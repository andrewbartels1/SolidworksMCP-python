"""A placed view keeps the sheet's scale, checked on real SolidWorks.

SolidWorks's "Automatically scale new drawing views" option rescales an
empty sheet to fit its first view: a sheet set to 1:2 read 2:1 after a front
view of a 30 mm block was placed (2026-11-28). ``create_drawing_view`` now
sets the scale back; with ``fit_sheet_scale`` it keeps SolidWorks's choice.

Run with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_drawing_view_scale.py::test_a_view_on_a_half_scale_sheet

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.live.drawing_parts import saved_bracket
from tests.live.evidence import evidence

pytestmark = pytest.mark.asyncio


async def _tools(adapter: Any) -> dict[str, Any]:
    """The drawing, drawing automation and modelling tools; name -> fn."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.drawing import register_drawing_tools
    from solidworks_mcp.tools.drawing_automation import (
        register_drawing_automation_tools,
    )
    from solidworks_mcp.tools.modeling import register_modeling_tools
    from solidworks_mcp.tools.sketching import register_sketching_tools

    mcp = FastMCP("view-scale-live")
    for register in (
        register_modeling_tools,
        register_sketching_tools,
        register_drawing_tools,
        register_drawing_automation_tools,
    ):
        await register(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


async def _ok(reply: dict[str, Any]) -> dict[str, Any]:
    assert reply["status"] == "success", reply
    return reply


async def _half_scale_drawing(tools: dict[str, Any], name: str) -> None:
    """A new A3 drawing whose sheet is set to 1:2."""
    await _ok(await tools["create_drawing"]({"name": name}))
    await _ok(await tools["update_sheet_format"]({"sheet_format": "a3 - iso"}))
    await _ok(await tools["set_sheet_scale"]({"numerator": 1, "denominator": 2}))


async def test_a_view_on_a_half_scale_sheet(scratch: Any, tmp_path: Path) -> None:
    """The sheet stays 1:2; with fit_sheet_scale SolidWorks's fit is kept."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    part = await saved_bracket(scratch, tools, tmp_path / "view-scale-bracket.SLDPRT")

    await _half_scale_drawing(tools, "kept-scale")
    call = {"model_path": part, "view_type": "front", "position_x": 140}
    kept = await _ok(await tools["create_drawing_view"](call))
    adapter._zoom_to_fit(adapter.currentModel)
    evidence("a front view on a 1:2 sheet", kept, call="create_drawing_view(front)")
    assert kept["data"]["sheet_scale"] == "1:2"
    assert kept["data"]["sheet_rescale_undone"] not in (None, "1:2")
    assert kept["data"]["fits_sheet"] is True
    # The top and right views (first angle: below it and on its left).
    for view_type, x, y in (("top", 140, 95), ("right", 80, 150)):
        more = {"model_path": part, "view_type": view_type}
        placed = await _ok(
            await tools["create_drawing_view"](
                {**more, "position_x": x, "position_y": y}
            )
        )
    adapter._zoom_to_fit(adapter.currentModel)
    scale_now = placed["data"]["sheet_scale"]
    evidence("the top and right views join it", {"sheet_scale": scale_now})
    assert scale_now == "1:2"

    await _half_scale_drawing(tools, "fitted-scale")
    fitted = await _ok(
        await tools["create_drawing_view"]({**call, "fit_sheet_scale": True})
    )
    adapter._zoom_to_fit(adapter.currentModel)
    evidence(
        "the same view with fit_sheet_scale: SolidWorks's choice kept",
        fitted["data"],
        call="create_drawing_view(front, fit_sheet_scale=True)",
    )
    assert fitted["data"]["sheet_scale"] != "1:2"
    assert fitted["data"]["sheet_rescale_undone"] is None
