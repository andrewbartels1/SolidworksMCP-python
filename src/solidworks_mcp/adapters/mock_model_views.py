"""The mock adapter's views, display states and sections (item 52)."""

from __future__ import annotations

from typing import Any

from .base import AdapterResult, ModelSectionParameters, ModelViewParameters
from .view_rules import check_display_state, check_view


class MockModelViewsMixin:
    """What ``solidworks.model_views`` does, in memory."""

    def _shown(self) -> dict[str, Any]:
        """How the open model is shown."""
        adapter: Any = self
        shown: dict[str, Any] = adapter.__dict__.setdefault("_views", {}).setdefault(
            adapter._current_model.name,
            {
                "display_mode": "shaded_with_edges",
                "saved_views": [],
                "display_state": "Display State-1",
                "display_states": ["Display State-1"],
            },
        )
        return shown

    async def get_model_view(self) -> AdapterResult[dict[str, Any]]:
        """Mock: how the model is shown.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self
        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(
            lambda: dict(self._shown())
        )
        return result

    async def set_model_view(
        self, params: ModelViewParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: remember the display mode and the saved view.

        Args:
            params: The view.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            shown = self._shown()
            check_view(params, shown["saved_views"])
            for entity_id in params.zoom_to:
                adapter._place_by_id(entity_id, "")
            shown["display_mode"] = params.display_mode or shown["display_mode"]
            if params.save_as:
                shown["saved_views"] = [*shown["saved_views"], params.save_as]
            return dict(shown)

        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(build)
        return result

    async def set_display_state(
        self, name: str, create: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: the named state first in the list.

        Args:
            name: The display state.
            create: Add it when there is none of that name.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            shown = self._shown()
            states = shown["display_states"]
            check_display_state(name, states, create)
            shown["display_state"] = name
            shown["display_states"] = [name, *(s for s in states if s != name)]
            return dict(shown)

        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(build)
        return result

    async def set_model_section(
        self, params: ModelSectionParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: what the real adapter says.

        Args:
            params: The section.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self
        cut = {
            "section": True,
            "plane": params.plane,
            "offset_mm": params.offset,
            "reverse_direction": params.reverse_direction,
            "graphics_only": False,
        }
        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(
            lambda: {"section": False} if params.remove else cut
        )
        return result
