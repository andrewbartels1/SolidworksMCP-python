"""The selftest's hand calculations come out as the design says."""

from __future__ import annotations

import pytest

from solidworks_mcp.selftest import expected as ex


def test_block_hole_fillet_and_pin_volumes() -> None:
    assert ex.BLOCK_VOLUME_MM3 == 8000.0
    assert ex.HOLE_VOLUME_MM3 == pytest.approx(7214.60, abs=0.01)
    assert ex.FILLET_VOLUME_MM3 == pytest.approx(7180.27, abs=0.01)
    assert ex.PIN_VOLUME_MM3 == pytest.approx(1417.64, abs=0.01)


def test_boxes_are_in_model_axes() -> None:
    assert ex.BLOCK_BOX_MM == [40.0, 10.0, 20.0]
    assert ex.PIN_BOX_MM == [9.5, 20.0, 9.5]


def test_the_pin_clears_the_hole() -> None:
    assert ex.HOLE_RADIUS_MM - ex.PIN_RADIUS_MM == pytest.approx(0.25)


@pytest.mark.parametrize(
    ("low", "high", "up"),
    [
        ([-20, 0, -10], [20, 10, 10], (1, 1)),
        ([-10, -20, 0], [10, 20, 10], (2, 1)),
        ([-10, -20, -10], [10, 20, 0], (2, -1)),
        ([0, -20, -10], [10, 20, 10], (0, 1)),
        ([-20, -5, -10], [20, 5, 10], None),
    ],
)
def test_up_axis_is_the_one_the_block_was_extruded_along(low, high, up) -> None:
    assert ex.up_axis(low, high) == up


@pytest.mark.parametrize(
    ("up", "point", "size", "name"),
    [
        ((1, 1), [0.0, 10.0, 0.0], [40.0, 10.0, 20.0], "+Y"),
        ((2, 1), [0.0, 0.0, 10.0], [20.0, 40.0, 10.0], "+Z"),
        ((2, -1), [0.0, 0.0, -10.0], [20.0, 40.0, 10.0], "-Z"),
        ((0, 1), [10.0, 0.0, 0.0], [10.0, 20.0, 40.0], "+X"),
    ],
)
def test_in_template_puts_y_on_the_up_axis(up, point, size, name) -> None:
    assert ex.in_template([0.0, 10.0, 0.0], up) == point
    assert ex.in_template(ex.BLOCK_BOX_MM, up, size=True) == size
    assert ex.axis_name(up) == name


def test_edge_name_is_metres_without_negative_zero() -> None:
    assert ex.edge_name(ex.FILLET_EDGE_M) == "0,0.01,0.01"
    assert ex.edge_name([-0.0, 0.01, 0.0]) == "0,0.01,0"
