"""The feature tree edited (queue item 49), on real SolidWorks.

A 40 x 40 x 10 mm block, shelled to 2 mm walls, then a 20 x 20 x 20 mm boss beside it.

1. The shell moved after the boss: the boss is hollow too. On purpose: a feature that
   isn't in the tree is refused.
2. The part rolled back to the block, a hole added there, and rolled forward again. Then
   the block and its hole in a folder.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_tree_edits.py::test_a_shell_moved_after_a_boss

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _block, _iso, _ok
from tests.live.test_live_sw_topology import _tools as _part_tools

pytestmark = pytest.mark.asyncio


async def _tools(adapter: Any) -> dict[str, Any]:
    """The modelling and feature-tree tools."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.tree_edits import register_tree_edit_tools

    tools = await _part_tools(adapter)
    mcp: Any = FastMCP("tree-edits-live")
    await register_tree_edit_tools(mcp, adapter, {})
    tools.update({t.name: t.fn for t in await mcp.list_tools()})
    return tools


async def _volume(tools: dict[str, Any]) -> float:
    """The part's volume, mm³."""
    mass = await _ok(await tools["get_mass_properties"]())
    return float(mass["mass_properties"]["volume"]["value"])


async def _boss(tools: dict[str, Any]) -> str:
    """A 20 x 20 x 20 mm boss on the Top plane, touching the block's side; its name."""
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    corners = {"x1": 20, "y1": -10, "x2": 40, "y2": 10}
    await _ok(await tools["add_rectangle"](corners))
    await _ok(await tools["exit_sketch"]())
    made = await _ok(await tools["create_extrusion"]({"depth": 20}))
    return str(made["extrusion"]["name"])


async def test_a_shell_moved_after_a_boss(scratch: Any) -> None:
    """A solid boss becomes hollow when the shell comes after it."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "shell_moved")
    shelled = await _ok(await tools["create_shell"]({"thickness": 2}))
    shell = shelled["shell"]["name"]
    boss = await _boss(tools)
    _iso(scratch.adapter)
    before = await _volume(tools)
    evidence("a hollow block with a solid boss", {"volume_mm3": before})

    call = {"name": shell, "target": boss}
    moved = await _ok(await tools["move_feature"](call))
    _iso(scratch.adapter)
    after = await _volume(tools)
    evidence(
        "the shell after the boss: the boss is hollow too",
        {**moved["move"], "volume_mm3": after},
        call=f"move_feature({call})",
    )
    # 24,000 mm³ solid, less the hollow: 7,776 in the block, 4,480 in the boss.
    assert after == pytest.approx(11744, rel=1e-3)

    refused = await tools["move_feature"]({"name": "Nope", "target": boss})
    evidence("a feature that isn't there is refused", refused)
    assert refused["error_type"] == "invalid_input", refused


async def test_a_hole_added_earlier(scratch: Any) -> None:
    """Rolled back to the block, given a hole there, rolled forward, and put in a folder."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "hole_added_earlier")
    block = "Boss-Extrude1"
    boss = await _boss(tools)
    _iso(scratch.adapter)
    evidence("a block, then a boss", {"volume_mm3": await _volume(tools)})

    call = {"feature": block}
    back = await _ok(await tools["set_rollback_bar"](call))
    _iso(scratch.adapter)
    evidence("rolled back: only the block", back, call=f"set_rollback_bar({call})")
    assert boss in back["rolled_back"]
    assert await _volume(tools) == pytest.approx(16000, rel=1e-4)

    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    await _ok(await tools["add_circle"]({"center_x": 0, "center_y": 0, "radius": 6}))
    await _ok(await tools["exit_sketch"]())
    through = {"depth": 10, "end_condition": "ThroughAllBoth"}
    cut = await _ok(await tools["create_cut_extrude"](through))
    end = await _ok(await tools["set_rollback_bar"]())
    _iso(scratch.adapter)
    volume = await _volume(tools)
    evidence("a hole added there, and the boss back", {**end, "volume_mm3": volume})
    assert end["rolled_back"] == []
    assert volume == pytest.approx(16000 + 8000 - 360 * math.pi, rel=1e-3)

    folder = {"name": "Block", "features": [block, cut["cut_extrude"]["name"]]}
    made = await _ok(await tools["create_feature_folder"](folder))
    evidence(
        "both in a folder", made["folder"], call=f"create_feature_folder({folder})"
    )
    assert made["folder"]["features"] == folder["features"]
