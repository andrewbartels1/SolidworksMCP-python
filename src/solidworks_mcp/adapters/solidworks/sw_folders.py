r"""Where the running SolidWorks keeps its files.

SolidWorks names its folders in Tools > Options > File Locations. An upgrade
copies those settings from the year before, so on a new release they can
still name the old, deleted folders (measured on SolidWorks 2027: 31 entries
named 2026 folders). Each reader here uses the setting's folders that exist,
then the folders that same SolidWorks install ships with, found from
SolidWorks itself, never from a fixed path:

* the install folder: ``ISldWorks.GetExecutablePath``;
* its language: ``ISldWorks.GetCurrentLanguage``;
* its data folder: ``%PROGRAMDATA%\SOLIDWORKS\SOLIDWORKS <year>``, the year
  from ``ISldWorks.RevisionNumber``.
"""

from __future__ import annotations

import os
from typing import Any

from .compat import release_year

#: The language whose files every install has.
_FALLBACK_LANGUAGE = "english"


def split_folders(text: Any) -> list[str]:
    """The folders in a ``;``-separated SolidWorks location preference.

    Args:
        text: The preference's value; anything not a string means none.

    Returns:
        list[str]: The folders, in order, blanks dropped.
    """
    if not isinstance(text, str):
        return []
    return [folder.strip() for folder in text.split(";") if folder.strip()]


def install_folder(adapter: Any) -> str:
    """The SolidWorks install folder (``...\\SOLIDWORKS``), or ``""``."""
    app = adapter.swApp
    path = str(adapter._attempt(lambda: app.GetExecutablePath(), default="") or "")
    return os.path.dirname(path) if path.lower().endswith(".exe") else path


def languages(adapter: Any) -> list[str]:
    """SolidWorks' interface language, then English: the ``lang`` folders to use."""
    app = adapter.swApp
    current = str(adapter._attempt(lambda: app.GetCurrentLanguage(), "") or "")
    return list(dict.fromkeys(n for n in (current, _FALLBACK_LANGUAGE) if n))


def data_folder(adapter: Any) -> str:
    r"""``%PROGRAMDATA%\SOLIDWORKS\SOLIDWORKS <year>`` for the running release, or ``""``."""
    revision = adapter._attempt(
        lambda: adapter._get_attr_or_call(adapter.swApp, "RevisionNumber")
    )
    year = release_year(str(revision or ""))
    root = os.environ.get("PROGRAMDATA", "")
    if year is None or not root:
        return ""
    return os.path.join(root, "SOLIDWORKS", f"SOLIDWORKS {year}")


def configured(adapter: Any, preference: int) -> list[str]:
    """The folders a File Locations setting names, existing or not."""
    app = adapter.swApp
    return split_folders(
        adapter._attempt(lambda: app.GetUserPreferenceStringValue(preference), "")
    )


def search_folders(adapter: Any, preference: int, defaults: list[str]) -> list[str]:
    """The folders to search: the setting's that exist, then ``defaults`` that do.

    Args:
        adapter: The connected adapter (``swApp``, ``_attempt``).
        preference: The ``swUserPreferenceStringValue_e`` File Locations entry.
        defaults: Where this install keeps these files, best first.

    Returns:
        Existing folders, each once (case and separators ignored), in order.
    """
    found: dict[str, str] = {}
    for folder in [*configured(adapter, preference), *defaults]:
        if folder and os.path.isdir(folder):
            found.setdefault(os.path.normcase(os.path.normpath(folder)), folder)
    return list(found.values())


def data_defaults(adapter: Any, *parts: str) -> list[str]:
    """``parts`` under the data folder; ``"{lang}"`` repeats per language."""
    return _under(data_folder(adapter), adapter, parts)


def install_defaults(adapter: Any, *parts: str) -> list[str]:
    """``parts`` under the install folder; ``"{lang}"`` repeats per language."""
    return _under(install_folder(adapter), adapter, parts)


def _under(root: str, adapter: Any, parts: tuple[str, ...]) -> list[str]:
    """``root``/``parts``, once per language when a part is ``"{lang}"``."""
    if not root:
        return []
    names = languages(adapter) if "{lang}" in parts else [""]
    return [
        os.path.join(root, *(name if part == "{lang}" else part for part in parts))
        for name in names
    ]
