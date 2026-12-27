"""Tools that choose how the model is shown: view, display mode, states and section."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP
from pydantic import Field

from ..adapters.base import (
    ModelSectionParameters,
    ModelViewParameters,
    SolidWorksAdapter,
)
from .document_target import DocumentInput
from .input_compat import CompatInput
from .tool_boundary import (
    normalize_input,
    require_capability,
    require_success,
    with_tool_boundary,
)

DisplayMode = Literal[
    "wireframe",
    "hidden_lines_removed",
    "hidden_lines_visible",
    "shaded",
    "shaded_with_edges",
]


class SetModelViewInput(CompatInput, DocumentInput):
    """Input schema for setting the view.

    Attributes:
        orientation (str | None): A standard or saved view.
        display_mode (DisplayMode | None): How faces and edges are drawn.
        zoom_to (list[str]): Face or edge ids to fill the window with.
        save_as (str | None): Save the view under this name.
    """

    orientation: str | None = Field(
        default=None,
        description="front, back, left, right, top, bottom, isometric, trimetric, "
        "dimetric, or a saved view's name",
    )
    display_mode: DisplayMode | None = Field(
        default=None, description="How faces and edges are drawn"
    )
    zoom_to: list[str] = Field(
        default_factory=list,
        description="Ids from list_faces or list_edges to fill the window with",
    )
    save_as: str | None = Field(
        default=None, min_length=1, description="Save the view under this new name"
    )

    def model_post_init(self, __context: Any) -> None:
        """Require something to do."""
        if not (self.orientation or self.display_mode or self.zoom_to or self.save_as):
            raise ValueError("Give orientation, display_mode, zoom_to or save_as.")


class SetDisplayStateInput(CompatInput, DocumentInput):
    """Input schema for switching display states.

    Attributes:
        name (str): The display state.
        create (bool): Add it when there is none of that name.
    """

    name: str = Field(min_length=1, description="The display state's name")
    create: bool = Field(default=False, description="Add it if there is none")


class SetModelSectionInput(CompatInput, DocumentInput):
    """Input schema for a section view of the model.

    Attributes:
        plane (str): Where to cut.
        offset (float): How far from the plane.
        reverse_direction (bool): Hide the other half.
        remove (bool): Show the model whole again.
    """

    plane: str = Field(
        default="Front", description="Front, Top, Right or a reference plane's name"
    )
    offset: float = Field(default=0, description="How far to move the cut, mm")
    reverse_direction: bool = Field(default=False, description="Hide the other half")
    remove: bool = Field(default=False, description="Show the model whole again")


async def register_model_view_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: Any
) -> int:
    """Register the model-view tools with FastMCP.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The adapter the tools call.
        config (Any): Configuration values (unused).

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp, adapter)

    @mcp.tool()
    async def get_model_view() -> dict[str, Any]:
        """Read how the active part or assembly is shown.

        Use it to find a saved view or a display state before `set_model_view` or
        `set_display_state`. Needs: an open part or assembly. Changes: nothing.
        Returns: `view` with `display_mode`, `saved_views`, `display_state` (the active
        one) and `display_states`.
        """
        require_capability(
            adapter, "get_model_view", "Active adapter can't read the view"
        )
        result = await adapter.get_model_view()
        view = require_success(result, context="Failed to read the view").data or {}
        return {
            "status": "success",
            "message": f"Shown {view.get('display_mode') or 'in another mode'}, "
            f"display state '{view.get('display_state')}'",
            "view": view,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_model_view(input_data: SetModelViewInput) -> dict[str, Any]:
        """Turn the model to a view, choose how it is drawn, zoom to faces, or save the view.

        Use it to show the user something, or before `export_image` with `current` and
        `keep_zoom`. Give any of the inputs; they apply in the order above. Needs: an
        open part or assembly. Changes: the display only, never the geometry. Returns:
        `view`, as `get_model_view` gives it.

        Args:
            input_data: `orientation`, `display_mode`, `zoom_to` (ids) and `save_as`;
                at least one.

        Returns:
            dict[str, Any]: How the model is now shown.
        """
        input_data = normalize_input(input_data, SetModelViewInput)
        require_capability(
            adapter, "set_model_view", "Active adapter can't set the view"
        )
        params = ModelViewParameters(**input_data.model_dump())
        result = await adapter.set_model_view(params)
        require_success(result, context="Failed to set the view")
        return {
            "status": "success",
            "message": "Set the view",
            "view": result.data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_display_state(input_data: SetDisplayStateInput) -> dict[str, Any]:
        """Switch the model to a display state, which holds what is hidden; a part colour shows in every state.

        Use it to keep two looks of one model, such as with and without its hidden parts. For
        different sizes or features, use `create_configuration`. Needs: an open part or
        assembly. Changes: the active display state, and adds one with `create`.
        Returns: `view`, as `get_model_view` gives it.

        Args:
            input_data: `name`, and `create` to add it if there is none.

        Returns:
            dict[str, Any]: How the model is now shown.
        """
        input_data = normalize_input(input_data, SetDisplayStateInput)
        require_capability(
            adapter, "set_display_state", "Active adapter can't switch display states"
        )
        result = await adapter.set_display_state(input_data.name, input_data.create)
        require_success(result, context="Failed to switch the display state")
        return {
            "status": "success",
            "message": f"Display state '{input_data.name}' is active",
            "view": result.data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_model_section(
        input_data: SetModelSectionInput | None = None,
    ) -> dict[str, Any]:
        """Show the model cut open at a plane, to see inside it, or whole again with `remove`.

        Use it to check a bore, a wall or a fit by eye. It cuts only the picture; for a
        section on a drawing use `create_section_view` (drawing toolset). Needs: an open
        part or assembly the plane crosses. Changes: the display only; it stays until removed. Returns:
        `section` (true while cut open), `plane`, `offset_mm`, `reverse_direction` and
        `graphics_only` (true where only the picture could be cut, e.g. tangent to a hole).

        Args:
            input_data: Optional `plane` (default Front), `offset` in mm,
                `reverse_direction` and `remove`.

        Returns:
            dict[str, Any]: The section.
        """
        input_data = normalize_input(input_data or {}, SetModelSectionInput)
        require_capability(
            adapter, "set_model_section", "Active adapter can't cut the view open"
        )
        params = ModelSectionParameters(**input_data.model_dump())
        result = await adapter.set_model_section(params)
        require_success(result, context="Failed to cut the view open")
        return {
            "status": "success",
            "message": "The model is shown whole"
            if input_data.remove
            else f"The model is shown cut at {input_data.plane}",
            **(result.data or {}),
            "execution_time": result.execution_time,
        }

    return 4
