"""Revolved and lofted cuts, a dome and a deleted hole (queue item 47), on real SolidWorks.

1. A rod 20 mm across and 40 mm long: an O-ring groove turned into it, then its end
   domed by 4 mm. On purpose: a sketch beside the rod cuts nothing, and its leftover sketch is deleted.
2. A 40 x 40 x 10 mm block with a funnel: 20 mm square at the top, 10 mm at the
   bottom.
3. A block with a hole: the hole's wall is deleted, as on an imported part. On
   purpose: the id of the deleted wall is refused.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_solid_edits.py::test_a_grooved_rod

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _block, _iso, _ok
from tests.live.test_live_sw_topology import _faces
from tests.live.test_live_sw_topology import _tools as _part_tools

pytestmark = pytest.mark.asyncio


async def _tools(adapter: Any) -> dict[str, Any]:
    """The modelling, topology and solid-edit tools."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.solid_edits import register_solid_edit_tools

    tools = await _part_tools(adapter)
    mcp: Any = FastMCP("solid-edits-live")
    await register_solid_edit_tools(mcp, adapter, {})
    tools.update({t.name: t.fn for t in await mcp.list_tools()})
    return tools


async def _profile(tools: dict[str, Any], inner: float, outer: float) -> None:
    """A closed sketch on the front: a 3 mm high rectangle and the rod's axis."""
    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    corners = {"x1": inner, "y1": 18, "x2": outer, "y2": 21}
    await _ok(await tools["add_rectangle"](corners))
    axis = {"x1": 0, "y1": 0, "x2": 0, "y2": 40}
    await _ok(await tools["add_centerline"](axis))
    await _ok(await tools["exit_sketch"]())


async def test_a_grooved_rod(scratch: Any) -> None:
    """A groove 2 mm deep and 3 mm wide, then a 4 mm dome."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "grooved_rod"}))
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    circle = {"center_x": 0, "center_y": 0, "radius": 10}
    await _ok(await tools["add_circle"](circle))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 40}))
    _iso(scratch.adapter)

    await _profile(tools, 8, 12)
    cut = (await _ok(await tools["create_cut_revolve"]()))["cut_revolve"]
    _iso(scratch.adapter)
    evidence(
        "an O-ring groove: pi x (100 - 64) x 3 = 339.3 mm³ gone",
        cut,
        call="create_cut_revolve()",
    )
    assert cut["volume_change"] == pytest.approx(-108 * math.pi, rel=1e-3)

    top = (await _faces(tools, side="top"))[0]
    before = top["box_mm"][4]
    call = {"face_id": top["id"], "height": 4}
    dome = (await _ok(await tools["add_dome"](call)))["dome"]
    _iso(scratch.adapter)
    # Just off the axis: the top of the dome may be a vertex.
    down = {"origin": [0.5, 100, 0.5], "direction": [0, -1, 0]}
    height = (await _ok(await tools["list_ray_hits"](down)))["hits"][0]["point_mm"][1]
    evidence(
        "the end domed by 4 mm", {**dome, "top_mm": height}, call=f"add_dome({call})"
    )
    assert height == pytest.approx(before + 4, abs=0.05)

    await _profile(tools, 15, 18)
    missed = await tools["create_cut_revolve"]()
    evidence("a sketch beside the rod cuts nothing", missed)
    assert missed["status"] == "error", missed
    # The refused cut leaves only its sketch: delete it, so the rod ends as built.
    stray = scratch.adapter._last_sketch_name
    await _ok(await tools["delete_feature"]({"name": stray}))
    _iso(scratch.adapter)
    built = await _ok(await tools["list_features"]({}))
    names = [f["name"] for f in built["features"] if "Sketch" not in f["name"]]
    evidence("the finished rod: the boss, its groove and the dome", names[-3:])


async def test_a_funnel(scratch: Any) -> None:
    """A square hole that narrows: 10 / 3 x (400 + 100 + 200) mm³."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "funnel")
    plane = await _ok(
        await tools["create_reference_plane"]({"reference": "Top Plane", "offset": 10})
    )
    profiles = []
    for where, half in (("Top", 5), (plane["plane"]["name"], 10)):
        made = await _ok(await tools["create_sketch"]({"plane": where}))
        corners = {"x1": -half, "y1": -half, "x2": half, "y2": half}
        await _ok(await tools["add_rectangle"](corners))
        await _ok(await tools["exit_sketch"]())
        profiles.append(made["sketch"]["name"])

    call = {"profiles": profiles}
    cut = (await _ok(await tools["create_cut_loft"](call)))["cut_loft"]
    _iso(scratch.adapter)
    evidence(
        "a funnel: 10 / 3 x (400 + 100 + 200) = 2333.3 mm³ gone",
        cut,
        call=f"create_cut_loft({call})",
    )
    assert cut["volume_change"] == pytest.approx(-7000 / 3, rel=1e-3)


async def test_a_hole_deleted(scratch: Any) -> None:
    """The hole's wall deleted: the block is whole again."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "hole_deleted")
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    circle = {"center_x": 5, "center_y": 5, "radius": 6}
    await _ok(await tools["add_circle"](circle))
    await _ok(await tools["exit_sketch"]())
    through = {"depth": 10, "end_condition": "ThroughAllBoth"}
    await _ok(await tools["create_cut_extrude"](through))
    _iso(scratch.adapter)
    wall = (await _faces(tools, type="cylinder"))[0]
    evidence("a block with a 12 mm hole", wall)

    call = {"faces": [wall["id"]]}
    gone = (await _ok(await tools["delete_faces"](call)))["feature"]
    _iso(scratch.adapter)
    evidence(
        "its wall deleted: the block is 16000 mm³ again",
        gone,
        call=f"delete_faces({call})",
    )
    assert gone["volume_after"] == pytest.approx(16000, rel=1e-4)

    refused = await tools["delete_faces"](call)
    evidence("the deleted wall's id is refused", refused)
    assert refused["error_type"] == "invalid_input", refused
