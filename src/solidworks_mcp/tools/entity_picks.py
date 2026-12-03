"""One face or edge, by a point on it or by its id (queue item 45).

Every tool that takes a ``face_point`` or an ``edge_point`` also takes the
``face_id`` or ``edge_id`` that ``list_faces`` and ``list_edges`` give. The
adapters take either in one argument, a :data:`..adapters.entity_ids.Pick`.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ..adapters.entity_ids import Pick


def id_field(kind: str) -> Any:
    """The schema field for a face's or edge's id.

    Args:
        kind: ``face`` or ``edge``.

    Returns:
        Any: The pydantic field, optional.
    """
    example = "F3" if kind == "face" else "E7"
    return Field(
        default=None,
        min_length=2,
        description=f"Its id from list_{kind}s, e.g. '{example}', instead of "
        f"{kind}_point",
    )


def pick(data: BaseModel, kind: str) -> Pick | None:
    """The face or edge an input names: its id, its point, or None.

    Args:
        data: An input with ``<kind>_point`` and ``<kind>_id``.
        kind: ``face`` or ``edge``.

    Returns:
        Pick | None: What the adapter takes.
    """
    chosen: Pick | None = getattr(data, f"{kind}_id") or getattr(data, f"{kind}_point")
    return chosen


def dump_with_pick(data: BaseModel, kind: str) -> dict[str, Any]:
    """The input's fields for the adapter's parameters, the pick in ``<kind>_point``."""
    return {**data.model_dump(), f"{kind}_point": pick(data, kind)}


def require_one_pick(data: BaseModel, kind: str, optional: bool = False) -> None:
    """Require a point or an id, not both.

    Args:
        data: An input with ``<kind>_point`` and ``<kind>_id``.
        kind: ``face`` or ``edge``.
        optional: Neither is fine.

    Raises:
        ValueError: Both are given, or neither when one is needed.
    """
    given = [getattr(data, f"{kind}_{how}") is not None for how in ("point", "id")]
    if all(given) or not (any(given) or optional):
        raise ValueError(f"give exactly one of {kind}_point and {kind}_id")
