"""One call of each solid-edit method (queue item 47), shared by the layer tests."""

from __future__ import annotations

from typing import Any

from solidworks_mcp.adapters.base import (
    CutLoftParameters,
    CutRevolveParameters,
    DeleteFacesParameters,
    DomeParameters,
)

from .body_calls import recorder_for

CALLS: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = [
    ("create_cut_revolve", (CutRevolveParameters(angle=90),), {}),
    ("create_cut_loft", (CutLoftParameters(profiles=["A", "B"]),), {}),
    ("add_dome", (DomeParameters(face_point="F1", height=3),), {}),
    ("delete_faces", (DeleteFacesParameters(faces=["F1"]),), {}),
]

IDS = [call[0] for call in CALLS]


def recorder() -> Any:
    """A mock adapter whose solid-edit methods record their arguments."""
    return recorder_for(IDS)
