"""Faces, edges, ray hits and selection by id on SolidWorks (queue item 45).

``list_faces``, ``list_edges``, ``list_ray_hits`` and ``set_selection``. The
geometry rules are in :mod:`..topology_rules` and the ids in
:mod:`.entity_refs`; this module reads SolidWorks's values and puts the replies
together. Every call runs inside ``_handle_com_operation``, on the connect
thread.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from ...exceptions import InputRefused
from .. import body_rules
from .. import topology_rules as rules
from ..base import (
    AdapterResult,
    AdapterResultStatus,
    ListEdgesParameters,
    ListFacesParameters,
    RayParameters,
    SelectionParameters,
)
from .com_utils import as_list, dispatch_array, double_array, flag
from .edge_circles import edge_at, rim_params
from .entity_refs import EntityRefs, select_entity
from .face_selection import side_vector

#: Where each round surface keeps its parameters.
_PARAMS = {
    "cylinder": "CylinderParams",
    "cone": "ConeParams2",
    "sphere": "SphereParams",
    "torus": "TorusParams",
}
#: How many points of a freeform face are sampled, and again round its tightest.
_SAMPLES = 16
#: ``swSelectType_e``: the selected entities that have ids.
_SELECTED = {1: "edge", 2: "face"}
#: ``RayIntersections``: the ray's thickness, and the offset edge hits use (m).
_HIT_RADIUS, _OFFSET = 1e-7, 1e-6
#: An edge whose ends are this close has none, metres.
_CLOSED = 1e-9


@dataclass
class _Row:
    """One entity, described but not yet given its id."""

    entity: Any
    order: tuple[Any, ...]
    reply: dict[str, Any] = field(default_factory=dict)


class TopologyReader:
    """Reads the active part's faces and edges for one call.

    Args:
        adapter: The connected adapter, with a part open.
    """

    def __init__(self, adapter: Any) -> None:
        self._adapter = adapter
        self.refs = EntityRefs(adapter)
        self._listing = self.refs.listing()
        self._ids: dict[tuple[str, bytes], str] = {}

    def bodies(self, name: str | None = None) -> list[tuple[str, Any]]:
        """The part's solid bodies by name, or the one named.

        Raises:
            InputRefused: The document isn't a part, it has no solid body, or
                none has the name.
        """
        measured = self._adapter._measure_bodies()
        states = [state for state, _ in measured]
        if not states:
            raise InputRefused("The part has no solid body; build one first.")
        wanted = body_rules.resolve_bodies(states, [name]) if name else None
        found = [
            (state.name, body)
            for state, body in measured
            if wanted is None or state.name in wanted
        ]
        return sorted(found, key=lambda pair: pair[0])

    def entities(self, kind: str, body: Any) -> list[Any]:
        """A body's faces or edges, flagged."""
        getter = "GetFaces" if kind == "face" else "GetEdges"
        flag(self._adapter, body, getter)
        return [self.refs.flagged(kind, e) for e in as_list(getattr(body, getter)())]

    def entity_id(self, kind: str, entity: Any) -> str:
        """The face's or edge's id, read once per call."""
        self.refs.flagged(kind, entity)
        reference = self.refs.reference(entity)
        key = (kind, reference)
        if key not in self._ids:
            face = entity if kind == "face" else self.faces_of(entity)[0]
            point = [c * 1000 for c in self.refs.inner_point(kind, entity)]
            self._ids[key] = self._listing.identify(
                kind,
                reference,
                point,
                self.refs.feature_name(face),
                lambda listed: self.refs.holds(entity, listed),
            )
        return self._ids[key]

    def face_point(self, face: Any) -> list[float]:
        """The point (mm) a face is known by, the same while it is on the face."""
        return self.refs.point_mm(self.entity_id("face", face))

    def faces_of(self, edge: Any) -> list[Any]:
        """The faces an edge joins, flagged."""
        faces = as_list(edge.GetTwoAdjacentFaces2())
        return [self.refs.flagged("face", f) for f in faces if f is not None]

    def sample(self, face: Any, point: list[float]) -> rules.SurfaceSample:
        """The face's outward normal and curvatures at a point (metres)."""
        surface = self.refs.support("face", face)
        values = as_list(surface.EvaluateAtPoint(*point))
        return rules.surface_sample(point, values, bool(face.FaceInSurfaceSense()))

    # ---- faces ------------------------------------------------------------

    def face(self, name: str, face: Any, wanted: str | None = None) -> _Row | None:
        """Describe a face, or None when it can't be of the wanted type.

        Args:
            name: Its body's name.
            face: The flagged ``IFace2``.
            wanted: The type filter.

        Returns:
            _Row | None: The face without its id.
        """
        surface = self.refs.support("face", face)
        type_ = rules.face_type(surface.Identity())
        if wanted and type_ not in (wanted, "freeform"):
            return None
        point = self.refs.inner_point("face", face)
        sample = self.sample(face, point)
        feature = self.refs.feature(face)
        if type_ == "plane":
            shape = {"normal": [round(c, 6) + 0.0 for c in sample.normal]}
        elif type_ == "freeform":
            shape = self._freeform(face, sample)
        else:
            shape = rules.surface_fields(
                type_, as_list(getattr(surface, _PARAMS[type_]))
            )
            shape.update(self._role(face, type_, shape, sample, feature))
        reply = {
            "body": name,
            "feature": str(feature.Name),
            "type": type_,
            "area_mm2": round(face.GetArea() * 1e6, 4),
            "point_mm": [round(c, 4) + 0.0 for c in sample.point],
            "box_mm": [round(c * 1000, 4) + 0.0 for c in face.GetBox()],
            **shape,
        }
        if wanted and reply["type"] != wanted:
            return None
        order = (name, feature.GetID(), reply["type"], reply["point_mm"])
        return _Row(face, order, reply)

    def _role(
        self,
        face: Any,
        type_: str,
        shape: dict[str, Any],
        sample: rules.SurfaceSample,
        feature: Any,
    ) -> dict[str, Any]:
        """A round face's role, and the angle a partial wall spans."""
        angle = None
        if type_ in ("cylinder", "cone"):
            angle = rules.wall_angle(*face.GetUVBounds()[:2])
        smooth = 0
        if angle is not None and type_ == "cylinder":
            edges = [self.refs.flagged("edge", e) for e in as_list(face.GetEdges())]
            smooth = sum(
                bool(self.refs.support("edge", e).IsLine())
                and self._convexity(e, self.faces_of(e)).get("convexity") == "smooth"
                for e in edges
            )
        fillet = rules.is_fillet(str(feature.GetTypeName2()), angle, smooth)
        role = {"role": rules.face_role(shape, sample, fillet)}
        return role if angle is None else {**role, "angle_deg": angle}

    def _freeform(self, face: Any, first: rules.SurfaceSample) -> dict[str, Any]:
        """A freeform face's curvature, or the simple surface it really is."""

        def sampled(points: list[Any]) -> list[rules.SurfaceSample]:
            return [
                self.sample(face, [float(c) for c in face.GetClosestPointOn(*p)[:3]])
                for p in points
            ]

        centres = rules.triangle_centres(as_list(face.GetTessTriangles(True)))
        samples = sampled(rules.spread(centres, _SAMPLES))
        fitted = rules.fit_analytic(samples)
        if fitted is None:
            # Look again around the tightest bend found, for its true radius.
            bend = [c / 1000 for c in rules.tightest(samples).point]
            centres.sort(key=lambda c: math.dist(c, bend))
            samples += sampled(centres[:_SAMPLES])
            return {"curvature": rules.curvature_summary(samples)}
        if fitted["type"] != "plane":
            fitted["role"] = rules.face_role(fitted, first, False)
        return {**fitted, "fitted": True}

    # ---- edges ------------------------------------------------------------

    def edge(self, name: str, edge: Any) -> _Row:
        """Describe an edge, without its id or its neighbours' ids."""
        curve = self.refs.support("edge", edge)
        ends = edge.GetCurveParams3()
        length = curve.GetLength3(ends.UMinValue, ends.UMaxValue) * 1000
        start, end = edge_at(edge, 0)[:3], edge_at(edge, 1)[:3]
        closed = sum((a - b) ** 2 for a, b in zip(start, end, strict=True)) < _CLOSED**2
        reply: dict[str, Any] = {
            "curve": rules.curve_type(curve.Identity()),
            "length_mm": round(length, 4),
            "closed": closed,
        }
        if not closed:
            reply["start_mm"] = [round(c * 1000, 4) + 0.0 for c in start]
            reply["end_mm"] = [round(c * 1000, 4) + 0.0 for c in end]
        faces = self.faces_of(edge)
        circle: list[float] = []
        if curve.IsLine():
            way = rules.unit(rules.minus(end, start))
            reply.update(curve="line", direction=[round(c, 6) + 0.0 for c in way])
        elif curve.IsCircle():
            circle = as_list(curve.CircleParams)
        elif reply["curve"] == "other" and (circle := rim_params(self._adapter, edge)):
            reply["fitted"] = True
        if circle:
            fields = rules.surface_fields("cylinder", circle)
            radius = fields["radius_mm"]
            reply.update(
                curve="circle",
                center_mm=fields["axis_point_mm"],
                axis=fields["axis"],
                radius_mm=radius,
                angle_deg=360.0 if closed else rules.arc_angle(length, radius),
            )
        reply.update(self._convexity(edge, faces))
        middle = [round(c * 1000, 4) + 0.0 for c in edge_at(edge, 0.5)[:3]]
        feature = self.refs.feature(faces[0])
        return _Row(edge, (name, feature.GetID(), reply["curve"], middle), reply)

    def _convexity(self, edge: Any, faces: list[Any]) -> dict[str, Any]:
        """Whether an edge is convex, concave or smooth, and its angle."""
        if len(faces) != 2:
            return {}
        middle = edge_at(edge, 0.5)
        tangent = rules.edge_tangent(
            middle[3:6],
            bool(edge.IsParamReversed()),
            bool(edge.EdgeInFaceSense(faces[0])),
        )
        normals = [self.sample(face, middle[:3]).normal for face in faces]
        convexity, angle = rules.edge_convexity(normals[0], normals[1], tangent)
        return {"convexity": convexity, "dihedral_deg": angle}

    def edge_reply(self, row: _Row) -> dict[str, Any]:
        """The edge's reply entry, with its id and its neighbours' ids."""
        reply = {
            "id": self.entity_id("edge", row.entity),
            **row.reply,
            "faces": [self.entity_id("face", f) for f in self.faces_of(row.entity)],
        }
        if reply.get("convexity") == "smooth":
            chain = as_list(row.entity.GetTangentEdges())
            reply["tangent_chain"] = [self.entity_id("edge", e) for e in chain]
        return reply

    # ---- rays -------------------------------------------------------------

    def cast(
        self, origin_mm: Sequence[float], direction: Sequence[float]
    ) -> list[tuple[rules.RayHit, Any]]:
        """Where a ray meets the part's solid bodies, nearest first.

        Args:
            origin_mm: The ray's origin.
            direction: Its direction (any length).

        Returns:
            list[tuple[rules.RayHit, Any]]: Each hit with the face, edge or
            vertex it meets, or None when SolidWorks names none.
        """
        way = rules.unit(direction)
        model = self._adapter.currentModel
        flag(
            self._adapter,
            model,
            "GetRayIntersectionsPoints",
            "GetRayIntersectionsTopology",
        )
        self.refs.extension.RayIntersections(
            dispatch_array([body for _, body in self.bodies()]),
            double_array([c / 1000 for c in origin_mm]),
            double_array(way),
            rules.RAY_OPTIONS,
            _HIT_RADIUS,
            _OFFSET,
            True,
        )
        values = as_list(model.GetRayIntersectionsPoints())
        entities = as_list(model.GetRayIntersectionsTopology())
        return [
            # A hit can come back with no entity (seen on SolidWorks 2027).
            (hit, entities[hit.index] if hit.index < len(entities) else None)
            for hit in rules.ray_hits(values, origin_mm, way)
        ]

    # ---- the selection ----------------------------------------------------

    def selected(self) -> dict[str, Any]:
        """The selected faces' and edges' ids, and how many things are selected."""
        manager = self._adapter.currentModel.SelectionManager
        flag(
            self._adapter,
            manager,
            "GetSelectedObjectCount2",
            "GetSelectedObjectType3",
            "GetSelectedObject6",
        )
        count = int(manager.GetSelectedObjectCount2(-1))
        ids = [
            self.entity_id(kind, manager.GetSelectedObject6(i, -1))
            for i in range(1, count + 1)
            if (kind := _SELECTED.get(manager.GetSelectedObjectType3(i, -1)))
        ]
        return {"selected": ids, "count": count}


class SolidWorksTopologyMixin:
    """``list_faces``, ``list_edges``, ``list_ray_hits`` and ``set_selection``."""

    def _topology_call(
        self, operation: str, read: Callable[[TopologyReader], dict[str, Any]]
    ) -> AdapterResult[dict[str, Any]]:
        """Run ``read`` on the active part inside the COM boundary."""
        adapter: Any = self
        if not adapter.currentModel:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active model"
            )
        return cast(
            AdapterResult[dict[str, Any]],
            adapter._handle_com_operation(
                operation, lambda: read(TopologyReader(adapter))
            ),
        )

    async def list_faces(
        self, params: ListFacesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """The active part's faces, each with an id and its geometry.

        Args:
            params: The filters and the cap.

        Returns:
            AdapterResult[dict[str, Any]]: ``faces`` and ``count``.
        """

        def read(reader: TopologyReader) -> dict[str, Any]:
            side = side_vector(params.side) if params.side else None
            rows = [
                row
                for name, body in reader.bodies(params.body)
                for face in reader.entities("face", body)
                if (row := reader.face(name, face, params.type))
                and (side is None or rules.faces_side(row.reply.get("normal"), side))
            ]
            shown, counts = rules.page(
                sorted(rows, key=lambda r: r.order), params.limit
            )
            faces = [
                {
                    "id": reader.entity_id("face", r.entity),
                    **r.reply,
                    "point_mm": reader.face_point(r.entity),
                }
                for r in shown
            ]
            return {"faces": faces, **counts}

        return self._topology_call("list_faces", read)

    async def list_edges(
        self, params: ListEdgesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """The active part's edges, or one face's, each with an id.

        Args:
            params: The filters and the cap.

        Returns:
            AdapterResult[dict[str, Any]]: ``edges`` and ``count``.
        """

        def read(reader: TopologyReader) -> dict[str, Any]:
            bodies = reader.bodies()
            if params.face:
                face = reader.refs.resolve(params.face, "face")
                edges = [
                    reader.refs.flagged("edge", e) for e in as_list(face.GetEdges())
                ]
                found = [("", edge) for edge in edges]
            else:
                found = [(n, e) for n, b in bodies for e in reader.entities("edge", b)]
            rows = [reader.edge(name, edge) for name, edge in found]
            kept = [
                row
                for row in rows
                if params.curve in (None, row.reply["curve"])
                and params.convexity in (None, row.reply.get("convexity"))
            ]
            shown, counts = rules.page(
                sorted(kept, key=lambda r: r.order), params.limit
            )
            return {"edges": [reader.edge_reply(r) for r in shown], **counts}

        return self._topology_call("list_edges", read)

    async def list_ray_hits(
        self, params: RayParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Where a ray meets the active part, nearest first. Selects nothing.

        Args:
            params: The ray's origin (mm) and direction.

        Returns:
            AdapterResult[dict[str, Any]]: ``hits`` and ``count``.
        """

        def read(reader: TopologyReader) -> dict[str, Any]:
            hits = []
            for hit, entity in reader.cast(params.origin, params.direction):
                entry: dict[str, Any] = {
                    "on": hit.on,
                    "point_mm": hit.point_mm,
                    "distance_mm": hit.distance_mm,
                    "enters": hit.enters,
                    "exits": hit.exits,
                }
                if hit.on != "vertex" and entity is not None:
                    entry["id"] = reader.entity_id(hit.on, entity)
                hits.append(entry)
            return {"hits": hits, "count": len(hits)}

        return self._topology_call("list_ray_hits", read)

    async def set_selection(
        self, params: SelectionParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Select faces and edges by id, or clear the selection.

        Args:
            params: The ids, and whether to add to the selection.

        Returns:
            AdapterResult[dict[str, Any]]: ``selected`` and ``count``.
        """

        def read(reader: TopologyReader) -> dict[str, Any]:
            # Resolved first, so a bad id leaves the selection as it was.
            entities = reader.refs.resolve_all(params.ids)
            if not params.append:
                cast(Any, self).currentModel.ClearSelection2(True)
            for entity_id, entity in zip(params.ids, entities, strict=True):
                select_entity(self, entity, True, 0, entity_id)
            return reader.selected()

        return self._topology_call("set_selection", read)
