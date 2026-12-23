"""Act on the document you meant: the ``expect_document`` input (spec: tools/document-target).

A tool that changes a document takes an optional ``expect_document``. The
tool boundary reads it before the tool runs and refuses the call, with nothing
changed, unless SolidWorks' active document and the server's working document
(``list_open_documents``' ``is_active`` and ``is_working``) both match it.
Everything here is pure; the boundary does the one adapter call.
"""

from __future__ import annotations

import ntpath
from collections.abc import Mapping, MutableMapping, Sequence
from typing import Any

from pydantic import BaseModel, Field

#: The input field's name, in a model or a free-dictionary input.
FIELD = "expect_document"

#: Tools that open, create or switch documents, work from a path, take no
#: input or change no document (``add_thread_size`` writes a thread profile
#: file): they don't take ``expect_document``.
NOT_CHECKED: frozenset[str] = frozenset(
    {
        "create_part",
        "create_assembly",
        "create_drawing",
        "create_technical_drawing",
        "open_model",
        "load_part",
        "load_assembly",
        "activate_document",
        "generate_drawing_package",
        "pack_and_go_assembly",
        "create_center_of_mass_point",
        "sketch_tutorial_simple_hole",
        "add_thread_size",
    }
)


class DocumentInput(BaseModel):
    """The optional document a changing tool's call is meant for."""

    expect_document: str = Field(
        default="",
        description="Path or title of the document to change; refused if another is active.",
    )


def document_matches(expected: str, title: Any, path: Any) -> bool:
    """Whether ``expected`` names a document, as ``activate_document`` matches.

    Args:
        expected: A title, full path or file name.
        title: The document's title, or None.
        path: The document's saved path, or None or "" when unsaved.

    Returns:
        bool: True when ``expected`` equals the title, the path or the file
        name, ignoring case; either slash direction works in a path.
    """
    names = {str(title).strip().casefold()} if title else set()
    if path:
        names |= {
            ntpath.normpath(str(path)).casefold(),
            ntpath.basename(str(path)).casefold(),
        }
    wanted = expected.strip()
    return bool({wanted.casefold(), ntpath.normpath(wanted).casefold()} & names)


def _label(document: Mapping[str, Any] | None) -> str:
    """A document's title (else its path) in quotes, or ``none``."""
    if document is None:
        return "none"
    return f"'{document.get('title') or document.get('path')}'"


def refusal(expected: str, documents: Sequence[Mapping[str, Any]]) -> str | None:
    """Why a call meant for ``expected`` must not run, or None when it may.

    Args:
        expected: The ``expect_document`` value.
        documents: ``list_open_documents`` entries, each with ``title``,
            ``path``, ``is_active`` and ``is_working``.

    Returns:
        str | None: The refusal, naming the active and working documents and
        listing the open ones; None when both match ``expected``.
    """
    active = next((d for d in documents if d.get("is_active")), None)
    working = next((d for d in documents if d.get("is_working")), None)
    if all(
        d is not None and document_matches(expected, d.get("title"), d.get("path"))
        for d in (active, working)
    ):
        return None
    listed = ", ".join(str(d.get("title") or d.get("path")) for d in documents)
    return (
        f"Expected document '{expected}' but SolidWorks' active document is "
        f"{_label(active)} and the server works on {_label(working)}; nothing "
        f"was changed. Open: {listed or 'none'}."
    )


def expected_document(arguments: MutableMapping[str, Any]) -> str | None:
    """The ``expect_document`` among a tool's bound arguments, if one is set.

    A free-dictionary argument has the key removed, so the tool never sees it.

    Args:
        arguments: The tool's bound arguments by name.

    Returns:
        str | None: The stripped value, or None when absent or blank.
    """
    for name, value in list(arguments.items()):
        if isinstance(value, dict) and FIELD in value:
            arguments[name] = {k: v for k, v in value.items() if k != FIELD}
            value = value[FIELD]
        else:
            value = getattr(value, FIELD, None)
        if value is not None and str(value).strip():
            return str(value).strip()
    return None
