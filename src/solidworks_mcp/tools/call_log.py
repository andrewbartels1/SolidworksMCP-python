"""Who hears each tool's reply: listeners the tool boundary calls.

``tool_boundary`` calls :func:`notify` once per tool call, with the tool's
name and its final reply (an error payload included). Nothing in the server
listens; the live tests do, to record the releases each tool was checked on
(:mod:`.live_checks`). Spec: tools/live-checked-versions.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

Listener = Callable[[str, dict[str, Any]], None]

#: Called with each tool's name and reply, in the order added.
listeners: list[Listener] = []


def notify(name: str, reply: dict[str, Any]) -> None:
    """Tell every listener a tool answered.

    Args:
        name: The tool's name.
        reply: What it returned.
    """
    for listener in list(listeners):
        listener(name, reply)


@contextmanager
def listening() -> Iterator[list[tuple[str, str]]]:
    """Collect ``(tool, status)`` for every call made inside the block.

    Yields:
        list[tuple[str, str]]: The calls so far, in order.
    """
    calls: list[tuple[str, str]] = []

    def collect(name: str, reply: dict[str, Any]) -> None:
        calls.append((name, str(reply.get("status"))))

    listeners.append(collect)
    try:
        yield calls
    finally:
        listeners.remove(collect)
