"""The feature-tree tools on the mock adapter (queue item 49). Spec: tools/tree-edits."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.base import ExtrusionParameters
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.tree_edits import register_tree_edit_tools


@pytest.fixture
async def part() -> tuple[dict[str, Any], list[str]]:
    """The tools over a mock part with three bosses, and the bosses' names."""
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    for _ in range(3):
        await adapter.create_sketch("Top")
        await adapter.add_rectangle(-20, -20, 20, 20)
        await adapter.exit_sketch()
        await adapter.create_extrusion(ExtrusionParameters(depth=10))
    mcp: Any = FastMCP("tree")
    assert await register_tree_edit_tools(mcp, adapter, {}) == 3
    names = [feature.name for feature in adapter._features.values()]
    return {t.name: t.fn for t in await mcp.list_tools()}, names


@pytest.mark.asyncio
async def test_the_tree_edited(part: tuple[dict[str, Any], list[str]]) -> None:
    tools, (first, second, third) = part

    call = {"name": third, "target": first, "before": True}
    moved = await tools["move_feature"](call)
    bar = await tools["set_rollback_bar"]({"feature": first})
    end = await tools["set_rollback_bar"]()
    made = await tools["create_feature_folder"](
        {"name": "Holes", "features": [first, second]}
    )

    assert moved["move"]["order"] == [third, first, second]
    assert moved["message"] == f"Moved {third} before {first}"
    assert (bar["rolled_back"], end["rolled_back"]) == ([second], [])
    assert made["folder"] == {"name": "Holes", "features": [first, second]}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "payload"),
    [
        ("move_feature", {"name": "Nope", "target": "Nope"}),
        ("set_rollback_bar", {"feature": "Nope"}),
        ("create_feature_folder", {"name": "Holes", "features": ["Nope"]}),
        ("create_feature_folder", {"name": "Holes", "features": []}),
    ],
)
async def test_what_is_refused(
    part: tuple[dict[str, Any], list[str]], tool: str, payload: dict[str, Any]
) -> None:
    assert (await part[0][tool](payload))["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_a_feature_next_to_itself(
    part: tuple[dict[str, Any], list[str]],
) -> None:
    tools, names = part

    reply = await tools["move_feature"]({"name": names[0], "target": names[0]})

    assert reply["error_type"] == "invalid_input"
