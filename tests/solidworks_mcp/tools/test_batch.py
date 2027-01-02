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
    mcp, _adapter, tool = await _server()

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
    assert "Plate" in str(info)
    assert reply["results"][0]["result"]["status"] == "success"
    assert reply["images"] == []
    features = await mcp.call_tool("list_features", {"input_data": {}})
    names = [
        item.get("name")
        for item in (features.structured_content or {}).get("features", [])
    ]
    assert any(str(name).startswith("Sketch") for name in names)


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
    before_names = [
        item.get("name")
        for item in (before.structured_content or {}).get("features", [])
    ]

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
    after_names = [
        item.get("name")
        for item in (after.structured_content or {}).get("features", [])
    ]
    assert after_names == before_names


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
async def test_images_from_an_inner_call_keep_their_call_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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

    monkeypatch.setattr(mcp, "call_tool", with_image)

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


@pytest.mark.asyncio
async def test_a_misplaced_expect_document_is_refused() -> None:
    _mcp, adapter, tool = await _server()
    await adapter.create_part(name="Plate")

    reply = await tool(
        {
            "calls": [
                {
                    "tool": "create_sketch",
                    "arguments": {"input_data": {"plane": "Top"}},
                    "expect_document": "Wrong",
                }
            ]
        }
    )

    assert reply["status"] == "error"
    assert reply["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_a_call_with_bad_arguments_is_an_error_entry() -> None:
    _mcp, _adapter, tool = await _server()

    reply = await tool(
        {
            "calls": [
                {"tool": "create_part", "arguments": {"input_data": {"name": "A"}}},
                {"tool": "create_sketch", "arguments": {"input_data": {}}},
            ]
        }
    )

    assert reply["results"][1]["status"] == "error"
    assert reply["results"][1]["result"]["status"] == "error"
    assert "hint" in reply["results"][1]["result"]


@pytest.mark.asyncio
async def test_search_mode_still_runs_a_hidden_tool() -> None:
    from solidworks_mcp.tools.toolsets import apply_tool_visibility, parse_toolsets

    mcp, _adapter, tool = await _server()
    apply_tool_visibility(mcp, parse_toolsets("all"), "search")

    reply = await tool(
        {"calls": [{"tool": "create_part", "arguments": {"input_data": {"name": "S"}}}]}
    )
    nested = await tool(
        {
            "calls": [
                {
                    "tool": "call_tool",
                    "arguments": {"name": "run_batch", "arguments": {"calls": []}},
                }
            ]
        }
    )

    assert reply["status"] == "success"
    assert nested["status"] == "error"
    assert "call_tool" in nested["message"]


@pytest.mark.asyncio
async def test_a_per_call_expect_document_is_honoured() -> None:
    _mcp, adapter, tool = await _server()
    await adapter.create_part(name="Plate")
    await adapter.create_part(name="Bracket")

    reply = await tool(
        {
            "calls": [
                {
                    "tool": "create_sketch",
                    "arguments": {
                        "input_data": {"plane": "Top", "expect_document": "Plate"}
                    },
                }
            ]
        }
    )

    assert reply["results"][0]["status"] == "error"
    assert reply["results"][0]["result"]["error_type"] == "unexpected_document"


def _assert_full_error(result: dict[str, Any], error_type: str) -> None:
    assert result["status"] == "error"
    assert result["error_type"] == error_type
    assert result["message"]
    assert result["hint"]
    assert isinstance(result["execution_time"], float)


@pytest.mark.asyncio
async def test_mcp_call_keeps_the_inner_tools_structured_result() -> None:
    mcp, _adapter, _tool = await _server()

    reply = await mcp.call_tool(
        "run_batch",
        {
            "input_data": {
                "calls": [
                    {
                        "tool": "create_part",
                        "arguments": {"input_data": {"name": "MCP"}},
                    },
                    {
                        "tool": "save_file",
                        "arguments": {
                            "input_data": {"file_path": "/nonexistent dir/x.sldprt"}
                        },
                    },
                    {"tool": "get_model_info", "arguments": {}},
                ]
            }
        },
    )

    assert isinstance(reply, ToolResult)
    data = reply.structured_content
    assert data is not None
    assert data["status"] == "error"
    assert [row["status"] for row in data["results"]] == ["success", "error", "skipped"]
    assert data["results"][0]["result"]["part"]["name"] == "MCP"
    _assert_full_error(data["results"][1]["result"], "invalid_input")
    assert "Target directory does not exist" in data["results"][1]["result"]["message"]


@pytest.mark.asyncio
async def test_mcp_call_reports_arguments_fastmcp_refuses() -> None:
    mcp, _adapter, _tool = await _server()

    reply = await mcp.call_tool(
        "run_batch",
        {
            "input_data": {
                "calls": [
                    {"tool": "create_sketch", "arguments": {"nonsense": 1}},
                    {
                        "tool": "create_part",
                        "arguments": {"input_data": {"name": "After"}},
                    },
                ],
                "stop_on_error": False,
            }
        },
    )

    data = reply.structured_content
    assert data is not None
    assert [row["status"] for row in data["results"]] == ["error", "success"]
    _assert_full_error(data["results"][0]["result"], "invalid_input")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "error_type"),
    [
        ("no_structured", "operation_failed"),
        ("unexpected_raise", "internal"),
        ("removed", "invalid_input"),
    ],
)
async def test_mcp_call_turns_dispatch_failures_into_boundary_errors(
    monkeypatch: pytest.MonkeyPatch, case: str, error_type: str
) -> None:
    from fastmcp.exceptions import NotFoundError

    mcp, _adapter, _tool = await _server()
    original = mcp.call_tool

    async def broken(
        name: str, arguments: dict[str, Any] | None = None, **kwargs: Any
    ) -> ToolResult:
        if name != "get_model_info":
            return await original(name, arguments, **kwargs)
        if case == "no_structured":
            return ToolResult(content="plain text", is_error=False)
        if case == "removed":
            raise NotFoundError("Unknown tool: 'get_model_info'")
        raise RuntimeError("dispatch broke")

    monkeypatch.setattr(mcp, "call_tool", broken)

    reply = await mcp.call_tool(
        "run_batch",
        {
            "input_data": {
                "calls": [
                    {"tool": "get_model_info", "arguments": {}},
                    {
                        "tool": "create_part",
                        "arguments": {"input_data": {"name": "Skipped"}},
                    },
                ]
            }
        },
    )

    data = reply.structured_content
    assert data is not None
    assert [row["status"] for row in data["results"]] == ["error", "skipped"]
    _assert_full_error(data["results"][0]["result"], error_type)


@pytest.mark.asyncio
async def test_mcp_call_honours_an_error_flag_on_the_tool_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mcp, _adapter, _tool = await _server()
    original = mcp.call_tool

    async def flagged(
        name: str, arguments: dict[str, Any] | None = None, **kwargs: Any
    ) -> ToolResult:
        if name == "get_model_info":
            return ToolResult(
                content="failed",
                structured_content={"status": "success", "message": "flagged"},
                is_error=True,
            )
        return await original(name, arguments, **kwargs)

    monkeypatch.setattr(mcp, "call_tool", flagged)
    reply = await mcp.call_tool(
        "run_batch",
        {"input_data": {"calls": [{"tool": "get_model_info", "arguments": {}}]}},
    )

    data = reply.structured_content
    assert data is not None
    assert data["results"][0]["status"] == "error"
