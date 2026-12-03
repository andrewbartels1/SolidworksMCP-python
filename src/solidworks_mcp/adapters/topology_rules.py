"""Geometry rules behind the face, edge and ray listings (queue item 45).

Pure functions on plain numbers, used by the SolidWorks adapter and the mock:
surface and curve types, a round wall's role, the shape of a freeform face,
whether an edge is convex, and the hits along a ray. The sources are in
``openspec/research/topology-queries.md``. Lengths are in whatever unit the
caller passes unless a name says ``mm``.

Curvatures follow SolidWorks's convention for the *outward* normal: positive
where the surface curves away from it (convex).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Vector = Sequence[float]

#: ``swSurfaceTypes_e`` to the types ``list_faces`` reports; the rest are freeform.
_SURFACES = {
    4001: "plane",
    4002: "cylinder",
    4003: "cone",
    4004: "sphere",
    4005: "torus",
}
FACE_TYPES = ("plane", "cylinder", "cone", "sphere", "torus", "freeform")
#: ``swCurveTypes_e`` to the types ``list_edges`` reports; the rest are other.
_CURVES = {3001: "line", 3002: "circle", 3003: "ellipse"}
CURVE_TYPES = ("line", "circle", "ellipse", "other")
CONVEXITIES = ("convex", "concave", "smooth")

#: Two faces meet smoothly when their normals are within 0.1 degree.
_SMOOTH_DEG = 0.1
#: A curvature (1/mm) below this is flat: a radius over 100 m.
_FLAT_PER_MM = 1e-5
#: How closely a freeform face's samples must agree to be an analytic surface.
_FIT = 1e-3

#: ``swRayPtsOpts_e``: normals, the entities hit, entering or leaving.
RAY_OPTIONS = 1 | 2 | 4
#: ``swRayPtsResults_e.swRayPtsResultsENTER`` and ``EXIT``.
_ENTER, _EXIT = 16, 32
#: Doubles per hit with normals on: body, ray, type, xyz, normal.
_HIT_SIZE = 9


# ---- vectors --------------------------------------------------------------


def dot(a: Vector, b: Vector) -> float:
    """The dot product."""
    return sum(x * y for x, y in zip(a, b, strict=True))


def cross(a: Vector, b: Vector) -> list[float]:
    """The cross product of two 3-vectors."""
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def minus(a: Vector, b: Vector) -> list[float]:
    """``a - b``."""
    return [x - y for x, y in zip(a, b, strict=True)]


def along(point: Vector, direction: Vector, distance: float) -> list[float]:
    """The point ``distance`` along ``direction`` from ``point``."""
    return [p + distance * d for p, d in zip(point, direction, strict=True)]


def unit(vector: Vector) -> list[float]:
    """The vector scaled to length 1.

    Raises:
        ValueError: The vector has no length.
    """
    length = math.hypot(*vector)
    if length == 0:
        raise ValueError("direction must not be [0, 0, 0].")
    return [c / length for c in vector]


# ---- types ----------------------------------------------------------------


def face_type(identity: int) -> str:
    """The face type for ``ISurface.Identity``.

    Example:
        >>> face_type(4002), face_type(4006)
        ('cylinder', 'freeform')
    """
    return _SURFACES.get(identity, "freeform")


def curve_type(identity: int) -> str:
    """The curve type for ``ICurve.Identity``.

    Example:
        >>> curve_type(3001), curve_type(3005)
        ('line', 'other')
    """
    return _CURVES.get(identity, "other")


# ---- faces ----------------------------------------------------------------


def largest_triangle_centre(triangles: Vector) -> list[float] | None:
    """The centroid of the largest display triangle, which lies on the face.

    Args:
        triangles: Nine numbers per triangle (``IFace2.GetTessTriangles``).

    Returns:
        list[float] | None: The centroid, or None with no triangles.
    """
    corners = [
        (triangles[i : i + 3], triangles[i + 3 : i + 6], triangles[i + 6 : i + 9])
        for i in range(0, len(triangles) - 8, 9)
    ]
    if not corners:
        return None
    a, b, c = max(
        corners, key=lambda t: math.hypot(*cross(minus(t[1], t[0]), minus(t[2], t[0])))
    )
    return [sum(p) / 3 for p in zip(a, b, c, strict=True)]


def round_role(
    normal: Vector, point: Vector, centre: Vector, axis: Vector | None, blend: bool
) -> str:
    """Whether a round face is a hole's wall, a boss's or a fillet.

    Args:
        normal: The face's outward normal at ``point``.
        point: A point on the face.
        centre: A point on the axis, or a sphere's centre. For a torus, the
            centre of its tube nearest ``point``.
        axis: The unit axis; None for a sphere or a torus's tube.
        blend: True when the face rounds an edge.

    Returns:
        str: ``fillet``, ``hole`` (the material is outside) or ``boss``.
    """
    if blend:
        return "fillet"
    radial = minus(point, centre)
    if axis is not None:
        radial = along(radial, axis, -dot(radial, axis))
    return "hole" if dot(normal, radial) < 0 else "boss"


@dataclass(frozen=True)
class SurfaceSample:
    """One sampled point of a face, in mm.

    Attributes:
        point: The point.
        normal: The outward unit normal.
        directions: The two principal directions.
        curvatures: The two principal curvatures, 1/mm, positive convex.
    """

    point: Vector
    normal: Vector
    directions: tuple[Vector, Vector]
    curvatures: tuple[float, float]


def surface_sample(point: Vector, evaluated: Vector, reversed_: bool) -> SurfaceSample:
    """Read ``ISurface.EvaluateAtPoint`` into an outward-facing sample in mm.

    Args:
        point: The point, in metres.
        evaluated: The eleven doubles SolidWorks returned.
        reversed_: ``IFace2.FaceInSurfaceSense``: true when the face's normal
            is opposite the surface's.

    Returns:
        SurfaceSample: The sample, turned to the face's outward normal.
    """
    sign = -1.0 if reversed_ else 1.0
    return SurfaceSample(
        point=[c * 1000 for c in point],
        normal=[sign * c + 0.0 for c in evaluated[0:3]],
        directions=(list(evaluated[3:6]), list(evaluated[6:9])),
        curvatures=(
            sign * evaluated[9] / 1000 + 0.0,
            sign * evaluated[10] / 1000 + 0.0,
        ),
    )


def _shape(k1: float, k2: float) -> str:
    """One point's shape, from the signs of its principal curvatures.

    The same classes as the signs of Gaussian and mean curvature (Besl and
    Jain 1986).
    """
    signs = sorted(
        0 if abs(k) < _FLAT_PER_MM else int(math.copysign(1, k)) for k in (k1, k2)
    )
    return {
        (0, 0): "flat",
        (1, 1): "convex",
        (-1, -1): "concave",
        (-1, 1): "saddle",
        (0, 1): "ridge",
        (-1, 0): "valley",
    }[(signs[0], signs[1])]


def curvature_summary(samples: Sequence[SurfaceSample]) -> dict[str, object]:
    """A freeform face's tightest and gentlest radius and its shape.

    Args:
        samples: Points across the face; at least one.

    Returns:
        dict[str, object]: ``shape``, ``min_radius_mm`` unless the face is
        flat, and ``max_radius_mm`` unless some curvature is zero.
    """
    shapes = {_shape(*s.curvatures) for s in samples}
    sizes = [abs(k) for s in samples for k in s.curvatures]
    reply: dict[str, object] = {"shape": shapes.pop() if len(shapes) == 1 else "mixed"}
    if max(sizes) >= _FLAT_PER_MM:
        reply["min_radius_mm"] = round(1 / max(sizes), 3)
    if min(sizes) >= _FLAT_PER_MM:
        reply["max_radius_mm"] = round(1 / min(sizes), 3)
    return reply


def _all_near(points: Sequence[Vector], tolerance: float) -> bool:
    """Whether every point lies within ``tolerance`` of the first."""
    return all(math.dist(p, points[0]) <= tolerance for p in points)


def fit_analytic(samples: Sequence[SurfaceSample]) -> dict[str, object] | None:
    """The plane, cylinder or sphere a freeform face really is, if any.

    Imported parts often hold these as splines. A sphere's samples share a
    centre; a cylinder's share an axis line and a radius; a plane's lie in one
    plane.

    Args:
        samples: Points across the face; at least four.

    Returns:
        dict[str, object] | None: ``type`` and its parameters in mm, or None.
    """
    if len(samples) < 4:
        return None
    first = samples[0]
    span = max(math.dist(s.point, first.point) for s in samples)
    if all(_shape(*s.curvatures) == "flat" for s in samples):
        level = all(
            abs(dot(minus(s.point, first.point), first.normal)) <= _FIT * span
            for s in samples
        )
        return {"type": "plane", "normal": list(first.normal)} if level else None
    if any(_shape(*s.curvatures) == "flat" for s in samples):
        return None
    # The curvature furthest from zero bends around the axis or centre.
    bend = max(first.curvatures, key=abs)
    radius = 1 / abs(bend)
    centres = [
        along(s.point, s.normal, -1 / max(s.curvatures, key=abs)) for s in samples
    ]
    if all(
        abs(k - bend) <= _FIT * abs(bend) for s in samples for k in s.curvatures
    ) and _all_near(centres, 2 * _FIT * radius):
        return {"type": "sphere", "center_mm": centres[0], "radius_mm": radius}
    straight = min((0, 1), key=lambda i: abs(first.curvatures[i]))
    axis = list(first.directions[straight])
    on_axis = [along(c, axis, -dot(minus(c, centres[0]), axis)) for c in centres]
    if all(
        min(abs(k) for k in s.curvatures) <= _FIT * abs(bend)
        and abs(max(s.curvatures, key=abs) - bend) <= _FIT * abs(bend)
        for s in samples
    ) and _all_near(on_axis, 2 * _FIT * radius):
        return {
            "type": "cylinder",
            "axis": axis,
            "axis_point_mm": centres[0],
            "radius_mm": radius,
        }
    return None


# ---- edges ----------------------------------------------------------------


def edge_tangent(
    tangent: Vector, param_reversed: bool, in_face_sense: bool
) -> list[float]:
    """The edge's direction around its first face's loop.

    Args:
        tangent: The curve's derivative at the point.
        param_reversed: ``IEdge.IsParamReversed``.
        in_face_sense: ``IEdge.EdgeInFaceSense`` for the first face.

    Returns:
        list[float]: The unit direction.
    """
    sign = 1.0 if param_reversed != in_face_sense else -1.0
    return [sign * c for c in unit(tangent)]


def edge_convexity(
    normal1: Vector, normal2: Vector, tangent: Vector
) -> tuple[str, float]:
    """Whether an edge is an outside edge, an inside corner or smooth.

    Args:
        normal1: The first face's outward unit normal at the edge.
        normal2: The second face's.
        tangent: The edge's direction around the first face's loop
            (:func:`edge_tangent`), counterclockwise seen from outside.

    Returns:
        tuple[str, float]: ``convex``, ``concave`` or ``smooth``, and the angle
        inside the material in degrees (90 at a block's edge).

    Example:
        >>> edge_convexity([0, 1, 0], [1, 0, 0], [0, 0, -1])
        ('convex', 90.0)
    """
    turn = cross(normal1, normal2)
    between = math.degrees(math.atan2(math.hypot(*turn), dot(normal1, normal2)))
    if between <= _SMOOTH_DEG:
        return "smooth", 180.0
    if dot(turn, tangent) > 0:
        return "convex", round(180 - between, 2)
    return "concave", round(180 + between, 2)


def arc_angle(length: float, radius: float) -> float:
    """The degrees an arc spans, from its length and radius."""
    return round(math.degrees(length / radius), 2)


# ---- rays -----------------------------------------------------------------


@dataclass(frozen=True)
class RayHit:
    """One place a ray meets the part.

    Attributes:
        index: Its place in SolidWorks's lists, to find the entity hit.
        point_mm: Where.
        distance_mm: How far along the ray from its origin.
        enters: True when the ray goes into the material there.
        exits: True when it leaves.
    """

    index: int
    point_mm: list[float]
    distance_mm: float
    enters: bool
    exits: bool


def ray_hits(values: Vector, origin_mm: Vector, direction: Vector) -> list[RayHit]:
    """SolidWorks's hit array as hits ahead of the origin, nearest first.

    Args:
        values: ``GetRayIntersectionsPoints``: nine doubles per hit, metres.
        origin_mm: The ray's origin.
        direction: Its unit direction.

    Returns:
        list[RayHit]: The hits.
    """
    hits = []
    for index in range(len(values) // _HIT_SIZE):
        row = values[index * _HIT_SIZE : (index + 1) * _HIT_SIZE]
        point = [c * 1000 for c in row[3:6]]
        distance = dot(minus(point, origin_mm), direction)
        if distance >= -1e-6:
            kind = int(row[2])
            hits.append(
                RayHit(
                    index,
                    [round(c, 6) + 0.0 for c in point],
                    round(max(distance, 0.0), 6),
                    bool(kind & _ENTER),
                    bool(kind & _EXIT),
                )
            )
    return sorted(hits, key=lambda h: h.distance_mm)
