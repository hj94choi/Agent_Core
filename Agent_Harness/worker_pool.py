"""Optional CPU selection for an authorized, disposable worker process."""
from contextlib import contextmanager


def _snapshot(current):
    mask = current()
    if (not isinstance(mask, (set, frozenset)) or not mask
            or not all(type(cpu) is int and cpu >= 0 for cpu in mask)):
        raise ValueError("Expected a nonempty set of allowed logical processors")
    return frozenset(mask)


@contextmanager
def shared_worker_pool(cores, *, workers, current, apply):
    """Temporarily share one allowed processor per approved physical core.

    The host supplies ordered sibling groups excluding reserved cores. Both
    callbacks must operate only on the current disposable worker process.
    """
    if type(workers) is not int or not 2 <= workers <= 4:
        raise ValueError("Supply two to four workers")
    if not callable(current) or not callable(apply):
        raise ValueError("Supply worker mask callbacks")
    if not isinstance(cores, (list, tuple)) or not cores:
        raise ValueError("Supply ordered physical cores")
    seen = set()
    groups = []
    for group in cores:
        if not isinstance(group, (list, tuple)) or not group:
            raise ValueError("Supply a nonempty processor list per core")
        for cpu in group:
            if type(cpu) is not int or cpu < 0 or cpu in seen:
                raise ValueError("Logical processor indices must be distinct nonnegative integers")
            seen.add(cpu)
        groups.append(tuple(group))

    original = _snapshot(current)
    selected = set()
    for group in groups:
        for cpu in group:
            if cpu in original:
                selected.add(cpu)
                break
        if len(selected) == workers:
            break
    if len(selected) != workers:
        raise ValueError("Insufficient eligible physical cores")
    pool = frozenset(selected)
    if pool == original:
        yield pool
        return

    try:
        apply(pool)
        if _snapshot(current) != pool:
            raise RuntimeError("Worker mask did not match the selected pool")
        yield pool
    finally:
        # A failed setter may already have changed the mask.
        try:
            apply(original)
        finally:
            if _snapshot(current) != original:
                raise RuntimeError("Worker mask restoration failed")
