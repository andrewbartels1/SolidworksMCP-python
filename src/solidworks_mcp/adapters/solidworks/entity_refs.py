"""Face and edge ids on SolidWorks: issued, resolved and selected (queue item 45).

The one place an id becomes a SolidWorks face or edge again. What SolidWorks
2026 does with a persistent reference was measured on 2026-12-02 (design.md of
the ``topology-queries`` change):

- the old bytes keep resolving after a rebuild, a boss, a cut into the face
  and a Save As, though newly read bytes may differ;
- a removed face and one whose feature is suppressed both give no object and
  the same code, 1, so the feature is asked which it is;
- a face that a cut splits resolves to one of the pieces, with no error. That
  is refused here, as the id no longer names one thing. So does a straight
  edge (2026-12-03), and its curve then stops at the piece's ends.

Call these inside ``_handle_com_operation``, on the connect thread.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from ...exceptions import InputRefused
from .. import topology_rules as rules
from ..entity_ids import (
    Document,
    EntityIdRegistry,
    IdListing,
    KnownEntity,
    id_kind,
    stale_reason,
)
from .com_utils import as_list, byte_array, flag, long_ref
from .edge_circles import edge_at
from .features import _BodyEntityPicker

#: ``swSummInfoField_e.swSumInfoCreateDate``.
_CREATED = 6
#: A point is on a face or edge when this close, metres.
_ON_M = 1e-6

_MODEL = ("SummaryInfo", "GetTitle", "FeatureByName", "ClearSelection2")
_EXTENSION = (
    "GetPersistReference3",
    "GetObjectByPersistReference3",
    "RayIntersections",
)
#: The members read on each kind, flagged as methods on every fresh dispatch.
FACE_MEMBERS = (
    "GetSurface",
    "GetArea",
    "GetBox",
    "GetBody",
    "GetEdges",
    "GetFeature",
    "GetUVBounds",
    "GetTessTriangles",
    "GetClosestPointOn",
    "FaceInSurfaceSense",
)
EDGE_MEMBERS = (
    "GetCurve",
    "GetCurveParams3",
    "Evaluate2",
    "GetBody",
    "GetTwoAdjacentFaces2",
    "GetTangentEdges",
    "GetClosestPointOn",
    "IsParamReversed",
    "EdgeInFaceSense",
)
_SURFACE = ("Identity", "EvaluateAtPoint", "GetClosestPointOn")
_CURVE = ("Identity", "IsLine", "IsCircle", "GetLength3")


def _away(thing: Any, point: list[float]) -> bool:
    """Whether a point in metres is off a face, edge or surface."""
    return math.dist(thing.GetClosestPointOn(*point)[:3], point) > _ON_M


class EntityRefs:
    """The active part's faces and edges, by id.

    Args:
        adapter: The connected adapter, with a document open.
    """

    def __init__(self, adapter: Any) -> None:
        self._adapter = adapter
        self._registry: EntityIdRegistry = adapter.entity_ids
        self._model = adapter.currentModel
        flag(adapter, self._model, *_MODEL)
        self.extension = self._model.Extension
        flag(adapter, self.extension, *_EXTENSION)
        self.document: Document = self._registry.document(
            str(self._model.SummaryInfo(_CREATED)),
            str(self._model.GetTitle()),
            self._open_titles,
        )

    def _open_titles(self) -> list[str]:
        """The titles of every open document."""
        app = self._adapter.swApp
        flag(self._adapter, app, "GetDocuments")
        titles = []
        for document in as_list(app.GetDocuments()):
            flag(self._adapter, document, "GetTitle")
            titles.append(str(document.GetTitle()))
        return titles

    def flagged(self, kind: str, entity: Any) -> Any:
        """The face or edge with the members read here flagged as methods."""
        members = FACE_MEMBERS if kind == "face" else EDGE_MEMBERS
        flag(self._adapter, entity, *members)
        return entity

    def support(self, kind: str, entity: Any) -> Any:
        """The surface a face lies on, or the curve an edge lies on, flagged."""
        under = entity.GetSurface() if kind == "face" else entity.GetCurve()
        flag(self._adapter, under, *(_SURFACE if kind == "face" else _CURVE))
        return under

    def inner_point(self, kind: str, entity: Any) -> list[float]:
        """A point inside a face's boundary, or an edge's middle, in metres."""
        if kind == "edge":
            return edge_at(entity, 0.5)[:3]
        centre = rules.triangle_centres(as_list(entity.GetTessTriangles(True)))[0]
        return [float(c) for c in entity.GetClosestPointOn(*centre)[:3]]

    def holds(self, entity: Any, point_mm: Sequence[float]) -> bool:
        """Whether a point in mm is on a face or edge."""
        return not _away(entity, [c / 1000 for c in point_mm])

    def point_mm(self, entity_id: str) -> list[float]:
        """The point an id's face or edge was listed with."""
        known = self._registry.find(entity_id, self.document)
        return [round(c, 4) + 0.0 for c in known.point_mm]

    def feature(self, face: Any) -> Any:
        """The feature that made a face, flagged."""
        feature = face.GetFeature()
        flag(self._adapter, feature, "GetTypeName2", "GetID")
        return feature

    def feature_name(self, face: Any) -> str:
        """The name of the feature that made a face."""
        return str(self.feature(face).Name)

    def reference(self, entity: Any) -> bytes:
        """SolidWorks's persistent reference for a face or edge, as it is now."""
        return bytes(self.extension.GetPersistReference3(entity))

    def listing(self) -> IdListing:
        """A listing that gives this part's entities their ids."""
        return IdListing(self._registry, self.document, self._follow)

    def resolve(self, entity_id: str, kind: str = "") -> Any:
        """The face or edge an id names.

        Args:
            entity_id: The id.
            kind: ``face`` or ``edge``, when only that will do.

        Returns:
            Any: The flagged ``IFace2`` or ``IEdge``.

        Raises:
            InputRefused: The id is malformed, of the wrong kind, another
                document's, or its entity is gone.
        """
        known = self._registry.find(entity_id, self.document, kind)
        entity = self._alive(known)
        if entity is None:
            raise InputRefused(stale_reason(known, self._suppressed(known.feature)))
        return entity

    def resolve_all(self, entity_ids: list[str]) -> list[Any]:
        """Every id's face or edge, or one refusal naming each bad id.

        Raises:
            InputRefused: Any id can't be resolved.
        """
        found, refused = [], []
        for entity_id in entity_ids:
            try:
                found.append(self.resolve(entity_id))
            except InputRefused as reason:
                refused.append(str(reason))
        if refused:
            raise InputRefused(" ".join(refused))
        return found

    def _follow(self, known: KnownEntity) -> bytes | None:
        """An issued id's reference bytes now, or None when its entity is gone."""
        entity = self._alive(known)
        return None if entity is None else self.reference(entity)

    def _alive(self, known: KnownEntity) -> Any:
        """The id's face or edge, or None when it is removed, split or suppressed."""
        entity = self.extension.GetObjectByPersistReference3(
            byte_array(known.reference), long_ref(0)
        )
        if entity is None:
            return None
        self.flagged(known.kind, entity)
        return None if self._split(known, entity) else entity

    def _suppressed(self, feature_name: str) -> bool:
        """Whether a feature is in the tree but suppressed or rolled back."""
        feature = self._model.FeatureByName(feature_name)
        if feature is None:
            return False
        flag(self._adapter, feature, "IsSuppressed", "IsRolledBack")
        return bool(feature.IsSuppressed() or feature.IsRolledBack())

    def _surfaces(self, kind: str, entity: Any) -> list[Any]:
        """The surfaces a face or edge lies on, which run on past its ends.

        An edge lies where its two faces' surfaces meet. Its own curve won't
        do: SolidWorks ends it where the edge ends.
        """
        faces = [entity] if kind == "face" else as_list(entity.GetTwoAdjacentFaces2())
        return [self.support("face", self.flagged("face", face)) for face in faces]

    def _split(self, known: KnownEntity, entity: Any) -> bool:
        """Whether ``entity`` is only one piece of what the id named.

        It is when the point listed for the id is off this piece but still on
        the surfaces it lies on, and the body has another piece there.
        """
        if self.holds(entity, known.point_mm):
            return False
        under = self._surfaces(known.kind, entity)

        def along(at: list[float]) -> bool:
            return not any(_away(surface, at) for surface in under)

        if not along([c / 1000 for c in known.point_mm]):
            return False  # the model changed size: the whole entity moved
        body = entity.GetBody()
        getter = "GetFaces" if known.kind == "face" else "GetEdges"
        flag(self._adapter, body, getter)
        mine = self.reference(entity)
        for other in as_list(getattr(body, getter)()):
            self.flagged(known.kind, other)
            if (
                self.reference(other) != mine
                and (known.kind == "edge" or self.feature_name(other) == known.feature)
                and along(self.inner_point(known.kind, other))
            ):
                return True
        return False


class SolidWorksEntityIdsMixin:
    """What the tools that take a face or edge use to take its id."""

    def entity_by_id(self, entity_id: str, kind: str = "") -> Any:
        """The face or edge an id names (:meth:`EntityRefs.resolve`)."""
        return EntityRefs(self).resolve(entity_id, kind)

    def select_by_id(
        self, entity_id: str, kind: str = "", append: bool = False, mark: int = 0
    ) -> Any:
        """Select the face or edge an id names, and return it.

        Args:
            entity_id: The id.
            kind: ``face`` or ``edge``, when only that will do.
            append: Add to the selection instead of replacing it.
            mark: The selection mark the feature reads it by.

        Returns:
            Any: The face or edge, selected.

        Raises:
            InputRefused: The id can't be resolved; nothing is selected.
            LookupError: SolidWorks would not select it.
        """
        entity = self.entity_by_id(entity_id, kind)
        select_entity(self, entity, append, mark, entity_id)
        return entity


def select_entity(
    adapter: Any, entity: Any, append: bool, mark: int, name: str
) -> None:
    """Select a face or edge with ``IEntity.Select4``.

    Raises:
        LookupError: SolidWorks would not select it.
    """
    if not _BodyEntityPicker(adapter).select(entity, append, mark):
        kind = id_kind(name) or "entity"
        raise LookupError(f"SolidWorks would not select the {kind} {name}.")
