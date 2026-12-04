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
from typing import Any

from ..exceptions import InputRefused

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
#: An edge round a cylinder is a circle when its height varies less than this, m.
_LEVEL_M = 2e-5

#: ``swRayPtsOpts_e``: normals, the entities hit, entering or leaving.
RAY_OPTIONS = 1 | 2 | 4
#: ``swRayPtsResults_e``: the ray meets an edge or a vertex, enters or exits.
_ON_EDGE, _ON_VERTEX, _ENTER, _EXIT = 4, 8, 16, 32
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
        InputRefused: The vector has no length.
    """
    length = math.hypot(*vector)
    if length == 0:
        raise InputRefused("direction must not be [0, 0, 0].")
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


def triangle_centres(triangles: Vector) -> list[list[float]]:
    """The centroids of a face's display triangles, which lie on the face.

    Args:
        triangles: Nine numbers per triangle (``IFace2.GetTessTriangles``).

    Returns:
        list[list[float]]: The centroids, the largest triangle's first.
    """
    corners = [
        (triangles[i : i + 3], triangles[i + 3 : i + 6], triangles[i + 6 : i + 9])
        for i in range(0, len(triangles) - 8, 9)
    ]
    corners.sort(
        key=lambda t: -math.hypot(*cross(minus(t[1], t[0]), minus(t[2], t[0])))
    )
    return [[sum(p) / 3 for p in zip(a, b, c, strict=True)] for a, b, c in corners]


def spread(centres: Sequence[Vector], count: int) -> list[Vector]:
    """Up to ``count`` centres, evenly from the largest triangle to the smallest.

    The largest lie where a face is flattest, so they alone miss its bends.

    Example:
        >>> spread([[9], [7], [5], [3], [1]], 3)
        [[9], [5], [1]]
    """
    if len(centres) <= count:
        return list(centres)
    step = (len(centres) - 1) / (count - 1)
    return [centres[round(i * step)] for i in range(count)]


def tightest(samples: Sequence[SurfaceSample]) -> SurfaceSample:
    """The sample where the surface bends most."""
    return max(samples, key=lambda s: max(abs(k) for k in s.curvatures))


def _mm(point: Vector) -> list[float]:
    """A point in metres as millimetres, rounded to a nanometre."""
    return [round(c * 1000, 6) + 0.0 for c in point]


def _direction(vector: Vector) -> list[float]:
    """A direction rounded for a reply."""
    return [round(c, 6) + 0.0 for c in vector]


def surface_fields(type_: str, params: Vector) -> dict[str, Any]:
    """A round surface's parameters, as ``list_faces`` reports them.

    Args:
        type_: ``cylinder``, ``cone``, ``sphere`` or ``torus``.
        params: SolidWorks's parameters (``CylinderParams``, ``ConeParams2``,
            ``SphereParams`` or ``TorusParams``), in metres and radians.

    Returns:
        dict[str, Any]: The fields, in mm and degrees.

    Example:
        >>> surface_fields("sphere", [0, 0, 0, 0.005])
        {'center_mm': [0.0, 0.0, 0.0], 'radius_mm': 5.0}
    """
    if type_ == "sphere":
        return {"center_mm": _mm(params[0:3]), "radius_mm": round(params[3] * 1000, 6)}
    axis = {"axis": _direction(params[3:6])}
    radius = round(params[6] * 1000, 6)
    if type_ == "torus":
        minor = round(params[7] * 1000, 6)
        fields = {
            "center_mm": _mm(params[0:3]),
            **axis,
            "major_radius_mm": radius,
            "minor_radius_mm": minor,
        }
        return {**fields, "self_intersecting": True} if radius <= minor else fields
    fields = {**axis, "axis_point_mm": _mm(params[0:3]), "radius_mm": radius}
    if type_ == "cone":
        fields["half_angle_deg"] = round(math.degrees(params[7]), 4)
    return fields


def wall_angle(u_min: float, u_max: float) -> float | None:
    """The degrees a round wall spans, or None for a full turn.

    Example:
        >>> wall_angle(0, math.pi / 2), wall_angle(0, 2 * math.pi)
        (90.0, None)
    """
    angle = round(math.degrees(u_max - u_min), 2)
    return None if angle >= 359.99 else angle


def is_fillet(feature_type: str, angle: float | None, smooth_lines: int) -> bool:
    """Whether a round face rounds an edge.

    SolidWorks doesn't mark its fillets as blends (checked on 2026), so a
    fillet is what a fillet feature made. A rounding drawn in a sketch, or
    imported, is a wall of less than half a turn that runs smoothly into its
    neighbours along two straight edges. A slot's end is half a turn.

    Args:
        feature_type: ``IFeature.GetTypeName2`` of the feature that made it.
        angle: The degrees a cylinder spans; None for a full wall or another
            surface.
        smooth_lines: How many of its straight edges are smooth.

    Returns:
        bool: True for a fillet.
    """
    return "Fillet" in feature_type or (
        angle is not None and angle < 179.9 and smooth_lines >= 2
    )


def face_role(fields: dict[str, Any], sample: SurfaceSample, fillet: bool) -> str:
    """A round face's role: ``hole``, ``boss`` or ``fillet``.

    Args:
        fields: Its parameters, from :func:`surface_fields`.
        sample: A point on it with its outward normal.
        fillet: :func:`is_fillet`.

    Returns:
        str: The role.
    """
    if "major_radius_mm" in fields:
        # Measured from the tube's centre nearest the point.
        centre, axis = fields["center_mm"], fields["axis"]
        out = minus(sample.point, centre)
        flat = along(out, axis, -dot(out, axis))
        tube = along(centre, unit(flat), fields["major_radius_mm"])
        return round_role(sample.normal, sample.point, tube, None, fillet)
    centre = fields.get("center_mm") or fields["axis_point_mm"]
    return round_role(sample.normal, sample.point, centre, fields.get("axis"), fillet)


def round_role(
    normal: Vector, point: Vector, centre: Vector, axis: Vector | None, blend: bool
) -> str:
    """Whether a round face is a hole's wall, a boss's or a fillet.

    Args:
        normal: The face's outward normal at ``point``.
        point: A point on the face.
        centre: A point on the axis, or a sphere's centre. For a torus, the
            centre of its tube nearest ``point`` (:func:`face_role`).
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
        return {"type": "plane", "normal": _direction(first.normal)} if level else None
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
        return {
            "type": "sphere",
            "center_mm": _direction(centres[0]),
            "radius_mm": round(radius, 4),
        }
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
            "axis": _direction(axis),
            "axis_point_mm": _direction(centres[0]),
            "radius_mm": round(radius, 4),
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


def rim_circle(cylinder: Vector, points: Sequence[Vector]) -> list[float]:
    """The circle an edge of a cylindrical face is, if it runs round at one height.

    Args:
        cylinder: ``ISurface.CylinderParams``: root, axis and radius, metres.
        points: Points along the edge, metres.

    Returns:
        list[float]: Centre, axis and radius, as ``ICurve.CircleParams`` lays
        them out, or empty.

    Example:
        >>> rim_circle([0, 0, 0, 0, 1, 0, 3], [[3, 5, 0], [0, 5, 3]])
        [0.0, 5.0, 0.0, 0.0, 1.0, 0.0, 3.0]
    """
    root, axis = cylinder[0:3], cylinder[3:6]
    heights = [dot(minus(point, root), axis) for point in points]
    if max(heights) - min(heights) > _LEVEL_M:
        return []
    centre = along(root, axis, sum(heights) / len(heights))
    return [float(v) for v in (*centre, *axis, cylinder[6])]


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
        on: ``face``, ``edge`` or ``vertex``: what it meets there.
    """

    index: int
    point_mm: list[float]
    distance_mm: float
    enters: bool
    exits: bool
    on: str = "face"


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
                    "vertex"
                    if kind & _ON_VERTEX
                    else "edge"
                    if kind & _ON_EDGE
                    else "face",
                )
            )
    return sorted(hits, key=lambda h: h.distance_mm)


# ---- listings -------------------------------------------------------------


def faces_side(normal: Vector | None, side: Vector) -> bool:
    """Whether a flat face's outward normal points to a side.

    Args:
        normal: The face's normal; None for a face that isn't flat.
        side: The side's unit vector.

    Returns:
        bool: True within about 2.5 degrees.
    """
    return normal is not None and dot(normal, side) >= 0.999


def page[Row](rows: Sequence[Row], limit: int) -> tuple[list[Row], dict[str, Any]]:
    """The rows a reply shows, and its count fields.

    Args:
        rows: Every row that passed the filters, in order.
        limit: How many to show.

    Returns:
        tuple[list[Row], dict[str, Any]]: The rows; ``count`` (shown), and
        when some are left out ``truncated`` and ``total``.
    """
    shown = list(rows[:limit])
    counts: dict[str, Any] = {"count": len(shown)}
    if len(rows) > limit:
        counts.update(truncated=True, total=len(rows))
    return shown, counts
