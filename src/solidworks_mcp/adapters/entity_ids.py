"""Short face and edge ids (``F1``, ``E7``) over SolidWorks references (queue item 45).

Pure Python, no COM: the SolidWorks adapter and the mock each own one
:class:`EntityIdRegistry`. SolidWorks's reference bytes change when a face is
cut into and on a Save As, but the old bytes still resolve. So an entity whose
bytes are new is recognised by re-reading the references already issued
(:class:`IdListing`). An id belongs to the document it was issued in, and a
number is never used twice while the server runs.

A tool that takes a point on a face or edge takes an id in its place: a
:data:`Pick` is either.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from ..exceptions import InputRefused

#: A face or edge as a tool names it: a point on it (mm) or its id.
Pick = list[float] | str

#: What each id's letter names.
KINDS = {"F": "face", "E": "edge"}
_LETTERS = {kind: letter for letter, kind in KINDS.items()}
_ID = re.compile(r"^([FE])([1-9]\d*)$")


@dataclass(frozen=True)
class Document:
    """An open document ids were issued in.

    Attributes:
        key: The registry's own name for it, unchanged by a Save As.
        created: Its creation date, as SolidWorks gives it.
        title: Its title when last seen.
    """

    key: int
    created: str
    title: str


@dataclass(frozen=True)
class KnownEntity:
    """One issued id and what it stands for.

    Attributes:
        id: The short id, such as ``F3``.
        kind: ``face`` or ``edge``.
        reference: SolidWorks's persistent reference, newest bytes seen.
        point_mm: A point on the entity, kept while it stays there. After a
            split it says which piece the id meant.
        feature: The feature that made it.
        document: The key of the document it was issued in.
    """

    id: str
    kind: str
    reference: bytes
    point_mm: tuple[float, ...]
    feature: str
    document: int


#: Re-reads an issued id's reference: its bytes now, or None when it is gone.
Follow = Callable[[KnownEntity], bytes | None]
#: Whether a point (mm) is on the entity being listed.
Holds = Callable[[Sequence[float]], bool]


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


def check_pick(pick: Pick, field: str) -> None:
    """Refuse a point that isn't three numbers; an id is checked when resolved.

    Args:
        pick: The point or id.
        field: The point's field name, for the message.

    Raises:
        InputRefused: The point isn't three numbers.
    """
    if not isinstance(pick, str) and len(pick) != 3:
        raise InputRefused(f"{field} must be [x, y, z] in mm.")


def pick_name(pick: Sequence[float] | str) -> str:
    """How a message names a pick.

    Example:
        >>> pick_name("F3"), pick_name([0, 10, 0])
        ('F3', '[0, 10, 0] mm')
    """
    return pick if isinstance(pick, str) else f"{list(pick)} mm"


def pick_reply(kind: str, pick: Pick | None) -> dict[str, object]:
    """The reply field saying which face or edge was picked.

    Example:
        >>> pick_reply("face", "F3"), pick_reply("face", [0, 10, 0])
        ({'face_id': 'F3'}, {'face_point': [0, 10, 0]})
    """
    if isinstance(pick, str):
        return {f"{kind}_id": pick}
    return {f"{kind}_point": None if pick is None else list(pick)}


def stale_reason(entity: KnownEntity, suppressed: bool) -> str:
    """Why an id no longer resolves, as the refusal's sentence.

    SolidWorks gives one code for both cases, so the caller looks at the
    feature.

    Args:
        entity: The id's entry.
        suppressed: Whether the feature that made it is suppressed now.

    Returns:
        str: The reason and what to do next.
    """
    if suppressed:
        return (
            f"{entity.id} can't be reached: {entity.feature}, which made it, is "
            f"suppressed or rolled back; bring it back, or list the {entity.kind}s "
            "again."
        )
    return (
        f"{entity.id} no longer exists: a later feature removed or split it; "
        f"list the {entity.kind}s again."
    )


class EntityIdRegistry:
    """The ids issued while the server runs."""

    def __init__(self) -> None:
        self._known: dict[str, KnownEntity] = {}
        self._documents: dict[int, Document] = {}
        self._counts = dict.fromkeys(_LETTERS, 0)

    def document(
        self, created: str, title: str, open_titles: Callable[[], Sequence[str]]
    ) -> Document:
        """The active document's entry: the one it already has, or a new one.

        Titles are unique among open documents, and the creation date survives
        a Save As. So a document with the date of a known one is that one when
        the titles agree, or when the known title is no longer open (renamed).
        A copy opened beside its original is a document of its own.

        Args:
            created: The active document's creation date.
            title: Its title.
            open_titles: Reads the titles of every open document.

        Returns:
            Document: The entry.
        """
        born = [d for d in self._documents.values() if d.created == created]
        found = next((d for d in born if d.title == title), None)
        if found is None and born:
            titles = set(open_titles())
            found = next((d for d in born if d.title not in titles), None)
        key = found.key if found else len(self._documents) + 1
        self._documents[key] = Document(key, created, title)
        return self._documents[key]

    def by_reference(
        self, kind: str, reference: bytes, document: Document
    ) -> KnownEntity | None:
        """The document's entry holding exactly these reference bytes, if any."""
        return next(
            (
                e
                for e in self._known.values()
                if (e.kind, e.document, e.reference) == (kind, document.key, reference)
            ),
            None,
        )

    def follow_all(self, document: Document, follow: Follow) -> None:
        """Re-read every reference issued in a document.

        Args:
            document: The active document.
            follow: Gives an id's reference bytes now, or None when its entity
                is gone; the old bytes are then kept, as it may come back.
        """
        for entity in list(self._known.values()):
            if entity.document == document.key:
                now = follow(entity)
                if now is not None:
                    self._known[entity.id] = replace(entity, reference=now)

    def keep(
        self,
        known: KnownEntity | None,
        kind: str,
        reference: bytes,
        point_mm: Sequence[float],
        feature: str,
        document: Document,
    ) -> str:
        """Store what was just listed, under its id or a new one.

        Args:
            known: The entity's entry, or None for a new id.
            kind: ``face`` or ``edge``.
            reference: Its persistent reference now.
            point_mm: A point on it now.
            feature: The feature that made it.
            document: The document it is in.

        Returns:
            str: The id.
        """
        if known is None:
            self._counts[kind] += 1
        entity_id = known.id if known else f"{_LETTERS[kind]}{self._counts[kind]}"
        self._known[entity_id] = KnownEntity(
            entity_id, kind, reference, tuple(point_mm), feature, document.key
        )
        return entity_id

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
                f"{entity_id} is an id of an edge, and this takes a face."
                if actual == "edge"
                else f"{entity_id} is an id of a face, and this takes an edge."
            )
        entity = self._known.get(entity_id)
        if entity is None:
            raise InputRefused(
                f"{entity_id} was never issued; list_{actual}s gives the ids."
            )
        if entity.document != document.key:
            raise InputRefused(
                f"{entity_id} belongs to another document, "
                f"{self._documents[entity.document].title}; activate it, or list "
                f"the {actual}s of this one."
            )
        return entity


class IdListing:
    """Gives ids to the entities one call lists.

    The references already issued are re-read at most once per call, and only
    when an entity's bytes aren't known.
    """

    def __init__(
        self, registry: EntityIdRegistry, document: Document, follow: Follow
    ) -> None:
        self._registry = registry
        self._document = document
        self._follow = follow
        self._followed = False

    def identify(
        self,
        kind: str,
        reference: bytes,
        point_mm: Sequence[float],
        feature: str,
        holds: Holds | None = None,
    ) -> str:
        """The entity's id: the one it already has, or a new one.

        Args:
            kind: ``face`` or ``edge``.
            reference: Its persistent reference now.
            point_mm: A point on it.
            feature: The feature that made it.
            holds: Says whether the point it was listed with before is still on
                it; that point is then kept, so it doesn't jump about.

        Returns:
            str: The id, such as ``F3``.
        """
        known = self._registry.by_reference(kind, reference, self._document)
        if known is None and not self._followed:
            self._followed = True
            self._registry.follow_all(self._document, self._follow)
            known = self._registry.by_reference(kind, reference, self._document)
        if known and holds and holds(known.point_mm):
            point_mm = known.point_mm
        return self._registry.keep(
            known, kind, reference, point_mm, feature, self._document
        )
