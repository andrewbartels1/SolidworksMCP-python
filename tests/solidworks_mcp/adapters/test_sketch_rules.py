"""The maths of sketch curves (queue item 46). Spec: tools/sketch-curves."""

from __future__ import annotations

import pytest

from solidworks_mcp.adapters.sketch_rules import (
    curve_ends,
    curve_expression,
    curve_value,
    defined_by_design,
    ellipse_point,
    fix_note,
    fixed_entities,
)
from solidworks_mcp.exceptions import InputRefused


@pytest.mark.parametrize(
    ("expression", "value"),
    [
        ("t", 2),
        ("2*t^2 - 1", 7),
        ("-t/4 + abs(-1)", 0.5),
        ("sqrt(t*8)", 4),
        ("cos(pi)", -1),
        (" exp(0) ", 1),
    ],
)
def test_values(expression: str, value: float) -> None:
    assert curve_value(expression, 2) == pytest.approx(value)


@pytest.mark.parametrize(
    ("expression", "reason"),
    [
        ("5*foo(t)", r"Can't work out 'foo\(t\)'"),
        ("x", "Can't work out 'x'"),
        ("'t'", "Can't work out"),
        ("t +", "isn't an expression"),
        ("1/t", "has no value at t = 0"),
        ("sqrt(t - 1)", "has no value at t = 0"),
        ("(t - 8)^0.5", "has no value at t = 0"),
    ],
)
def test_what_is_refused(expression: str, reason: str) -> None:
    with pytest.raises(InputRefused, match=reason):
        curve_value(expression, 0)


def test_ends() -> None:
    assert curve_ends("t", "5*sin(t/5)", 0, 40) == ([0, 0], [40, 4.9468])
    with pytest.raises(InputRefused, match="two halves"):
        curve_ends("cos(t)", "sin(t)", 0, 2 * 3.14159265)


def test_what_solidworks_is_given() -> None:
    assert curve_expression("sqrt(t)**2", 1) == "sqr(t)^2"
    assert curve_expression("t + 1", 0.5) == "(t + 1)*0.5"


@pytest.mark.parametrize(
    ("turn", "angle", "expected"),
    [(0, 0, (11, 0)), (0, 90, (1, 5)), (90, 0, (1, 10)), (0, 180, (-9, 0))],
)
def test_points_of_an_ellipse(
    turn: float, angle: float, expected: tuple[float, float]
) -> None:
    assert ellipse_point((1, 0), (20, 10), turn, angle) == pytest.approx(expected)


def test_what_a_fix_holds() -> None:
    relations = [
        {"type": "fix", "entities": ["Line_1"]},
        {"type": "horizontal", "entities": ["Line_2"]},
        {"type": "fixed slot", "entities": ["Slot_3", "Line_1"]},
        {"type": "block fixed"},
    ]
    assert fixed_entities(relations) == ["Line_1", "Slot_3"]


@pytest.mark.parametrize(
    ("state", "fixed", "expected"),
    [
        ("fully_defined", [], True),
        ("fully_defined", ["Line_1"], False),
        ("under_defined", [], False),
    ],
)
def test_defined_by_design(state: str, fixed: list[str], expected: bool) -> None:
    assert defined_by_design(state, fixed) is expected


def test_the_note_names_each_fixed_entity() -> None:
    note = fix_note(["Line_1", "Circle_2"])
    assert note.startswith("Fully defined only by a Fix on Line_1, Circle_2")
    assert "add_sketch_dimension" in note
