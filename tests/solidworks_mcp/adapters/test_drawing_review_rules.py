"""What get_drawing_contents reports from SolidWorks' raw values. Spec: tools/drawing-review."""

from __future__ import annotations

import math
from typing import Any

import pytest

from solidworks_mcp.adapters import drawing_review_rules as rules


@pytest.mark.parametrize(
    ("value", "param_type", "expected"),
    [
        (0.04, 0, 40.0),
        (math.pi / 2, 1, 90.0),
        (0.0000123, 2, 0.0123),
        (None, 0, None),
        ("x", 0, None),
    ],
)
def test_values_in_mm_or_degrees(value: Any, param_type: Any, expected: Any) -> None:
    assert rules.in_units(value, param_type) == expected


@pytest.mark.parametrize(
    ("tol_type", "expected"),
    [
        (0, None),
        (None, None),
        (2, {"type": "bilateral", "lower": -0.05, "upper": 0.1}),
        (3, {"type": "limit", "lower": -0.05, "upper": 0.1}),
        (1, {"type": "basic"}),
        (11, {"type": "general"}),
        (99, {"type": "type 99", "lower": -0.05, "upper": 0.1}),
    ],
)
def test_tolerances(tol_type: Any, expected: Any) -> None:
    assert rules.tolerance(tol_type, -0.00005, 0.0001, 0) == expected


def test_an_angle_tolerance_is_in_degrees() -> None:
    found = rules.tolerance(4, -math.pi / 180, math.pi / 180, rules.ANGULAR)

    assert found == {"type": "symmetric", "lower": -1.0, "upper": 1.0}


def test_a_dimension_row() -> None:
    assert rules.dimension_row("D1@Sketch1", 1, math.pi, None) == {
        "name": "D1@Sketch1",
        "kind": "angle",
        "value": 180.0,
        "tolerance": None,
    }


@pytest.mark.parametrize(
    ("kind", "name"),
    [(2, "bom"), (3, "revision"), (1, "hole"), (42, "unknown"), (None, "unknown")],
)
def test_table_names(kind: Any, name: str) -> None:
    assert rules.table_name(kind) == name


@pytest.mark.parametrize(
    ("rows", "columns", "window"),
    [
        (3, 3, (3, 3, False)),
        (250, 3, (100, 3, True)),
        (5, 40, (5, 20, True)),
        (None, 3, (0, 3, False)),
        (0, 0, (0, 0, False)),
    ],
)
def test_the_cell_window(rows: Any, columns: Any, window: Any) -> None:
    assert rules.cell_window(rows, columns) == window
