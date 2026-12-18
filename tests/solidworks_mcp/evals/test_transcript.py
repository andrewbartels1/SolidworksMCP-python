"""A stream-json transcript is read into calls and totals (spec: agents/skill-evaluation)."""

from __future__ import annotations

from solidworks_mcp.evals.transcript import ToolCall, read_transcript, split_name
from tests.solidworks_mcp.evals.fakes import session


def test_names_split_into_server_and_tool() -> None:
    assert split_name("mcp__solidworks__create_part") == ("solidworks", "create_part")
    assert split_name("mcp__oops") == (None, "mcp__oops")
    assert split_name("Bash") == (None, "Bash")


def test_a_session_is_read_in_order() -> None:
    transcript = read_transcript(session())

    assert transcript.model == "claude-opus-5-5"
    assert transcript.tools_available[-1] == "Bash"
    assert [c.tool for c in transcript.calls] == [
        "create_sketch",
        "create_sketch",
        "verify_model",
        "made_up_tool",
        "Bash",
        "verify_model",
    ]


def test_each_call_carries_its_outcome() -> None:
    calls = read_transcript(session()).calls

    assert calls[0] == ToolCall(
        "create_sketch",
        "solidworks",
        {"plane": "Plane9"},
        "error",
        "not_found",
        "No plane Plane9",
    )
    assert (calls[2].status, calls[2].error_type) == ("success", None)
    assert (calls[3].status, calls[3].message) == ("error", "Error: no such tool")
    assert (calls[4].server, calls[4].status, calls[4].message) == (
        None,
        "success",
        "a.txt",
    )
    assert calls[5].status is None


def test_the_totals_come_from_the_result_event() -> None:
    transcript = read_transcript(session())

    assert (transcript.turns, transcript.duration_ms, transcript.cost_usd) == (
        7,
        12500,
        0.42,
    )
    assert (transcript.input_tokens, transcript.output_tokens) == (60, 40)
    assert (transcript.is_error, transcript.final_text) == (False, "Done.")


def test_an_empty_result_has_no_message() -> None:
    from tests.solidworks_mcp.evals.fakes import tool_result, tool_use

    lines = [tool_use("1", "Bash"), tool_result("1", {"odd": "content"})]

    call = read_transcript(lines).calls[0]

    assert (call.status, call.message) == ("success", None)


def test_an_empty_transcript_has_no_totals() -> None:
    transcript = read_transcript([])

    assert transcript.calls == [] and transcript.turns is None
