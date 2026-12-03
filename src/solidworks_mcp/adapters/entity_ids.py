"""Short face and edge ids (``F1``, ``E7``) over SolidWorks references (queue item 45).

Pure Python, no COM: the SolidWorks adapter and the mock each own one
:class:`EntityIdRegistry`. SolidWorks's reference bytes may change from one
rebuild to the next, so an entity is recognised by equal bytes first, then by
asking SolidWorks (the ``same`` callable) about the known ids whose geometry
matches. An id belongs to the document it was issued in, and a number is never
used twice while the server runs: references from one part can resolve in
another, so an id shared between parts could name the wrong face.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace

from ..exceptions import InputRefused

#: What each id's letter names.
KINDS = {"F": "face", "E": "edge"}
_LETTERS = {kind: letter for letter, kind in KINDS.items()}
_ID = re.compile(r"^([FE])([1-9]\d*)$")

#: ``swPersistReferencedObjectStates_e``, a bitmask: 0 is resolved.
REFERENCE_OK = 0
REFERENCE_SUPPRESSED = 2
REFERENCE_DELETED = 4


@dataclass(frozen=True)
class Signature:
    """An entity's geometry, rounded, to find the ids it might already have.

    Attributes:
        type: The surface or curve type, such as ``plane`` or ``line``.
        size: The area (mm²) or length (mm), to four significant figures.
        point: The representative point in mm, to 0.01 mm.
    """

    type: str
    size: float
    point: tuple[float, ...]

    @classmethod
    def of(cls, type_: str, size: float, point: list[float]) -> Signature:
        """Build a signature from measured values.

        Args:
            type_: The surface or curve type.
            size: The area in mm² or the length in mm.
            point: The representative point in mm.

        Returns:
            Signature: The rounded signature.

        Example:
            >>> Signature.of("plane", 1600.04, [0, 10.001, 0]).size
            1600.0
        """
        return cls(type_, float(f"{size:.4g}"), tuple(round(c, 2) + 0.0 for c in point))

    def matches(self, other: Signature) -> bool:
        """Whether the two could be one entity measured twice.

        Compared with a tolerance of one rounding step, so a value that falls
        either side of a rounding boundary still matches.

        Args:
            other: The other signature.

        Returns:
            bool: True when type, size and point agree.
        """
        return (
            self.resembles(other)
            and len(self.point) == len(other.point)
            and all(
                abs(a - b) < 0.015 for a, b in zip(self.point, other.point, strict=True)
            )
        )

    def resembles(self, other: Signature) -> bool:
        """Whether type and size agree, wherever the entity is.

        Args:
            other: The other signature.

        Returns:
            bool: True when the type is equal and the size within 0.2 %.
        """
        larger = max(abs(self.size), abs(other.size))
        return self.type == other.type and abs(self.size - other.size) <= 0.002 * larger


@dataclass(frozen=True)
class Document:
    """The document an id was issued in.

    Attributes:
        key: What identifies the document while it is open, renamed or not.
        title: Its title, for messages.
    """

    key: str
    title: str


@dataclass(frozen=True)
class KnownEntity:
    """One issued id and what it stands for.

    Attributes:
        id: The short id, such as ``F3``.
        kind: ``face`` or ``edge``.
        reference: SolidWorks's persistent reference, newest bytes seen.
        signature: The geometry when it was last listed.
        document: The document it was issued in.
    """

    id: str
    kind: str
    reference: bytes
    signature: Signature
    document: Document


def id_kind(entity_id: str) -> str | None:
    """The kind an id's form names.

    Args:
        entity_id: Any text.

    Returns:
        str | None: ``face``, ``edge``, or None when the text isn't an id.

    Example:
        >>> id_kind("E7"), id_kind("Edge<1>")
        ('edge', None)
    """
    match = _ID.match(entity_id)
    return KINDS[match.group(1)] if match else None


def stale_reason(entity: KnownEntity, state: int) -> str:
    """Why an id no longer resolves, as the refusal's sentence.

    Args:
        entity: The id's entry.
        state: SolidWorks's state for the reference, a bitmask.

    Returns:
        str: The reason and what to do next.
    """
    again = f"list the {entity.kind}s again"
    if state & REFERENCE_DELETED:
        return (
            f"{entity.id} no longer exists: a later feature removed or split it; "
            f"{again}."
        )
    if state & REFERENCE_SUPPRESSED:
        return (
            f"{entity.id} can't be reached: the feature that made it is suppressed "
            f"or rolled back; bring it back, or {again}."
        )
    return f"{entity.id} no longer names a {entity.kind} in this part; {again}."


class EntityIdRegistry:
    """The ids issued while the server runs."""

    def __init__(self) -> None:
        self._known: dict[str, KnownEntity] = {}
        self._counts = dict.fromkeys(_LETTERS, 0)

    def identify(
        self,
        kind: str,
        reference: bytes,
        signature: Signature,
        document: Document,
        same: Callable[[bytes, bytes], bool],
    ) -> str:
        """The entity's id: the one it already has, or a new one.

        Args:
            kind: ``face`` or ``edge``.
            reference: The entity's persistent reference now.
            signature: Its geometry now.
            document: The document it is in.
            same: Asks SolidWorks whether two references name one entity.

        Returns:
            str: The id, such as ``F3``.
        """
        mine = [
            e
            for e in self._known.values()
            if e.kind == kind and e.document.key == document.key
        ]
        found = next((e for e in mine if e.reference == reference), None) or next(
            (
                e
                for e in mine
                if e.signature.matches(signature) and same(e.reference, reference)
            ),
            None,
        )
        if found is None:
            self._counts[kind] += 1
            entity_id = f"{_LETTERS[kind]}{self._counts[kind]}"
            found = KnownEntity(entity_id, kind, reference, signature, document)
        self._known[found.id] = replace(
            found, reference=reference, signature=signature, document=document
        )
        return found.id

    def find(self, entity_id: str, document: Document, kind: str = "") -> KnownEntity:
        """The entry behind an id, checked before SolidWorks is asked.

        Args:
            entity_id: The id a caller gave.
            document: The active document.
            kind: The kind the caller's field takes; empty for either.

        Returns:
            KnownEntity: The id's entry.

        Raises:
            InputRefused: The text isn't an id, names the wrong kind, was
                never issued, or belongs to another document.
        """
        actual = id_kind(entity_id)
        if actual is None:
            raise InputRefused(
                f"'{entity_id}' is not an id; ids look like F3 (a face, from "
                "list_faces) or E7 (an edge, from list_edges)."
            )
        if kind and actual != kind:
            raise InputRefused(
                f"{entity_id} is an id of an {actual}, and this takes a {kind}."
                if actual == "edge"
                else f"{entity_id} is an id of a {actual}, and this takes an {kind}."
            )
        entity = self._known.get(entity_id)
        if entity is None:
            raise InputRefused(
                f"{entity_id} was never issued; list_{actual}s gives the ids."
            )
        if entity.document.key != document.key:
            raise InputRefused(
                f"{entity_id} belongs to another document, {entity.document.title}; "
                f"activate it, or list the {actual}s of this one."
            )
        return entity
