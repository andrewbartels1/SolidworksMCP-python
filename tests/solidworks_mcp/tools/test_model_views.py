"""The model-view tools on the mock adapter (queue item 52). Spec: tools/model-views."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.base import ExtrusionParameters
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.model_views import register_model_view_tools
from solidworks_mcp.tools.topology import register_topology_tools


@pytest.fixture
async def tools() -> dict[str, Any]:
    """The tools over a mock 40 x 40 x 10 block."""
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    await adapter.create_sketch("Top")
    await adapter.add_rectangle(-20, -20, 20, 20)
    await adapter.exit_sketch()
    await adapter.create_extrusion(ExtrusionParameters(depth=10))
    mcp: Any = FastMCP("views")
    assert await register_model_view_tools(mcp, adapter, {}) == 4
    await register_topology_tools(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


@pytest.mark.asyncio
async def test_a_view_saved_and_found_again(tools: dict[str, Any]) -> None:
    top = (await tools["list_faces"]({"side": "top"}))["faces"][0]["id"]

    call = {"zoom_to": [top], "display_mode": "wireframe", "save_as": "Close"}
    assert (await tools["set_model_view"](call))["status"] == "success"
    shown = await tools["get_model_view"]()

    assert shown["view"]["saved_views"] == ["Close"]
    assert "Shown wireframe" in shown["message"]
    again = await tools["set_model_view"]({"orientation": "Close"})
    assert again["view"]["display_mode"] == "wireframe"


@pytest.mark.asyncio
async def test_display_states_and_the_section(tools: dict[str, Any]) -> None:
    glass = await tools["set_display_state"]({"name": "Glass", "create": True})
    cut = await tools["set_model_section"]()
    whole = await tools["set_model_section"]({"remove": True})

    assert glass["view"]["display_states"] == ["Glass", "Display State-1"]
    assert (cut["section"], cut["plane"]) == (True, "Front")
    assert (whole["section"], whole["message"]) == (False, "The model is shown whole")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "payload"),
    [
        ("set_model_view", {}),
        ("set_model_view", {"orientation": "Nope"}),
        ("set_model_view", {"save_as": "front"}),
        ("set_model_view", {"zoom_to": ["F99"]}),
        ("set_model_view", {"display_mode": "x-ray"}),
        ("set_display_state", {"name": "Nope"}),
    ],
)
async def test_what_is_refused(
    tools: dict[str, Any], tool: str, payload: dict[str, Any]
) -> None:
    assert (await tools[tool](payload))["error_type"] == "invalid_input"
