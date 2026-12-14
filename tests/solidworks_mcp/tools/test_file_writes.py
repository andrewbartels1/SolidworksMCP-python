"""Whether an export or save wrote its file. Spec: tools/file-writes."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.tools.file_writes import (
    FileWatch,
    add_report,
    given_or_active_path,
    given_path,
    input_path,
    reply_path,
    reports_writes,
    writes_file,
)


def _age(path: Path, seconds: float = 3600) -> None:
    """Make ``path`` look written ``seconds`` ago."""
    stamp = path.stat().st_mtime - seconds
    os.utime(path, (stamp, stamp))


def test_a_new_file_was_written(tmp_path: Path) -> None:
    target = tmp_path / "part.step"
    watch = FileWatch.start(str(target))

    target.write_bytes(b"ISO-10303")

    assert watch.report() == {"written_this_run": True, "size_bytes": 9}


def test_an_old_file_rewritten_was_written(tmp_path: Path) -> None:
    target = tmp_path / "part.step"
    target.write_bytes(b"old")
    _age(target)
    watch = FileWatch.start(str(target))

    target.write_bytes(b"old")  # the same bytes, a new time

    assert watch.report()["written_this_run"] is True


def test_the_same_time_but_new_bytes_was_written(tmp_path: Path) -> None:
    target = tmp_path / "part.step"
    target.write_bytes(b"old")
    watch = FileWatch.start(str(target))
    stamp = target.stat().st_mtime

    target.write_bytes(b"new")
    os.utime(target, (stamp, stamp))  # a coarse-timestamp drive

    assert watch.report()["written_this_run"] is True


def test_an_untouched_file_was_not_written(tmp_path: Path) -> None:
    target = tmp_path / "part.step"
    target.write_bytes(b"stale")
    watch = FileWatch.start(str(target))

    assert watch.report() == {"written_this_run": False, "size_bytes": 5}


def test_no_file_was_not_written(tmp_path: Path) -> None:
    watch = FileWatch.start(str(tmp_path / "never.step"))

    assert watch.report() == {"written_this_run": False, "size_bytes": None}


def test_with_no_path_at_all_nothing_was_written() -> None:
    assert FileWatch.start(None).report() == {
        "written_this_run": False,
        "size_bytes": None,
    }


def test_an_unknown_path_is_judged_by_its_time(tmp_path: Path) -> None:
    fresh, stale = tmp_path / "fresh.sldprt", tmp_path / "stale.sldprt"
    stale.write_bytes(b"x")
    _age(stale)
    watch = FileWatch.start(None)

    fresh.write_bytes(b"x")

    assert watch.report(str(fresh))["written_this_run"] is True
    assert watch.report(str(stale))["written_this_run"] is False


def test_a_path_moved_by_the_tool_is_judged_by_its_time(tmp_path: Path) -> None:
    watch = FileWatch.start(str(tmp_path / "asked.sldprt"))
    written = tmp_path / "asked.SLDPRT.bak"
    written.write_bytes(b"x")

    assert watch.report(str(written))["written_this_run"] is True


@pytest.mark.parametrize(
    ("reply", "path"),
    [
        ({"file_path": "a"}, "a"),
        ({"data": {"file_path": "b"}}, "b"),
        ({"export": {"file_path": "c"}}, "c"),
        ({"data": None, "export": {}}, None),
        ({"data": "text"}, None),
    ],
)
def test_the_path_a_reply_names(reply: dict[str, Any], path: str | None) -> None:
    assert reply_path(reply) == path


def test_a_stale_file_is_warned_about(tmp_path: Path) -> None:
    target = tmp_path / "part.step"
    target.write_bytes(b"stale")
    watch = FileWatch.start(str(target))

    reply = add_report({"status": "success", "warning": "options skipped."}, watch)

    assert reply["written_this_run"] is False
    assert reply["warning"].startswith("options skipped. SolidWorks reported success")
    assert str(target) in reply["warning"]


def test_a_written_file_adds_no_warning(tmp_path: Path) -> None:
    target = tmp_path / "part.step"
    watch = FileWatch.start(str(target))
    target.write_bytes(b"new")

    reply = add_report({"status": "success", "file_path": str(target)}, watch)

    assert reply["written_this_run"] is True and "warning" not in reply


def test_an_error_reply_is_passed_through(tmp_path: Path) -> None:
    error = {"status": "error", "message": "no"}

    assert add_report(error, FileWatch.start(str(tmp_path / "x"))) is error


def test_a_warning_without_any_path_says_the_file() -> None:
    reply = add_report({"status": "success"}, FileWatch.start(None))

    assert "the file wasn't written" in reply["warning"]


@pytest.mark.parametrize(
    ("input_data", "path"),
    [
        ({"file_path": "a.step"}, "a.step"),
        (SimpleNamespace(file_path="b.step"), "b.step"),
        ({"file_path": ""}, None),
        (None, None),
    ],
)
def test_the_path_an_input_gives(input_data: Any, path: str | None) -> None:
    assert input_path(input_data) == path


@pytest.mark.asyncio
async def test_the_decorated_tool_reports_its_file(tmp_path: Path) -> None:
    target = tmp_path / "part.step"

    @writes_file(given_path)
    async def export(input_data: Any = None) -> dict[str, Any]:
        """Write the file."""
        Path(input_data["file_path"]).write_bytes(b"step")
        return {"status": "success"}

    reply = await export({"file_path": str(target)})

    assert reply["written_this_run"] is True
    assert export.__doc__ == "Write the file."


def _lister(documents: list[dict[str, Any]], success: bool = True) -> Any:
    async def list_open_documents() -> Any:
        return SimpleNamespace(is_success=success, data=documents)

    return SimpleNamespace(list_open_documents=list_open_documents)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("adapter", "input_data", "path"),
    [
        (_lister([]), {"file_path": "new.sldprt"}, "new.sldprt"),
        (
            _lister(
                [
                    {"path": "C:/b.sldprt", "is_active": False},
                    {"path": "C:/a.sldprt", "is_active": True},
                ]
            ),
            {},
            "C:/a.sldprt",
        ),
        (_lister([{"path": "", "is_active": True}]), {}, None),
        (_lister([], success=False), {}, None),
        (object(), {}, None),
    ],
)
async def test_a_save_in_place_watches_the_active_document(
    adapter: Any, input_data: dict[str, Any], path: str | None
) -> None:
    assert await given_or_active_path(adapter)(input_data) == path


def test_a_decorated_tool_is_found_inside_other_wrappers() -> None:
    @writes_file(given_path)
    async def export(input_data: Any = None) -> dict[str, Any]:
        return {"status": "success"}

    async def plain(input_data: Any = None) -> dict[str, Any]:
        return {"status": "success"}

    outer = SimpleNamespace(__wrapped__=export)

    assert reports_writes(outer) and not reports_writes(plain)
