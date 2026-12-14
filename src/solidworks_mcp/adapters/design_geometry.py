"""The geometry ``check_design_rules`` measures with, as plain functions.

Draft angles, distances from an axis, and the grouping of round faces into
holes and inside roundings. Millimetres and degrees; vectors are lists of
three floats. Spec: tools/design-rules.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

from . import topology_rules as rules

Vector = Sequence[float]

#: Faces this close to square with the direction are tops and bottoms (deg).
SQUARE_DEG = 89.9
#: A line or axis this close to the direction runs along it (cosine).
ALONG_COS = 0.999
#: Round faces on one hole share an axis to this (cosine, about 0.01 deg) ...
_SAME_AXIS_COS = math.cos(math.radians(0.01))
#: ... and to this distance and radius (mm).
_SAME_MM = 1e-3
#: A group of round faces this many degrees round is a full hole.
_FULL_TURN = 359.99


def draft_deg(normal: Vector, direction: Vector) -> float | None:
    """A flat face's draft to a direction, or None for a top or bottom.

    Args:
        normal: The face's outward normal.
        direction: The pull direction.

    Returns:
        float | None: Degrees, positive when the face leans towards it.

    Example:
        >>> draft_deg([1, 0, 0], [0, 1, 0]), draft_deg([0, 1, 0], [0, 1, 0])
        (0.0, None)
    """
    cosine = max(-1.0, min(1.0, rules.dot(rules.unit(normal), rules.unit(direction))))
    angle = math.degrees(math.asin(cosine))
    return None if abs(angle) >= SQUARE_DEG else round(angle, 4) + 0.0


def round_draft(
    type_: str, axis: Vector, direction: Vector, half_angle_deg: float = 0.0
) -> float | None:
    """A cylinder's or cone's draft to a direction, or None off its axis.

    Args:
        type_: ``cylinder`` or ``cone``.
        axis: The face's axis.
        direction: The pull direction.
        half_angle_deg: A cone's half angle.

    Returns:
        float | None: 0 for a cylinder on the axis, a cone's half angle.
    """
    if not along(axis, direction):
        return None
    return 0.0 if type_ == "cylinder" else round(abs(half_angle_deg), 4)


def along(vector: Vector, direction: Vector) -> bool:
    """Whether a line or an axis runs along a direction, either way."""
    return abs(rules.dot(rules.unit(vector), rules.unit(direction))) >= ALONG_COS


def axis_distance(point: Vector, axis_point: Vector, axis: Vector) -> float:
    """A point's distance from an axis line.

    Example:
        >>> axis_distance([3, 4, 9], [0, 0, 0], [0, 0, 1])
        5.0
    """
    offset = rules.minus(point, axis_point)
    way = rules.unit(axis)
    return math.dist(rules.along(offset, way, -rules.dot(offset, way)), [0, 0, 0])


def axis_foot(point: Vector, axis_point: Vector, axis: Vector) -> list[float]:
    """The point of an axis line nearest a point.

    Example:
        >>> axis_foot([3, 4, 9], [0, 0, 1], [0, 0, 2])
        [0.0, 0.0, 9.0]
    """
    way = rules.unit(axis)
    return rules.along(axis_point, way, rules.dot(rules.minus(point, axis_point), way))


def concave(normal: Vector, point: Vector, centre: Vector, axis: Vector) -> bool:
    """Whether a round face's material lies outside it (a hole's or an inside
    rounding's wall), from its outward normal at a point."""
    return rules.round_role(normal, point, centre, axis, False) == "hole"


@dataclass
class RoundFace:
    """A concave round face: a hole's wall or part of an inside rounding.

    Attributes:
        id: Its face id.
        axis_point: A point on its axis, mm.
        axis: Its unit axis.
        radius: Its radius, mm.
        angle: The degrees it spans; None for a full turn.
    """

    id: str
    axis_point: list[float]
    axis: list[float]
    radius: float
    angle: float | None


@dataclass
class RoundGroup:
    """Round faces on one axis with one radius."""

    faces: list[RoundFace] = field(default_factory=list)

    @property
    def full(self) -> bool:
        """Whether the faces go all the way round: a hole."""
        angles = [face.angle for face in self.faces]
        return None in angles or sum(a or 0.0 for a in angles) >= _FULL_TURN

    def takes(self, face: RoundFace) -> bool:
        """Whether a face lies on this group's axis with its radius."""
        first = self.faces[0]
        return (
            abs(face.radius - first.radius) <= _SAME_MM
            and abs(rules.dot(face.axis, first.axis)) >= _SAME_AXIS_COS
            and axis_distance(face.axis_point, first.axis_point, first.axis) <= _SAME_MM
        )


def group_round(faces: Sequence[RoundFace]) -> list[RoundGroup]:
    """Group concave round faces into holes and inside roundings.

    SolidWorks makes a cut circle two half-cylinder faces, so a hole is the
    faces sharing an axis and a radius.

    Args:
        faces: The concave round faces, in a stable order.

    Returns:
        list[RoundGroup]: The groups, in the order their first face came.
    """
    groups: list[RoundGroup] = []
    for face in faces:
        group = next((g for g in groups if g.takes(face)), None)
        if group is None:
            groups.append(RoundGroup([face]))
        else:
            group.faces.append(face)
    return groups
