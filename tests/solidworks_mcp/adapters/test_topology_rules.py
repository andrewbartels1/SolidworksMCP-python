"""Geometry rules behind the face, edge and ray listings (queue item 45).

Spec: tools/topology-queries. The surfaces here are built from their
equations, so each rule is checked against geometry with a known answer.
"""

from __future__ import annotations

import math

import pytest

from solidworks_mcp.adapters import topology_rules as rules
from solidworks_mcp.adapters.topology_rules import SurfaceSample

X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]


def sample(
    point: list[float],
    normal: list[float],
    k1: float,
    k2: float,
    directions: tuple[list[float], list[float]] = (X, Y),
) -> SurfaceSample:
    """A sample with its curvatures in 1/mm."""
    return SurfaceSample(point, normal, directions, (k1, k2))


def cylinder(radius: float, side: float = 1.0) -> list[SurfaceSample]:
    """A wall about the z axis: a boss (side 1) or a hole (side -1)."""
    return [
        sample(
            [radius * math.cos(a), radius * math.sin(a), 3 * a],
            [side * math.cos(a), side * math.sin(a), 0.0],
            0.0,
            side / radius,
            (Z, X),
        )
        for a in (0.0, 0.4, 0.9, 1.7, 2.6)
    ]


def sphere(radius: float) -> list[SurfaceSample]:
    """Points on a ball about the origin."""
    ways = [X, Y, Z, rules.unit([1, 1, 1]), rules.unit([1, -2, 1])]
    return [
        sample([radius * c for c in n], list(n), 1 / radius, 1 / radius) for n in ways
    ]


def test_types() -> None:
    assert [rules.face_type(i) for i in range(4001, 4007)] == list(rules.FACE_TYPES)
    assert [rules.curve_type(i) for i in range(3001, 3005)] == list(rules.CURVE_TYPES)


def test_the_largest_triangle_gives_the_point() -> None:
    small = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    large = [0, 0, 5, 6, 0, 5, 0, 6, 5]
    assert rules.largest_triangle_centre(small + large) == [2, 2, 5]
    assert rules.largest_triangle_centre([]) is None


@pytest.mark.parametrize(
    ("normal", "axis", "blend", "role"),
    [
        (X, Z, False, "boss"),
        ([-1, 0, 0], Z, False, "hole"),
        (X, None, False, "boss"),
        ([-1, 0, 0], None, False, "hole"),
        (X, Z, True, "fillet"),
    ],
)
def test_round_roles(
    normal: list[float], axis: list[float] | None, blend: bool, role: str
) -> None:
    centre = [0.0, 0.0, 0.0 if axis is None else -20.0]
    assert rules.round_role(normal, [3, 0, 0], centre, axis, blend) == role


def test_a_surface_sample_turns_to_the_outward_normal() -> None:
    # A 3 mm hole's wall: the surface's normal points out of the axis, and the
    # face's (out of the material) points in.
    evaluated = [1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 1 / 0.003]
    wall = rules.surface_sample([0.003, 0, 0], evaluated, True)
    assert wall.point == [3, 0, 0]
    assert wall.normal == [-1, 0, 0]
    assert wall.curvatures == pytest.approx((0, -1 / 3))
    assert rules.surface_sample([0.003, 0, 0], evaluated, False).normal == [1, 0, 0]


@pytest.mark.parametrize(
    ("k1", "k2", "expected"),
    [
        (0.0, 0.0, {"shape": "flat"}),
        (0.1, 0.5, {"shape": "convex", "min_radius_mm": 2, "max_radius_mm": 10}),
        (-0.5, -0.1, {"shape": "concave", "min_radius_mm": 2, "max_radius_mm": 10}),
        (-0.1, 0.5, {"shape": "saddle", "min_radius_mm": 2, "max_radius_mm": 10}),
        (0.0, 0.5, {"shape": "ridge", "min_radius_mm": 2}),
        (-0.5, 0.0, {"shape": "valley", "min_radius_mm": 2}),
    ],
)
def test_curvature_shapes(k1: float, k2: float, expected: dict[str, object]) -> None:
    assert rules.curvature_summary([sample(X, Z, k1, k2)]) == expected


def test_a_face_of_several_shapes_is_mixed() -> None:
    samples = [sample(X, Z, 0.1, 0.1), sample(Y, Z, -0.1, 0.1)]
    assert rules.curvature_summary(samples)["shape"] == "mixed"


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_a_spline_that_is_a_cylinder(side: float) -> None:
    fit = rules.fit_analytic(cylinder(5, side))
    assert fit is not None
    assert fit["type"] == "cylinder"
    assert fit["radius_mm"] == pytest.approx(5)
    assert fit["axis"] == Z
    assert fit["axis_point_mm"] == pytest.approx([0, 0, 0])


def test_a_spline_that_is_a_sphere() -> None:
    fit = rules.fit_analytic(sphere(7))
    assert fit is not None
    assert fit["type"] == "sphere"
    assert fit["radius_mm"] == pytest.approx(7)
    assert fit["center_mm"] == pytest.approx([0, 0, 0])


def test_a_spline_that_is_a_plane() -> None:
    flat = [sample([x, y, 4], Z, 0, 0) for x in (0, 9) for y in (0, 9)]
    assert rules.fit_analytic(flat) == {"type": "plane", "normal": Z}


@pytest.mark.parametrize(
    "samples",
    [
        pytest.param(sphere(7)[:3], id="too few points"),
        pytest.param(sphere(7)[:4] + sphere(9)[4:], id="two radii"),
        pytest.param(cylinder(5)[:4] + [sample([0, 0, 0], Z, 0, 0)], id="partly flat"),
        pytest.param(
            [sample([x, y, x], Z, 0, 0) for x in (0, 9) for y in (0, 9)],
            id="flat but stepped",
        ),
        pytest.param(
            [sample([i, 0, 0], Z, 0.1, 0.2) for i in range(4)], id="egg-shaped"
        ),
    ],
)
def test_a_truly_freeform_face_fits_nothing(samples: list[SurfaceSample]) -> None:
    assert rules.fit_analytic(samples) is None


def test_a_block_edge_an_inside_corner_and_a_tangent_edge() -> None:
    # A block's top (+y) and right (+x) faces: the edge runs along -z around
    # the top's loop, counterclockwise seen from above.
    assert rules.edge_convexity(Y, X, [0, 0, -1]) == ("convex", 90)
    # A slot's floor (+y) and its right-hand wall, which faces -x.
    assert rules.edge_convexity(Y, [-1, 0, 0], [0, 0, -1]) == ("concave", 270)
    assert rules.edge_convexity(Y, Y, X) == ("smooth", 180)


def test_a_chamfered_edge_is_wider() -> None:
    sloped = rules.unit([1, 1, 0])
    assert rules.edge_convexity(Y, sloped, [0, 0, -1]) == ("convex", 135)


@pytest.mark.parametrize(
    ("reversed_", "in_sense", "sign"),
    [(False, True, 1), (True, True, -1), (False, False, -1), (True, False, 1)],
)
def test_the_tangent_follows_the_loop(
    reversed_: bool, in_sense: bool, sign: int
) -> None:
    assert rules.edge_tangent([0, 0, 2], reversed_, in_sense) == [0, 0, sign]


def test_a_full_circle_spans_360() -> None:
    assert rules.arc_angle(2 * math.pi * 3, 3) == 360


def test_a_direction_needs_a_length() -> None:
    with pytest.raises(ValueError, match=r"not be \[0, 0, 0\]"):
        rules.unit([0, 0, 0])


def test_ray_hits_are_sorted_and_only_ahead() -> None:
    def hit(y: float, kind: int) -> list[float]:
        return [0, 0, kind, 0, y / 1000, 0, 0, 1, 0]

    values = hit(0, 1 | 32) + hit(60, 1 | 32) + hit(10, 1 | 16)
    hits = rules.ray_hits(values, [0, 50, 0], [0, -1, 0])
    assert [(h.index, h.point_mm, h.distance_mm) for h in hits] == [
        (2, [0, 10, 0], 40),
        (0, [0, 0, 0], 50),
    ]
    assert [(h.enters, h.exits) for h in hits] == [(True, False), (False, True)]
