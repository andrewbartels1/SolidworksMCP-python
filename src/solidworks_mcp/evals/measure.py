"""Measure saved files through the registered tools, as a client would.

Used for the answer key and for grading. Each file is opened, read with
``verify_model`` (and ``get_mass_properties`` for a part), then closed
unsaved. Between trials every document is closed, so one trial's documents
never reach the next; the runner refuses to start while any is open.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..selftest.results import ToolCaller, ToolFailed
from .shape import Grade, assembly_signature, grade, missing, part_signature

#: Close order: an assembly before the parts it references.
_CLOSE_ORDER = {"Drawing": 0, "Assembly": 1}


async def open_documents(call: ToolCaller) -> list[dict[str, Any]]:
    """The documents open in SolidWorks.

    Args:
        call: The tool caller.

    Returns:
        list[dict[str, Any]]: ``list_open_documents``' entries.
    """
    reply = await call("list_open_documents", record=False)
    return list(reply.get("documents") or [])


async def close_all(call: ToolCaller) -> list[str]:
    """Close every open document, unsaved, assemblies first.

    Args:
        call: The tool caller.

    Returns:
        list[str]: The titles closed.
    """
    documents = sorted(
        await open_documents(call),
        key=lambda d: _CLOSE_ORDER.get(str(d.get("type")), 2),
    )
    closed = []
    for document in documents:
        title = str(document.get("title") or "")
        await call("activate_document", {"title_or_path": title}, record=False)
        await call("close_model", {"save": False}, record=False)
        closed.append(title)
    return closed


async def measure(call: ToolCaller, path: Path) -> dict[str, Any]:
    """A saved file's signature, read through the tools; the file is closed after.

    Args:
        call: The tool caller.
        path: The part or assembly.

    Returns:
        dict[str, Any]: :func:`.shape.part_signature` or
        :func:`.shape.assembly_signature`.

    Raises:
        ToolFailed: A tool refused (the file won't open, for one).
        ValueError: A part with no solid body, or no principal moments.
    """
    await call("open_model", {"file_path": str(path)}, record=False)
    try:
        measured = (await call("verify_model", {}, record=False))["measured"]
        if measured.get("document_type") == "assembly":
            return assembly_signature(measured)
        if not measured.get("solid_body_count"):
            raise ValueError("the part has no solid body")
        reply = await call("get_mass_properties", record=False)
        return part_signature(reply["mass_properties"])
    finally:
        await call("close_model", {"save": False}, record=False)


async def grade_file(
    call: ToolCaller, path: Path, key: dict[str, Any], tolerance: float
) -> Grade:
    """Measure a saved file and grade it against its key entry.

    Args:
        call: The tool caller.
        path: Where the task asked the file to be saved.
        key: Its answer-key entry.
        tolerance: Relative tolerance for a part.

    Returns:
        Grade: Failed with a reason when the file is missing or can't be read.
    """
    if not path.exists():
        return missing(path.name, "not saved")
    try:
        signature = await measure(call, path)
    except (ToolFailed, ValueError) as exc:
        return missing(path.name, str(exc))
    return grade(path.name, signature, key, tolerance)
