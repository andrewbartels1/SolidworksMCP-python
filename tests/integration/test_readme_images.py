"""Every picture in the README can be shown by GitHub.

GitHub's raw file server drops requests when a page asks for many files at
once ("503 Backend.max_conn reached"), which left README demo cells blank at
random. The README therefore links its pictures on the docs site; GitHub
fetches those through its own image proxy, which shows nothing above 5 MB.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = "https://andrewbartels1.com/SolidworksMCP-python/"
#: The proxy's limit.
PROXY_LIMIT = 5 * 1024 * 1024
#: What every picture on the page may weigh together.
PAGE_LIMIT = 25 * 1024 * 1024
#: Badges, drawn by the service that owns the number.
BADGES = ("https://img.shields.io/", "https://codecov.io/")


def _pictures() -> list[str]:
    """Every picture's address in the README, badges left out."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    found = re.findall(r'<img [^>]*?src="([^"]+)"|!\[[^\]]*\]\(([^)\s]+)\)', readme)
    return [url for pair in found for url in pair if url and not url.startswith(BADGES)]


def test_pictures_come_from_the_docs_site() -> None:
    assert _pictures()
    assert [url for url in _pictures() if not url.startswith(SITE)] == []


def test_pictures_are_in_docs_and_small_enough_to_show() -> None:
    sizes = {
        url: (ROOT / "docs" / url.removeprefix(SITE)).stat().st_size
        for url in _pictures()
    }

    assert {url: size for url, size in sizes.items() if size > PROXY_LIMIT} == {}
    assert sum(sizes.values()) <= PAGE_LIMIT
