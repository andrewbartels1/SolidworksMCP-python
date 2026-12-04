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


def test_samples_come_from_every_size_of_triangle() -> None:
    centres = [[float(i)] for i in range(101)]
    assert rules.spread(centres, 5) == [[0], [25], [50], [75], [100]]
    assert rules.spread(centres[:3], 5) == centres[:3]


def test_the_largest_triangle_gives_the_point() -> None:
    small = [0, 0, 0, 1, 0, 0, 0, 1, 0]
    large = [0, 0, 5, 6, 0, 5, 0, 6, 5]
    assert rules.triangle_centres(small + large)[0] == [2, 2, 5]
    assert len(rules.triangle_centres(small + large)) == 2
    assert rules.triangle_centres([]) == []


def test_round_surface_parameters_in_mm() -> None:
    base = [0.001, 0.002, 0.003, 0, 1, 0, 0.004]
    wall = {"axis": Y, "axis_point_mm": [1, 2, 3], "radius_mm": 4}
    assert rules.surface_fields("cylinder", base) == wall
    cone = rules.surface_fields("cone", [*base, math.pi / 4, 1, 0, 0])
    assert cone == {**wall, "half_angle_deg": 45}
    ring = {"center_mm": [1, 2, 3], "axis": Y, "major_radius_mm": 4}
    assert rules.surface_fields("torus", [*base, 0.001]) == {
        **ring,
        "minor_radius_mm": 1,
    }
    assert rules.surface_fields("torus", [*base, 0.005])["self_intersecting"] is True
    assert rules.surface_fields("sphere", [0, 0, 0, 0.005])["radius_mm"] == 5


def test_a_wall_spans_an_angle_unless_it_is_full() -> None:
    assert rules.wall_angle(1, 1 + math.pi / 2) == 90
    assert rules.wall_angle(0, 2 * math.pi) is None


@pytest.mark.parametrize(
    ("feature", "angle", "smooth", "fillet"),
    [
        ("Fillet", None, 0, True),
        ("Extrusion", 90, 2, True),
        ("Extrusion", 180, 2, False),  # a slot's end
        ("Extrusion", 90, 0, False),
        ("Extrusion", None, 0, False),
    ],
)
def test_what_is_a_fillet(
    feature: str, angle: float | None, smooth: int, fillet: bool
) -> None:
    assert rules.is_fillet(feature, angle, smooth) is fillet


def test_a_tube_is_judged_from_its_own_centre() -> None:
    ring = rules.surface_fields("torus", [0, 0, 0, 0, 0, 1, 0.010, 0.002])
    # The inside of a doughnut's ring: its normal points at the hole.
    inside = sample([8, 0, 0], [-1, 0, 0], 0, 0)
    assert rules.face_role(ring, inside, False) == "boss"
    assert rules.face_role(ring, sample([8, 0, 0], X, 0, 0), False) == "hole"


def test_a_wall_and_a_ball_have_roles() -> None:
    wall = rules.surface_fields("cylinder", [0, 0, 0, 0, 0, 1, 0.003])
    assert rules.face_role(wall, sample([3, 0, 9], [-1, 0, 0], 0, 0), False) == "hole"
    ball = rules.surface_fields("sphere", [0, 0, 0, 0.003])
    assert rules.face_role(ball, sample([3, 0, 0], X, 0, 0), False) == "boss"


def test_only_a_flat_face_is_on_a_side() -> None:
    assert rules.faces_side(Y, Y)
    assert not rules.faces_side(X, Y)
    assert not rules.faces_side(None, Y)


def test_a_long_listing_says_it_was_cut() -> None:
    assert rules.page("abc", 3) == (["a", "b", "c"], {"count": 3})
    assert rules.page("abc", 2) == (
        ["a", "b"],
        {"count": 2, "truncated": True, "total": 3},
    )


def test_a_ray_can_meet_an_edge_or_a_vertex() -> None:
    values = [v for kind in (17, 20, 24) for v in (0, 0, kind, 0, 0, 0, 0, 1, 0)]
    hits = rules.ray_hits(values, [0, 0, 0], Y)
    assert [h.on for h in hits] == ["face", "edge", "vertex"]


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


def test_an_edge_round_a_wall_at_one_height_is_a_circle() -> None:
    wall = [0.001, 0, 0, 0, 1, 0, 0.003]
    level = [[0.004, 0.005, 0], [0.001, 0.005005, 0.003], [0.001, 0.004995, -0.003]]
    circle = [0.001, 0.005, 0, 0, 1, 0, 0.003]
    assert rules.rim_circle(wall, level) == pytest.approx(circle)
    assert rules.rim_circle(wall, [[0.004, 0.005, 0], [0.001, 0.0051, 0.003]]) == []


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
