"""Fake SolidWorks faces and edges with real geometry, for the topology tests.

Shaped like what the probe of 2026-12-02 measured (design.md of the
``topology-queries`` change): metres, ``EvaluateAtPoint``'s eleven doubles, a
reference that resolves to nothing with state 1 when its entity is gone.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from solidworks_mcp.adapters.entity_ids import EntityIdRegistry
from solidworks_mcp.adapters.solidworks.entity_refs import SolidWorksEntityIdsMixin
from solidworks_mcp.adapters.solidworks.point_marks import SolidWorksPointMarksMixin
from solidworks_mcp.adapters.solidworks.topology import SolidWorksTopologyMixin
from solidworks_mcp.adapters.topology_rules import along, cross, dot, minus, unit

from .appearance_fakes import Harness

Point = list[float]


class Feature:
    """IFeature: the feature that made a face."""

    def __init__(self, name: str, number: int, kind: str = "Extrusion") -> None:
        self.Name, self.number, self.kind = name, number, kind
        self.suppressed = self.rolled_back = False

    def GetID(self) -> int:
        return self.number

    def GetTypeName2(self) -> str:
        return self.kind

    def IsSuppressed(self) -> bool:
        return self.suppressed

    def IsRolledBack(self) -> bool:
        return self.rolled_back


class Plane:
    """ISurface: a plane."""

    identity = 4001

    def __init__(self, root: Point, normal: Point) -> None:
        self.root, self.normal = root, normal

    def Identity(self) -> int:
        return self.identity

    def EvaluateAtPoint(self, *point: float) -> list[float]:
        return [*self.normal, 1, 0, 0, 0, 0, 1, 0, 0]

    def GetClosestPointOn(self, *point: float) -> list[float]:
        away = dot(minus(point, self.root), self.normal)
        return [*along(point, self.normal, -away), 0, 0]


class Round:
    """ISurface: a cylinder about the y axis, or a spline that is one."""

    def __init__(self, root: Point, radius: float, identity: int = 4002) -> None:
        self.root, self.radius, self.identity = root, radius, identity
        self.CylinderParams = (*root, 0, 1, 0, radius)

    def Identity(self) -> int:
        return self.identity

    def _out(self, point: Any) -> Point:
        x, _, z = minus(point, self.root)
        return unit([x, 0, z])

    def EvaluateAtPoint(self, *point: float) -> list[float]:
        return [*self._out(point), 0, 1, 0, 1, 0, 0, 0, 1 / self.radius]

    def GetClosestPointOn(self, *point: float) -> list[float]:
        on_axis = [self.root[0], point[1], self.root[2]]
        return [*along(on_axis, self._out(point), self.radius), 0, 0]


class Saddle(Plane):
    """ISurface: a spline bent both ways."""

    identity = 4006

    def EvaluateAtPoint(self, *point: float) -> list[float]:
        return [*self.normal, 1, 0, 0, 0, 0, 1, -100, 100]


class Face:
    """IFace2 over a box of space on its surface."""

    def __init__(
        self,
        ref: bytes,
        surface: Any,
        box: Point,
        feature: Feature,
        *,
        points: list[Point] | None = None,
        reversed_: bool = False,
        turn: float = 2 * math.pi,
    ) -> None:
        self.ref, self.surface, self.box, self.feature = ref, surface, box, feature
        self.points = points or [[(box[i] + box[i + 3]) / 2 for i in range(3)]]
        self.reversed, self.turn = reversed_, turn
        self.edges: list[Any] = []
        self.body: Any = None

    @property
    def Normal(self) -> Point:
        return getattr(self.surface, "normal", [0.0, 0.0, 0.0])

    def GetSurface(self) -> Any:
        return self.surface

    def GetFeature(self) -> Feature:
        return self.feature

    def GetBody(self) -> Any:
        return self.body

    def GetEdges(self) -> list[Any]:
        return self.edges

    def GetBox(self) -> Point:
        return self.box

    def GetArea(self) -> float:
        return math.prod(
            side for i in range(3) if (side := self.box[i + 3] - self.box[i])
        )

    def GetUVBounds(self) -> Point:
        return [0, self.turn, 0, 1]

    def FaceInSurfaceSense(self) -> bool:
        return self.reversed

    def GetTessTriangles(self, no_conversion: bool) -> Point:
        out: Point = []
        for x, y, z in self.points:
            out += [x - 1e-4, y, z, x + 1e-4, y, z - 1e-4, x, y, z + 1e-4]
        return out

    def GetClosestPointOn(self, *point: float) -> Point:
        near = self.surface.GetClosestPointOn(*point)[:3]
        low, high = self.box[:3], self.box[3:]
        return [
            *(min(max(c, a), b) for c, a, b in zip(near, low, high, strict=True)),
            0,
            0,
        ]


class Edge:
    """IEdge and its ICurve: a path over u, between two faces."""

    def __init__(
        self,
        ref: bytes,
        path: Callable[[float], Point],
        faces: list[Any],
        *,
        line: bool = True,
        circle: Point | None = None,
        length: float = 0.0,
    ) -> None:
        self.ref, self.path, self.faces = ref, path, faces
        self.line, self.CircleParams = line, circle
        self.length = length or math.dist(path(0), path(1))
        self.tangent: list[Any] = []
        self.body: Any = None

    # IEdge
    def GetCurve(self) -> Any:
        return SimpleNamespace(
            Identity=lambda: 3001 if self.line else 3005,
            IsLine=lambda: self.line,
            IsCircle=lambda: self.CircleParams is not None,
            CircleParams=self.CircleParams,
            GetLength3=lambda low, high: self.length,
        )

    def GetCurveParams3(self) -> Any:
        return SimpleNamespace(UMinValue=0.0, UMaxValue=1.0)

    def Evaluate2(self, u: float, derivatives: int) -> Point:
        step = minus(self.path(u + 1e-6), self.path(u))
        return [*self.path(u), *(c * 1e6 for c in step), 1]

    def GetBody(self) -> Any:
        return self.body

    def GetTwoAdjacentFaces2(self) -> tuple[Any, ...]:
        return tuple(self.faces)

    def GetTangentEdges(self) -> list[Any]:
        return self.tangent

    def IsParamReversed(self) -> bool:
        return False

    def EdgeInFaceSense(self, face: Any) -> bool:
        """Convex by construction: the loop runs so the faces turn outwards."""
        middle = self.Evaluate2(0.5, 1)
        normals = []
        for side in self.faces:
            sign = -1 if side.reversed else 1
            values = side.surface.EvaluateAtPoint(*middle[:3])
            normals.append([sign * c for c in values[:3]])
        # SolidWorks's curve runs against its edge unless the parameter is
        # reversed, so "in the face's sense" turns the tangent round.
        return dot(cross(*normals), middle[3:6]) > 0

    def GetClosestPointOn(self, *point: float) -> Point:
        start, way = self.path(0), minus(self.path(1), self.path(0))
        u = dot(minus(point, start), way) / dot(way, way)
        return along(start, way, min(max(u, 0.0), 1.0))


class Solid:
    """IBody2 holding faces and edges."""

    def __init__(self, name: str, faces: list[Face], edges: list[Edge]) -> None:
        self.Name, self.faces, self.edges = name, faces, edges
        for entity in [*faces, *edges]:
            entity.body = self
        for face in faces:
            face.edges = [e for e in edges if face in e.faces]

    def GetFaces(self) -> Any:
        return tuple(self.faces)

    def GetEdges(self) -> Any:
        return tuple(self.edges)

    def GetMassProperties(self, density: float) -> tuple[float, ...]:
        return (0.0, 0.0, 0.0, 1e-6, 0.0, 0.0)

    def GetBodyBox(self) -> tuple[float, ...]:
        return (0.0,) * 6


def line(ref: bytes, start: Point, end: Point, faces: list[Any]) -> Edge:
    """A straight edge."""
    way = minus(end, start)
    return Edge(ref, lambda u: along(start, way, u), faces)


def rim(ref: bytes, centre: Point, radius: float, faces: list[Any]) -> Edge:
    """A full-circle edge about the y axis."""

    def path(u: float) -> Point:
        a = 2 * math.pi * u
        out = [radius * math.cos(a), 0.0, radius * math.sin(a)]
        return [c + o for c, o in zip(centre, out, strict=True)]

    circle = [*centre, 0, 1, 0, radius]
    length = 2 * math.pi * radius
    return Edge(ref, path, faces, line=False, circle=circle, length=length)


def block(feature: Feature, name: str = "Boss-Extrude1") -> Solid:
    """The 40 x 10 x 40 mm block: six faces, twelve edges."""
    low, high = [-0.02, 0.0, -0.02], [0.02, 0.01, 0.02]
    faces: dict[tuple[int, int], Face] = {}
    for axis in range(3):
        for side, at in enumerate((low[axis], high[axis])):
            a, b = list(low), list(high)
            a[axis] = b[axis] = at
            normal = [0.0] * 3
            normal[axis] = 2.0 * side - 1
            ref = f"face {axis}{side}".encode()
            faces[axis, side] = Face(ref, Plane(a, normal), [*a, *b], feature)
    edges = []
    for axis in range(3):
        one, two = (i for i in range(3) if i != axis)
        for s in range(2):
            for t in range(2):
                start = list(low)
                start[one], start[two] = (low, high)[s][one], (low, high)[t][two]
                end = list(start)
                end[axis] = high[axis]
                ref = f"edge {axis}{s}{t}".encode()
                edges.append(line(ref, start, end, [faces[one, s], faces[two, t]]))
    return Solid(name, list(faces.values()), edges)


class Part:
    """IModelDoc2 and its extension, holding solid bodies."""

    def __init__(self, *bodies: Solid, title: str = "Part1") -> None:
        self.bodies, self.title, self.created = list(bodies), title, "monday"
        self.features: dict[str, Feature] = {}
        self.selected: list[tuple[int, Any]] = []
        self.selectable = True
        self.stamp = 1
        self.SketchManager = SimpleNamespace(ActiveSketch=None)
        self.ray: tuple[list[float], list[Any]] = ([], [])
        self.SelectionManager = SimpleNamespace(
            CreateSelectData=lambda: SimpleNamespace(Mark=0),
            GetSelectedObjectCount2=lambda mark: len(self.selected),
            GetSelectedObjectType3=lambda i, mark: self.selected[i - 1][0],
            GetSelectedObject6=lambda i, mark: self.selected[i - 1][1],
        )
        self.Extension = SimpleNamespace(
            GetPersistReference3=lambda entity: entity.ref,
            GetObjectByPersistReference3=lambda ref, state: self.resolves(ref),
            RayIntersections=lambda *args: len(self.ray[1]),
        )
        #: Old references SolidWorks still resolves, to what it gives now.
        self.old: dict[bytes, Any] = {}

    def entities(self) -> list[Any]:
        """Every face and edge, each able to select itself."""
        found = [e for b in self.bodies for e in [*b.faces, *b.edges]]
        for entity in found:
            kind = 2 if isinstance(entity, Face) else 1  # swSelectType_e
            entity.Select4 = lambda append, data, e=entity, k=kind: self._select(
                k, e, append
            )
        return found

    def _select(self, kind: int, entity: Any, append: bool) -> bool:
        if not append:
            self.selected.clear()
        if self.selectable:
            self.selected.append((kind, entity))
        return self.selectable

    def resolves(self, ref: bytes) -> Any:
        now = {e.ref: e for e in self.entities()}
        return self.old.get(ref) or now.get(ref)

    def GetType(self) -> int:
        return 1

    def FeatureFillet3(self, *args: Any) -> int:
        return 1

    def GetUpdateStamp(self) -> int:
        return self.stamp

    def GetTitle(self) -> str:
        return self.title

    def SummaryInfo(self, field: int) -> str:
        return self.created

    def GetBodies2(self, kind: int, visible_only: bool) -> Any:
        return tuple(self.bodies) or None

    def FeatureByName(self, name: str) -> Any:
        return self.features.get(name)

    def ClearSelection2(self, everything: bool) -> None:
        self.selected.clear()

    def GraphicsRedraw2(self) -> None:
        pass

    def ForceRebuild3(self, top_only: bool) -> bool:
        return True

    def GetRayIntersectionsPoints(self) -> list[float]:
        return self.ray[0]

    def GetRayIntersectionsTopology(self) -> list[Any]:
        return self.ray[1]


class TemporaryBody:
    """IBody2: a temporary body, shown or not."""

    def __init__(self, box: Any) -> None:
        self.box, self.shown = list(box), {}

    def Display3(self, model: Any, colour: int, option: int) -> int:
        self.shown = {"colour": colour, "selectable": option}
        return 0

    def Hide(self, model: Any) -> None:
        self.shown = {}


class TopologyHarness(
    SolidWorksTopologyMixin,
    SolidWorksEntityIdsMixin,
    SolidWorksPointMarksMixin,
    Harness,
):
    """The topology mixins plus the PyWin32Adapter members they use."""

    def __init__(self, part: Part | None) -> None:
        super().__init__(part)
        self.entity_ids = EntityIdRegistry()
        self.point_marks = []
        #: What IModeler.CreateBodyFromBox3 makes.
        self.make_mark: Any = TemporaryBody
        self.swApp = SimpleNamespace(
            GetDocuments=lambda: (self.currentModel,),
            GetModeler=lambda: SimpleNamespace(
                CreateBodyFromBox3=lambda box: self.make_mark(box)
            ),
        )
