"""A trial is graded on what it saved, with its process beside (spec: agents/skill-evaluation)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from solidworks_mcp.evals import grade, runner
from tests.solidworks_mcp.evals.fakes import (
    ASSEMBLY_KEY,
    BLOCK_KEY,
    mass_properties,
    session,
)
from tests.solidworks_mcp.selftest.caller_stub import CallerStub

KEY = {"block": BLOCK_KEY, "pin": BLOCK_KEY, "sub": ASSEMBLY_KEY}


def _trial(tmp_path: Path, outputs: dict[str, str], transcript: bool = True) -> Path:
    folder = tmp_path / "part-block" / "baseline" / "3"
    (folder / runner.WORK).mkdir(parents=True)
    record = {
        "task": "part-block",
        "arm": {"name": "baseline", "model": "opus", "effort": "medium"},
        "outputs": outputs,
        "timed_out": False,
    }
    (folder / runner.RECORD).write_text(json.dumps(record), encoding="utf-8")
    if transcript:
        (folder / runner.TRANSCRIPT).write_text("\n".join(session()), encoding="utf-8")
    return folder


def _caller() -> CallerStub:
    return CallerStub(
        {
            "verify_model": {
                "measured": {"document_type": "part", "solid_body_count": 1}
            },
            "get_mass_properties": {"mass_properties": mass_properties()},
        }
    )


@pytest.mark.asyncio
async def test_a_trial_that_saved_one_of_two_parts_half_passes(tmp_path: Path) -> None:
    folder = _trial(tmp_path, {"block.SLDPRT": "block", "pin.SLDPRT": "pin"})
    (folder / runner.WORK / "block.SLDPRT").write_bytes(b"")

    result = await grade.grade_trial(_caller(), folder, KEY)

    assert (result["passed"], result["part_score"]) == (False, 0.5)
    assert (result["trial"], result["model"], result["motion"]) == (
        "3",
        "claude-opus-5-5",
        None,
    )
    assert result["files"][1]["reason"] == "not saved"
    assert result["process"]["repeated_errors"] == 1
    assert json.loads((folder / "grade.json").read_text(encoding="utf-8")) == result


@pytest.mark.asyncio
async def test_an_assembly_trial_with_no_transcript(tmp_path: Path) -> None:
    folder = _trial(tmp_path, {"sub.SLDASM": "sub"}, transcript=False)

    result = await grade.grade_trial(_caller(), folder, KEY)

    assert result["motion"] == "not graded"
    assert result["model"] == "opus"
    assert result["process"]["solidworks_calls"] == 0
