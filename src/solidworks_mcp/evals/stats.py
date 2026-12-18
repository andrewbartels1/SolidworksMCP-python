"""pass^k, pass@k and the paired bootstrap interval between two arms.

pass^k is τ-bench's: the chance that all k of k trials of a task pass,
estimated without bias from n trials with c passes as C(c, k) / C(n, k).
The interval follows SkillsBench: a 95 % percentile bootstrap of the mean
paired difference, 1,000 resamples, a fixed seed. Each resample draws the
tasks and then, within each task, each arm's trials, so a comparison on one
task still shows how much its five trials vary.
"""

from __future__ import annotations

import random
from math import comb
from statistics import mean

#: Bootstrap resamples, and the seed that makes an interval repeatable.
RESAMPLES = 1000
SEED = 207


def pass_hat_k(n: int, c: int, k: int) -> float | None:
    """The unbiased estimate of pass^k for one task.

    Args:
        n: Trials run.
        c: Trials passed.
        k: Trials that must all pass.

    Returns:
        float | None: C(c, k) / C(n, k), or ``None`` when ``n < k``.

    Example:
        >>> pass_hat_k(5, 4, 2)
        0.6
    """
    if k < 1 or n < k:
        return None
    return comb(c, k) / comb(n, k)


def pass_at_k(n: int, c: int, k: int) -> float | None:
    """The unbiased estimate of pass@k: at least one of k trials passes.

    Args:
        n: Trials run.
        c: Trials passed.
        k: Trials drawn.

    Returns:
        float | None: 1 - C(n - c, k) / C(n, k), or ``None`` when ``n < k``.

    Example:
        >>> pass_at_k(5, 1, 2)
        0.4
    """
    if k < 1 or n < k:
        return None
    return 1 - comb(n - c, k) / comb(n, k)


def paired_interval(
    a: dict[str, list[float]],
    b: dict[str, list[float]],
    resamples: int = RESAMPLES,
    seed: int = SEED,
) -> tuple[float, float, float, int] | None:
    """The mean of ``a - b`` over shared tasks, with its 95 % bootstrap interval.

    Args:
        a: Task -> arm A's trial outcomes (1.0 or 0.0 for a pass, or scores).
        b: Task -> arm B's.
        resamples: Bootstrap resamples.
        seed: Random seed, so the same data give the same interval.

    Returns:
        tuple | None: ``(difference, low, high, tasks)``, or ``None`` when the
        arms share no task with trials in both.

    Example:
        >>> diff, low, high, tasks = paired_interval({"t": [1, 1, 1, 1, 0]}, {"t": [1, 1, 1, 0, 0]})
        >>> round(diff, 3), low <= 0 <= high, tasks
        (0.2, True, 1)
    """
    tasks = sorted(t for t in set(a) & set(b) if a[t] and b[t])
    if not tasks:
        return None
    rng = random.Random(seed)

    def resampled() -> float:
        drawn = rng.choices(tasks, k=len(tasks))
        return mean(
            mean(rng.choices(a[t], k=len(a[t]))) - mean(rng.choices(b[t], k=len(b[t])))
            for t in drawn
        )

    means = sorted(resampled() for _ in range(resamples))
    low = means[int(0.025 * resamples)]
    high = means[min(int(0.975 * resamples), resamples - 1)]
    return mean(mean(a[t]) - mean(b[t]) for t in tasks), low, high, len(tasks)
