"""The record of releases each tool was checked live on (queue item 66).

Spec: tools/live-checked-versions.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from solidworks_mcp.tools import live_checks as lc


@pytest.mark.parametrize(
    ("revision", "label"),
    [
        ("34.4.0", "2026 SP4.0"),
        ("33.2.1.0021", "2025 SP2.1"),
        (" 32.0.0", "2024 SP0.0"),
        ("", None),
        (None, None),
        ("unknown", None),
    ],
)
def test_a_revision_as_a_release(revision: str | None, label: str | None) -> None:
    assert lc.release(revision) == label


def test_merge_adds_once_newest_first() -> None:
    record = {"create_part": ["2025 SP2.0"]}

    merged = lc.merge(record, ["create_part", "add_fillet"], "2026 SP4.0")
    again = lc.merge(merged, ["create_part"], "2026 SP4.0")
    odd = lc.merge(again, ["create_part"], "custom build")
    older = lc.merge(odd, ["create_part"], "2026 SP1.0")

    assert record == {"create_part": ["2025 SP2.0"]}  # not changed in place
    assert again == {
        "create_part": ["2026 SP4.0", "2025 SP2.0"],
        "add_fillet": ["2026 SP4.0"],
    }
    assert older["create_part"] == [
        "2026 SP4.0",
        "2026 SP1.0",
        "2025 SP2.0",
        "custom build",
    ]


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "record.json"

    lc.save({"b_tool": ["2026 SP4.0"], "a_tool": ["2025 SP2.0"]}, path)

    assert list(json.loads(path.read_text(encoding="utf-8"))["tools"]) == [
        "a_tool",
        "b_tool",
    ]
    assert lc.load(path) == {"a_tool": ["2025 SP2.0"], "b_tool": ["2026 SP4.0"]}
    assert lc.load(tmp_path / "none.json") == {}


def test_missing_names_each_unchecked_tool_once() -> None:
    record = {"create_part": ["2026 SP4.0"], "add_fillet": ["2025 SP2.0"]}

    assert lc.missing(
        ["create_part", "add_fillet", "add_fillet", "export_step"],
        "2026 SP4.0",
        record,
    ) == ["add_fillet", "export_step"]


def test_the_committed_record_is_sorted_and_parses() -> None:
    record = lc.load()

    # Live runs add releases; the selftest's first record stays.
    assert "2026 SP4.0" in record["create_part"]
    assert list(record) == sorted(record)
    text = lc.RECORD_PATH.read_text(encoding="utf-8")
    copy = Path(__file__).parent / "_unused.json"
    assert text.endswith("\n") and not copy.exists()


def test_a_passing_tests_successful_tools_are_recorded(tmp_path: Path) -> None:
    path = tmp_path / "record.json"
    calls = [
        ("create_part", "success"),
        ("add_fillet", "error"),
        ("create_part", "success"),
    ]

    recorded = lc.record_calls(calls, "34.4.0", path)

    assert recorded == ["create_part"]
    assert lc.load(path) == {"create_part": ["2026 SP4.0"]}


@pytest.mark.parametrize(
    ("calls", "revision"),
    [
        ([("create_part", "success")], None),
        ([("add_fillet", "error")], "34.4.0"),
        ([], "34.4.0"),
    ],
)
def test_nothing_is_recorded_without_a_release_or_a_success(
    tmp_path: Path, calls: list[tuple[str, str]], revision: str | None
) -> None:
    path = tmp_path / "record.json"

    assert lc.record_calls(calls, revision, path) == []
    assert not path.exists()
