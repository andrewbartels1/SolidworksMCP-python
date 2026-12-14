"""Measuring a part for the design rules, on a fake topology reader (queue item 65).

Spec: tools/design-rules.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.solidworks import design_measure
from solidworks_mcp.adapters.solidworks.design_measure import (
    DesignMeasurer,
    SolidWorksDesignMeasureMixin,
)

PLANE, CYLINDER, CONE, SPHERE = 4001, 4002, 4003, 4004
UP = [0.0, 1.0, 0.0]


class Entity:
    """A fake face or edge: an id, its reply row and whatever else it needs."""

    def __init__(self, id_: str, reply: dict[str, Any], **extra: Any) -> None:
        self.id, self.reply = id_, reply
        self.code: int = extra.get("code", PLANE)
        self.normal: list[float] = extra.get("normal", [0.0, 0.0, 0.0])
        self.hits: list[Any] = extra.get("hits", [])
        self.edges: list[Entity] = extra.get("edges", [])
        self.faces: list[Entity] = extra.get("faces", [])
        self.points: list[list[float]] = extra.get("points", [[0.0, 0.0, 0.0]])
        #: The exact point on the face (metres); the reply's ``point_mm`` is rounded.
        self.inner: list[float] = extra.get(
            "inner", [c / 1000 for c in reply.get("point_mm", [0.0, 0.0, 0.0])]
        )

    def GetEdges(self) -> list[Entity]:
        return self.edges

    def at(self, share: float) -> list[float]:
        """A point ``share`` along the edge, metres, on a straight run."""
        start, end = self.points[0], self.points[-1]
        return [(a + (b - a) * share) / 1000 for a, b in zip(start, end, strict=True)]

    def GetClosestPointOn(self, x: float, y: float, z: float) -> list[float]:
        """Like ``IEdge.GetClosestPointOn``: the nearest point of the straight
        run, metres, then its parameter."""
        start, end = self.at(0.0), self.at(1.0)
        run = [b - a for a, b in zip(start, end, strict=True)]
        span = sum(c * c for c in run)
        share = sum((p - a) * r for p, a, r in zip((x, y, z), start, run, strict=True))
        share = min(1.0, max(0.0, share / span))
        return [*self.at(share), share]


def _hit(distance: float, on: str = "face") -> SimpleNamespace:
    return SimpleNamespace(distance_mm=distance, on=on)


class Reader:
    """The TopologyReader members DesignMeasurer uses."""

    def __init__(self, faces: list[Entity], edges: list[Entity]) -> None:
        self.body = SimpleNamespace(faces=faces, edges=edges)
        self.refs = SimpleNamespace(
            flagged=lambda _kind, entity: entity,
            support=lambda _kind, face: SimpleNamespace(Identity=lambda: face.code),
            inner_point=lambda _kind, face: face.inner,
        )

    def bodies(self) -> list[tuple[str, Any]]:
        return [("Body", self.body)]

    def entities(self, kind: str, body: Any) -> list[Entity]:
        return list(body.faces if kind == "face" else body.edges)

    def face(self, _name: str, face: Entity) -> SimpleNamespace:
        return SimpleNamespace(reply=face.reply)

    def edge(self, _name: str, edge: Entity) -> SimpleNamespace:
        return SimpleNamespace(reply=edge.reply)

    def entity_id(self, _kind: str, entity: Entity) -> str:
        return entity.id

    def face_point(self, face: Entity) -> list[float]:
        return list(face.reply["point_mm"])

    def sample(self, face: Entity, point: list[float]) -> SimpleNamespace:
        """Like ``EvaluateAtPoint``: nothing to read for a point off the face."""
        if point != face.inner:
            raise IndexError("list index out of range")
        return SimpleNamespace(normal=face.normal)

    def cast(self, origin: list[float], _way: list[float]) -> list[Any]:
        """The hits set on the face the ray starts from."""
        return next(f.hits for f in self.body.faces if f.reply["point_mm"] == origin)

    def faces_of(self, edge: Entity) -> list[Entity]:
        return edge.faces


@pytest.fixture(autouse=True)
def straight_edges(monkeypatch: pytest.MonkeyPatch) -> None:
    """``edge_at`` on a fake edge."""
    monkeypatch.setattr(design_measure, "edge_at", lambda edge, share: edge.at(share))


def _plane(id_: str, normal: list[float], point: list[float], **extra: Any) -> Entity:
    reply = {"type": "plane", "normal": normal, "point_mm": point}
    return Entity(id_, reply, code=PLANE, **extra)


def _cylinder(
    id_: str, axis_point: list[float], radius: float, angle: float | None, inward: bool
) -> Entity:
    point = [axis_point[0] + radius, axis_point[1], axis_point[2]]
    reply = {
        "type": "cylinder",
        "axis": UP,
        "axis_point_mm": axis_point,
        "radius_mm": radius,
        "point_mm": point,
    }
    if angle is not None:
        reply["angle_deg"] = angle
    # The exact point sits a hair off the rounded one, as on a real hole.
    inner = [point[0] / 1000 + 1e-10, point[1] / 1000, point[2] / 1000]
    normal = [-1.0 if inward else 1.0, 0.0, 0.0]
    return Entity(id_, reply, code=CYLINDER, normal=normal, inner=inner)


def _part() -> Reader:
    """A plate with a thin spot, a hole near an edge, a rounding and edges."""
    top = _plane("F1", UP, [0.0, 10.0, 0.0])
    side = _plane("F2", [1.0, 0.0, 0.0], [20.0, 5.0, 0.0])
    floor = _plane("F3", [0.0, -1.0, 0.0], [0.0, 0.0, 0.0])
    top.hits = [(_hit(0.0), top), (_hit(0.6), floor)]
    # The floor's ray finds the same thin wall from its side: reported once.
    floor.hits = [(_hit(0.0), floor), (_hit(0.6), top)]
    hole_a = _cylinder("C1", [10.0, 0.0, 0.0], 3.0, 180.0, inward=True)
    hole_b = _cylinder("C2", [10.0, 0.0, 0.0], 3.0, 180.0, inward=True)
    rim = Entity("E1", {}, faces=[hole_a, top], points=[[13, 10, 0], [7, 10, 0]])
    rim_b = Entity("E5", {}, faces=[hole_b, hole_a], points=[[7, 10, 0], [13, 10, 0]])
    # No sample lands at z = 0, the point nearest the hole (samples alone: 1.5212).
    near = Entity("E2", {}, points=[[14.5, 10, -5.3], [14.5, 10, 10]])
    far = Entity("E8", {}, points=[[20, 10, -5], [20, 10, 5]])
    hole_a.edges, hole_b.edges = [rim], [rim_b]
    top.edges = [rim, near, far]
    boss = _cylinder("C3", [40.0, 0.0, 0.0], 4.0, None, inward=False)
    rounding = _cylinder("C4", [0.0, 0.0, 30.0], 0.4, 90.0, inward=True)
    blind = _cylinder("C6", [60.0, 0.0, 0.0], 2.0, None, inward=True)
    blind.edges = [Entity("E6", {}, faces=[blind])]
    cone = Entity(
        "K1",
        {
            "type": "cone",
            "axis": [1.0, 0.0, 0.0],
            "half_angle_deg": 5.0,
            "point_mm": [0.0, 0.0, 0.0],
        },
        code=CONE,
    )
    ball = Entity("S1", {"type": "sphere", "point_mm": [0.0, 0.0, 0.0]}, code=SPHERE)
    # The side's edge through the cast: an edge hit counts as a wall, named.
    side.hits = [
        (_hit(0.0), side),
        (_hit(2.0, "vertex"), None),
        (_hit(5.0, "edge"), near),
    ]
    corner = Entity(
        "E3",
        {"convexity": "concave", "direction": UP},
        points=[[0, 0, 0], [0, 10, 0]],
    )
    ring = Entity("E7", {"convexity": "concave"}, points=[[0, 0, 0], [0, 0, 0]])
    outside = Entity("E4", {"convexity": "convex"})
    # SolidWorks 2027 can name no face for a hit: the wall stands, unnamed.
    back = _plane("F9", [0.0, 0.0, -1.0], [0.0, 5.0, -20.0])
    back.hits = [(_hit(0.0), back), (_hit(8.0), None)]
    # A face whose ray meets nothing past itself: no wall.
    open_ = _plane("F12", [0.0, 0.0, 1.0], [0.0, 5.0, 20.0])
    open_.hits = [(_hit(0.0), open_)]
    faces = [
        top,
        side,
        floor,
        hole_a,
        hole_b,
        boss,
        rounding,
        blind,
        cone,
        ball,
        back,
        open_,
    ]
    return Reader(faces, [corner, ring, outside])


def test_a_part_measured() -> None:
    measured = DesignMeasurer(_part(), [0.0, 2.0, 0.0]).measure()

    assert measured["direction"] == UP
    assert measured["faces"] == 12
    assert measured["truncated"] is False
    assert measured["walls"] == [
        {
            "faces": ["F1", "F3"],
            "edges": [],
            "thickness_mm": 0.6,
            "point_mm": [0.0, 10.0, 0.0],
        },
        {
            "faces": ["F2"],
            "edges": ["E2"],
            "thickness_mm": 5.0,
            "point_mm": [20.0, 5.0, 0.0],
        },
        {
            "faces": ["F9"],
            "edges": [],
            "thickness_mm": 8.0,
            "point_mm": [0.0, 5.0, -20.0],
        },
    ]
    assert measured["holes"] == [
        {
            "faces": ["C1", "C2"],
            "edges": ["E2"],
            "diameter_mm": 6.0,
            "edge_distance_mm": 1.5,
            "point_mm": [14.5, 10.0, 0.0],
        }
    ]
    assert measured["inside_radii"] == [
        {
            "faces": [],
            "edges": ["E3"],
            "radius_mm": 0.0,
            "point_mm": [0.0, 5.0, 0.0],
            "direction": UP,
        },
        {"faces": [], "edges": ["E7"], "radius_mm": 0.0, "point_mm": [0.0, 0.0, 0.0]},
        {
            "faces": ["C4"],
            "edges": [],
            "radius_mm": 0.4,
            "axis": UP,
            "point_mm": [0.4, 0.0, 30.0],
        },
    ]
    drafts = {d["faces"][0]: d["draft_deg"] for d in measured["drafts"]}
    assert drafts == {
        "F2": 0.0,
        "C1": 0.0,
        "C2": 0.0,
        "C3": 0.0,
        "C4": 0.0,
        "C6": 0.0,
        "F9": 0.0,
        "F12": 0.0,
    }
    assert measured["not_checked"] == {"draft": 2}


def test_only_so_many_faces_are_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(design_measure, "MAX_ENTITIES", 2)

    measured = DesignMeasurer(_part(), UP).measure()

    assert measured["faces"] == 2
    assert measured["truncated"] is True


@pytest.mark.asyncio
async def test_the_mixin_reads_inside_the_topology_call() -> None:
    class Adapter(SolidWorksDesignMeasureMixin):
        def _topology_call(self, operation: str, read: Any) -> AdapterResult[Any]:
            return AdapterResult(
                status=AdapterResultStatus.SUCCESS, data=(operation, read(_part()))
            )

    result = await Adapter().measure_design(UP)

    operation, measured = result.data
    assert operation == "measure_design"
    assert measured["holes"][0]["edge_distance_mm"] == 1.5


@pytest.mark.asyncio
async def test_no_direction_means_the_top_planes_normal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Z-up template's Top Plane faces +Z, so that is the default pull."""

    class Selector:
        def __init__(self, adapter: Any) -> None:
            self.adapter = adapter

        def plane_geometry(self, plane: str) -> tuple[Any, Any]:
            assert plane == "Top"
            return (0.0, 0.0, 0.0), (0.0, 0.0, 1.0)

    monkeypatch.setattr(design_measure, "FaceEdgeSelector", Selector)

    class Adapter(SolidWorksDesignMeasureMixin):
        def _topology_call(self, operation: str, read: Any) -> AdapterResult[Any]:
            return AdapterResult(status=AdapterResultStatus.SUCCESS, data=read(_part()))

    result = await Adapter().measure_design(None)

    assert result.data["direction"] == [0.0, 0.0, 1.0]


@pytest.mark.asyncio
async def test_a_document_without_a_body_is_refused_before_the_top_plane_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from solidworks_mcp.adapters.topology_rules import InputRefused

    class Unreadable:
        def __init__(self, adapter: Any) -> None:
            raise AssertionError("the Top Plane was read before the part check")

    class NoBody(Reader):
        def bodies(self) -> list[tuple[str, Any]]:
            raise InputRefused("This operation requires a part document.")

    monkeypatch.setattr(design_measure, "FaceEdgeSelector", Unreadable)

    class Adapter(SolidWorksDesignMeasureMixin):
        def _topology_call(self, operation: str, read: Any) -> AdapterResult[Any]:
            return AdapterResult(
                status=AdapterResultStatus.SUCCESS, data=read(NoBody([], []))
            )

    with pytest.raises(InputRefused, match="requires a part"):
        await Adapter().measure_design(None)
