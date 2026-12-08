"""Topology tools: list a part's faces and edges, cast a ray, select by id, mark points.

``list_faces`` and ``list_edges`` give each face and edge a short id that
every tool taking a point on a face or edge also accepts (queue item 45).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from pydantic import Field

from ..adapters.base import (
    AdapterResult,
    ListEdgesParameters,
    ListFacesParameters,
    PointMarksParameters,
    RayParameters,
    SelectionParameters,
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

Side = Literal[
    "+x", "-x", "+y", "-y", "+z", "-z",
    "right", "left", "top", "bottom", "front", "back",
]  # fmt: skip
_LIMIT = Field(default=200, ge=1, le=2000, description="The most to list")


class ListFacesInput(CompatInput):
    """Input schema for listing faces.

    Attributes:
        body (str | None): One body's faces only.
        type (str | None): One type only.
        side (str | None): Flat faces facing this way only.
        limit (int): The most to list.
    """

    body: str | None = Field(
        default=None, min_length=1, description="One body's, as list_bodies names it"
    )
    type: Literal["plane", "cylinder", "cone", "sphere", "torus", "freeform"] | None = (
        Field(default=None, description="Only this type of face")
    )
    side: Side | None = Field(
        default=None, description="Only flat faces facing this way, e.g. 'top' or '+y'"
    )
    limit: int = _LIMIT


class ListEdgesInput(CompatInput):
    """Input schema for listing edges.

    Attributes:
        face (str | None): One face's edges only, by its id.
        curve (str | None): One type only.
        convexity (str | None): One convexity only.
        limit (int): The most to list.
    """

    face: str | None = Field(
        default=None, min_length=2, description="A face's id: only its edges"
    )
    curve: Literal["line", "circle", "ellipse", "other"] | None = Field(
        default=None, description="Only this type of edge"
    )
    convexity: Literal["convex", "concave", "smooth"] | None = Field(
        default=None,
        description="Only outside edges (convex), inside corners (concave) or "
        "edges where the faces meet tangent (smooth)",
    )
    limit: int = _LIMIT


class ListRayHitsInput(CompatInput):
    """Input schema for a ray through the part.

    Attributes:
        origin (list[float]): Where it starts.
        direction (list[float]): Which way it goes.
    """

    origin: list[float] = Field(
        min_length=3, max_length=3, description="[x, y, z] in mm where the ray starts"
    )
    direction: list[float] = Field(
        min_length=3,
        max_length=3,
        description="[x, y, z], any length but zero, e.g. [0, -1, 0] for down",
    )


class SetSelectionInput(CompatInput, DocumentInput):
    """Input schema for selecting by id.

    Attributes:
        ids (list[str]): Face and edge ids.
        append (bool): Add to the selection.
        clear (bool): Clear the selection.
    """

    ids: list[str] = Field(
        default_factory=list, description="Face and edge ids, e.g. ['E3', 'E7']"
    )
    append: bool = Field(
        default=False, description="Add to the selection instead of replacing it"
    )
    clear: bool = Field(default=False, description="Clear the selection; give no ids")

    def model_post_init(self, __context: Any) -> None:
        """Require ids or ``clear``, not both."""
        if bool(self.ids) == self.clear:
            raise ValueError("give ids, or clear: true to clear the selection")


class SetPointMarksInput(CompatInput, DocumentInput):
    """Input schema for showing points on the part.

    Attributes:
        ids (list[str]): Face and edge ids.
        points (list[list[float]]): Points in mm.
        append (bool): Keep the marks already shown.
        clear (bool): Remove the marks.
    """

    ids: list[str] = Field(
        default_factory=list, description="Face and edge ids, e.g. ['F3', 'E7']"
    )
    points: list[Annotated[list[float], Field(min_length=3, max_length=3)]] = Field(
        default_factory=list, description="Points to mark, each [x, y, z] in mm"
    )
    append: bool = Field(default=False, description="Keep the marks already shown")
    clear: bool = Field(
        default=False, description="Remove the marks; give no ids or points"
    )

    def model_post_init(self, __context: Any) -> None:
        """Require something to mark, or ``clear``, not both."""
        if bool(self.ids or self.points) == self.clear:
            raise ValueError("give ids or points, or clear: true to remove the marks")


def _reply(result: AdapterResult[dict[str, Any]], what: str) -> dict[str, Any]:
    """A listing's reply: '6 faces', and whether it was cut."""
    data = result.data or {}
    count = data.get("count", 0)
    message = f"{count} {what}" + ("" if count == 1 else "s")
    if data.get("truncated"):
        message += f" of {data.get('total')}; filter, or raise limit"
    return {
        "status": "success",
        "message": message,
        **data,
        "execution_time": result.execution_time,
    }


async def register_topology_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: Any
) -> int:
    """Register the topology tools with FastMCP.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The adapter the tools call.
        config (Any): Configuration values (unused).

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp, adapter)

    @mcp.tool()
    async def list_faces(input_data: ListFacesInput | None = None) -> dict[str, Any]:
        """List the active part's faces, each with an id that other tools take instead of a point.

        Use it before sketching on, colouring or measuring a face, rather than
        guessing a point. An id (`F3`) keeps naming the same face after later
        features; one whose face was removed or split is refused, so list
        again. Filter by `body`, `type` or `side`. Needs: an open part.
        Read-only. Returns: `faces`, each with `id`, `body`, `feature`,
        `type`, `area_mm2`, `point_mm` (on the face), `box_mm`, and its
        `normal` (flat), `axis`, `radius_mm` and `role` (`hole`, `boss` or
        `fillet`; round), or `curvature` (freeform).

        Args:
            input_data: Optional filters and `limit`.

        Returns:
            dict[str, Any]: The faces and `count`.
        """
        input_data = normalize_input(input_data or {}, ListFacesInput)
        require_capability(adapter, "list_faces", "Active adapter can't list faces")
        result = await adapter.list_faces(
            ListFacesParameters(**input_data.model_dump())
        )
        require_success(result, "Failed to list the faces")
        return _reply(result, "face")

    @mcp.tool()
    async def list_edges(input_data: ListEdgesInput | None = None) -> dict[str, Any]:
        """List the active part's edges, or one face's, each with an id for `add_fillet`, `add_chamfer` and other tools.

        Use it to pick edges by what they are: `convexity` `convex` for outside
        edges, `concave` for inside corners, `curve` `circle` for rims. Needs:
        an open part. Read-only. Returns: `edges`, each with `id`, `curve`,
        `length_mm`, `closed`, `start_mm` and `end_mm`, `faces` (the ids it
        joins), `convexity`, `dihedral_deg` (the angle inside the material),
        a line's `direction`, a circle's `center_mm`, `axis`, `radius_mm` and
        `angle_deg`, and a smooth edge's `tangent_chain`.

        Args:
            input_data: Optional filters and `limit`.

        Returns:
            dict[str, Any]: The edges and `count`.
        """
        input_data = normalize_input(input_data or {}, ListEdgesInput)
        require_capability(adapter, "list_edges", "Active adapter can't list edges")
        result = await adapter.list_edges(
            ListEdgesParameters(**input_data.model_dump())
        )
        require_success(result, "Failed to list the edges")
        return _reply(result, "edge")

    @mcp.tool()
    async def list_ray_hits(input_data: ListRayHitsInput) -> dict[str, Any]:
        """List where a straight line through the active part goes in and out, nearest first.

        Use it to find the face under a point, what a hole drilled there would
        go through, or a wall's thickness (the gap between going in and out).
        Needs: an open part. Read-only. Returns:
        `hits`, each with the face's or edge's `id`, `point_mm`,
        `distance_mm` from `origin`, `enters` and `exits`. No hit is an empty
        list, not an error.

        Args:
            input_data: `origin` (mm) and `direction`.

        Returns:
            dict[str, Any]: The hits and `count`.
        """
        input_data = normalize_input(input_data, ListRayHitsInput)
        require_capability(adapter, "list_ray_hits", "Active adapter can't cast a ray")
        result = await adapter.list_ray_hits(RayParameters(**input_data.model_dump()))
        require_success(result, "Failed to cast the ray")
        return _reply(result, "hit")

    @mcp.tool()
    async def set_selection(input_data: SetSelectionInput) -> dict[str, Any]:
        """Select faces and edges of the active part by id, or clear the selection.

        Use it before a tool that acts on the selection, e.g. `add_fillet`
        with no `edge_names`, or to show someone a face on screen. An id that
        can't be resolved fails, and the selection stays as it was. Needs: an
        open part. Changes: the selection only. Returns: `selected` (ids) and
        `count`.

        Args:
            input_data: `ids` from `list_faces` and `list_edges`, with
                `append` to add to the selection; or `clear`.

        Returns:
            dict[str, Any]: What is selected now.
        """
        input_data = normalize_input(input_data, SetSelectionInput)
        require_capability(
            adapter, "set_selection", "Active adapter can't select by id"
        )
        result = await adapter.set_selection(
            SelectionParameters(**input_data.model_dump())
        )
        require_success(result, "Failed to set the selection")
        data = result.data or {}
        return {
            "status": "success",
            "message": f"{data.get('count', 0)} selected",
            **data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_point_marks(input_data: SetPointMarksInput) -> dict[str, Any]:
        """Show coloured marks on the active part, so the user can confirm which face, edge or point you mean.

        Use it before acting on a pick the user should check, then `clear`.
        Blue is a face, yellow an edge's ends, green a circle's centre, red a
        point you gave. The marks replace those shown before. Needs: an open
        part. Changes: the screen only; no feature, nothing saved. Returns:
        `marks`, each with its `id`, `color` and `point_mm`, and `count`.

        Args:
            input_data: `ids` from `list_faces` and `list_edges`, `points` in
                mm, with `append` to keep the marks shown; or `clear`.

        Returns:
            dict[str, Any]: The marks drawn.
        """
        input_data = normalize_input(input_data, SetPointMarksInput)
        require_capability(
            adapter, "set_point_marks", "Active adapter can't show points"
        )
        result = await adapter.set_point_marks(
            PointMarksParameters(**input_data.model_dump(exclude={"clear"}))
        )
        require_success(result, "Failed to show the points")
        return _reply(result, "mark")

    return 5
