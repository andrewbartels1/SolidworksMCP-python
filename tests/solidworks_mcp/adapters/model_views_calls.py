"""One call of each model-view method (queue item 52), shared by the layer tests."""

from __future__ import annotations

from typing import Any

from solidworks_mcp.adapters.base import ModelSectionParameters, ModelViewParameters

from .body_calls import recorder_for

CALLS: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = [
    ("get_model_view", (), {}),
    ("set_model_view", (ModelViewParameters(orientation="top"),), {}),
    ("set_display_state", ("Glass", True), {}),
    ("set_model_section", (ModelSectionParameters(offset=2),), {}),
]

IDS = [call[0] for call in CALLS]


def recorder() -> Any:
    """A mock adapter whose model-view methods record their arguments."""
    return recorder_for(IDS)
