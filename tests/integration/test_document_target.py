"""Every changing tool takes ``expect_document``. Spec: tools/document-target."""

from __future__ import annotations

import asyncio
import inspect
import typing
from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools import register_tools
from solidworks_mcp.tools.document_target import FIELD, NOT_CHECKED
from solidworks_mcp.tools.requirements import Requirement, requirement_of
from solidworks_mcp.tools.tool_boundary import model_parameters
from solidworks_mcp.tools.tool_hints import TOOL_HINTS


def _takes_it(fn: Any) -> bool | None:
    """Whether a tool takes the field; None when it takes nothing at all."""
    body = inspect.unwrap(fn)
    models = model_parameters(body)
    if models:
        return any(FIELD in model.model_fields for model in models.values())
    hints = typing.get_type_hints(body)
    hints.pop("return", None)
    if not hints:
        return None
    # A free dictionary takes it as a key.
    return all(typing.get_origin(hint) is dict for hint in hints.values())


@pytest.fixture(scope="module")
def tools() -> dict[str, Any]:
    """Every registered tool function, by name."""

    async def _tools() -> list[Any]:
        mcp = FastMCP("documents")
        await register_tools(mcp, MockSolidWorksAdapter({}), {})
        return list(await mcp.list_tools())

    return {tool.name: tool.fn for tool in asyncio.run(_tools())}


def test_every_changing_tool_takes_the_expected_document(tools) -> None:
    changing = {
        name
        for name in tools
        if not TOOL_HINTS[name].read_only
        and requirement_of(name) is Requirement.RUNNING
    }

    missing = sorted(
        name for name in changing - NOT_CHECKED if not _takes_it(tools[name])
    )

    assert missing == []


def test_the_exceptions_are_registered_and_do_not_take_it(tools) -> None:
    assert NOT_CHECKED <= set(tools)
    assert [name for name in sorted(NOT_CHECKED) if _takes_it(tools[name])] == []


@pytest.mark.asyncio
async def test_a_change_meant_for_another_document_is_refused() -> None:
    mcp = FastMCP("documents")
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await register_tools(mcp, adapter, {})
    plate = await adapter.create_part(name="Plate")
    await adapter.create_part(name="Bracket")
    sketch = await mcp.get_tool("create_sketch")

    refused = await sketch.fn({"plane": "Top", "expect_document": str(plate.data.name)})
    made = await sketch.fn({"plane": "Top"})

    assert refused["error_type"] == "unexpected_document"
    assert made["status"] == "success"
