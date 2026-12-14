"""Tests for ``adapters/solidworks/sw_folders.py``: where SolidWorks keeps its files."""

from __future__ import annotations

import os
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import sw_folders

_PREF = 7


class _App:
    """The ``ISldWorks`` reads the module makes."""

    def __init__(
        self,
        setting: Any = "",
        exe: str = "",
        language: str = "english",
        revision: str = "35.0.0",
    ) -> None:
        self.setting, self.exe = setting, exe
        self.language, self.revision = language, revision

    def GetUserPreferenceStringValue(self, _key):  # noqa: N802
        return self.setting

    def GetExecutablePath(self):  # noqa: N802
        return self.exe

    def GetCurrentLanguage(self):  # noqa: N802
        return self.language

    @property
    def RevisionNumber(self):  # noqa: N802
        return self.revision


class _Adapter:
    def __init__(self, app: _App) -> None:
        self.swApp = app

    def _attempt(self, operation, default=None):
        try:
            return operation()
        except Exception:
            return default

    def _get_attr_or_call(self, obj, name):
        attr = getattr(obj, name, None)
        return attr() if callable(attr) else attr


def test_split_folders() -> None:
    assert sw_folders.split_folders("C:/a; ;C:/b;") == ["C:/a", "C:/b"]
    assert sw_folders.split_folders(None) == []


@pytest.mark.parametrize(
    ("exe", "expected"),
    [
        (r"C:\SW\SOLIDWORKS", r"C:\SW\SOLIDWORKS"),  # SW 2027 gives the folder
        (r"C:\SW\SOLIDWORKS\SLDWORKS.exe", os.path.dirname(r"C:\SW\SOLIDWORKS\x")),
        ("", ""),
    ],
)
def test_install_folder(exe: str, expected: str) -> None:
    assert sw_folders.install_folder(_Adapter(_App(exe=exe))) == expected


@pytest.mark.parametrize(
    ("language", "expected"),
    [("german", ["german", "english"]), ("english", ["english"]), (None, ["english"])],
)
def test_languages_put_english_after_solidworks_own(language, expected) -> None:
    assert sw_folders.languages(_Adapter(_App(language=language))) == expected


def test_data_folder_is_programdata_for_the_running_year(monkeypatch) -> None:
    monkeypatch.setenv("PROGRAMDATA", r"D:\Data")
    assert sw_folders.data_folder(_Adapter(_App(revision="35.0.0"))) == os.path.join(
        r"D:\Data", "SOLIDWORKS", "SOLIDWORKS 2027"
    )
    assert sw_folders.data_folder(_Adapter(_App(revision=""))) == ""
    monkeypatch.delenv("PROGRAMDATA")
    assert sw_folders.data_folder(_Adapter(_App())) == ""


def test_defaults_repeat_per_language(monkeypatch) -> None:
    monkeypatch.setenv("PROGRAMDATA", r"D:\Data")
    adapter = _Adapter(_App(exe=r"C:\SW", language="german"))
    root = os.path.join(r"D:\Data", "SOLIDWORKS", "SOLIDWORKS 2027")
    assert sw_folders.data_defaults(adapter, "lang", "{lang}", "sheetformat") == [
        os.path.join(root, "lang", "german", "sheetformat"),
        os.path.join(root, "lang", "english", "sheetformat"),
    ]
    assert sw_folders.data_defaults(adapter, "Thread Profiles") == [
        os.path.join(root, "Thread Profiles")
    ]
    assert sw_folders.install_defaults(adapter, "lang", "{lang}")[1] == os.path.join(
        r"C:\SW", "lang", "english"
    )
    assert sw_folders.install_defaults(_Adapter(_App()), "lang") == []


def test_search_folders_skip_stale_and_repeated_folders(tmp_path) -> None:
    """The setting's folders that exist, then the defaults that exist, once each."""
    mine, own = tmp_path / "mine", tmp_path / "own"
    mine.mkdir()
    own.mkdir()
    stale = tmp_path / "SOLIDWORKS 2026"
    adapter = _Adapter(_App(setting=f"{stale};{mine}"))
    found = sw_folders.search_folders(
        adapter, _PREF, [str(own), str(mine).upper(), "", str(tmp_path / "gone")]
    )
    assert found == [str(mine), str(own)]
    assert sw_folders.configured(adapter, _PREF) == [str(stale), str(mine)]
