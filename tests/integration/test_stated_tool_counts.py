"""The tool counts the README and docs state match what the server registers."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from solidworks_mcp.tools.support_levels import SUPPORT_LEVELS, SupportLevel

_ROOT = Path(__file__).resolve().parents[2]
_ALL = len(SUPPORT_LEVELS)
_CURRENT = sum(s.level is not SupportLevel.DEPRECATED for s in SUPPORT_LEVELS.values())

#: File, the words around the count, and the count they state.
_STATED = [
    ("README.md", r"automation with (\d+) tools", _ALL),
    ("README.md", r"!\[(\d+) MCP tools by support level", _CURRENT),
    ("README.md", r"exposed as (\d+) MCP tools", _ALL),
    ("README.md", r"Discovered (\d+) tools", _ALL),
    ("README.es-ES.md", r"con (\d+) herramientas", _ALL),
    ("docs/index.md", r"the server's (\d+) tools", _ALL),
    ("docs/index.md", r"- (\d+) tools across", _ALL),
    ("docs/index.md", r"Explore all (\d+) tools", _ALL),
    ("docs/user-guide/tool-catalog/index.md", r"All (\d+) Tools", _ALL),
    ("docs/user-guide/tools-overview.md", r"provides (\d+) specialized tools", _ALL),
    ("mkdocs.yml", r"automation with (\d+) tools", _ALL),
    ("docs/user-guide/tool-catalog/index.md", r"\*\*(\d+) MCP tools\*\*", _ALL),
    ("docs/getting-started/installation.md", r"Listing (\d+) tools", _ALL),
    ("docs/getting-started/vscode-mcp-setup.md", r"Discovered (\d+) tools", _ALL),
]


@pytest.mark.parametrize(("file", "words", "count"), _STATED)
def test_a_stated_count_is_the_real_one(file: str, words: str, count: int) -> None:
    text = (_ROOT / file).read_text(encoding="utf-8")

    assert [int(n) for n in re.findall(words, text)] == [count]
