"""The solid-edit tools on the mock adapter (queue item 47). Spec: tools/solid-edits."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.base import ExtrusionParameters
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.solid_edits import register_solid_edit_tools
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
    mcp: Any = FastMCP("edits")
    assert await register_solid_edit_tools(mcp, adapter, {}) == 4
    await register_topology_tools(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


@pytest.mark.asyncio
async def test_each_tool_says_what_it_did_to_the_volume(tools: dict[str, Any]) -> None:
    top = (await tools["list_faces"]({"side": "top"}))["faces"][0]["id"]

    turned = await tools["create_cut_revolve"]()
    lofted = await tools["create_cut_loft"]({"profiles": ["A", "B"]})
    domed = await tools["add_dome"]({"face_id": top, "height": 2})
    sunk = await tools["add_dome"](
        {"face_point": [0, 10, 0], "height": 2, "concave": True}
    )
    deleted = await tools["delete_faces"]({"faces": [top]})

    assert "-300.0 mm³" in turned["message"]
    assert lofted["cut_loft"]["volume_change"] == -900
    assert domed["dome"]["face_id"] == top
    assert (domed["dome"]["volume_change"], sunk["dome"]["volume_change"]) == (
        1600,
        -1600,
    )
    assert deleted["feature"]["deleted"] == [top]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "payload"),
    [
        ("add_dome", {"height": 2}),
        ("add_dome", {"height": 2, "face_id": "F99"}),
        ("delete_faces", {"faces": ["F99"]}),
        ("create_cut_loft", {"profiles": ["A"]}),
        ("create_cut_revolve", {"angle": 400}),
    ],
)
async def test_what_is_refused(
    tools: dict[str, Any], tool: str, payload: dict[str, Any]
) -> None:
    assert (await tools[tool](payload))["error_type"] == "invalid_input"
