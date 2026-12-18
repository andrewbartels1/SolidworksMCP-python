"""Summarise graded trials per arm and task, and compare two arms.

A trial passes when every file its task asks for passes (:mod:`.shape`).
Its part score is the share of those files that pass. The process figures
are reported as medians beside them.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Any

from .stats import paired_interval, pass_hat_k

#: Each graded trial's grade file, beside its record.
GRADE = "grade.json"
#: The process figures shown as medians.
FIGURES = (
    "solidworks_calls",
    "errors",
    "repeated_errors",
    "verify_model_calls",
    "duration_s",
    "output_tokens",
    "cost_usd",
)


def load_grades(run: Path) -> list[dict[str, Any]]:
    """Every graded trial under a run folder.

    Args:
        run: The run folder.

    Returns:
        list[dict[str, Any]]: Each ``grade.json``, in path order.
    """
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(run.rglob(GRADE))]


def _median(values: list[Any]) -> float | None:
    """The median of the values that were measured."""
    known = [v for v in values if v is not None]
    return median(known) if known else None


def summarise(grades: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
    """One row per arm and task.

    Args:
        grades: Graded trials.
        k: The k of pass^k.

    Returns:
        list[dict[str, Any]]: ``arm``, ``task``, ``trials``, ``passed``,
        ``pass_rate``, ``pass_hat_k`` (``None`` with fewer than k trials),
        ``part_score``, a median per process figure, and each trial's
        ``outcomes`` (1.0 for a pass) and ``scores`` for :func:`compare`.
    """
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for g in grades:
        groups[(g["arm"], g["task"])].append(g)
    rows = []
    for (arm, task), trials in sorted(groups.items()):
        passed = sum(1 for t in trials if t["passed"])
        rows.append(
            {
                "arm": arm,
                "task": task,
                "trials": len(trials),
                "passed": passed,
                "pass_rate": passed / len(trials),
                "pass_hat_k": pass_hat_k(len(trials), passed, k),
                "part_score": mean(t["part_score"] for t in trials),
                **{f: _median([t["process"].get(f) for t in trials]) for f in FIGURES},
                "outcomes": [1.0 if t["passed"] else 0.0 for t in trials],
                "scores": [float(t["part_score"]) for t in trials],
            }
        )
    return rows


def compare(
    rows: list[dict[str, Any]], arm_a: str, arm_b: str
) -> dict[str, Any] | None:
    """Arm A minus arm B over the tasks both ran, with bootstrap intervals.

    The intervals resample tasks and each task's trials (:func:`.stats.paired_interval`).

    Args:
        rows: :func:`summarise`' rows.
        arm_a: The arm under test.
        arm_b: The arm it is compared with.

    Returns:
        dict[str, Any] | None: ``pass_rate`` and ``part_score``, each
        ``(difference, low, high, tasks)``; ``None`` with no shared task.
    """
    by = {(r["arm"], r["task"]): r for r in rows}

    def per_task(arm: str, field: str) -> dict[str, list[float]]:
        return {task: r[field] for (a, task), r in by.items() if a == arm}

    rate = paired_interval(per_task(arm_a, "outcomes"), per_task(arm_b, "outcomes"))
    if rate is None:
        return None
    score = paired_interval(per_task(arm_a, "scores"), per_task(arm_b, "scores"))
    return {"a": arm_a, "b": arm_b, "pass_rate": rate, "part_score": score}


def _cell(value: Any) -> str:
    """A table cell: numbers rounded, unknowns as a dash."""
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.3g}"
    return str(value)


def markdown(
    rows: list[dict[str, Any]], k: int, comparison: dict[str, Any] | None
) -> str:
    """The report as Markdown.

    Args:
        rows: :func:`summarise`' rows.
        k: The k of pass^k.
        comparison: :func:`compare`'s result, if two arms were compared.

    Returns:
        str: A table per arm and task, then the comparison.
    """
    head = [
        "arm",
        "task",
        "trials",
        "passed",
        "pass_rate",
        f"pass^{k}",
        "part_score",
        *FIGURES,
    ]
    lines = [
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
    ]
    for r in rows:
        values = [
            r["arm"],
            r["task"],
            r["trials"],
            r["passed"],
            r["pass_rate"],
            r["pass_hat_k"],
            r["part_score"],
            *(r[f] for f in FIGURES),
        ]
        lines.append("| " + " | ".join(_cell(v) for v in values) + " |")
    if any(r["pass_hat_k"] is None for r in rows):
        lines.append(f"\npass^{k} is `-` where an arm ran fewer than {k} trials.")
    if comparison:
        lines.append(
            f"\n**{comparison['a']} minus {comparison['b']}** (95 % bootstrap interval over tasks):\n"
        )
        for name in ("pass_rate", "part_score"):
            diff, low, high, tasks = comparison[name]
            verdict = "within noise" if low <= 0 <= high else "a difference"
            lines.append(
                f"- {name}: {diff:+.3f} [{low:+.3f}, {high:+.3f}] over {tasks} tasks: {verdict}"
            )
    return "\n".join(lines) + "\n"
