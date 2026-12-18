"""The process figures are counted from the transcript (spec: agents/skill-evaluation)."""

from __future__ import annotations

from solidworks_mcp.evals.metrics import process_figures
from solidworks_mcp.evals.transcript import Transcript, read_transcript
from tests.solidworks_mcp.evals.fakes import session


def test_a_session_is_counted() -> None:
    assert process_figures(read_transcript(session())) == {
        "solidworks_calls": 5,
        "errors": 3,
        "repeated_errors": 1,
        "verify_model_calls": 2,
        "unknown_tool_calls": 1,
        "other_calls": 1,
        "turns": 7,
        "duration_s": 12.5,
        "input_tokens": 60,
        "output_tokens": 40,
        "cost_usd": 0.42,
    }


def test_an_empty_session_has_no_unknown_count_or_time() -> None:
    figures = process_figures(Transcript())

    assert figures["unknown_tool_calls"] is None
    assert figures["duration_s"] is None
    assert figures["solidworks_calls"] == 0
