"""Run several registered tool calls in one server session (#349).

A client that can send only one request at a time used to restart the
server between batches and lose the active document. ``run_batch`` keeps
the session and the COM connection, and dispatches each call through the
registered tool so validation, preflight and ``expect_document`` still apply.
"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from mcp.types import ImageContent
from pydantic import ConfigDict, Field

from ..adapters.base import SolidWorksAdapter
from .document_target import DocumentInput
from .error_classifier import INVALID_INPUT, ErrorClassifier
from .input_compat import CompatInput
from .tool_boundary import (
    InvalidInputError,
    error_payload,
    normalize_input,
    with_tool_boundary,
)

#: Names a batch must not call: itself, and the search-mode dispatch tools
#: that would hide a nested or unknown call.
_REFUSED = frozenset({"run_batch", "call_tool", "search_tools"})
_CLASSIFIER = ErrorClassifier()


class BatchCall(CompatInput):
    """One call inside a batch.

    Attributes:
        tool: The registered tool name.
        arguments: The same object a normal call to that tool takes,
            including ``input_data`` when the tool uses it.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    tool: str = Field(description="Registered tool name to call.")
    arguments: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Arguments for that tool, in the same shape as a normal call, "
            "including input_data when the tool takes it."
        ),
    )


class RunBatchInput(DocumentInput):
    """Input schema for ``run_batch``.

    Attributes:
        calls: Ordered tool calls.
        stop_on_error: Stop at the first error when true.
    """

    model_config = ConfigDict(extra="forbid")

    calls: list[BatchCall] = Field(
        description="Ordered list of {tool, arguments} calls to run in this session."
    )
    stop_on_error: bool = Field(
        default=True,
        description=(
            "When true (the default), stop at the first error and mark later "
            "calls skipped. When false, keep going."
        ),
    )


def _payload(result: Any) -> dict[str, Any]:
    """The tool's own reply dict from a FastMCP ``ToolResult``."""
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        return structured
    return {"status": "error", "message": "The tool returned no structured result."}


def _images(result: Any, index: int) -> list[dict[str, Any]]:
    """Image blocks from one inner call, tagged with that call's index."""
    found: list[dict[str, Any]] = []
    for block in getattr(result, "content", None) or []:
        if isinstance(block, ImageContent) or getattr(block, "type", None) == "image":
            found.append(
                {
                    "index": index,
                    "mime_type": getattr(block, "mime_type", None) or "image/png",
                    "data": getattr(block, "data", ""),
                }
            )
    return found


async def register_batch_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: dict[str, Any]
) -> int:
    """Register ``run_batch``.

    Args:
        mcp: The MCP server.
        adapter: Adapter used by every tool.
        config: Server configuration (unused).

    Returns:
        int: Number of tools registered.
    """
    server = mcp
    mcp = with_tool_boundary(mcp, adapter)

    @mcp.tool()
    async def run_batch(input_data: RunBatchInput) -> dict[str, Any]:
        """Run an ordered list of tool calls in this server session and COM connection.

        Use it when a client can send only one request at a time and would
        otherwise restart the server between calls, losing the active
        document. Each call is dispatched through the registered tool, so
        validation, preflight and `expect_document` still apply. Nested
        `run_batch` calls and unknown tool names are refused before anything
        runs. Changes: whatever the inner calls change. Returns: `results`
        (each `index`, `tool`, `status` of success, error or skipped, and the
        tool's own `result`) and `images` (any image block, with the call
        `index` that produced it).

        Args:
            input_data: The batch. `calls` is required. `stop_on_error`
                defaults to true. `expect_document` is checked before the
                first call; an inner call can still set its own.

        Returns:
            dict[str, Any]: Each call's result, in order.
        """
        input_data = normalize_input(input_data, RunBatchInput)
        unknown: list[str] = []
        for call in input_data.calls:
            if call.tool in _REFUSED or await server.get_tool(call.tool) is None:
                unknown.append(call.tool)
        if unknown:
            names = ", ".join(dict.fromkeys(unknown))
            raise InvalidInputError(
                f"run_batch refused these calls before anything ran: {names}. "
                "Use a registered tool name, and do not nest run_batch."
            )

        results: list[dict[str, Any]] = []
        images: list[dict[str, Any]] = []
        stopped = False
        for index, call in enumerate(input_data.calls):
            if stopped:
                results.append(
                    {
                        "index": index,
                        "tool": call.tool,
                        "status": "skipped",
                        "result": None,
                    }
                )
                continue
            try:
                outcome = await server.call_tool(call.tool, call.arguments)
            except Exception as exc:
                message = f"{call.tool} failed: {type(exc).__name__}: {exc}"
                payload = error_payload(
                    message,
                    _CLASSIFIER.classify(message, exc, fallback=INVALID_INPUT),
                )
                results.append(
                    {
                        "index": index,
                        "tool": call.tool,
                        "status": "error",
                        "result": payload,
                    }
                )
                if input_data.stop_on_error:
                    stopped = True
                continue
            payload = _payload(outcome)
            images.extend(_images(outcome, index))
            failed = (
                getattr(outcome, "is_error", False) or payload.get("status") == "error"
            )
            results.append(
                {
                    "index": index,
                    "tool": call.tool,
                    "status": "error" if failed else "success",
                    "result": payload,
                }
            )
            if failed and input_data.stop_on_error:
                stopped = True

        failed_count = sum(1 for row in results if row["status"] == "error")
        return {
            "status": "error" if failed_count else "success",
            "message": (
                f"{len(results)} call(s), {failed_count} error(s)"
                if failed_count
                else f"{len(results)} call(s) succeeded"
            ),
            "results": results,
            "images": images,
        }

    return 1
