"""The geometry design rules measure with (queue item 65). Spec: tools/design-rules."""

from __future__ import annotations

import math

import pytest

from solidworks_mcp.adapters import design_geometry as geo

UP = [0.0, 1.0, 0.0]


@pytest.mark.parametrize(
    ("normal", "expected"),
    [
        ([1, 0, 0], 0.0),
        ([0, 1, 0], None),
        ([0, -1, 0], None),
        ([math.cos(math.radians(2)), math.sin(math.radians(2)), 0], 2.0),
        ([math.cos(math.radians(2)), -math.sin(math.radians(2)), 0], -2.0),
        ([0, 1.0000001, 0], None),
    ],
)
def test_a_flat_face_draft(normal: list[float], expected: float | None) -> None:
    assert geo.draft_deg(normal, UP) == expected


@pytest.mark.parametrize(
    ("type_", "axis", "half", "expected"),
    [
        ("cylinder", [0, 1, 0], 0.0, 0.0),
        ("cylinder", [0, -1, 0], 0.0, 0.0),
        ("cone", [0, 1, 0], -3.0, 3.0),
        ("cylinder", [1, 0, 0], 0.0, None),
    ],
)
def test_a_round_face_draft(
    type_: str, axis: list[float], half: float, expected: float | None
) -> None:
    assert geo.round_draft(type_, axis, UP, half) == expected


def test_along_and_axis_distance() -> None:
    assert geo.along([0, -2, 0], UP)
    assert not geo.along([1, 1, 0], UP)
    assert geo.axis_distance([3, 4, 9], [0, 0, 0], [0, 0, 2]) == 5.0


def test_concave_round_faces() -> None:
    # A hole along z through the origin: the normal at (3, 0, 0) points in.
    assert geo.concave([-1, 0, 0], [3, 0, 0], [0, 0, 0], [0, 0, 1])
    assert not geo.concave([1, 0, 0], [3, 0, 0], [0, 0, 0], [0, 0, 1])


def _face(id_: str, x: float, radius: float, angle: float | None) -> geo.RoundFace:
    return geo.RoundFace(id_, [x, 0.0, 5.0], [0.0, 0.0, 1.0], radius, angle)


def test_half_cylinders_group_into_a_hole_and_a_part_turn_stays_a_rounding() -> None:
    groups = geo.group_round(
        [
            _face("a", 0, 3, 180.0),
            _face("b", 0, 3, 180.0),
            _face("c", 10, 3, 90.0),  # another axis
            _face("d", 0, 2, None),  # another radius, a full turn
        ]
    )

    assert [[f.id for f in g.faces] for g in groups] == [["a", "b"], ["c"], ["d"]]
    assert [g.full for g in groups] == [True, False, True]


def test_a_tilted_axis_is_another_group() -> None:
    tilted = geo.RoundFace("t", [0.0, 0.0, 0.0], [0.0, 0.1, 0.995], 3, 180.0)

    groups = geo.group_round([_face("a", 0, 3, 180.0), tilted])

    assert len(groups) == 2
