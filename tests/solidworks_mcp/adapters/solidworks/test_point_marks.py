"""Marks on the part, on SolidWorks fakes (queue item 45). Spec: tools/topology-queries."""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import (
    ListEdgesParameters,
    ListFacesParameters,
    PointMarksParameters,
)
from solidworks_mcp.adapters.solidworks import entity_refs, point_marks

from .topology_fakes import Feature, Part, TemporaryBody, TopologyHarness, block


@pytest.fixture
def adapter(monkeypatch: pytest.MonkeyPatch) -> TopologyHarness:
    """The block, with no flagging and arrays passed as they are."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(entity_refs, "byte_array", lambda ref: ref)
    monkeypatch.setattr(point_marks, "double_array", lambda values: values)
    return TopologyHarness(Part(block(Feature("Boss-Extrude1", 10))))


async def marked(adapter: TopologyHarness, **what: Any) -> dict[str, Any]:
    """``set_point_marks``'s data."""
    result = await adapter.set_point_marks(PointMarksParameters(**what))
    assert result.is_success, result.error
    return result.data or {}


@pytest.mark.asyncio
async def test_a_face_an_edge_and_a_point(adapter: TopologyHarness) -> None:
    face = (await adapter.list_faces(ListFacesParameters(side="top"))).data["faces"][0]
    edge = (await adapter.list_edges(ListEdgesParameters())).data["edges"][0]

    data = await marked(adapter, ids=[face["id"], edge["id"]], points=[[0, 10, 0]])

    assert [(m.get("id"), m["color"], m["point_mm"]) for m in data["marks"]] == [
        (face["id"], "blue", face["point_mm"]),
        (edge["id"], "yellow", edge["start_mm"]),
        (edge["id"], "yellow", edge["end_mm"]),
        (None, "red", [0, 10, 0]),
    ]
    red = adapter.point_marks[-1].body
    assert red.shown == {"colour": 255, "selectable": 0}
    assert red.box[:6] == [0, 0.01, 0, 0, 0, 1]


@pytest.mark.asyncio
async def test_a_faces_mark_stays_put(adapter: TopologyHarness) -> None:
    """A later feature re-meshes the face; the mark moves only if it must."""

    async def top() -> dict[str, Any]:
        listed = await adapter.list_faces(ListFacesParameters(side="top"))
        return dict(listed.data["faces"][0])

    first = await top()
    solid = adapter.currentModel.bodies[0]
    face = next(f for f in solid.faces if f.surface.normal == [0, 1, 0])
    face.points = [[0.015, 0.01, 0.015]]
    assert (await marked(adapter, ids=[first["id"]]))["marks"][0]["point_mm"] == first[
        "point_mm"
    ]
    assert await top() == first

    face.box = [0.01, 0.01, 0.01, 0.02, 0.01, 0.02]  # cut away under the mark
    assert (await marked(adapter, ids=[first["id"]]))["marks"][0]["point_mm"] == [
        15,
        10,
        15,
    ]


@pytest.mark.asyncio
async def test_marks_are_replaced_kept_or_cleared(adapter: TopologyHarness) -> None:
    await marked(adapter, points=[[0, 0, 0]])
    first = adapter.point_marks[0].body
    await marked(adapter, points=[[1, 0, 0]], append=True)
    assert first.shown and len(adapter.point_marks) == 2

    bad = await adapter.set_point_marks(PointMarksParameters(ids=["F99"]))
    assert "F99 was never issued" in (bad.error or "")
    assert len(adapter.point_marks) == 2

    await marked(adapter, points=[[2, 0, 0]])
    assert not first.shown and len(adapter.point_marks) == 1

    assert (await marked(adapter)) == {"marks": [], "count": 0}
    assert adapter.point_marks == []


@pytest.mark.asyncio
async def test_marks_are_shown_again_once_the_part_changed(
    adapter: TopologyHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Else SolidWorks leaves the part undrawn after a feature is built."""
    await marked(adapter, points=[[0, 0, 0], [1, 0, 0]])
    calls: list[str] = []
    for name in ("Hide", "Display3"):
        monkeypatch.setattr(TemporaryBody, name, lambda *args, n=name: calls.append(n))
    part = adapter.currentModel

    adapter.refresh_point_marks()
    assert calls == []

    part.stamp += 1
    part.SketchManager.ActiveSketch = object()
    adapter.refresh_point_marks()
    assert calls == []

    part.SketchManager.ActiveSketch = None
    adapter.refresh_point_marks()
    adapter.refresh_point_marks()
    assert calls == ["Hide", "Hide", "Display3", "Display3"]


@pytest.mark.asyncio
async def test_solidworks_makes_no_mark(adapter: TopologyHarness) -> None:
    adapter.make_mark = lambda box: None

    result = await adapter.set_point_marks(PointMarksParameters(points=[[0, 0, 0]]))

    assert "SolidWorks made no mark at [0.0, 0.0, 0.0] mm" in (result.error or "")
