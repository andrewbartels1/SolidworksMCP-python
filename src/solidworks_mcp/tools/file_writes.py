"""Whether an export or save wrote its file during the call (spec: tools/file-writes).

An adapter checks that a file exists after a write, which a file left by an
earlier run also passes. :class:`FileWatch` snapshots the target before the
call and again after, so a reply can say ``written_this_run`` honestly;
:func:`writes_file` adds that report to a tool's reply.
"""

from __future__ import annotations

import functools
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from .file_facts import file_fact_snapshot

#: File-system timestamps can round down: allowed when only the time is known.
_TIMESTAMP_SLACK_S = 1.0

#: What a snapshot compares: any change means the file was written.
_COMPARED = ("modified_time", "size_bytes", "sha256")


def _same_path(first: str, second: str) -> bool:
    """Whether two paths name one file, ignoring case and slash direction."""
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(
        os.path.abspath(second)
    )


@dataclass(frozen=True)
class FileWatch:
    """A file's state before a write, to tell afterwards whether the write happened.

    Attributes:
        path: The path the call is expected to write, or None when unknown.
        before: Its snapshot before the call; None when there was no file.
        started: When the watch began (``time.time()``).
    """

    path: str | None
    before: dict[str, Any] | None
    started: float

    @classmethod
    def start(cls, path: str | None) -> FileWatch:
        """Snapshot ``path`` before the call.

        Args:
            path: The path the call should write, or None when unknown.

        Returns:
            FileWatch: The watch.
        """
        return cls(path, file_fact_snapshot(path) if path else None, time.time())

    def report(self, final_path: str | None = None) -> dict[str, Any]:
        """Whether the file was written since :meth:`start`, and its size.

        Args:
            final_path: The path the call says it wrote; the watched path when
                None.

        Returns:
            dict[str, Any]: ``written_this_run`` and ``size_bytes`` (None when
            there is no file).
        """
        path = final_path or self.path
        after = file_fact_snapshot(path) if path else None
        if after is None:
            return {"written_this_run": False, "size_bytes": None}
        if self.path and _same_path(path or "", self.path):
            written = self.before is None or any(
                self.before[key] != after[key] for key in _COMPARED
            )
        else:
            written = after["modified_time"] >= self.started - _TIMESTAMP_SLACK_S
        return {"written_this_run": written, "size_bytes": after["size_bytes"]}


def reply_path(reply: dict[str, Any]) -> str | None:
    """The path a tool's reply says it wrote, if it names one.

    Args:
        reply: The tool's success reply.

    Returns:
        str | None: ``file_path``, else ``data.file_path``, else
        ``export.file_path``.
    """
    for holder in (reply, reply.get("data"), reply.get("export")):
        if isinstance(holder, dict) and holder.get("file_path"):
            return str(holder["file_path"])
    return None


def add_report(reply: dict[str, Any], watch: FileWatch) -> dict[str, Any]:
    """``reply`` with the watch's report, and a warning when nothing was written.

    Args:
        reply: The tool's reply; an error reply is returned unchanged.
        watch: The watch started before the call.

    Returns:
        dict[str, Any]: The reply with ``written_this_run`` and ``size_bytes``.
    """
    if reply.get("status") != "success":
        return reply
    path = reply_path(reply) or watch.path
    report = watch.report(path)
    merged = {**reply, **report}
    if not report["written_this_run"]:
        note = (
            f"SolidWorks reported success, but {path or 'the file'} wasn't written "
            "during this call: the file there (if any) is from before."
        )
        own = reply.get("warning")
        merged["warning"] = f"{own} {note}" if own else note
    return merged


def writes_file(
    target: Callable[[Any], Awaitable[str | None]],
) -> Callable[
    [Callable[..., Awaitable[dict[str, Any]]]], Callable[..., Awaitable[dict[str, Any]]]
]:
    """Decorate a tool so its reply says whether it wrote its file.

    Place it under ``@mcp.tool()``: the tool boundary has validated the input
    by the time ``target`` sees it.

    Args:
        target: Given the tool's input, the path the tool will write, or None
            when that can't be known before the call.

    Returns:
        The decorator.
    """

    def decorate(
        fn: Callable[..., Awaitable[dict[str, Any]]],
    ) -> Callable[..., Awaitable[dict[str, Any]]]:
        @functools.wraps(fn)
        async def wrapper(input_data: Any = None) -> dict[str, Any]:
            watch = FileWatch.start(await target(input_data))
            return add_report(await fn(input_data), watch)

        wrapper.__writes_file__ = True  # type: ignore[attr-defined]
        return wrapper

    return decorate


def reports_writes(fn: Any) -> bool:
    """True when a tool, inside any other wrappers, is decorated by :func:`writes_file`."""
    while fn is not None:
        if getattr(fn, "__writes_file__", False):
            return True
        fn = getattr(fn, "__wrapped__", None)
    return False


def input_path(input_data: Any) -> str | None:
    """The ``file_path`` of a tool input, a model or a dictionary.

    Args:
        input_data: The tool's input, or None.

    Returns:
        str | None: The path, or None when none was given.
    """
    value = (
        input_data.get("file_path")
        if isinstance(input_data, dict)
        else getattr(input_data, "file_path", None)
    )
    return str(value) if value else None


async def given_path(input_data: Any) -> str | None:
    """The target of a tool that writes the ``file_path`` it is given.

    Args:
        input_data: The tool's input.

    Returns:
        str | None: Its ``file_path``.
    """
    return input_path(input_data)


def given_or_active_path(adapter: Any) -> Callable[[Any], Awaitable[str | None]]:
    """The target of a save: the given ``file_path``, else the active document's path.

    Args:
        adapter: Asked for the open documents when no path is given; an
            adapter that can't list them gives no target.

    Returns:
        The target function for :func:`writes_file`.
    """

    async def target(input_data: Any) -> str | None:
        given = input_path(input_data)
        lister = getattr(adapter, "list_open_documents", None)
        if given or lister is None:
            return given
        listed = await lister()
        documents = listed.data if listed.is_success and listed.data else []
        return next(
            (str(d["path"]) for d in documents if d.get("is_active") and d.get("path")),
            None,
        )

    return target
