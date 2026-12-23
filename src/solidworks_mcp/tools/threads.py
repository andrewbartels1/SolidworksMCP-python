"""Modelled threads: the standard sizes, and external or internal threads (queue item 43).

``list_thread_sizes`` reads the sizes SolidWorks's own thread profiles hold,
with coarse or fine, the ISO 68-1 basic depth and the ISO 3508 runout;
``create_thread`` cuts a thread with SolidWorks's Thread feature, checked
before and measured after; ``add_thread_size`` adds a size the profiles don't
hold to the server's own copy of them (#288). ``add_cosmetic_thread`` remains for a thread
shown only in drawings.
"""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP
from pydantic import Field

from ..adapters.base import SolidWorksAdapter, ThreadParameters
from .document_target import DocumentInput
from .entity_picks import dump_with_pick, id_field, require_one_pick
from .input_compat import CompatInput
from .tool_boundary import (
    normalize_input,
    require_capability,
    require_success,
    with_tool_boundary,
)


class ThreadSizesInput(CompatInput):
    """Input schema for listing thread sizes.

    Attributes:
        standard (str): ``metric`` or ``inch``.
    """

    standard: Literal["metric", "inch"] = Field(
        default="metric", description="'metric' (ISO, e.g. M6x1.0) or 'inch' (UTS)"
    )


class AddThreadSizeInput(CompatInput):
    """Input schema for adding a thread size.

    Attributes:
        standard (str): ``metric`` or ``inch``.
        size (str): Diameter and pitch, e.g. ``M1x0.25``.
    """

    standard: Literal["metric", "inch"] = Field(
        default="metric", description="'metric' (ISO) or 'inch' (UTS)"
    )
    size: str = Field(
        min_length=1,
        description="Diameter and pitch: metric 'M1x0.25' (mm); inch '0.073-64' "
        "(inches, then threads per inch)",
    )


class CreateThreadInput(CompatInput, DocumentInput):
    """Input schema for a modelled thread.

    Attributes:
        kind (str): ``external`` or ``internal``.
        standard (str): ``metric`` or ``inch``.
        size (str): A size from ``list_thread_sizes``.
        edge_point (list[float] | None): ``[x, y, z]`` mm on the circular edge.
        edge_id (str | None): Its id instead.
        length (float): mm.
        hand (str): ``right`` or ``left``.
        runout (str): ``none``, ``fade``, ``undercut_a`` or ``undercut_b``.
        lead_in (bool): Chamfer the thread's start 45° (ISO 4753).
    """

    kind: Literal["external", "internal"] = Field(
        default="external",
        description="'external' (a bolt or rod, male) or 'internal' (a tapped "
        "hole, female)",
    )
    standard: Literal["metric", "inch"] = Field(
        default="metric", description="'metric' or 'inch'"
    )
    size: str = Field(
        min_length=1,
        description="A size as list_thread_sizes names it, e.g. 'M6x1.0'; inch "
        "also takes '1/4-20'",
    )
    edge_point: list[float] | None = Field(
        default=None,
        min_length=3,
        max_length=3,
        description="[x, y, z] in mm on the circular edge where the thread "
        "starts: a rod's end edge, or a hole's edge at its opening",
    )
    edge_id: str | None = id_field("edge")
    length: float = Field(gt=0, description="Length of full thread in mm")
    hand: Literal["right", "left"] = Field(
        default="right", description="'right' (the usual) or 'left' hand"
    )
    runout: Literal["none", "fade", "undercut_a", "undercut_b"] = Field(
        default="none",
        description="How the thread ends: 'none' (square), 'fade' (the groove "
        "runs out: swept straight along the helix's tangent on a rod, along an "
        "arc over DIN 76-1's x1 in a hole), 'undercut_a' or 'undercut_b' (a DIN 76-1 "
        "Form A or short Form B groove at the end; external metric only, and "
        "`length` then reaches the shoulder)",
    )
    lead_in: bool = Field(
        default=False,
        description="Chamfer the thread's start 45° to just under the minor "
        "diameter (ISO 4753's chamfered end), so the part starts in a nut; made "
        "last; external threads only",
    )

    def model_post_init(self, __context: Any) -> None:
        """Require a point or an id."""
        require_one_pick(self, "edge")


def _lead_in_words(lead: dict[str, Any] | None) -> str:
    """The message's words for a lead-in, or nothing without one."""
    if not lead:
        return ""
    return (
        f", its start chamfered {lead['angle_deg']:g}° to "
        f"{lead['end_diameter_mm']:g} mm"
    )


def _runout_words(runout: dict[str, Any] | None) -> str:
    """The message's words for a runout, or nothing for none."""
    if not runout:
        return ""
    if runout["style"] == "fade":
        return f", fading out over {runout['length_mm']:g} mm"
    return (
        f", ending in a DIN 76-1 Form {runout['form']} undercut "
        f"(dg {runout['diameter_mm']:g} x {runout['width_mm']:g} mm)"
    )


async def register_thread_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: Any
) -> int:
    """Register the thread tools with FastMCP.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The adapter the tools call.
        config (Any): Configuration values (unused).

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp, adapter)

    @mcp.tool()
    async def list_thread_sizes(
        input_data: ThreadSizesInput | None = None,
    ) -> dict[str, Any]:
        """List the standard thread sizes SolidWorks holds, metric or inch, with coarse or fine pitch, depth and runout.

        Read from SolidWorks's own thread profiles, so every size works in
        `create_thread`. Each size gives `diameter_mm`, `pitch_mm` (`tpi` for
        inch), `pitch_class` (coarse, fine, or only), `basic_depth_mm` (ISO
        68-1) and `runout_mm` (normal and short, ISO 3508; for inch the same
        rule on 1/TPI, as `runout_basis` says). M3 to M6 are the common bolt
        sizes. Needs: SolidWorks running. Read-only. Returns: `sizes`,
        `count`, `profile` and `runout_basis`.

        Args:
            input_data: Optional `standard`, metric by default.

        Returns:
            dict[str, Any]: The sizes.
        """
        input_data = normalize_input(input_data or {}, ThreadSizesInput)
        require_capability(
            adapter, "list_thread_sizes", "Active adapter can't read thread sizes"
        )
        result = await adapter.list_thread_sizes(input_data.standard)
        require_success(result, "Failed to read the thread sizes")
        data = result.data or {}
        return {
            "status": "success",
            "message": f"{data.get('count', 0)} {input_data.standard} thread sizes",
            **data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_thread(input_data: CreateThreadInput) -> dict[str, Any]:
        """Cut a modelled thread, external (a bolt) or internal (a tapped hole), at a standard size.

        `edge_point` is on the circular edge where it starts: a rod's end (rod
        at the nominal diameter, M6: 6 mm) or a hole's opening (about the tap
        drill, M6: 5 mm). Fails, changing nothing, for a size not in
        `list_thread_sizes`, no circular edge there, or a diameter that
        doesn't suit; a thread that cuts nothing is undone. `runout` ends it at
        the shoulder end: `fade` sweeps the groove straight along the helix's
        tangent out of a rod (in a hole: an arc over x1);
        `undercut_a`/`undercut_b` cut a DIN 76-1 Form A or B groove whose
        shoulder side is `length` from the start (external metric).
        `lead_in` chamfers the start 45° to just under the minor diameter, so
        a bolt starts in a nut (external; made last). Undercut and lead-in
        need the axis on the Front, Top or Right Plane. Needs: an open part
        with the cylinder or hole. Changes: adds a Thread feature, and each
        end's sketch and cut. Returns: `thread` with `name`, `size`,
        `pitch_mm`, `runout_mm`, `turns`, `volume_change`, `runout` and
        `lead_in` (dimensions, features, volume).

        Args:
            input_data: `size`, `edge_point` (or `edge_id`) and `length`; `kind`, `standard`,
                `hand`, `runout` and `lead_in` optional.

        Returns:
            dict[str, Any]: The thread and its measured change.
        """
        input_data = normalize_input(input_data, CreateThreadInput)
        require_capability(
            adapter, "create_thread", "Active adapter can't model threads"
        )
        result = await adapter.create_thread(
            ThreadParameters(**dump_with_pick(input_data, "edge"))
        )
        require_success(result, "Failed to create the thread")
        data = result.data or {}
        return {
            "status": "success",
            "message": (
                f"{data.get('name')}: {data.get('size')} {input_data.kind}, "
                f"{input_data.length:g} mm, {float(data.get('volume_change') or 0):,.1f} mm³"
                + _runout_words(data.get("runout"))
                + _lead_in_words(data.get("lead_in"))
            ),
            "thread": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def add_thread_size(input_data: AddThreadSizeInput) -> dict[str, Any]:
        """Add a thread size SolidWorks's profiles don't hold (M1x0.25, a custom pitch), so create_thread can cut it.

        The size goes into the server's own die and tap profiles,
        `Metric Die (MCP)` and `Metric Tap (MCP)` (inch alike), beside
        SolidWorks's in its Thread Profiles folder, sized from ISO 68-1: pitch
        P, depth 0.541266 x P, 60°. SolidWorks's own profiles and options are
        never changed. Fails, writing nothing, for a size SolidWorks already
        holds (`list_thread_sizes`), a pitch too coarse for its diameter, or a
        folder it can't write. Adding a size twice changes nothing. Needs:
        SolidWorks running; no document. Changes: writes the two profile
        files. Returns: `size`, `diameter_mm`, `pitch_mm` and `profiles` (per
        kind: `file`, `added`, `dimensions_mm`).

        Args:
            input_data: `size` as diameter and pitch; `standard` optional.

        Returns:
            dict[str, Any]: The size and the profiles it went into.
        """
        input_data = normalize_input(input_data, AddThreadSizeInput)
        require_capability(
            adapter, "add_thread_size", "Active adapter can't add thread sizes"
        )
        result = await adapter.add_thread_size(input_data.standard, input_data.size)
        require_success(result, "Failed to add the thread size")
        data = result.data or {}
        added = any(p.get("added") for p in data.get("profiles", []))
        return {
            "status": "success",
            "message": (
                f"Added {data.get('size')} to the server's own thread profiles"
                if added
                else f"{data.get('size')} was already in the server's own thread profiles"
            ),
            "thread_size": data,
            "execution_time": result.execution_time,
        }

    return 3
