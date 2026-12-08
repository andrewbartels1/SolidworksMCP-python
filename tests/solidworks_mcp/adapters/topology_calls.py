"""One call of each topology method (queue item 45), shared by the layer tests."""

from __future__ import annotations

from typing import Any

from solidworks_mcp.adapters.base import (
    ListEdgesParameters,
    ListFacesParameters,
    PointMarksParameters,
    RayParameters,
    SelectionParameters,
)

from .body_calls import recorder_for

CALLS: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = [
    ("list_faces", (ListFacesParameters(side="top"),), {}),
    ("list_edges", (ListEdgesParameters(face="F1"),), {}),
    ("list_ray_hits", (RayParameters(origin=[0, 50, 0], direction=[0, -1, 0]),), {}),
    ("set_selection", (SelectionParameters(ids=["F1"]),), {}),
    ("set_point_marks", (PointMarksParameters(ids=["F1"]),), {}),
    ("measure_design", ([0.0, 1.0, 0.0],), {}),
]

IDS = [call[0] for call in CALLS]


def recorder() -> Any:
    """A mock adapter whose topology methods record their arguments."""
    return recorder_for(IDS)
