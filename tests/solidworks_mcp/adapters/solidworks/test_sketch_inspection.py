"""Reading a sketch back and fully defining it (queue item 46).

Spec: tools/sketch-inspection.
"""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.solidworks import sketch_inspection
from solidworks_mcp.adapters.solidworks.sketch_inspection import (
    SolidWorksSketchInspectionMixin,
)

from .appearance_fakes import Harness


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)


def point(number: int, x: float, y: float, kind: int = 1) -> Any:
    """A sketch point, in mm."""
    return SimpleNamespace(
        GetID=lambda: (0, number), X=x / 1000, Y=y / 1000, Type=kind, Status=2
    )


def segment(kind: int, number: int, length: float = 10, **members: Any) -> Any:
    """A sketch segment; each place it has is given by its getter."""
    getters = {
        name: (lambda value=value: value)
        for name, value in members.items()
        if name.startswith("Get")
    }
    return SimpleNamespace(
        GetType=lambda: kind,
        GetID=lambda: (0, number),
        GetName=lambda: f"Line{number}",
        GetLength=lambda: length / 1000,
        ConstructionGeometry=False,
        Status=3,
        **getters,
    )


def line(number: int, start: Any, end: Any) -> Any:
    """A line between two points."""
    return segment(0, number, GetStartPoint2=start, GetEndPoint2=end)


def relation(kind: int, *entities: tuple[Any, int], dimension: Any = None) -> Any:
    """A relation between entities, each with its ``swSketchRelationEntityTypes_e``."""
    return SimpleNamespace(
        GetRelationType=lambda: kind,
        GetEntities=lambda: tuple(e for e, _ in entities),
        GetEntitiesType=lambda: tuple(what for _, what in entities),
        GetDisplayDimension=lambda: dimension,
    )


def shown(name: str, value: float) -> Any:
    """A display dimension holding a value in SI units."""
    return SimpleNamespace(
        GetDimension2=lambda _: SimpleNamespace(FullName=name, SystemValue=value)
    )


class Sketch:
    """A sketch; ``defines`` is what each ``FullyDefineSketch`` call returns."""

    def __init__(self, segments: Any = None, points: Any = None) -> None:
        self.segments, self.points = segments, points
        self.relations: list[Any] = []
        self.status = 2
        self.RelationManager = SimpleNamespace(
            GetRelations=lambda every: tuple(self.relations)
        )

    def GetSketchSegments(self) -> Any:
        return self.segments

    def GetSketchPoints2(self) -> Any:
        return self.points

    def GetConstrainedStatus(self) -> int:
        return self.status


class Scene(SolidWorksSketchInspectionMixin, Harness):
    """An adapter with a sketch open."""

    def __init__(self, sketch: Sketch) -> None:
        super().__init__(SimpleNamespace(ClearSelection2=lambda everything: None))
        self.sketch = sketch
        self.currentSketchManager: Any = SimpleNamespace(ActiveSketch=sketch)
        self._last_sketch_name = "Sketch1"
        self._sketch_entities: dict[str, Any] = {}

    def _register_sketch_entity(self, prefix: str, entity: Any) -> str:
        entity_id = f"{prefix}_{len(self._sketch_entities) + 1}"
        self._sketch_entities[entity_id] = entity
        return entity_id


async def read(scene: Scene, name: str | None = None) -> dict[str, Any]:
    """The listing."""
    result = await scene.list_sketch_entities(name)
    assert result.is_success, result.error
    return dict(result.data or {})


@pytest.mark.asyncio
async def test_each_side_of_a_rectangle_gets_its_own_id() -> None:
    a, b, c = point(1, 0, 0), point(2, 20, 0), point(3, 20, 10)
    scene = Scene(Sketch((line(1, a, b), line(2, b, c)), (a, b, c)))
    # What add_rectangle kept: other dispatches of the same two lines.
    scene._sketch_entities = {
        "Rectangle_1": (line(1, a, b), line(2, b, c)),
        "Constraint_2": object(),
    }

    first, again = await read(scene), await read(scene)

    assert first["entities"][0] == {
        "id": "Line_3",
        "part_of": "Rectangle_1",
        "type": "line",
        "start": [0, 0],
        "end": [20, 0],
        "length_mm": 10,
        "construction": False,
        "definition": "fully_defined",
    }
    assert (first["sketch"], first["definition"]) == ("Sketch1", "under_defined")
    assert again == first


@pytest.mark.asyncio
async def test_every_kind_of_entity() -> None:
    seam, middle = point(1, 5, 0), point(2, 0, 0)
    ends = {"GetStartPoint2": point(3, -8, 0), "GetEndPoint2": point(4, 8, 0)}
    same = {"GetStartPoint2": seam, "GetEndPoint2": seam}
    loose, owned, derived = point(9, 1, 2), middle, point(10, 3, 3, kind=6)
    scene = Scene(
        Sketch(
            (
                segment(1, 1, 31.4, **same, GetCenterPoint2=middle, GetRadius=0.005),
                segment(
                    2,
                    1,
                    **ends,
                    GetCenterPoint2=middle,
                    GetMajorPoint2=ends["GetEndPoint2"],
                    GetMinorPoint2=point(5, 0, 3),
                ),
                segment(3, 1, GetPoints2=(ends["GetStartPoint2"], seam)),
                segment(4, 1),
                segment(
                    5,
                    1,
                    **ends,
                    GetFocalPoint2=point(6, 0, 4),
                    GetApexPoint2=point(7, 0, 1),
                ),
            ),
            (loose, owned, derived),
        )
    )

    circle, ellipse, spline, text, parabola, dot = (await read(scene))["entities"]

    assert circle["closed"] and "start" not in circle
    assert (circle["center"], circle["radius_mm"]) == ([0, 0], 5)
    assert (ellipse["major"], ellipse["minor"]) == ([8, 0], [0, 3])
    assert (spline["start"], spline["end"]) == ([-8, 0], [5, 0])
    assert (text["type"], "length_mm" in text) == ("text", False)
    assert (parabola["focus"], parabola["vertex"]) == ([0, 4], [0, 1])
    assert dot == {
        "id": "Point_6",
        "type": "point",
        "at": [1, 2],
        "definition": "under_defined",
    }


@pytest.mark.asyncio
async def test_relations_name_what_they_tie_together() -> None:
    a, b = point(1, 0, 0), point(2, 20, 0)
    side = line(1, a, b)
    sketch = Sketch((side,), (a, b))
    sketch.relations = [
        relation(9, (a, 2), (point(1, 0, 0, kind=8), 2)),
        relation(9, (point(77, 4, 5), 2), (point(1, 0, 0, kind=10), 2)),
        relation(1, (side, 3), dimension=shown("D1@Sketch1@Part1", 0.02)),
        relation(2, (side, 3), (line(99, a, b), 3), dimension=shown("D2", math.pi / 4)),
        relation(999, (object(), 10)),
    ]
    outside = "something outside the sketch"

    rows = (await read(Scene(sketch)))["relations"]

    assert [row["entities"] for row in rows] == [
        ["Line_1.start", "origin"],
        ["point at [4.0, 5.0]", outside],
        ["Line_1"],
        ["Line_1", outside],
        [outside],
    ]
    assert rows[2] == {
        "type": "distance",
        "entities": ["Line_1"],
        "dimension": "D1@Sketch1@Part1",
        "value_mm": 20,
    }
    assert (rows[3]["value_deg"], rows[4]["type"]) == (45, "type 999")


@pytest.mark.asyncio
async def test_a_closed_sketch_goes_by_solidworks_names() -> None:
    a, b = point(1, 0, 0), point(2, 20, 0)
    closed = Sketch((line(1, a, b),), (a, b, point(3, 1, 1)))
    closed.status = 99
    scene = Scene(Sketch())
    feature = SimpleNamespace(
        GetTypeName2=lambda: "ProfileFeature", GetSpecificFeature2=lambda: closed
    )
    scene.currentModel.FeatureByName = {"Sketch0": feature}.get

    data = await read(scene, "Sketch0")

    assert data["entities"][0]["name"] == "Line1"
    assert data["entities"][1]["at"] == [1, 1]
    assert (data["definition"], scene._sketch_entities) == ("unknown", {})


@pytest.mark.asyncio
async def test_a_sketch_that_is_not_there() -> None:
    scene = Scene(Sketch())
    boss = SimpleNamespace(GetTypeName2=lambda: "Boss")
    scene.currentModel.FeatureByName = {"Boss1": boss}.get

    missing = await scene.list_sketch_entities("Nope")
    other = await scene.list_sketch_entities("Boss1")
    scene.currentSketchManager = None
    none_open = await scene.list_sketch_entities()
    scene.currentModel = None
    no_model = await scene.list_sketch_entities()

    assert "No sketch is called 'Nope'" in str(missing.error)
    assert "'Boss1' is not a sketch" in str(other.error)
    assert "No sketch is open" in str(none_open.error)
    assert no_model.error == "No active model"


class Defining:
    """``FullyDefineSketch`` answering with each status in turn."""

    def __init__(self, scene: Scene, *statuses: int) -> None:
        self.statuses = list(statuses)
        self.calls: list[tuple[Any, ...]] = []
        self.scene = scene
        scene.currentSketchManager.FullyDefineSketch = self

    def __call__(self, *args: Any) -> int:
        self.calls.append(args)
        status = self.statuses.pop(0)
        if not status:
            self.scene.sketch.status = 3
            self.scene.sketch.relations.append(relation(4))
        return status


@pytest.fixture
def loose(monkeypatch: pytest.MonkeyPatch) -> Scene:
    """An open sketch with one relation, not fully defined."""
    scene = Scene(Sketch())
    scene.sketch.relations = [relation(5)]
    scene.selected = []  # type: ignore[attr-defined]
    scene.named = scene.picked = True  # type: ignore[attr-defined]

    def by_name(name: str, kind: str, *place: Any) -> bool:
        scene.selected.append((name, kind, place[4]))  # type: ignore[attr-defined]
        return bool(scene.named)  # type: ignore[attr-defined]

    def itself(append: bool, mark: int) -> bool:
        scene.selected.append(("the point", mark))  # type: ignore[attr-defined]
        return bool(scene.picked)  # type: ignore[attr-defined]

    scene.currentModel.Extension = SimpleNamespace(SelectByID2=by_name)
    scene.redrawn = []  # type: ignore[attr-defined]
    scene.currentModel.GraphicsRedraw2 = lambda: scene.redrawn.append(  # type: ignore[attr-defined]
        scene.sketch.status
    )
    origin = SimpleNamespace(Select4=itself)
    monkeypatch.setattr(sketch_inspection, "_sketch_origin_point", lambda _: origin)
    monkeypatch.setattr(sketch_inspection, "entity_name", lambda _, name: name)
    monkeypatch.setattr(sketch_inspection, "_null_callout", lambda: None)
    monkeypatch.setattr(sketch_inspection, "_select_data", lambda adapter, mark: mark)
    return scene


@pytest.mark.asyncio
async def test_defining_a_sketch_says_what_it_added(loose: Scene) -> None:
    defining = Defining(loose, 0)

    result = await loose.sketch_fully_define(dimensions=False)

    assert result.data == {
        "before": "under_defined",
        "after": "fully_defined",
        "added": [{"type": "horizontal", "entities": []}],
        "fixed": [],
    }
    # Measured from the marked selection: no datum objects.
    assert defining.calls == [(True, True, 1023, False, 1, None, 1, None, -1, -1)]
    assert loose.selected == [  # type: ignore[attr-defined]
        ("Point1@Origin", "EXTSKETCHPOINT", 6)
    ]
    # Once it is defined, so the screen shows it.
    assert loose.redrawn == [3]  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_the_origin_is_found_whatever_its_point_is_called(loose: Scene) -> None:
    defining = Defining(loose, 0)
    loose.named = False  # type: ignore[attr-defined]

    result = await loose.sketch_fully_define()
    again = await loose.sketch_fully_define()
    loose.sketch.status = 2
    loose.picked = False  # type: ignore[attr-defined]
    neither = await loose.sketch_fully_define()

    assert result.is_success and len(defining.calls) == 1
    # Already defined: there was nothing to add.
    assert again.data["added"] == []
    assert loose.selected[1] == ("the point", 6)  # type: ignore[attr-defined]
    assert "did not select the origin" in str(neither.error)


@pytest.mark.asyncio
async def test_a_refusal_in_words(loose: Scene) -> None:
    Defining(loose, 7, 99)

    over = await loose.sketch_fully_define()
    odd = await loose.sketch_fully_define()
    loose.currentSketchManager = None
    none_open = await loose.sketch_fully_define()

    assert "already over-defined" in str(over.error)
    assert "status 99" in str(odd.error)
    assert none_open.error == "No active sketch"


@pytest.mark.asyncio
async def test_what_a_fix_holds_is_named(loose: Scene) -> None:
    a, b = point(1, 0, 0), point(2, 20, 0)
    side = line(1, a, b)
    loose.sketch.segments, loose.sketch.points = (side,), (a, b)
    loose.sketch.relations = [relation(17, (side, 3)), relation(74, (side, 3))]
    loose.sketch.status = 3

    result = await loose.sketch_fully_define()

    assert result.data is not None
    assert result.data["added"] == [] and result.data["fixed"] == ["Line_1"]


@pytest.mark.asyncio
async def test_a_fix_left_after_defining_is_named(loose: Scene) -> None:
    Defining(loose, 0)
    loose.sketch.relations = [relation(17, (point(77, 4, 5), 2))]

    result = await loose.sketch_fully_define()

    assert result.data is not None
    assert result.data["fixed"] == ["point at [4.0, 5.0]"]


def test_the_automatic_definition_never_adds_a_fix() -> None:
    # swSketchFullyDefineRelationType_e: ten bits, equal (1) to coincident (512);
    # there is no Fix bit to set (SolidWorks 2026 type library).
    assert sketch_inspection._EVERY_RELATION == sum(1 << bit for bit in range(10))
