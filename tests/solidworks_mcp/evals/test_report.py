"""A run is summarised per arm and task, and two arms compared (spec: agents/skill-evaluation)."""

from __future__ import annotations

import json
from pathlib import Path

from solidworks_mcp.evals import report


def _grade(arm: str, task: str, passed: bool, score: float, calls=10) -> dict:
    return {
        "arm": arm,
        "task": task,
        "passed": passed,
        "part_score": score,
        "process": {"solidworks_calls": calls, "cost_usd": None},
    }


GRADES = [
    _grade("skill", "part-pin", True, 1.0, 8),
    _grade("skill", "part-pin", True, 1.0, 12),
    _grade("skill", "part-pin", False, 0.0),
    _grade("baseline", "part-pin", False, 0.0),
    _grade("baseline", "part-pin", False, 0.0),
    _grade("baseline", "part-pin", True, 1.0),
    _grade("skill", "part-spider", True, 1.0),
]


def test_the_grades_are_loaded_from_the_run(tmp_path: Path) -> None:
    for i, g in enumerate(GRADES[:2]):
        trial = tmp_path / "t" / str(i)
        trial.mkdir(parents=True)
        (trial / report.GRADE).write_text(json.dumps(g), encoding="utf-8")

    assert report.load_grades(tmp_path) == GRADES[:2]


def test_each_arm_and_task_is_one_row() -> None:
    rows = report.summarise(GRADES, k=2)

    assert [(r["arm"], r["task"], r["trials"], r["passed"]) for r in rows] == [
        ("baseline", "part-pin", 3, 1),
        ("skill", "part-pin", 3, 2),
        ("skill", "part-spider", 1, 1),
    ]
    pin = rows[1]
    assert round(pin["pass_hat_k"], 4) == round(1 / 3, 4)
    assert (pin["solidworks_calls"], pin["cost_usd"]) == (10, None)
    assert rows[2]["pass_hat_k"] is None
    assert (pin["outcomes"], pin["scores"]) == ([1.0, 1.0, 0.0], [1.0, 1.0, 0.0])


def test_two_arms_are_compared_over_shared_tasks() -> None:
    comparison = report.compare(report.summarise(GRADES, 2), "skill", "baseline")

    assert comparison is not None
    diff, _low, _high, tasks = comparison["pass_rate"]
    assert (round(diff, 4), tasks) == (round(1 / 3, 4), 1)


def test_arms_with_no_shared_task_are_not_compared() -> None:
    assert report.compare(report.summarise(GRADES, 2), "skill", "nobody") is None


def test_the_markdown_says_when_a_difference_is_noise() -> None:
    rows = report.summarise(GRADES, 2)

    text = report.markdown(rows, 2, report.compare(rows, "skill", "baseline"))

    assert "| arm | task |" in text
    assert "| skill | part-spider | 1 | 1 | 1 | - | 1 |" in text
    assert "pass^2 is `-` where an arm ran fewer than 2 trials." in text
    assert "**skill minus baseline**" in text
    assert "within noise" in text


def test_a_clear_difference_is_called_one() -> None:
    rows = report.summarise(GRADES[:6], 3)
    interval = (0.5, 0.2, 0.8, 4)
    comparison = {"a": "x", "b": "y", "pass_rate": interval, "part_score": interval}

    text = report.markdown(rows, 3, comparison)

    assert "a difference" in text
    assert "fewer than" not in text
