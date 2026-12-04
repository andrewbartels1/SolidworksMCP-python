"""Reading a sketch back, defining it, and its new curves (queue item 46), on real SolidWorks.

1. A loose sketch: a rectangle and a circle are listed with their ids, the
   rectangle's right side is tied to the circle, and SolidWorks defines the rest.
   On purpose: a sketch that isn't there is refused.
2. A wavy plate: y = 10 + 3 sin(pi t / 10) over 40 mm, 20 mm thick: 8000 mm³. On
   purpose: an equation that can't be worked out is refused.
3. A solid dish: a parabola with its focus 10 mm up, revolved: 2000 pi mm³.
4. Half an ellipse, 40 x 20 mm across, 10 mm thick: 1000 pi mm³.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_sketch_extras.py::test_a_wavy_plate

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _iso, _ok
from tests.live.test_live_sw_part_features import _volume
from tests.live.test_live_sw_topology import _tools as _part_tools

pytestmark = pytest.mark.asyncio


async def _tools(adapter: Any, name: str) -> dict[str, Any]:
    """Every tool the demos use, on a new part with a sketch open on the front."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.analysis import register_analysis_tools
    from solidworks_mcp.tools.sketch_extras import register_sketch_extras_tools

    tools = await _part_tools(adapter)
    mcp: Any = FastMCP("sketch-extras-live")
    await register_sketch_extras_tools(mcp, adapter, {})
    await register_analysis_tools(mcp, adapter, {})
    tools.update({t.name: t.fn for t in await mcp.list_tools()})
    await _ok(await tools["create_part"]({"name": name}))
    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    return tools


async def _lines(tools: dict[str, Any], *points: tuple[float, float]) -> list[str]:
    """Lines from each point to the next; their ids."""
    ids = []
    for (x1, y1), (x2, y2) in zip(points, points[1:], strict=False):
        line = {"x1": x1, "y1": y1, "x2": x2, "y2": y2}
        ids.append((await _ok(await tools["add_line"](line)))["line"]["id"])
    return ids


def _show_from_origin(model: Any) -> None:
    """Frame the origin too: the new dimensions start there, below and to the left."""
    sw_type_info.flag_members(model, "ViewZoomTo2")
    model.ViewZoomTo2(-0.03, -0.03, 0.0, 0.055, 0.04, 0.0)


async def test_a_loose_sketch_read_and_defined(scratch: Any) -> None:
    """Listed, tied together, then fully defined."""
    adapter = scratch.adapter
    tools = await _tools(adapter, "loose_sketch")
    corners = {"x1": 5, "y1": 5, "x2": 45, "y2": 30}
    await _ok(await tools["add_rectangle"](corners))
    circle = {"center_x": 25, "center_y": 17.5, "radius": 6}
    await _ok(await tools["add_circle"](circle))
    adapter._zoom_to_fit(adapter.currentModel)

    before = await _ok(await tools["list_sketch_entities"]())
    evidence("a loose sketch, read back", before, call="list_sketch_entities()")
    sides = [e for e in before["entities"] if "part_of" in e]
    assert before["definition"] == "under_defined"
    assert len(sides) == 4
    right = next(s for s in sides if s["start"][0] == s["end"][0] == 45)

    # The side's own id is what a dimension needs; the rectangle's names all four.
    call = {"entity1": right["id"], "dimension_type": "linear", "value": 25}
    await _ok(await tools["add_sketch_dimension"](call))
    defined = await _ok(await tools["sketch_fully_define"]())
    _show_from_origin(adapter.currentModel)
    after = await _ok(await tools["list_sketch_entities"]())
    evidence("SolidWorks added what was missing", defined, call="sketch_fully_define()")
    evidence("and nothing moved", after["entities"])
    assert defined["after"] == after["definition"] == "fully_defined"
    kept = {e["id"]: e.get("start") for e in before["entities"]}
    for entity in after["entities"]:
        assert entity.get("start") == pytest.approx(kept[entity["id"]], abs=1e-3)

    refused = await tools["list_sketch_entities"]({"sketch_name": "Sketch99"})
    evidence("a sketch that isn't there is refused", refused)
    assert refused["error_type"] == "invalid_input", refused


async def test_a_wavy_plate(scratch: Any) -> None:
    """Two whole waves add nothing to 40 x 10 x 20 mm."""
    tools = await _tools(scratch.adapter, "wavy_plate")
    bad = {"y": "10 + 3*wave(t)", "t_start": 0, "t_end": 40}
    refused = await tools["add_equation_curve"](bad)
    evidence("an equation with an unknown function is refused", refused)
    assert refused["error_type"] == "invalid_input", refused

    wave = {"y": "10 + 3*sin(pi*t/10)", "t_start": 0, "t_end": 40}
    curve = await _ok(await tools["add_equation_curve"](wave))
    evidence("a wave from its equation", curve, call=f"add_equation_curve({wave})")
    await _lines(tools, (0, 10), (0, 0), (40, 0), (40, 10))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 20}))
    _iso(scratch.adapter)
    volume = await _volume(tools)
    evidence("the plate's volume: 40 x 10 x 20 = 8000 mm³", {"volume_mm3": volume})
    assert volume == pytest.approx(8000, rel=1e-3)


async def test_a_solid_dish(scratch: Any) -> None:
    """Half of pi r² h, as any paraboloid is."""
    tools = await _tools(scratch.adapter, "solid_dish")
    dish = {"focus": [0, 10], "vertex": [0, 0], "start": [0, 0], "end": [20, 10]}
    curve = await _ok(await tools["add_parabola"](dish))
    evidence("half a parabola", curve, call=f"add_parabola({dish})")
    _, axis = await _lines(tools, (20, 10), (0, 10), (0, 0))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_revolve"]({"axis_entity": axis, "angle": 360}))
    _iso(scratch.adapter)
    volume = await _volume(tools)
    evidence("the dish's volume: 2000 pi = 6283.2 mm³", {"volume_mm3": volume})
    assert volume == pytest.approx(2000 * math.pi, rel=1e-3)


async def test_half_an_ellipse(scratch: Any) -> None:
    """Half of pi a b, 10 mm thick."""
    tools = await _tools(scratch.adapter, "half_ellipse")
    arc = {"major_axis": 40, "minor_axis": 20, "start_angle": 0, "end_angle": 180}
    half = await _ok(await tools["add_ellipse"](arc))
    evidence("the upper half of an ellipse", half, call=f"add_ellipse({arc})")
    await _lines(tools, (-20, 0), (20, 0))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 10}))
    _iso(scratch.adapter)
    volume = await _volume(tools)
    evidence("its volume: 1000 pi = 3141.6 mm³", {"volume_mm3": volume})
    assert volume == pytest.approx(1000 * math.pi, rel=1e-3)
