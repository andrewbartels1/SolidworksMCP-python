"""Whether an edge is a circle, however SolidWorks stores it (queue item 45).

SolidWorks can keep one rim of a hole as a curve on a surface, for which
``ICurve.IsCircle`` is false and ``CircleParams`` is empty (seen live on 2026).
Every tool that needs a circular edge asks here, so each accepts such a rim.

Call these inside ``_handle_com_operation``, on the connect thread.
"""

from __future__ import annotations

from typing import Any

from .. import topology_rules as rules
from .com_utils import as_list, flag

#: How many steps along an edge are compared with a circle.
_STEPS = 16


def edge_at(edge: Any, share: float) -> list[float]:
    """A point and direction on an edge, ``share`` of the way along it.

    Args:
        edge: A flagged ``IEdge``.
        share: 0 (its start) to 1 (its end).

    Returns:
        list[float]: x, y, z in metres, then the curve's derivative.
    """
    ends = edge.GetCurveParams3()
    low, high = ends.UMinValue, ends.UMaxValue
    return [float(v) for v in edge.Evaluate2(low + share * (high - low), 1)[:6]]


def rim_params(adapter: Any, edge: Any) -> list[float]:
    """The circle of an edge not stored as one, from the cylinder it runs round.

    Args:
        adapter: The connected adapter.
        edge: An ``IEdge`` whose curve is neither a line nor a circle.

    Returns:
        list[float]: Laid out as ``ICurve.CircleParams`` (metres), or empty.
    """
    flag(adapter, edge, "GetCurveParams3", "Evaluate2", "GetTwoAdjacentFaces2")
    points = [edge_at(edge, i / _STEPS)[:3] for i in range(_STEPS + 1)]
    for face in as_list(edge.GetTwoAdjacentFaces2()):
        if face is None:
            continue  # a sheet's boundary has one face
        flag(adapter, face, "GetSurface")
        surface = face.GetSurface()
        flag(adapter, surface, "Identity")
        if rules.face_type(surface.Identity()) == "cylinder":
            circle = rules.rim_circle(as_list(surface.CylinderParams), points)
            if circle:
                return circle
    return []


def circle_params(adapter: Any, edge: Any) -> list[float]:
    """An edge's circle.

    Args:
        adapter: The connected adapter.
        edge: An ``IEdge``.

    Returns:
        list[float]: Centre, axis and radius, laid out as
        ``ICurve.CircleParams`` (metres), or empty when it isn't a circle.
    """
    flag(adapter, edge, "GetCurve")
    curve = edge.GetCurve()
    flag(adapter, curve, "IsCircle", "IsLine")
    if curve.IsCircle():
        return [float(v) for v in as_list(curve.CircleParams)]
    return [] if curve.IsLine() else rim_params(adapter, edge)
