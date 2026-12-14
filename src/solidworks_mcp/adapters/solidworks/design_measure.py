"""What ``check_design_rules`` measures on a SolidWorks part (queue item 65).

``measure_design`` reads the active part's walls, holes, inside roundings and
drafts through item 45's :class:`.topology.TopologyReader`, so every face
and edge is named by the id ``list_faces`` and ``list_edges`` give. It judges
nothing: the rule sets are in :mod:`solidworks_mcp.tools.design_rules`. One
read inside ``_handle_com_operation``, on the connect thread. Spec:
tools/design-rules.
"""

from __future__ import annotations

from typing import Any, cast

from .. import design_geometry as geo
from .. import topology_rules as rules
from ..base import AdapterResult
from .com_utils import as_list
from .edge_circles import edge_at
from .face_selection import FaceEdgeSelector
from .topology import TopologyReader

#: At most this many faces, and edges, are measured.
MAX_ENTITIES = 500
#: A ray's own face is met at its origin; hits nearer than this are skipped (mm).
_PAST_MM = 1e-3
#: How many points along an edge a hole's distance is measured to.
_EDGE_SAMPLES = 17


#: Steps between a hole's axis and an edge when finding their nearest points.
_REFINE_STEPS = 8


def _mm(point: list[float]) -> list[float]:
    """Metres to millimetres, rounded."""
    return [round(c * 1000, 4) + 0.0 for c in point]


def _new_walls(
    walls: list[dict[str, Any]], seen: set[frozenset[str]]
) -> list[dict[str, Any]]:
    """The walls not found before: a wall's far face finds it again."""
    fresh = []
    for wall in walls:
        key = frozenset(wall["faces"] + wall["edges"])
        if key not in seen:
            seen.add(key)
            fresh.append(wall)
    return fresh


def top_normal(adapter: Any) -> list[float]:
    """The part's Top Plane normal: +Y on a Y-up template, +Z on a Z-up one.

    Found by its place in the tree, so in any language (see
    :mod:`.default_entities`).
    """
    return list(FaceEdgeSelector(adapter).plane_geometry("Top")[1])


class DesignMeasurer:
    """Measures one part for the design rules.

    Args:
        reader: The topology reader for this call.
        direction: The pull direction or the cutter's axis.
    """

    def __init__(self, reader: TopologyReader, direction: list[float]) -> None:
        self.reader = reader
        self.direction = rules.unit(direction)
        self.truncated = False

    def _capped(self, kind: str) -> list[tuple[str, Any]]:
        """The bodies' faces or edges, at most :data:`MAX_ENTITIES`."""
        found = [
            (name, entity)
            for name, body in self.reader.bodies()
            for entity in self.reader.entities(kind, body)
        ]
        self.truncated |= len(found) > MAX_ENTITIES
        return found[:MAX_ENTITIES]

    def measure(self) -> dict[str, Any]:
        """Walls, holes, inside radii and drafts, each with ids and a point."""
        walls: list[dict[str, Any]] = []
        drafts: list[dict[str, Any]] = []
        round_faces: list[geo.RoundFace] = []
        entities: dict[str, Any] = {}
        seen: set[frozenset[str]] = set()
        not_checked = 0
        faces = self._capped("face")
        for name, face in faces:
            row = self.reader.face(name, face)
            reply = cast(Any, row).reply
            face_id = self.reader.entity_id("face", face)
            point = reply["point_mm"]
            if reply["type"] == "plane":
                walls += _new_walls(self._wall(face_id, point, reply["normal"]), seen)
                draft = geo.draft_deg(reply["normal"], self.direction)
            elif reply["type"] in ("cylinder", "cone"):
                draft = geo.round_draft(
                    reply["type"],
                    reply["axis"],
                    self.direction,
                    reply.get("half_angle_deg", 0.0),
                )
                if reply["type"] == "cylinder" and self._concave(face, reply):
                    entities[face_id] = face
                    round_faces.append(
                        geo.RoundFace(
                            face_id,
                            reply["axis_point_mm"],
                            reply["axis"],
                            reply["radius_mm"],
                            reply.get("angle_deg"),
                        )
                    )
            else:
                draft = None
                not_checked += 1
            if draft is not None:
                drafts.append(
                    {
                        "faces": [face_id],
                        "edges": [],
                        "draft_deg": draft,
                        "point_mm": point,
                    }
                )
            elif reply["type"] in ("cylinder", "cone"):
                not_checked += 1
        groups = geo.group_round(round_faces)
        holes = [
            hole
            for group in groups
            if group.full and (hole := self._hole(group, entities)) is not None
        ]
        roundings = [
            {
                "faces": [face.id for face in group.faces],
                "edges": [],
                "radius_mm": group.faces[0].radius,
                "axis": group.faces[0].axis,
                "point_mm": self.reader.face_point(entities[group.faces[0].id]),
            }
            for group in groups
            if not group.full
        ]
        return {
            "direction": [round(c, 6) + 0.0 for c in self.direction],
            "faces": len(faces),
            "walls": walls,
            "holes": holes,
            "inside_radii": self._sharp_edges() + roundings,
            "drafts": drafts,
            "not_checked": {"draft": not_checked},
            "truncated": self.truncated,
        }

    def _concave(self, face: Any, reply: dict[str, Any]) -> bool:
        """Whether a cylinder's material lies outside it.

        Sampled at the face's own inner point, not the reply's rounded one:
        ``ISurface.EvaluateAtPoint`` returns nothing for a point off the
        surface, and a rounded point on a small hole is off it.
        """
        exact = [float(c) for c in self.reader.refs.inner_point("face", face)]
        sample = self.reader.sample(face, exact)
        return geo.concave(
            sample.normal,
            [c * 1000 for c in exact],
            reply["axis_point_mm"],
            reply["axis"],
        )

    def _wall(
        self, face_id: str, point: list[float], normal: list[float]
    ) -> list[dict[str, Any]]:
        """The wall behind a flat face: the first face a ray inward meets."""
        inward = [-c for c in normal]
        for hit, entity in self.reader.cast(point, inward):
            if hit.distance_mm > _PAST_MM and hit.on != "vertex":
                # SolidWorks 2027 can return no entity for a hit; the
                # thickness still holds, only the far side goes unnamed.
                far = [] if entity is None else [self.reader.entity_id(hit.on, entity)]
                return [
                    {
                        "faces": [face_id] + (far if hit.on == "face" else []),
                        "edges": far if hit.on == "edge" else [],
                        "thickness_mm": round(hit.distance_mm, 4),
                        "point_mm": point,
                    }
                ]
        return []

    def _hole(
        self, group: geo.RoundGroup, entities: dict[str, Any]
    ) -> dict[str, Any] | None:
        """A hole's diameter and the material to the nearest other edge of the
        flat faces it goes through, or None when it goes through none."""
        first = group.faces[0]
        own = {face.id for face in group.faces}
        rims = [
            edge for face in group.faces for edge in self._edges_of(entities[face.id])
        ]
        rim_ids = {self.reader.entity_id("edge", edge) for edge in rims}
        through = {
            face_id: face
            for edge in rims
            for face in self.reader.faces_of(edge)
            if (face_id := self.reader.entity_id("face", face)) not in own
            and self._flat(face)
        }
        sampled: dict[str, tuple[float, Any, list[float]]] = {}
        for face in through.values():
            for edge in self._edges_of(face):
                edge_id = self.reader.entity_id("edge", edge)
                if edge_id in rim_ids:
                    continue
                for step in range(_EDGE_SAMPLES):
                    point = _mm(edge_at(edge, step / (_EDGE_SAMPLES - 1))[:3])
                    gap = geo.axis_distance(point, first.axis_point, first.axis)
                    if edge_id not in sampled or gap < sampled[edge_id][0]:
                        sampled[edge_id] = (gap, edge, point)
        if not sampled:
            return None
        (gap, point), edge_id = min(
            (self._nearest(edge, gap, point, first), edge_id)
            for edge_id, (gap, edge, point) in sampled.items()
        )
        return {
            "faces": [face.id for face in group.faces],
            "edges": [edge_id],
            "diameter_mm": round(2 * first.radius, 4),
            "edge_distance_mm": round(gap - first.radius, 4),
            "point_mm": point,
        }

    def _nearest(
        self, edge: Any, gap: float, point: list[float], hole: geo.RoundFace
    ) -> tuple[float, list[float]]:
        """An edge's point nearest a hole's axis, and its distance from it.

        From the best sample, steps between the axis and the edge
        (``IEdge.GetClosestPointOn``): samples alone sit up to half their
        spacing off on a long edge. Keeps the sample if a step does no better.
        """
        best = (gap, point)
        for _ in range(_REFINE_STEPS):
            foot = geo.axis_foot(point, hole.axis_point, hole.axis)
            point = _mm(list(edge.GetClosestPointOn(*[c / 1000 for c in foot]))[:3])
            best = min(
                best, (geo.axis_distance(point, hole.axis_point, hole.axis), point)
            )
        return best

    def _edges_of(self, face: Any) -> list[Any]:
        """A face's edges, flagged."""
        return [self.reader.refs.flagged("edge", e) for e in as_list(face.GetEdges())]

    def _flat(self, face: Any) -> bool:
        """Whether a face is a plane."""
        surface = self.reader.refs.support("face", face)
        return rules.face_type(surface.Identity()) == "plane"

    def _sharp_edges(self) -> list[dict[str, Any]]:
        """Every concave edge: a sharp inside corner, radius 0."""
        sharp = []
        for name, edge in self._capped("edge"):
            reply = self.reader.edge(name, edge).reply
            if reply.get("convexity") != "concave":
                continue
            entry: dict[str, Any] = {
                "faces": [],
                "edges": [self.reader.entity_id("edge", edge)],
                "radius_mm": 0.0,
                "point_mm": _mm(edge_at(edge, 0.5)[:3]),
            }
            if "direction" in reply:
                entry["direction"] = reply["direction"]
            sharp.append(entry)
        return sharp


def _measure(
    reader: TopologyReader, direction: list[float] | None, adapter: Any
) -> dict[str, Any]:
    """Measure the part; the Top Plane is read only once it is a part with a body,
    so a drawing gets the reader's refusal, not a missing plane."""
    reader.bodies()
    return DesignMeasurer(reader, direction or top_normal(adapter)).measure()


class SolidWorksDesignMeasureMixin:
    """``measure_design`` on the pywin32 adapter."""

    async def measure_design(
        self, direction: list[float] | None
    ) -> AdapterResult[dict[str, Any]]:
        """Measure the active part for the design rules.

        Args:
            direction: The pull direction or the cutter's axis; None for the
                part's Top Plane normal.

        Returns:
            AdapterResult[dict[str, Any]]: ``walls``, ``holes``,
            ``inside_radii`` and ``drafts``, with ``not_checked`` counts.
        """
        adapter: Any = self
        return cast(
            AdapterResult[dict[str, Any]],
            adapter._topology_call(
                "measure_design",
                lambda reader: _measure(reader, direction, adapter),
            ),
        )
