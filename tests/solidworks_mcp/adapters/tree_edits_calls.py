"""One call of each tree-edit method (queue item 49), shared by the layer tests."""

from __future__ import annotations

from typing import Any

from solidworks_mcp.adapters.base import (
    FeatureFolderParameters,
    MoveFeatureParameters,
    RollbackParameters,
)

from .body_calls import recorder_for

CALLS: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = [
    ("move_feature", (MoveFeatureParameters(name="A", target="B"),), {}),
    ("set_rollback_bar", (RollbackParameters(feature="A"),), {}),
    ("create_feature_folder", (FeatureFolderParameters(name="F", features=["A"]),), {}),
]

IDS = [call[0] for call in CALLS]


def recorder() -> Any:
    """A mock adapter whose tree-edit methods record their arguments."""
    return recorder_for(IDS)
