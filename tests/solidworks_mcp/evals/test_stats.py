"""pass^k, pass@k and the paired interval (spec: agents/skill-evaluation)."""

from __future__ import annotations

import pytest

from solidworks_mcp.evals.stats import paired_interval, pass_at_k, pass_hat_k


@pytest.mark.parametrize(
    ("n", "c", "k", "expected"),
    [(5, 5, 5, 1.0), (5, 4, 5, 0.0), (5, 4, 2, 0.6), (5, 0, 1, 0.0)],
)
def test_pass_hat_k(n, c, k, expected) -> None:
    assert pass_hat_k(n, c, k) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("n", "c", "k", "expected"),
    [(5, 1, 2, 0.4), (5, 0, 3, 0.0), (5, 5, 1, 1.0)],
)
def test_pass_at_k(n, c, k, expected) -> None:
    assert pass_at_k(n, c, k) == pytest.approx(expected)


@pytest.mark.parametrize("estimate", [pass_hat_k, pass_at_k])
@pytest.mark.parametrize(("n", "k"), [(2, 3), (3, 0)])
def test_too_few_trials_give_no_estimate(estimate, n, k) -> None:
    assert estimate(n, 0, k) is None


def test_the_interval_is_over_shared_tasks_and_repeatable() -> None:
    a = {"x": [1.0, 1.0], "y": [1.0, 0.0], "z": [0.0, 1.0], "only_a": [0.0]}
    b = {"x": [0.0, 1.0], "y": [0.0, 1.0], "z": [0.0, 1.0], "only_b": [1.0]}

    first = paired_interval(a, b)

    assert first is not None
    diff, low, high, tasks = first
    assert (round(diff, 6), tasks) == (round(1 / 6, 6), 3)
    assert low <= diff <= high
    assert paired_interval(a, b) == first


def test_four_of_five_against_three_of_five_is_within_noise() -> None:
    """The spec's scenario: one task, so the trials' own variation must show."""
    result = paired_interval({"t": [1, 1, 1, 1, 0]}, {"t": [1, 1, 1, 0, 0]})

    assert result is not None
    diff, low, high, _tasks = result
    assert round(diff, 6) == 0.2
    assert low <= 0 <= high


def test_every_trial_passing_in_one_arm_and_none_in_the_other_is_clear() -> None:
    result = paired_interval({"t": [1.0] * 5}, {"t": [0.0] * 5})

    assert result == (1.0, 1.0, 1.0, 1)


@pytest.mark.parametrize(
    ("a", "b"), [({"x": [1.0]}, {"y": [1.0]}), ({"x": []}, {"x": [1.0]})]
)
def test_no_shared_task_with_trials_gives_no_interval(a, b) -> None:
    assert paired_interval(a, b) is None
