"""The mock adapter's revolved and lofted cuts, domes and deleted faces (item 47).

Each is a feature that moves the mock part's volume the way the real one must.
"""

from __future__ import annotations

from typing import Any

from .base import (
    AdapterResult,
    CutLoftParameters,
    CutRevolveParameters,
    DeleteFacesParameters,
    DomeParameters,
)
from .entity_ids import pick_reply


class MockSolidEditsMixin:
    """What ``solidworks.solid_edits`` does, in memory."""

    async def create_cut_revolve(
        self, params: CutRevolveParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: a groove.

        Args:
            params: The cut.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self
        data = {"sketch": params.sketch_name, "angle": params.angle}
        result: AdapterResult[dict[str, Any]] = adapter._mock_feature(
            "Cut-Revolve", -300.0, data
        )
        return result

    async def create_cut_loft(
        self, params: CutLoftParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: a funnel.

        Args:
            params: The cut.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self
        result: AdapterResult[dict[str, Any]] = adapter._mock_feature(
            "Cut-Loft", -900.0, {"profiles": params.profiles}
        )
        return result

    async def add_dome(self, params: DomeParameters) -> AdapterResult[dict[str, Any]]:
        """Mock: a 40 x 40 mm face raised or sunk by half its height.

        Args:
            params: The dome.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self
        refused: AdapterResult[Any] | None = adapter._pick_refusal(
            "face", params.face_point
        )
        if refused is not None:
            return refused
        change = 800.0 * params.height * (-1 if params.concave else 1)
        result: AdapterResult[dict[str, Any]] = adapter._mock_feature(
            "Dome",
            change,
            {
                **pick_reply("face", params.face_point),
                "height_mm": params.height,
                "concave": params.concave,
            },
        )
        return result

    async def delete_faces(
        self, params: DeleteFacesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: a hole filled in.

        Args:
            params: The faces.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self
        refused: AdapterResult[Any] | None = adapter._pick_refusal(
            "face", *params.faces
        )
        if refused is not None:
            return refused
        result: AdapterResult[dict[str, Any]] = adapter._mock_feature(
            "DeleteFace", 300.0, {"deleted": params.faces, "filled": params.fill}
        )
        return result
