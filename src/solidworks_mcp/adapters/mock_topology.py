"""The mock adapter's faces, edges, ray hits and selection by id (queue item 45).

The faces and edges are those of the mock's box bodies (:mod:`mock_bodies`):
six flat faces and twelve straight edges each. The ids come from the real
adapter's registry (:mod:`entity_ids`); an entity's reference is its body's
name and place on the box, so an id goes stale when its body is gone.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import product
from typing import Any

from ..exceptions import InputRefused
from . import body_rules, point_mark_rules
from . import topology_rules as rules
from .base import (
    AdapterResult,
    AdapterResultStatus,
    ListEdgesParameters,
    ListFacesParameters,
    PointMarksParameters,
    RayParameters,
    SelectionParameters,
)
from .body_rules import BodyState
from .entity_ids import (
    Document,
    EntityIdRegistry,
    IdListing,
    Pick,
    id_kind,
    stale_reason,
)
from .solidworks.face_selection import side_vector


@dataclass(frozen=True)
class _Place:
    """A face or edge of a box: each axis at its low side, high side or along.

    Attributes:
        body: The box.
        sides: Per axis, 0 (low), 1 (high) or None (the entity runs along it).
    """

    body: BodyState
    sides: tuple[int | None, ...]

    @property
    def kind(self) -> str:
        """``face`` (fixed on one axis) or ``edge`` (on two)."""
        return "face" if self.sides.count(None) == 2 else "edge"

    @property
    def reference(self) -> bytes:
        """What the registry knows it by."""
        return f"{self.body.name}:{self.sides}".encode()

    def corner(self, end: int) -> list[float]:
        """Its low (0) or high (1) corner, mm."""
        box = (self.body.box_min, self.body.box_max)
        return [
            float(box[end if side is None else side][axis])
            for axis, side in enumerate(self.sides)
        ]

    @property
    def middle(self) -> list[float]:
        """Its centre, mm."""
        return [
            (a + b) / 2 for a, b in zip(self.corner(0), self.corner(1), strict=True)
        ]

    def normal(self) -> list[float]:
        """A face's outward normal."""
        return [0.0 if s is None else 2.0 * s - 1 for s in self.sides]

    def faces(self) -> list[_Place]:
        """The two faces an edge joins."""
        return [
            _Place(self.body, tuple(s if i == axis else None for i in range(3)))
            for axis, s in enumerate(self.sides)
            if s is not None
        ]


def _places(body: BodyState, kind: str) -> Iterator[_Place]:
    """A box's faces or edges."""
    for sides in product((None, 0, 1), repeat=3):
        if sides.count(None) == (2 if kind == "face" else 1):
            yield _Place(body, sides)


class MockTopologyMixin:
    """The topology tools' methods, over box bodies."""

    _current_model: Any
    _selection: list[str]
    #: From :class:`MockBodiesMixin`: the active part's box bodies.
    _bodies: Callable[[], list[BodyState]]

    def _id_registry(self) -> EntityIdRegistry:
        """The ids issued."""
        if "_mock_ids" not in self.__dict__:
            self._mock_ids = EntityIdRegistry()
        return self._mock_ids

    def _document(self) -> Document:
        """The active part's entry in the registry."""
        model = self._current_model
        return self._id_registry().document(str(id(model)), str(model.name), list)

    def _listing(self) -> IdListing:
        """One call's ids. A mock reference never changes, so none is re-read."""
        return IdListing(self._id_registry(), self._document(), lambda _: None)

    def _identify(self, listing: IdListing, place: _Place) -> str:
        """A face's or edge's id."""
        return listing.identify(
            place.kind, place.reference, place.middle, place.body.name
        )

    def _place_by_id(self, entity_id: str, kind: str = "") -> _Place:
        """The face or edge an id names.

        Raises:
            InputRefused: As the real adapter's.
        """
        known = self._id_registry().find(entity_id, self._document(), kind)
        for body in self._bodies():
            for place in _places(body, known.kind):
                if place.reference == known.reference:
                    return place
        raise InputRefused(stale_reason(known, suppressed=False))

    def _picked_point(self, pick: Pick, kind: str) -> list[float]:
        """The point a pick gives, or the middle of the entity its id names.

        Raises:
            InputRefused: The id can't be resolved.
        """
        if isinstance(pick, str):
            return self._place_by_id(pick, kind).middle
        return list(pick)

    def _pick_refusal(self, kind: str, *picks: Any) -> AdapterResult[Any] | None:
        """The error for the first pick that is an id naming nothing, if any."""
        try:
            for pick in picks:
                if isinstance(pick, str):
                    self._place_by_id(pick, kind)
        except InputRefused as refused:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error=str(refused), refused=True
            )
        return None

    def _solid_bodies(self) -> list[BodyState]:
        """The part's bodies.

        Raises:
            InputRefused: It has none.
        """
        bodies = self._bodies()
        if not bodies:
            raise InputRefused("The part has no solid body; build one first.")
        return bodies

    def _topology_reply(
        self, read: Callable[[], dict[str, Any]]
    ) -> AdapterResult[dict[str, Any]]:
        """``read``'s reply, or its refusal as an error."""
        if not self._current_model:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active model"
            )
        try:
            return AdapterResult(status=AdapterResultStatus.SUCCESS, data=read())
        except InputRefused as refused:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error=str(refused), refused=True
            )

    async def list_faces(
        self, params: ListFacesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: the box bodies' faces. As the real adapter's."""

        def read() -> dict[str, Any]:
            bodies = self._solid_bodies()
            if params.body:
                names = body_rules.resolve_bodies(bodies, [params.body])
                bodies = [b for b in bodies if b.name in names]
            side = side_vector(params.side) if params.side else None
            places = [
                place
                for body in bodies
                for place in _places(body, "face")
                if params.type in (None, "plane")
                and (side is None or rules.faces_side(place.normal(), side))
            ]
            shown, counts = rules.page(places, params.limit)
            listing = self._listing()
            faces = []
            for place in shown:
                low, high = place.corner(0), place.corner(1)
                spans = [b - a for a, b in zip(low, high, strict=True) if b != a]
                faces.append(
                    {
                        "id": self._identify(listing, place),
                        "body": place.body.name,
                        "feature": place.body.name,
                        "type": "plane",
                        "area_mm2": math.prod(spans),
                        "point_mm": place.middle,
                        "box_mm": [*low, *high],
                        "normal": place.normal(),
                    }
                )
            return {"faces": faces, **counts}

        return self._topology_reply(read)

    async def list_edges(
        self, params: ListEdgesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: the box bodies' edges. As the real adapter's."""

        def read() -> dict[str, Any]:
            face = self._place_by_id(params.face, "face") if params.face else None
            places = [
                place
                for body in self._solid_bodies()
                for place in _places(body, "edge")
                if face is None or face in place.faces()
                if params.curve in (None, "line")
                and params.convexity in (None, "convex")
            ]
            shown, counts = rules.page(places, params.limit)
            listing = self._listing()
            edges = []
            for place in shown:
                start, end = place.corner(0), place.corner(1)
                edges.append(
                    {
                        "id": self._identify(listing, place),
                        "curve": "line",
                        "length_mm": math.dist(start, end),
                        "closed": False,
                        "start_mm": start,
                        "end_mm": end,
                        "direction": rules.unit(rules.minus(end, start)),
                        "convexity": "convex",
                        "dihedral_deg": 90.0,
                        "faces": [self._identify(listing, f) for f in place.faces()],
                    }
                )
            return {"edges": edges, **counts}

        return self._topology_reply(read)

    async def list_ray_hits(
        self, params: RayParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: where a ray meets the boxes' faces. As the real adapter's."""

        def read() -> dict[str, Any]:
            way = rules.unit(params.direction)
            listing = self._listing()
            hits = []
            for body in self._solid_bodies():
                for place in _places(body, "face"):
                    slope = rules.dot(place.normal(), way)
                    if slope == 0:
                        continue  # the ray runs along the face
                    gap = rules.minus(place.middle, params.origin)
                    distance = rules.dot(gap, place.normal()) / slope
                    point = rules.along(params.origin, way, distance)
                    low, high = place.corner(0), place.corner(1)
                    on_face = all(
                        a - 1e-6 <= p <= b + 1e-6
                        for a, p, b in zip(low, point, high, strict=True)
                    )
                    if distance >= 0 and on_face:
                        hits.append(
                            {
                                "on": "face",
                                "point_mm": point,
                                "distance_mm": distance,
                                "enters": slope < 0,
                                "exits": slope > 0,
                                "id": self._identify(listing, place),
                            }
                        )
            hits.sort(key=lambda h: float(str(h["distance_mm"])))
            return {"hits": hits, "count": len(hits)}

        return self._topology_reply(read)

    async def set_selection(
        self, params: SelectionParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: select by id. As the real adapter's."""

        def read() -> dict[str, Any]:
            for entity_id in params.ids:
                self._place_by_id(entity_id)
            if not params.append:
                self._selection.clear()
            self._selection.extend(i for i in params.ids if i not in self._selection)
            selected = [i for i in self._selection if id_kind(i)]
            return {"selected": selected, "count": len(self._selection)}

        return self._topology_reply(read)

    async def set_point_marks(
        self, params: PointMarksParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: the marks that would be shown. As the real adapter's."""

        def read() -> dict[str, Any]:
            marks = []
            for entity_id in params.ids:
                place = self._place_by_id(entity_id)
                if place.kind == "face":
                    marks.append(point_mark_rules.Mark("face", place.middle, entity_id))
                else:
                    edge = {"start_mm": place.corner(0), "end_mm": place.corner(1)}
                    marks += point_mark_rules.edge_marks(entity_id, edge, place.middle)
            marks += [point_mark_rules.Mark("point", p) for p in params.points]
            return point_mark_rules.reply(marks)

        return self._topology_reply(read)
