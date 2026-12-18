"""The process figures of one trial, counted from its transcript.

They are reported beside the grade and never change it (spec: "The process
is reported beside the result").
"""

from __future__ import annotations

from typing import Any

from .transcript import Transcript

#: The server's name in the trial's MCP config (:mod:`.runner`).
SERVER = "solidworks"


def process_figures(transcript: Transcript, server: str = SERVER) -> dict[str, Any]:
    """Count what the agent did.

    A repeated error is a call that failed the way an earlier call to the
    same tool already had (the same ``error_type``, or the same message when
    there is none): the agent met the error and did the same thing again.

    Args:
        transcript: The trial's transcript.
        server: The SolidWorks server's name in that session.

    Returns:
        dict[str, Any]: ``solidworks_calls``, ``errors``, ``repeated_errors``,
        ``verify_model_calls``, ``unknown_tool_calls``, ``other_calls``,
        ``turns``, ``duration_s``, ``input_tokens``, ``output_tokens`` and
        ``cost_usd``.
    """
    ours = [c for c in transcript.calls if c.server == server]
    known = {
        name.rsplit("__", 1)[-1]
        for name in transcript.tools_available
        if name.startswith(f"mcp__{server}__")
    }
    seen: set[tuple[str, str | None]] = set()
    repeated = 0
    for call in ours:
        if call.status != "error":
            continue
        signature = (call.tool, call.error_type or call.message)
        if signature in seen:
            repeated += 1
        seen.add(signature)
    return {
        "solidworks_calls": len(ours),
        "errors": sum(1 for c in ours if c.status == "error"),
        "repeated_errors": repeated,
        "verify_model_calls": sum(1 for c in ours if c.tool == "verify_model"),
        "unknown_tool_calls": (
            sum(1 for c in ours if c.tool not in known) if known else None
        ),
        "other_calls": len(transcript.calls) - len(ours),
        "turns": transcript.turns,
        "duration_s": (
            None if transcript.duration_ms is None else transcript.duration_ms / 1000
        ),
        "input_tokens": transcript.input_tokens,
        "output_tokens": transcript.output_tokens,
        "cost_usd": transcript.cost_usd,
    }
