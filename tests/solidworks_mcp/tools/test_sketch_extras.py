"""The sketch extras on the mock adapter (queue item 46).

Specs: tools/sketch-inspection, tools/sketch-curves.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.sketch_extras import register_sketch_extras_tools
from solidworks_mcp.tools.sketching import register_sketching_tools


@pytest.fixture
async def tools() -> dict[str, Any]:
    """The tools over a mock part with no sketch open."""
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    mcp: Any = FastMCP("sketch")
    assert await register_sketch_extras_tools(mcp, adapter, {}) == 4
    await register_sketching_tools(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


WAVE = {"y": "5*sin(t/5)", "t_start": 0, "t_end": 40}
DISH = {"focus": [0, 5], "vertex": [0, 0], "start": [-10, 5], "end": [10, 5]}


@pytest.mark.asyncio
async def test_draw_read_and_define(tools: dict[str, Any]) -> None:
    await tools["create_sketch"]({"plane": "Front"})
    wave = await tools["add_equation_curve"](WAVE)
    dish = await tools["add_parabola"](DISH)
    tied = await tools["add_sketch_constraint"](
        {
            "entity1": f"{dish['id']}.start",
            "entity2": "origin",
            "relation_type": "coincident",
        }
    )
    listed = await tools["list_sketch_entities"]()
    defined = await tools["sketch_fully_define"]()

    assert (wave["end"], dish["end"], tied["status"]) == (
        [40, 4.9468],
        [10, 5],
        "success",
    )
    assert [e["id"] for e in listed["entities"]] == sorted([wave["id"], dish["id"]])
    assert listed["message"] == "Sketch1 is fully_defined: 2 entities, 0 relations"
    assert defined["message"] == "The sketch is fully_defined; 0 added"


@pytest.mark.asyncio
async def test_with_no_sketch_open(tools: dict[str, Any]) -> None:
    listed = await tools["list_sketch_entities"]()
    named = await tools["list_sketch_entities"]({"sketch_name": "Nope"})
    defined = await tools["sketch_fully_define"]()
    dish = await tools["add_parabola"](DISH)

    assert (listed["error_type"], named["error_type"]) == ("invalid_input",) * 2
    assert {defined["error_type"], dish["error_type"]} == {"no_active_sketch"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "payload", "reason"),
    [
        ("add_equation_curve", {**WAVE, "y": "5*foo(t)"}, "foo"),
        ("add_parabola", {**DISH, "focus": [0, 0]}, "same point"),
        ("sketch_fully_define", {"relations": False, "dimensions": False}, "turn on"),
        ("add_ellipse", {"start_angle": 0}, "together"),
        ("add_ellipse", {"start_angle": 90, "end_angle": 90}, "different"),
    ],
)
async def test_what_is_refused(
    tools: dict[str, Any], tool: str, payload: dict[str, Any], reason: str
) -> None:
    await tools["create_sketch"]({"plane": "Front"})

    reply = await tools[tool](payload)

    assert reply["error_type"] == "invalid_input"
    assert reason in reply["message"]


@pytest.mark.asyncio
async def test_half_an_ellipse(tools: dict[str, Any]) -> None:
    await tools["create_sketch"]({"plane": "Front"})

    half = await tools["add_ellipse"]({"start_angle": 0, "end_angle": 180})

    assert half["ellipse"]["end_angle"] == 180


@pytest.mark.asyncio
async def test_a_fixed_circle_is_named(tools: dict[str, Any]) -> None:
    await tools["create_sketch"]({"plane": "Front"})
    circle = await tools["add_circle"]({"center_x": 0, "center_y": 0, "radius": 5})
    circle_id = circle["circle"]["id"]
    await tools["add_sketch_constraint"]({"entity1": circle_id, "relation_type": "fix"})

    listed = await tools["list_sketch_entities"]()
    defined = await tools["sketch_fully_define"]()

    for reply in (listed, defined):
        assert reply["fixed"] == [circle_id]
        assert reply["defined_by_design"] is False
        assert "Fix on" in reply["definition_note"]
