"""The mock ``measure_design``: fixed measurements of a plate (queue item 65).

The plate has a 0.6 mm thin spot, a 6 mm hole 1.5 mm from an edge, a sharp
inside corner along Y, a 0.4 mm inside rounding and a side wall with no
draft, so each design rule has something to find. Spec: tools/design-rules.
"""

from __future__ import annotations

from typing import Any

from .base import AdapterResult
from .topology_rules import unit

_UP = [0.0, 1.0, 0.0]


def _measured(direction: list[float]) -> dict[str, Any]:
    """The plate's measurements, as the real adapter gives them."""
    return {
        "direction": [round(c, 6) + 0.0 for c in unit(direction)],
        "faces": 12,
        "walls": [
            {
                "faces": ["F1", "F6"],
                "edges": [],
                "thickness_mm": 10.0,
                "point_mm": [0.0, 10.0, 0.0],
            },
            {
                "faces": ["F7", "F8"],
                "edges": [],
                "thickness_mm": 0.6,
                "point_mm": [25.0, 5.0, 0.0],
            },
        ],
        "holes": [
            {
                "faces": ["F9", "F10"],
                "edges": ["E4"],
                "diameter_mm": 6.0,
                "edge_distance_mm": 1.5,
                "point_mm": [-30.0, 10.0, 0.0],
            }
        ],
        "inside_radii": [
            {
                "faces": [],
                "edges": ["E12"],
                "radius_mm": 0.0,
                "point_mm": [10.0, 5.0, 10.0],
                "direction": _UP,
            },
            {
                "faces": ["F11"],
                "edges": [],
                "radius_mm": 0.4,
                "axis": _UP,
                "point_mm": [-10.0, 5.0, 10.0],
            },
        ],
        "drafts": [
            {
                "faces": ["F2"],
                "edges": [],
                "draft_deg": 0.0,
                "point_mm": [30.0, 5.0, 0.0],
            },
            {
                "faces": ["F3"],
                "edges": [],
                "draft_deg": 2.0,
                "point_mm": [0.0, 5.0, 20.0],
            },
        ],
        "not_checked": {"draft": 0},
        "truncated": False,
    }


class MockDesignMeasureMixin:
    """``measure_design`` on the mock."""

    async def measure_design(
        self, direction: list[float] | None
    ) -> AdapterResult[dict[str, Any]]:
        """The plate's measurements, or an error unless a part with a body is active."""
        adapter: Any = self
        guard: AdapterResult[dict[str, Any]] | None = adapter._mock_doc_error(
            {"Part"}, "measure_design"
        )
        if guard is not None:
            return guard

        def read() -> dict[str, Any]:
            adapter._solid_bodies()
            # The mock's template is Y up: its Top Plane faces +Y.
            return _measured(direction or _UP)

        reply: AdapterResult[dict[str, Any]] = adapter._topology_reply(read)
        return reply
