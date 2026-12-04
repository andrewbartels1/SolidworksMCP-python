"""The topology tools on the mock adapter (queue item 45). Spec: tools/topology-queries."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.base import ExtrusionParameters
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.appearance import register_appearance_tools
from solidworks_mcp.tools.sketching import register_sketching_tools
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
    mcp: Any = FastMCP("topology")
    assert await register_topology_tools(mcp, adapter, {}) == 5
    await register_sketching_tools(mcp, adapter, {})
    await register_appearance_tools(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


@pytest.mark.asyncio
async def test_list_then_select(tools: dict[str, Any]) -> None:
    faces = await tools["list_faces"]()
    one = await tools["list_faces"]({"side": "front"})
    cut = await tools["list_edges"]({"limit": 5})
    picked = await tools["set_selection"]({"ids": [cut["edges"][0]["id"]]})
    cleared = await tools["set_selection"]({"clear": True})

    assert (faces["message"], one["message"]) == ("6 faces", "1 face")
    assert cut["message"] == "5 edges of 12; filter, or raise limit"
    assert (picked["message"], cleared["selected"]) == ("1 selected", [])


@pytest.mark.asyncio
async def test_marking_picks(tools: dict[str, Any]) -> None:
    face = (await tools["list_faces"]({"side": "front"}))["faces"][0]
    edge = (await tools["list_edges"]({"face": face["id"]}))["edges"][0]

    shown = await tools["set_point_marks"](
        {"ids": [face["id"], edge["id"]], "points": [[1, 2, 3]]}
    )
    cleared = await tools["set_point_marks"]({"clear": True})

    assert shown["message"] == "4 marks"
    assert [m["color"] for m in shown["marks"]] == ["blue", "yellow", "yellow", "red"]
    assert shown["marks"][0]["point_mm"] == face["point_mm"]
    assert cleared["marks"] == []


@pytest.mark.asyncio
async def test_a_ray_that_misses_is_not_an_error(tools: dict[str, Any]) -> None:
    reply = await tools["list_ray_hits"](
        {"origin": [99, 0, 50], "direction": [0, 0, -1]}
    )

    assert (reply["status"], reply["message"]) == ("success", "0 hits")


@pytest.mark.asyncio
async def test_a_face_id_in_place_of_a_point(tools: dict[str, Any]) -> None:
    face = (await tools["list_faces"]({"side": "front"}))["faces"][0]["id"]

    coloured = await tools["set_appearance"]({"face_id": face, "color": "#1f77b4"})
    sketch = await tools["create_sketch"]({"face_id": face})

    assert coloured["message"] == f"Coloured: #1f77b4 on face {face}"
    assert sketch["sketch"]["face_id"] == face
    assert sketch["message"].endswith(f"on the face {face}")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments", "words"),
    [
        ("set_selection", {"ids": ["F99"]}, "F99 was never issued"),
        ("set_selection", {}, "give ids, or clear"),
        ("set_selection", {"ids": ["F1"], "clear": True}, "give ids, or clear"),
        ("set_point_marks", {"ids": ["F99"]}, "F99 was never issued"),
        ("set_point_marks", {}, "give ids or points, or clear"),
        ("set_point_marks", {"points": [[1, 2]]}, "points"),
        ("create_sketch", {"face_id": "F99"}, "F99 was never issued"),
    ],
)
async def test_bad_input(
    tools: dict[str, Any], tool: str, arguments: dict[str, Any], words: str
) -> None:
    reply = await tools[tool](arguments)

    assert (reply["status"], reply["error_type"]) == ("error", "invalid_input")
    assert words in reply["message"]
