"""Recommend a worker count from matched read timings without dispatching work."""
from .contracts import _require, _text


def choose_read_capacity(blocks, *, capacity, minimum_efficiency_pct=0, min_saving_us=0):
    """Compare complete blocks of {worker count: elapsed microseconds}.

    Start with one worker. Each larger count must meet the efficiency floor
    and beat the current choice by more than the margin both on average and
    in a strict majority of blocks. Report total savings against that choice
    and aggregate efficiency in basis points rounded down.
    """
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
        if meets_floor and saving > min_saving_us * len(blocks) and 2 * wins > len(blocks):
            chosen = n
    return dict(count=chosen, details=details)
