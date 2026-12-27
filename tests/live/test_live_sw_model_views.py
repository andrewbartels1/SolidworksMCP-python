"""How the model is shown (queue item 52), on real SolidWorks.

1. A block with a hole: drawn as wireframe, zoomed to the hole, saved as a view, and
   shown again after another view. On purpose: a view that doesn't exist is refused.
2. The block cut open at its middle, then 10 mm further, then whole again. The volume
   never changes. On purpose: a plane that doesn't exist is refused.
3. Two display states, one blue and one orange, switched back and forth.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_model_views.py::test_a_view_to_come_back_to

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _block, _iso, _ok
from tests.live.test_live_sw_topology import _faces
from tests.live.test_live_sw_topology import _tools as _part_tools

pytestmark = pytest.mark.asyncio


async def _tools(adapter: Any) -> dict[str, Any]:
    """The modelling, topology, export and model-view tools."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.export import register_export_tools
    from solidworks_mcp.tools.model_views import register_model_view_tools

    tools = await _part_tools(adapter)
    mcp: Any = FastMCP("model-views-live")
    await register_model_view_tools(mcp, adapter, {})
    await register_export_tools(mcp, adapter, {})
    tools.update({t.name: t.fn for t in await mcp.list_tools()})
    return tools


async def _block_with_a_hole(scratch: Any, name: str) -> dict[str, Any]:
    """The tools, with a 40 x 40 x 10 mm block and a 12 mm hole open."""
    tools = await _tools(scratch.adapter)
    await _block(tools, name)
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    circle = {"center_x": 0, "center_y": 0, "radius": 6}
    await _ok(await tools["add_circle"](circle))
    await _ok(await tools["exit_sketch"]())
    through = {"depth": 10, "end_condition": "ThroughAllBoth"}
    await _ok(await tools["create_cut_extrude"](through))
    _iso(scratch.adapter)
    return tools


async def test_a_view_to_come_back_to(scratch: Any, tmp_path: Path) -> None:
    """Wireframe, a close-up saved as a view, and the view shown again."""
    tools = await _block_with_a_hole(scratch, "views")

    call: dict[str, Any] = {"display_mode": "wireframe"}
    wire = await _ok(await tools["set_model_view"](call))
    evidence("drawn as wireframe", wire["view"], call=f"set_model_view({call})")
    assert wire["view"]["display_mode"] == "wireframe"

    wall = (await _faces(tools, type="cylinder"))[0]
    call = {
        "orientation": "trimetric",
        "display_mode": "shaded_with_edges",
        "zoom_to": [wall["id"]],
        "save_as": "Hole",
    }
    close = await _ok(await tools["set_model_view"](call))
    evidence(
        "zoomed to the hole and saved", close["view"], call=f"set_model_view({call})"
    )
    assert close["view"]["saved_views"] == ["Hole"]

    picture = {
        "file_path": str(tmp_path / "hole.png"),
        "view_orientation": "current",
        "keep_zoom": True,
    }
    saved = await _ok(await tools["export_image"](picture))
    evidence("a picture that keeps the close-up", saved["data"])
    assert Path(picture["file_path"]).exists()

    call = {"orientation": "front"}
    await _ok(await tools["set_model_view"](call))
    evidence("the front, zoomed to fit", call, call=f"set_model_view({call})")
    call = {"orientation": "Hole"}
    await _ok(await tools["set_model_view"](call))
    evidence("the saved close-up again", call, call=f"set_model_view({call})")

    refused = await tools["set_model_view"]({"orientation": "Nope"})
    evidence("a view that doesn't exist is refused", refused)
    assert refused["error_type"] == "invalid_input", refused


async def test_a_block_cut_open(scratch: Any, tmp_path: Path) -> None:
    """Cut at the middle, 10 mm further, then whole: the volume stays the same."""
    tools = await _block_with_a_hole(scratch, "cut_open")
    before = (await _ok(await tools["get_mass_properties"]()))["mass_properties"]

    async def picture(name: str) -> bytes:
        call = {"view_orientation": "current", "keep_zoom": True}
        path = tmp_path / f"{name}.png"
        await _ok(await tools["export_image"]({"file_path": str(path), **call}))
        return path.read_bytes()

    # 6 mm is tangent to the hole: SolidWorks can't cut the solid there.
    seen = [await picture("whole")]
    for offset, graphics_only in ((0, False), (10, False), (6, True)):
        call = {"plane": "Front", "offset": offset}
        cut = await _ok(await tools["set_model_section"](call))
        evidence("cut open", cut, call=f"set_model_section({call})")
        assert (cut["section"], cut["graphics_only"]) == (True, graphics_only)
        seen.append(await picture(f"cut_{offset}"))
    assert len(set(seen)) == 4, "a cut that doesn't show"

    # The block is 40 x 40 mm, from y 0 to 10.
    for call in ({"plane": "Front", "offset": 25}, {"plane": "Top", "offset": -5}):
        missed = await tools["set_model_section"](call)
        evidence("a plane beside the block is refused", missed, call=f"{call}")
        assert missed["error_type"] == "invalid_input", missed
    inside = {"plane": "Top", "offset": 5}
    cut = await _ok(await tools["set_model_section"](inside))
    evidence("cut level, 5 mm up", cut, call=f"set_model_section({inside})")
    assert await picture("level") not in seen

    refused = await tools["set_model_section"]({"plane": "Nope"})
    evidence("a plane that doesn't exist is refused; the cut stays", refused)
    assert refused["error_type"] == "invalid_input", refused

    whole = await _ok(await tools["set_model_section"]({"remove": True}))
    after = (await _ok(await tools["get_mass_properties"]()))["mass_properties"]
    evidence(
        "whole again, with the same volume",
        {**whole, "volume": after["volume"]["value"]},
    )
    assert after["volume"]["value"] == pytest.approx(
        before["volume"]["value"], rel=1e-9
    )


async def test_two_looks_of_one_part(scratch: Any) -> None:
    """One display state blue and one orange; the evidence shows if each keeps its own."""
    tools = await _block_with_a_hole(scratch, "two_looks")
    first = (await _ok(await tools["get_model_view"]()))["view"]["display_state"]

    await _ok(await tools["set_appearance"]({"color": "#194cf2"}))
    evidence("blue in the first display state", first)
    call = {"name": "Orange", "create": True}
    added = await _ok(await tools["set_display_state"](call))
    await _ok(await tools["set_appearance"]({"color": "#f28c1a"}))
    evidence("a second state, orange", added["view"], call=f"set_display_state({call})")

    for name in (first, "Orange"):
        shown = await _ok(await tools["set_display_state"]({"name": name}))
        colour = await _ok(await tools["get_appearance"]())
        evidence(f"'{name}' again: its colour", colour)
        assert shown["view"]["display_state"] == name
