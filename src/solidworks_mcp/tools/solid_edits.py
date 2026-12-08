"""Tools that cut by revolving or lofting, dome a face, or delete faces."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from pydantic import Field

from ..adapters.base import (
    AdapterResult,
    CutLoftParameters,
    CutRevolveParameters,
    DeleteFacesParameters,
    DomeParameters,
    SolidWorksAdapter,
)
from .document_target import DocumentInput
from .entity_picks import dump_with_pick, id_field, require_one_pick
from .input_compat import CompatInput
from .tool_boundary import (
    normalize_input,
    require_capability,
    require_success,
    with_tool_boundary,
)


class CreateCutRevolveInput(CompatInput, DocumentInput):
    """Input schema for a revolved cut.

    Attributes:
        sketch_name (str | None): The sketch to turn.
        axis_entity (str | None): The axis to turn it about.
        angle (float): How far.
        reverse_direction (bool): The other way.
    """

    sketch_name: str | None = Field(
        default=None, description="The closed sketch to turn; default the last closed"
    )
    axis_entity: str | None = Field(
        default=None,
        description="A line's id from add_centerline or add_line, or a reference "
        "axis's name; default the sketch's centreline",
    )
    angle: float = Field(default=360, gt=0, le=360, description="Degrees to turn")
    reverse_direction: bool = Field(default=False, description="Turn the other way")


class CreateCutLoftInput(CompatInput, DocumentInput):
    """Input schema for a lofted cut.

    Attributes:
        profiles (list[str]): The profile sketches, in order.
        guide_curves (list[str]): Optional guide curves.
    """

    profiles: list[str] = Field(
        min_length=2, description="Closed sketches' names, in order, each on its plane"
    )
    guide_curves: list[str] = Field(
        default_factory=list, description="Sketches or curves the sides follow"
    )


class AddDomeInput(CompatInput, DocumentInput):
    """Input schema for a dome.

    Attributes:
        face_point (list[float] | None): ``[x, y, z]`` mm on the face.
        face_id (str | None): Its id instead.
        height (float): How high.
        concave (bool): Into the part.
        elliptical (bool): Half an ellipsoid.
    """

    face_point: list[float] | None = Field(
        default=None,
        min_length=3,
        max_length=3,
        description="[x, y, z] in mm, a point on the face",
    )
    face_id: str | None = id_field("face")
    height: float = Field(gt=0, description="The dome's height, mm")
    concave: bool = Field(default=False, description="Into the part, removing material")
    elliptical: bool = Field(
        default=False, description="Half an ellipsoid, upright at the face's edge"
    )

    def model_post_init(self, __context: Any) -> None:
        """Require a point or an id."""
        require_one_pick(self, "face")


class DeleteFacesInput(CompatInput, DocumentInput):
    """Input schema for deleting faces.

    Attributes:
        faces (list[str]): Face ids.
        fill (bool): Fill the gap with one face.
    """

    faces: list[str] = Field(
        min_length=1, description="Face ids from list_faces, e.g. ['F7']"
    )
    fill: bool = Field(
        default=False,
        description="Fill the gap with one new face, instead of extending the faces "
        "around it",
    )


def _reply(result: AdapterResult[dict[str, Any]], key: str) -> dict[str, Any]:
    """A success reply: the feature's name and what it did to the volume."""
    data = result.data or {}
    change = float(data.get("volume_change", 0.0))
    return {
        "status": "success",
        "message": f"Made {data.get('name')}: {change:+.1f} mm³",
        key: data,
        "execution_time": result.execution_time,
    }


async def register_solid_edit_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: Any
) -> int:
    """Register the solid-edit tools with FastMCP.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The adapter the tools call.
        config (Any): Configuration values (unused).

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp, adapter)

    @mcp.tool()
    async def create_cut_revolve(
        input_data: CreateCutRevolveInput | None = None,
    ) -> dict[str, Any]:
        """Turn a closed sketch about an axis to remove material (Insert > Cut > Revolve).

        Use it for O-ring grooves, undercuts and conical seats: as
        `create_cut_extrude` is to `create_extrusion`. The volume must go down, or
        the cut is removed and the call fails. Needs: an open part with a solid the
        sketch overlaps, and a centreline in the sketch or an `axis_entity`. Changes:
        adds a Cut-Revolve feature. Returns: `cut_revolve` with `name`, `sketch`,
        `angle` and `volume_before`, `volume_after`, `volume_change` (mm³).

        Args:
            input_data: Optional `sketch_name`, `axis_entity`, `angle` (default 360)
                and `reverse_direction`.

        Returns:
            dict[str, Any]: The cut.
        """
        input_data = normalize_input(input_data or {}, CreateCutRevolveInput)
        require_capability(
            adapter, "create_cut_revolve", "Active adapter can't cut by revolving"
        )
        params = CutRevolveParameters(**input_data.model_dump())
        result = await adapter.create_cut_revolve(params)
        require_success(result, context="Failed to create the revolved cut")
        return _reply(result, "cut_revolve")

    @mcp.tool()
    async def create_cut_loft(input_data: CreateCutLoftInput) -> dict[str, Any]:
        """Loft through two or more closed sketches to remove material (Insert > Cut > Loft).

        Use it for a hole that changes shape or size along its length, such as a
        funnel. Put each profile on its own plane (`create_reference_plane`). The
        volume must go down, or the cut is removed and the call fails. Needs: an open
        part with a solid and the profile sketches. Changes: adds a Cut-Loft feature.
        Returns: `cut_loft` with `name`, `profiles` and `volume_before`,
        `volume_after`, `volume_change` (mm³).

        Args:
            input_data: `profiles` in order, and optional `guide_curves`.

        Returns:
            dict[str, Any]: The cut.
        """
        input_data = normalize_input(input_data, CreateCutLoftInput)
        require_capability(
            adapter, "create_cut_loft", "Active adapter can't cut by lofting"
        )
        params = CutLoftParameters(**input_data.model_dump())
        result = await adapter.create_cut_loft(params)
        require_success(result, context="Failed to create the lofted cut")
        return _reply(result, "cut_loft")

    @mcp.tool()
    async def add_dome(input_data: AddDomeInput) -> dict[str, Any]:
        """Dome a face of the active part: raise it into a smooth cap, or sink it with `concave`.

        Use it for button tops, rod ends and pressure-vessel caps. Needs: an open part
        with a solid. Changes: adds a Dome feature; undone if the volume doesn't
        change the right way. Returns: `dome` with `name`, the face, `height_mm`,
        `concave` and `volume_before`, `volume_after`, `volume_change` (mm³).

        Args:
            input_data: `height` in mm, with `face_point` in mm or `face_id`;
                `concave` and `elliptical` are off by default.

        Returns:
            dict[str, Any]: The dome.
        """
        input_data = normalize_input(input_data, AddDomeInput)
        require_capability(adapter, "add_dome", "Active adapter can't dome a face")
        params = DomeParameters(**dump_with_pick(input_data, "face"))
        result = await adapter.add_dome(params)
        require_success(result, context="Failed to add the dome")
        return _reply(result, "dome")

    @mcp.tool()
    async def delete_faces(input_data: DeleteFacesInput) -> dict[str, Any]:
        """Delete faces of the active part and close the gap, such as to remove a hole or a fillet.

        Use it on an imported part, where there is no feature to delete or suppress;
        otherwise use `delete_feature`. Name every face of what you are removing (a
        blind hole has its wall and its bottom). Needs: an open part with a solid.
        Changes: adds a Delete Face feature; undone if it changes nothing. Returns:
        `feature` with `name`, `deleted` and `volume_before`, `volume_after`,
        `volume_change` (mm³).

        Args:
            input_data: `faces` (ids from `list_faces`), and optional `fill`.

        Returns:
            dict[str, Any]: What was deleted.
        """
        input_data = normalize_input(input_data, DeleteFacesInput)
        require_capability(adapter, "delete_faces", "Active adapter can't delete faces")
        params = DeleteFacesParameters(**input_data.model_dump())
        result = await adapter.delete_faces(params)
        require_success(result, context="Failed to delete the faces")
        return _reply(result, "feature")

    return 4
