"""Parabolas and equation curves in a SolidWorks sketch (queue item 46).

The create calls take sketch coordinates in metres. An equation curve takes its
length unit from somewhere else, so it is checked against its own equation and
drawn again at the right scale when it differs.

Every call runs inside ``_handle_com_operation``, on the connect thread.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any, cast

from .. import sketch_rules as rules
from ..base import (
    AdapterResult,
    AdapterResultStatus,
    EquationCurveParameters,
    ParabolaParameters,
)
from .com_utils import as_list, flag
from .sketch import _select_data
from .sketch_inspection import point_mm

#: How far an equation curve's ends may be off, as a share of its span.
_OFF = 1e-3


def _draw_equation(
    adapter: Any, params: EquationCurveParameters, scale: float
) -> tuple[Any, list[float], list[float]]:
    """Draw an equation curve; the segment and where it starts and ends, in mm."""
    curve = adapter.currentSketchManager.CreateEquationSpline2(
        rules.curve_expression(params.x, scale),
        rules.curve_expression(params.y, scale),
        "",
        f"{params.t_start:.10g}",
        f"{params.t_end:.10g}",
        False,  # the range isn't an angle range
        0.0,
        0.0,
        0.0,
        True,
        True,
    )
    if curve is None:
        raise RuntimeError(
            "SolidWorks did not draw the curve. One that crosses itself has to be "
            "drawn in parts."
        )
    flag(adapter, curve, "GetPoints2", "Select4", "GetLength")
    through = as_list(curve.GetPoints2())
    return curve, point_mm(through[0]), point_mm(through[-1])


def _remove(adapter: Any, segment: Any) -> None:
    """Delete a segment just drawn."""
    flag(adapter, adapter.currentModel, "EditDelete", "ClearSelection2")
    adapter.currentModel.ClearSelection2(True)
    segment.Select4(False, _select_data(adapter))
    adapter.currentModel.EditDelete()


def _in_sketch(
    adapter: Any, operation: str, draw: Callable[[], dict[str, Any]]
) -> AdapterResult[dict[str, Any]]:
    """Run ``draw`` inside the COM boundary, with a sketch open."""
    if not adapter.currentSketchManager:
        return AdapterResult(status=AdapterResultStatus.ERROR, error="No active sketch")
    return cast(
        AdapterResult[dict[str, Any]], adapter._handle_com_operation(operation, draw)
    )


class SolidWorksSketchCurvesMixin:
    """``add_parabola`` and ``add_equation_curve``."""

    async def add_parabola(
        self, params: ParabolaParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Draw a parabola.

        Args:
            params: Its focus, vertex and ends, sketch mm.

        Returns:
            AdapterResult[dict[str, Any]]: ``id``, ``start``, ``end`` and
            ``length_mm``, as SolidWorks drew it.
        """
        adapter: Any = self

        def draw() -> dict[str, Any]:
            places = (params.focus, params.vertex, params.start, params.end)
            metres = [c for x, y in places for c in (x / 1000, y / 1000, 0.0)]
            curve = adapter.currentSketchManager.CreateParabola(*metres)
            if curve is None:
                raise RuntimeError("SolidWorks did not draw the parabola.")
            flag(adapter, curve, "GetStartPoint2", "GetEndPoint2", "GetLength")
            return {
                "id": adapter._register_sketch_entity("Parabola", curve),
                "start": point_mm(curve.GetStartPoint2()),
                "end": point_mm(curve.GetEndPoint2()),
                "length_mm": round(curve.GetLength() * 1000, 4),
            }

        return _in_sketch(adapter, "add_parabola", draw)

    async def add_equation_curve(
        self, params: EquationCurveParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Draw the curve ``x(t)``, ``y(t)`` in mm.

        Args:
            params: The two expressions and the range of ``t``.

        Returns:
            AdapterResult[dict[str, Any]]: ``id``, ``start``, ``end`` and
            ``length_mm``, as SolidWorks drew it.
        """
        adapter: Any = self

        def draw() -> dict[str, Any]:
            start, end = rules.curve_ends(
                params.x, params.y, params.t_start, params.t_end
            )
            span = math.dist(start, end)
            scale = 1.0
            for _ in range(2):
                curve, first, last = _draw_equation(adapter, params, scale)
                if max(math.dist(first, start), math.dist(last, end)) <= span * _OFF:
                    return {
                        "id": adapter._register_sketch_entity("Curve", curve),
                        "start": first,
                        "end": last,
                        "length_mm": round(curve.GetLength() * 1000, 4),
                    }
                _remove(adapter, curve)
                scale = span / (math.dist(first, last) or span)
            raise RuntimeError(
                f"SolidWorks drew the curve from {first} to {last} mm, not from "
                f"{start} to {end}, so it was removed."
            )

        return _in_sketch(adapter, "add_equation_curve", draw)
