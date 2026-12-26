"""Recommend a worker count from matched read timings without dispatching work."""
from .contracts import _require, _text


def choose_read_capacity(blocks, *, capacity, minimum_efficiency_pct=0, min_saving_us=0):
    """Compare complete blocks of {worker count: elapsed microseconds}.

    Start with one worker. Each larger count must meet the efficiency floor
    and beat the current choice by more than the margin both on average and
    in a strict majority of blocks. Report total savings against that choice
    and aggregate efficiency in basis points rounded down.
    """
    return _compare_counts(blocks, capacity, minimum_efficiency_pct, min_saving_us,
                           lambda count, current: True)


def _compare_counts(blocks, capacity, minimum_efficiency_pct, min_saving_us, fits):
    """Keep the reference at the last count that passed both gates."""
    _require(type(capacity) is int and 1 <= capacity <= 4, "Supply one to four workers")
    _require(type(minimum_efficiency_pct) is int and 0 <= minimum_efficiency_pct <= 100,
             "Supply a whole percentage from 0 to 100")
    _require(type(min_saving_us) is int and min_saving_us >= 0,
             "Supply a nonnegative integer margin in microseconds")
    _require(isinstance(blocks, dict) and len(blocks) >= 2 and all(map(_text, blocks)),
             "Supply at least two named blocks")
    counts = range(1, capacity + 1)
    for row in blocks.values():
        _require(isinstance(row, dict) and row.keys() == set(counts)
                 and all(type(n) is int and type(t) is int and t > 0 for n, t in row.items()),
                 "Supply positive integer microseconds for every worker count in each block")

    totals = {n: sum(row[n] for row in blocks.values()) for n in counts}
    chosen = 1
    details = []
    for n in counts:
        cost = n * totals[n]
        meets_floor = 100 * totals[1] >= minimum_efficiency_pct * cost
        saving = totals[chosen] - totals[n]
        wins = sum(row[chosen] - row[n] > min_saving_us for row in blocks.values())
        details.append(dict(count=n, total_us=totals[n], efficiency_bp=10_000 * totals[1] // cost,
                            meets_floor=meets_floor, compared_to=chosen, saving_us=saving, wins=wins))
        if (meets_floor and saving > min_saving_us * len(blocks)
                and 2 * wins > len(blocks) and fits(n, chosen)):
            chosen = n
    return dict(count=chosen, details=details)


def _balance_pairwise(queues, costs, offsets):
    """Try one exchange per pair before pinning, keeping each worker active."""
    from itertools import combinations

    load = {w: offsets.get(w, 0) + sum(costs[key] for key in queue)
            for w, queue in queues.items()}
    for left, right in combinations(queues, 2):
        a, b = queues[left], queues[right]
        gap = load[left] - load[right]
        best = abs(gap)
        if best < 2:
            continue
        # Both queues are in descending cost order. Move one pointer toward
        # a smaller absolute gap on each comparison, retaining ties.
        i = j = 0
        swap = None
        while i < len(a) and j < len(b):
            delta = costs[a[i]] - costs[b[j]]
            after = gap - 2 * delta
            if abs(after) < best:
                swap = i, j, delta
                best = abs(after)
            if after == 0:
                break
            if after < 0:
                i += 1
            else:
                j += 1
        if swap is not None:
            i, j, delta = swap
            a[i], b[j] = b[j], a[i]
            load[left] -= delta
            load[right] += delta
            a.sort(key=costs.get, reverse=True)
            b.sort(key=costs.get, reverse=True)


def read_batches(batches, *, workers, start_offsets_ms):
    """Plan one activation per owner across up to four independent read batches.

    Keep batch names and read IDs separate. Carry each estimated finish time
    into the next assignment without waiting for the slowest queue. The host
    selects capacity first and pins and verifies each (batch, read) separately.
    """
    from .delivery import read_queues

    _require(isinstance(batches, dict) and 1 <= len(batches) <= 4 and all(map(_text, batches)),
             "Supply one to four named independent batches")
    _require(isinstance(start_offsets_ms, dict), "Supply observed start delays")
    available = start_offsets_ms.copy()
    assignments = {}
    for name, costs in batches.items():
        queues = read_queues(costs, workers=workers, start_offsets_ms=available)
        _balance_pairwise(queues, costs, available)
        for owner, queue in queues.items():
            assignments.setdefault(owner, {})[name] = queue
            available[owner] += sum(costs[key] for key in queue)
    return {owner: assignments[owner] for owner in workers if owner in assignments}


def balance_read_window(duration_ms, *, workers, rounds, worker_ms):
    """Refine an unbound read window using per-worker observations.

    Exchange independent reads within a round, keeping its queue sizes and
    active workers. Only accept a strictly better sorted finish-time profile.
    One sweep over worker pairs per round keeps planning bounded.
    """
    from itertools import combinations
    from .delivery import read_window

    window = read_window(duration_ms, workers=workers, rounds=rounds)
    _require(isinstance(worker_ms, dict) and worker_ms.keys() == set(workers)
             and all(isinstance(row, dict) and row.keys() == duration_ms.keys()
                     and all(type(t) is int and t > 0 for t in row.values())
                     for row in worker_ms.values()),
             "Supply positive integer milliseconds per read for every worker")
    load = {w: sum(worker_ms[w][key] for batch in window for key in batch[w])
            for w in window[0]}
    for batch in window:
        for left, right in combinations(load, 2):
            a, b = batch[left], batch[right]
            x, y = worker_ms[left], worker_ms[right]
            best = sorted((load[left], load[right]), reverse=True)
            swap = None
            for i, u in enumerate(a):
                for j, v in enumerate(b):
                    new_left = load[left] + x[v] - x[u]
                    new_right = load[right] + y[u] - y[v]
                    profile = sorted((new_left, new_right), reverse=True)
                    if profile < best:
                        best = profile
                        swap = i, j, new_left, new_right
            if swap is not None:
                i, j, load[left], load[right] = swap
                a[i], b[j] = b[j], a[i]
    return window
