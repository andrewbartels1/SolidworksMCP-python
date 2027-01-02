"""``run_batch`` runs several tool calls in one server session (#349)."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP
from fastmcp.tools.base import ToolResult
from mcp.types import ImageContent

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools import register_tools
from solidworks_mcp.tools.batch import RunBatchInput, register_batch_tools


async def _server() -> tuple[FastMCP, MockSolidWorksAdapter, Any]:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    mcp = FastMCP("batch")
    await register_tools(mcp, adapter, {})
    tool = next(t.fn for t in await mcp.list_tools() if t.name == "run_batch")
    return mcp, adapter, tool


@pytest.mark.asyncio
async def test_a_batch_opens_changes_and_reads_on_one_adapter() -> None:
    _mcp, adapter, tool = await _server()

    reply = await tool(
        {
            "calls": [
                {"tool": "create_part", "arguments": {"input_data": {"name": "Plate"}}},
                {
                    "tool": "create_sketch",
                    "arguments": {"input_data": {"plane": "Top"}},
                },
                {"tool": "get_model_info", "arguments": {}},
            ]
        }
    )

    assert reply["status"] == "success"
    assert [row["status"] for row in reply["results"]] == [
        "success",
        "success",
        "success",
    ]
    assert [row["index"] for row in reply["results"]] == [0, 1, 2]
    info = reply["results"][2]["result"]
    assert info["status"] == "success"
    assert reply["results"][0]["result"]["status"] == "success"
    assert reply["images"] == []
    docs = await adapter.list_open_documents()
    assert docs.data


@pytest.mark.asyncio
async def test_stop_on_error_skips_the_rest_and_keeps_order() -> None:
    _mcp, _adapter, tool = await _server()

    reply = await tool(
        {
            "calls": [
                {"tool": "create_part", "arguments": {"input_data": {"name": "A"}}},
                {
                    "tool": "delete_feature",
                    "arguments": {"input_data": {"name": "NoSuchFeature"}},
                },
                {"tool": "get_model_info", "arguments": {}},
            ],
            "stop_on_error": True,
        }
    )

    assert reply["status"] == "error"
    assert [row["status"] for row in reply["results"]] == [
        "success",
        "error",
        "skipped",
    ]
    assert reply["results"][1]["result"]["status"] == "error"
    assert reply["results"][2]["result"] is None


@pytest.mark.asyncio
async def test_stop_on_error_false_runs_later_calls() -> None:
    _mcp, _adapter, tool = await _server()

    reply = await tool(
        {
            "calls": [
                {
                    "tool": "delete_feature",
                    "arguments": {"input_data": {"name": "NoSuchFeature"}},
                },
                {"tool": "create_part", "arguments": {"input_data": {"name": "B"}}},
            ],
            "stop_on_error": False,
        }
    )

    assert [row["status"] for row in reply["results"]] == ["error", "success"]
    assert reply["results"][1]["result"]["status"] == "success"


@pytest.mark.asyncio
async def test_expect_document_refuses_the_batch_before_any_change() -> None:
    mcp, adapter, tool = await _server()
    await adapter.create_part(name="Plate")
    await adapter.create_part(name="Bracket")
    before = await mcp.call_tool("list_features", {"input_data": {}})
    before_count = (before.structured_content or {}).get("count")

    reply = await tool(
        {
            "expect_document": "Plate",
            "calls": [
                {
                    "tool": "create_sketch",
                    "arguments": {"input_data": {"plane": "Top"}},
                }
            ],
        }
    )

    assert reply["status"] == "error"
    assert reply["error_type"] == "unexpected_document"
    after = await mcp.call_tool("list_features", {"input_data": {}})
    assert (after.structured_content or {}).get("count") == before_count


@pytest.mark.asyncio
async def test_unknown_and_nested_batch_are_rejected_before_anything_runs() -> None:
    _mcp, adapter, tool = await _server()
    before = await adapter.list_open_documents()

    unknown = await tool({"calls": [{"tool": "not_a_tool", "arguments": {}}]})
    nested = await tool(
        {
            "calls": [
                {"tool": "create_part", "arguments": {"input_data": {"name": "C"}}},
                {"tool": "run_batch", "arguments": {"input_data": {"calls": []}}},
            ]
        }
    )

    assert unknown["status"] == "error"
    assert "not_a_tool" in unknown["message"]
    assert nested["status"] == "error"
    assert "run_batch" in nested["message"]
    after = await adapter.list_open_documents()
    assert len(after.data or []) == len(before.data or [])


@pytest.mark.asyncio
async def test_images_from_an_inner_call_keep_their_call_index() -> None:
    mcp, _adapter, tool = await _server()
    image = ImageContent(type="image", data="abc", mime_type="image/png")
    original = mcp.call_tool

    async def with_image(
        name: str, arguments: dict[str, Any] | None = None, **kwargs: Any
    ) -> Any:
        result = await original(name, arguments, **kwargs)
        if name != "get_model_info":
            return result
        return ToolResult(
            content=[*result.content, image],
            structured_content=result.structured_content,
        )

    mcp.call_tool = with_image  # type: ignore[method-assign]

    reply = await tool(
        {
            "calls": [
                {"tool": "create_part", "arguments": {"input_data": {"name": "D"}}},
                {"tool": "get_model_info", "arguments": {}},
            ]
        }
    )

    assert {"index": 1, "mime_type": "image/png", "data": "abc"} in reply["images"]
    assert all(item["index"] == 1 for item in reply["images"])


def test_run_batch_input_defaults_stop_on_error() -> None:
    parsed = RunBatchInput(calls=[{"tool": "get_model_info", "arguments": {}}])
    assert parsed.stop_on_error is True


@pytest.mark.asyncio
async def test_register_batch_tools_counts_one(mcp_server, mock_adapter) -> None:
    assert await register_batch_tools(mcp_server, mock_adapter, {}) == 1
