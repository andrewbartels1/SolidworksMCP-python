"""How the model is shown: views, display modes, display states and sections (item 52).

None of it changes the geometry. Every call runs inside ``_handle_com_operation``, on
the connect thread.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from ...exceptions import InputRefused
from .. import sw_type_info
from ..base import AdapterResult, ModelSectionParameters, ModelViewParameters
from ..view_rules import (
    DISPLAY_MODES,
    STANDARD_VIEWS,
    check_display_state,
    check_view,
    plane_crosses,
)
from .com_utils import as_list, flag
from .default_entities import entity_name
from .entity_refs import select_entity
from .face_selection import plane_from_transform

#: ``swDocumentTypes_e.swDocDRAWING``.
_DRAWING = 3
#: ``swDocumentTypes_e.swDocASSEMBLY``.
_ASSEMBLY = 2
#: ``ShowNamedView2``'s ``ViewId`` for a view given by name.
_BY_NAME = -1


def _saved_views(adapter: Any) -> list[str]:
    """The views the user or a tool saved; SolidWorks's own start with ``*``."""
    flag(adapter, adapter.currentModel, "GetModelViewNames")
    names = adapter._attempt(lambda: adapter.currentModel.GetModelViewNames())
    return [str(name) for name in as_list(names) if not str(name).startswith("*")]


def _configuration(adapter: Any) -> Any:
    """The active configuration, which holds the display states."""
    return sw_type_info.flagged(
        adapter.currentModel.GetActiveConfiguration(), "IConfiguration"
    )


def _display_states(adapter: Any) -> list[str]:
    """The display states, the active one first."""
    configuration = _configuration(adapter)
    return [
        str(name)
        for name in as_list(adapter._attempt(lambda: configuration.GetDisplayStates()))
    ]


def _shown(adapter: Any) -> dict[str, Any]:
    """How the model is shown now."""
    mode = adapter._attempt(lambda: int(adapter.currentModel.ActiveView.DisplayMode))
    states = _display_states(adapter)
    return {
        "display_mode": next((n for n, v in DISPLAY_MODES.items() if v == mode), None),
        "saved_views": _saved_views(adapter),
        "display_state": states[0] if states else None,
        "display_states": states,
    }


def _plane(adapter: Any, name: str) -> Any:
    """The reference plane named.

    Raises:
        InputRefused: There is none.
    """
    found = adapter._attempt(
        lambda: adapter.currentModel.FeatureByName(entity_name(adapter, name))
    )
    feature = sw_type_info.flagged(found, "IFeature") if found else None
    if feature is None or feature.GetTypeName2() != "RefPlane":
        raise InputRefused(f"No plane named '{name}' to cut the view at.")
    return feature


def _misses_model(adapter: Any, feature: Any, offset: float) -> bool:
    """Whether the plane, moved by ``offset`` metres, passes the model by.

    ``CreateSectionView`` returns True for such a plane and shows the model whole. A
    plane or box that can't be read is left for SolidWorks to judge.
    """
    model = adapter.currentModel
    if adapter._get_attr_or_call(model, "GetType") == _ASSEMBLY:
        assembly = sw_type_info.flagged(model, "IAssemblyDoc")
        box = as_list(adapter._attempt(lambda: assembly.GetBox(0)))
    else:
        part = sw_type_info.flagged(model, "IPartDoc")
        box = as_list(adapter._attempt(lambda: part.GetPartBox(True)))
    placed = as_list(
        adapter._attempt(lambda: feature.GetSpecificFeature2().Transform.ArrayData)
    )
    if len(box) < 6 or len(placed) < 12:
        return False
    return not plane_crosses(*plane_from_transform(placed), offset, box)


class SolidWorksModelViewsMixin:
    """``get_model_view``, ``set_model_view``, ``set_display_state``, ``set_model_section``."""

    def _view_call(
        self, operation: str, build: Callable[[], dict[str, Any]]
    ) -> AdapterResult[dict[str, Any]]:
        """Run ``build`` on an open part or assembly."""
        adapter: Any = self

        def checked() -> dict[str, Any]:
            if adapter._get_attr_or_call(adapter.currentModel, "GetType") == _DRAWING:
                raise InputRefused(f"{operation} needs a part or assembly document.")
            return build()

        return cast(
            AdapterResult[dict[str, Any]], adapter._reference_call(operation, checked)
        )

    async def get_model_view(self) -> AdapterResult[dict[str, Any]]:
        """How the model is shown now.

        Returns:
            AdapterResult[dict[str, Any]]: ``display_mode``, ``saved_views``,
            ``display_state`` and ``display_states``.
        """
        return self._view_call("get_model_view", lambda: _shown(self))

    async def set_model_view(
        self, params: ModelViewParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Turn the model, set its display mode, zoom, and save the view.

        Args:
            params: Any of the four.

        Returns:
            AdapterResult[dict[str, Any]]: As ``get_model_view``.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            model = adapter.currentModel
            check_view(params, _saved_views(adapter))
            targets = [(i, adapter.entity_by_id(i)) for i in params.zoom_to]
            flag(adapter, model, "ShowNamedView2", "NameView", "ViewZoomToSelection")
            if params.orientation:
                standard = STANDARD_VIEWS.get(params.orientation.lower())
                if standard:
                    model.ShowNamedView2("", standard)
                    adapter._zoom_to_fit(model)
                else:
                    model.ShowNamedView2(params.orientation, _BY_NAME)
            if params.display_mode:
                model.ActiveView.DisplayMode = DISPLAY_MODES[params.display_mode]
            for index, (entity_id, entity) in enumerate(targets):
                select_entity(adapter, entity, index > 0, 0, entity_id)
            if targets:
                model.ViewZoomToSelection()
                adapter._attempt(lambda: model.ClearSelection2(True))
            if params.save_as:
                model.NameView(params.save_as)
            adapter._attempt(lambda: model.GraphicsRedraw2())
            shown = _shown(adapter)
            if params.display_mode not in (None, shown["display_mode"]) or (
                params.save_as and params.save_as not in shown["saved_views"]
            ):
                raise RuntimeError(f"SolidWorks did not keep the view: {shown}")
            return shown

        return self._view_call("set_model_view", build)

    async def set_display_state(
        self, name: str, create: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Switch to a display state, adding it if asked.

        Args:
            name: The display state.
            create: Add it when there is none of that name.

        Returns:
            AdapterResult[dict[str, Any]]: As ``get_model_view``.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            states = _display_states(adapter)
            check_display_state(name, states, create)
            configuration = _configuration(adapter)
            if name not in states:
                configuration.CreateDisplayState(name)
            configuration.ApplyDisplayState(name)
            shown = _shown(adapter)
            if shown["display_state"] != name:
                raise RuntimeError(f"SolidWorks did not keep the view: {shown}")
            return shown

        return self._view_call("set_display_state", build)

    async def set_model_section(
        self, params: ModelSectionParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Show the model cut open at a plane, or whole again.

        Args:
            params: The plane, or ``remove``.

        Returns:
            AdapterResult[dict[str, Any]]: ``section`` (whether it is cut open), the
            plane and offset, and ``graphics_only``.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            manager = sw_type_info.flagged(
                adapter.currentModel.ModelViewManager, "IModelViewManager"
            )
            if params.remove:
                manager.RemoveSectionView()
                return {"section": False}
            feature = _plane(adapter, params.plane)
            offset = params.offset / 1000.0
            if _misses_model(adapter, feature, offset):
                raise InputRefused(
                    f"'{params.plane}' moved by {params.offset:g} mm doesn't cross the "
                    "model, so there is nothing to cut. Give an offset inside it."
                )
            adapter._attempt(lambda: manager.RemoveSectionView())

            def cut(plane: Any, graphics_only: bool) -> bool:
                data = manager.CreateSectionViewData()
                data.FirstPlane = plane
                data.FirstOffset = offset
                data.FirstReverseDirection = params.reverse_direction
                data.ShowSectionCap = True
                data.GraphicsOnlySection = graphics_only
                # Without it CreateSectionView returns True for a cut it couldn't make.
                data.Redraw = True
                return bool(manager.CreateSectionView(data))

            # SolidWorks may take the plane as a feature or as a reference plane. Where
            # it can't cut the solid (a plane tangent to a hole), it still cuts the picture.
            for graphics_only in (False, True):
                for plane in (lambda: feature, lambda: feature.GetSpecificFeature2()):
                    if adapter._attempt(
                        lambda p=plane, g=graphics_only: cut(p(), g), default=False
                    ):
                        return {
                            "section": True,
                            "plane": feature.Name,
                            "offset_mm": params.offset,
                            "reverse_direction": params.reverse_direction,
                            "graphics_only": graphics_only,
                        }
            raise RuntimeError(f"SolidWorks showed no section at '{params.plane}'.")

        return self._view_call("set_model_section", build)
