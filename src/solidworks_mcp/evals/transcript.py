"""Read a Claude Code ``stream-json`` transcript into tool calls and totals.

``claude -p --output-format stream-json --verbose`` writes one JSON event
per line: a ``system``/``init`` event (model, tools, MCP servers),
``assistant`` messages holding ``tool_use`` blocks, ``user`` messages
holding the matching ``tool_result`` blocks, and a final ``result`` event
with the turns, time, cost and token usage.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

#: The prefix Claude Code gives an MCP server's tools: ``mcp__<server>__<tool>``.
MCP_PREFIX = "mcp__"


@dataclass
class ToolCall:
    """One tool call and how it ended.

    ``server`` is the MCP server's name, or ``None`` for one of the agent's
    own tools. ``status`` and ``error_type`` come from this server's reply
    payload when it has one; otherwise ``status`` follows the result's
    ``is_error`` flag, and is ``None`` when no result came back.
    """

    tool: str
    server: str | None
    input: dict[str, Any]
    status: str | None = None
    error_type: str | None = None
    message: str | None = None


@dataclass
class Transcript:
    """A session's calls and totals."""

    model: str | None = None
    tools_available: list[str] = field(default_factory=list)
    calls: list[ToolCall] = field(default_factory=list)
    turns: int | None = None
    duration_ms: int | None = None
    cost_usd: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    is_error: bool | None = None
    final_text: str | None = None


def split_name(name: str) -> tuple[str | None, str]:
    """An agent tool name as ``(server, tool)``.

    Args:
        name: The name the agent called, e.g. ``mcp__solidworks__create_part``.

    Returns:
        tuple[str | None, str]: The MCP server, or ``None``, and the tool.

    Example:
        >>> split_name("mcp__solidworks__create_part")
        ('solidworks', 'create_part')
        >>> split_name("Bash")
        (None, 'Bash')
    """
    if name.startswith(MCP_PREFIX):
        server, _, tool = name[len(MCP_PREFIX) :].partition("__")
        if tool:
            return server, tool
    return None, name


def _result_text(content: Any) -> str:
    """The text of a ``tool_result`` block's content (a string or blocks)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(block.get("text", "")) for block in content if isinstance(block, dict)
        )
    return ""


def _finish(call: ToolCall, block: dict[str, Any]) -> None:
    """Fill a call's outcome from its ``tool_result`` block.

    Args:
        call: The call, as made.
        block: Its ``tool_result`` block.
    """
    text = _result_text(block.get("content"))
    try:
        payload = json.loads(text)
    except ValueError:
        payload = None
    if isinstance(payload, dict) and payload.get("status") in {"success", "error"}:
        call.status = str(payload["status"])
        call.error_type = payload.get("error_type")
        call.message = payload.get("message")
        return
    call.status = "error" if block.get("is_error") else "success"
    call.message = text[:500] or None


def read_transcript(lines: Iterable[str]) -> Transcript:
    """Read a ``stream-json`` transcript.

    Lines that aren't JSON objects (a stray log line, a blank) are skipped.

    Args:
        lines: The transcript's lines.

    Returns:
        Transcript: Every tool call in order, with the session's totals.
    """
    out = Transcript()
    pending: dict[str, ToolCall] = {}
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            out.model = event.get("model")
            out.tools_available = [str(t) for t in event.get("tools") or []]
        elif kind in {"assistant", "user"}:
            for block in (event.get("message") or {}).get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    server, tool = split_name(str(block.get("name", "")))
                    call = ToolCall(tool, server, dict(block.get("input") or {}))
                    out.calls.append(call)
                    pending[str(block.get("id"))] = call
                elif block.get("type") == "tool_result":
                    made = pending.pop(str(block.get("tool_use_id")), None)
                    if made is not None:
                        _finish(made, block)
        elif kind == "result":
            usage = event.get("usage") or {}
            out.turns = event.get("num_turns")
            out.duration_ms = event.get("duration_ms")
            out.cost_usd = event.get("total_cost_usd")
            out.input_tokens = (
                int(usage.get("input_tokens") or 0)
                + int(usage.get("cache_creation_input_tokens") or 0)
                + int(usage.get("cache_read_input_tokens") or 0)
            )
            out.output_tokens = int(usage.get("output_tokens") or 0)
            out.is_error = event.get("is_error")
            out.final_text = event.get("result")
    return out
