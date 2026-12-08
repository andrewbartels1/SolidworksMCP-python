"""The SolidWorks releases each tool was checked live on.

The record is ``live_checks.json`` beside this module: ``{"tools": {name:
[release, ...]}}``, releases written ``2026 SP4.0`` and listed newest first.
Passing live tests add to it (``tests/live/conftest.py``); the progress page
and the ``selftest`` summary read it. Spec: tools/live-checked-versions.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

#: The committed record, shipped with the package.
RECORD_PATH = Path(__file__).with_name("live_checks.json")
#: SolidWorks' major revision number is the year less this.
_YEAR_OFFSET = 1992
_REVISION = re.compile(r"^\s*(\d+)\.(\d+)\.(\d+)")
_RELEASE = re.compile(r"^(\d{4}) SP(\d+)\.(\d+)$")

Record = dict[str, list[str]]


def release(revision: str | None) -> str | None:
    """A ``RevisionNumber`` as a release, or None when it can't be read.

    Example:
        >>> release("34.4.0"), release("33.2.1.0021"), release(None)
        ('2026 SP4.0', '2025 SP2.1', None)
    """
    match = _REVISION.match(revision or "")
    if not match:
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return f"{major + _YEAR_OFFSET} SP{minor}.{patch}"


def _newest_first(label: str) -> tuple[int, ...]:
    """Sort key: newest release first, anything unparsed last."""
    match = _RELEASE.match(label)
    if not match:
        return (1, 0, 0, 0)
    return (0, *(-int(part) for part in match.groups()))


def load(path: Path = RECORD_PATH) -> Record:
    """The record: each tool's releases. A missing file is an empty record."""
    if not path.is_file():
        return {}
    tools = json.loads(path.read_text(encoding="utf-8")).get("tools", {})
    return {str(name): [str(r) for r in releases] for name, releases in tools.items()}


def merge(record: Mapping[str, list[str]], tools: Iterable[str], label: str) -> Record:
    """The record with ``label`` added to each tool, once, newest first."""
    merged = {name: list(releases) for name, releases in record.items()}
    for name in tools:
        releases = merged.setdefault(name, [])
        if label not in releases:
            releases.append(label)
            releases.sort(key=_newest_first)
    return merged


def save(record: Mapping[str, list[str]], path: Path = RECORD_PATH) -> None:
    """Write the record, tools sorted, so diffs stay small."""
    ordered = {name: list(record[name]) for name in sorted(record)}
    text = json.dumps({"tools": ordered}, indent=1, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8")


def missing(
    tools: Iterable[str], label: str, record: Mapping[str, list[str]]
) -> list[str]:
    """The tools not checked live on ``label``, each once, in call order."""
    return [name for name in dict.fromkeys(tools) if label not in record.get(name, [])]


def record_calls(
    calls: Iterable[tuple[str, str]], revision: str | None, path: Path = RECORD_PATH
) -> list[str]:
    """Add a passing live test's successful tools to the record.

    Args:
        calls: ``(tool, status)`` per call, as ``call_log.listening`` gives.
        revision: SolidWorks' ``RevisionNumber`` the test ran on.
        path: The record.

    Returns:
        list[str]: The tools recorded; none when the release is unknown or
        no call succeeded.
    """
    label = release(revision)
    tools = list(dict.fromkeys(name for name, status in calls if status == "success"))
    if label is None or not tools:
        return []
    save(merge(load(path), tools, label), path)
    return tools
