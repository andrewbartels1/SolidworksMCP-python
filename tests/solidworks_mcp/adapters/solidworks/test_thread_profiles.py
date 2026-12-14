"""Adding a thread size to the server's own profiles, on fake COM (queue item 57, #288).

Spec: tools/threads. The fakes follow what the probe of 2026-12-14 measured
(design.md of the thread-size-profiles change): a profile is a file whose
configurations are its sizes; it is opened read-only, a configuration is added
and sized, and it is saved silently under a new name. Here a profile file's
text is its size names, one per line.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.solidworks import thread_profiles, threads
from solidworks_mcp.exceptions import InputRefused

METRIC = ["M1.2x0.25", "M6x1.0", "M8x1.25"]
INCH = ["#0-80", "0.2500-20"]
PREVIOUS = object()


def _ok(data: Any = True) -> AdapterResult[Any]:
    return AdapterResult(status=AdapterResultStatus.SUCCESS, data=data)


class _Profile:
    """An open profile: its sizes, as SolidWorks holds them in memory."""

    def __init__(self, path: Path, harness: _Harness) -> None:
        self.sizes = path.read_text().splitlines()
        self.harness = harness

    def Parameter(self, name: str) -> Any:
        return None if name in self.harness.missing else object()

    def SaveAs3(self, path: str, version: int, options: int) -> bool:
        assert (version, options) == (0, 1)
        if self.harness.writes:
            Path(path).write_text("\n".join(self.sizes))
        return self.harness.writes


class _Harness(threads.SolidWorksThreadsMixin):
    def __init__(self, folder: Path) -> None:
        self.currentModel: Any = PREVIOUS
        self.opens = True
        self.writes = True
        self.missing: set[str] = set()
        self.failing = ""
        self.closed: list[str] = []
        self.dimensions: list[tuple[str, float, list[str]]] = []
        self.swApp = SimpleNamespace(
            GetUserPreferenceStringValue=lambda pref: str(folder),
            GetConfigurationNames=lambda path: Path(path).read_text().splitlines(),
            OpenDoc6=self._open,
            CloseDoc=self.closed.append,
        )

    def _open(self, path: str, kind: int, options: int, *rest: Any) -> Any:
        assert (kind, options) == (1, 3)
        return _Profile(Path(path), self) if self.opens else None

    def _attempt(self, operation: Any, default: Any = None) -> Any:
        try:
            return operation()
        except Exception:
            return default

    def _handle_com_operation(self, name: str, operation: Any) -> AdapterResult[Any]:
        try:
            data = operation()
        except Exception as e:  # mirrors PyWin32Adapter._handle_com_operation
            return AdapterResult(
                status=AdapterResultStatus.ERROR,
                error=f"Error in {name}: {e}",
                refused=isinstance(e, InputRefused),
            )
        return _ok(data)

    async def create_configuration(self, name: str, activate: bool) -> Any:
        assert activate
        if self.failing == "configuration":
            return AdapterResult(status=AdapterResultStatus.ERROR, error="no room")
        self.currentModel.sizes.append(name)
        return _ok()

    async def set_dimension(self, name: str, value: float, configs: list[str]) -> Any:
        self.dimensions.append((name, value, configs))
        return _ok()


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """SolidWorks's four profiles; no flagging, no pywin32, an ISO library."""
    for name, sizes in [
        ("Metric Die", METRIC),
        ("Metric Tap", METRIC),
        ("Inch Die", INCH),
        ("Inch Tap", INCH),
    ]:
        (tmp_path / f"{name}.SLDLFP").write_text("\n".join(sizes))
    monkeypatch.setattr(sw_type_info, "flag_doc", lambda model, kind: None)
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(
        thread_profiles, "_byref_int", lambda: SimpleNamespace(value=1024)
    )
    library = SimpleNamespace(size_rows=lambda standard, table: [])
    monkeypatch.setattr(threads.hole_library, "find_library", lambda: library)
    return tmp_path


def _sizes(path: Path) -> list[str]:
    return path.read_text().splitlines()


@pytest.mark.asyncio
async def test_a_size_goes_into_new_copies_of_the_die_and_tap(folder: Path) -> None:
    harness = _Harness(folder)

    result = await harness.add_thread_size("metric", "M1x0.25")

    die, tap = result.data["profiles"]
    assert result.data["size"] == "M1x0.25"
    assert die["file"] == str(folder / "Metric Die (MCP).SLDLFP")
    assert tap["dimensions_mm"]["Profile_Land"] == 0.03125
    assert _sizes(folder / "Metric Tap (MCP).SLDLFP") == [*METRIC, "M1x0.25"]
    assert _sizes(folder / "Metric Die.SLDLFP") == METRIC
    assert not list(folder.glob("~*"))
    assert harness.currentModel is PREVIOUS
    assert ("Pitch@ThreadProfile", 0.25, ["M1x0.25"]) in harness.dimensions
    assert harness.closed[:2] == [
        str(folder / "Metric Die.SLDLFP"),
        str(folder / "~Metric Die (MCP).SLDLFP"),
    ]


@pytest.mark.asyncio
async def test_more_sizes_go_into_the_copies_and_twice_changes_nothing(
    folder: Path,
) -> None:
    harness = _Harness(folder)
    await harness.add_thread_size("inch", "0.073-64")

    more = await harness.add_thread_size("inch", "#0-64")
    again = await harness.add_thread_size("inch", "0.0600-64")

    assert [p["added"] for p in more.data["profiles"]] == [True, True]
    assert [p["added"] for p in again.data["profiles"]] == [False, False]
    assert _sizes(folder / "Inch Die (MCP).SLDLFP") == [
        *INCH,
        "0.0730-64",
        "0.0600-64",
    ]


@pytest.mark.asyncio
async def test_added_sizes_are_listed_and_chosen(folder: Path) -> None:
    harness = _Harness(folder)
    await harness.add_thread_size("metric", "M1x0.25")

    listed = await harness.list_thread_sizes("metric")
    by_name = harness._choose_size("metric", "internal", "m1x0.25")
    by_value = harness._choose_size("metric", "external", "M1x0.250")

    assert [e["size"] for e in listed.data["sizes"] if e.get("added")] == ["M1x0.25"]
    assert by_name[0] == "Metric Tap (MCP)"
    assert by_value[1].size == "M1x0.25"
    with pytest.raises(InputRefused):
        harness._choose_size("metric", "external", "M7x1.0")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("standard", "size", "writable", "words"),
    [
        ("din", "M1x0.25", True, "standard must be"),
        ("metric", "M1", True, "Give a metric size"),
        ("metric", "M1x0.5", True, "too coarse"),
        ("metric", "M6x1", True, "Metric Die profile already holds M6x1.0"),
        ("metric", "M1x0.25", False, "Can't write to"),
    ],
)
async def test_refusals_write_nothing(
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    standard: str,
    size: str,
    writable: bool,
    words: str,
) -> None:
    monkeypatch.setattr(thread_profiles.os, "access", lambda path, mode: writable)

    result = await _Harness(folder).add_thread_size(standard, size)

    assert result.refused
    assert words in (result.error or "")
    assert not list(folder.glob("*(MCP)*"))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"opens": False}, "didn't open Metric Die.SLDLFP (error 1024)"),
        ({"missing": {"Pitch@ThreadProfile"}}, "has no Pitch in its ThreadProfile"),
        ({"failing": "configuration"}, "Could not add M1x0.25 to Metric Die (MCP)"),
        ({"writes": False}, "wrote no ~Metric Die (MCP).SLDLFP"),
    ],
)
async def test_a_failure_leaves_no_copy_and_the_model_as_it_was(
    folder: Path, change: dict[str, Any], words: str
) -> None:
    harness = _Harness(folder)
    for name, value in change.items():
        setattr(harness, name, value)

    result = await harness.add_thread_size("metric", "M1x0.25")

    assert words in (result.error or "")
    assert not list(folder.glob("*(MCP)*"))
    assert harness.currentModel is PREVIOUS
    assert harness.closed[0] == str(folder / "Metric Die.SLDLFP")


def test_byrefs_are_variants_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    client = SimpleNamespace(VARIANT=lambda kind, value: ("VARIANT", kind, value))
    monkeypatch.setitem(
        sys.modules, "pythoncom", SimpleNamespace(VT_BYREF=0x4000, VT_I4=3)
    )
    monkeypatch.setitem(sys.modules, "win32com", SimpleNamespace(client=client))
    monkeypatch.setitem(sys.modules, "win32com.client", client)

    assert thread_profiles._byref_int() == ("VARIANT", 0x4003, 0)
