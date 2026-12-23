"""The answer key is the sample, measured (spec: agents/skill-evaluation)."""

from __future__ import annotations

import json
from pathlib import Path, PureWindowsPath

import pytest

from solidworks_mcp.evals import answer_key
from tests.solidworks_mcp.evals.fakes import mass_properties
from tests.solidworks_mcp.selftest.caller_stub import CallerStub

KEY = Path(__file__).parents[2] / "live" / "data" / "ujoint" / "answer_key.json"


def _verify(args):
    return {"measured": {"document_type": "part", "solid_body_count": 1}}


def test_the_sample_folder_follows_the_year() -> None:
    folder = PureWindowsPath(answer_key.sample_folder(2027))
    assert folder.parts[-4:] == (
        "SOLIDWORKS 2027",
        "samples",
        "learn",
        "U-Joint",
    )


@pytest.mark.asyncio
async def test_every_sample_file_is_measured(tmp_path: Path) -> None:
    for name in answer_key.SAMPLE_FILES:
        (tmp_path / name).write_bytes(b"")
    call = CallerStub(
        {
            "verify_model": _verify,
            "get_mass_properties": {"mass_properties": mass_properties()},
        }
    )

    key = await answer_key.build_key(call, tmp_path, "35.0.0")

    assert key["measured_on"] == "35.0.0"
    assert list(key["entries"])[-2:] == ["crank sub", "ujoint"]
    assert len(key["entries"]) == 10


@pytest.mark.asyncio
async def test_an_incomplete_sample_measures_nothing(tmp_path: Path) -> None:
    call = CallerStub()

    with pytest.raises(FileNotFoundError, match="incomplete"):
        await answer_key.build_key(call, tmp_path, None)
    assert call.log == []


def test_the_checked_in_key_covers_every_task_output(tmp_path: Path) -> None:
    entries = answer_key.load_key(KEY)

    assert set(entries) == {Path(n).stem.lower() for n in answer_key.SAMPLE_FILES}
    assert entries["pin"]["kind"] == "part"
    assert entries["ujoint"] == {
        "kind": "assembly",
        "component_count": 8,
        "mate_count": 16,
    }


def test_a_key_file_is_loaded(tmp_path: Path) -> None:
    path = tmp_path / "key.json"
    path.write_text(
        json.dumps({"measured_on": "x", "entries": {"a": {}}}), encoding="utf-8"
    )

    assert answer_key.load_key(path) == {"a": {}}
