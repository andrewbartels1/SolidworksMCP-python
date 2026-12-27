"""One call of each motion method (queue item 75), shared by the layer tests."""

from __future__ import annotations

from typing import Any

from solidworks_mcp.adapters.base import (
    MotionMotorParameters,
    MotionRunParameters,
    MotionStudyParameters,
)

from .body_calls import recorder_for

CALLS: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = [
    ("create_motion_study", (MotionStudyParameters(name="Spin"),), {}),
    (
        "add_motion_motor",
        (
            MotionMotorParameters(
                study="Spin", component="wheel-1", face_point=[1, 0, 0], speed=60
            ),
        ),
        {},
    ),
    (
        "measure_motion",
        (MotionRunParameters(study="Spin", components=["wheel-1"]),),
        {},
    ),
]

IDS = [call[0] for call in CALLS]


def recorder() -> Any:
    """A mock adapter whose motion methods record their arguments."""
    return recorder_for(IDS)
