"""How a face or edge id is resolved on SolidWorks (queue item 45).

Spec: tools/entity-ids. Each case is one the probe of 2026-12-02 saw on
SolidWorks 2026 (design.md of the topology-queries change).
"""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import ListEdgesParameters, ListFacesParameters
from solidworks_mcp.adapters.solidworks import entity_refs
from solidworks_mcp.exceptions import InputRefused

from .topology_fakes import Face, Feature, Part, Plane, TopologyHarness, block, line


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging; a reference passed as its bytes."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(entity_refs, "byte_array", lambda ref: ref)


class Scene:
    """A block whose top face has an id."""

    def __init__(self) -> None:
        self.feature = Feature("Boss-Extrude1", 10)
        self.body = block(self.feature)
        self.part = Part(self.body)
        self.part.features["Boss-Extrude1"] = self.feature
        self.adapter = TopologyHarness(self.part)
        self.top = next(f for f in self.body.faces if f.surface.normal == [0, 1, 0])

    async def top_id(self) -> str:
        listed = await self.adapter.list_faces(ListFacesParameters(side="top"))
        return str(listed.data["faces"][0]["id"])

    def replace_top(self, *pieces: Face) -> None:
        """Cut into the top: the old reference resolves to the first piece."""
        self.body.faces.remove(self.top)
        for piece in pieces:
            piece.body = self.body
        self.body.faces.extend(pieces)
        self.part.old[self.top.ref] = pieces[0] if pieces else None

    def piece(self, ref: bytes, x1: float, x2: float, y: float = 0.01) -> Face:
        """A piece of the top between two x values."""
        plane = Plane([0, y, 0], [0, 1, 0])
        return Face(ref, plane, [x1, y, -0.02, x2, y, 0.02], self.feature)


@pytest.fixture
def scene() -> Scene:
    """The block."""
    return Scene()


@pytest.mark.asyncio
async def test_a_face_cut_into_keeps_its_id(scene: Scene) -> None:
    top = await scene.top_id()
    smaller = scene.piece(b"new bytes", -0.02, 0.015)
    scene.replace_top(smaller)

    assert scene.adapter.entity_by_id(top, "face") is smaller
    assert await scene.top_id() == top


@pytest.mark.asyncio
async def test_a_split_face_is_refused_not_re_pointed(scene: Scene) -> None:
    top = await scene.top_id()
    # SolidWorks hands back the left piece; the id's point is in the slot.
    scene.replace_top(
        scene.piece(b"left", -0.02, -0.005), scene.piece(b"right", 0.005, 0.02)
    )

    with pytest.raises(InputRefused, match=f"{top} no longer exists.*split"):
        scene.adapter.entity_by_id(top)
    assert await scene.top_id() != top


@pytest.mark.asyncio
async def test_a_split_edge_is_refused_a_shortened_one_is_not(scene: Scene) -> None:
    listed = await scene.adapter.list_edges(ListEdgesParameters(curve="line"))
    gone = scene.body.edges[0]
    edge_id = next(
        e["id"]
        for e in listed.data["edges"]
        if scene.adapter.entity_by_id(e["id"]) is gone
    )
    start, end = gone.path(0), gone.path(1)
    pieces = [
        line(b"one", start, gone.path(0.3), gone.faces),
        line(b"two", gone.path(0.7), end, gone.faces),
    ]
    for piece in pieces:
        piece.body = scene.body
    scene.body.edges[:1] = pieces
    scene.part.old[gone.ref] = pieces[0]

    with pytest.raises(InputRefused, match=f"{edge_id} no longer exists"):
        scene.adapter.entity_by_id(edge_id)

    # Only one piece left: the edge was cut short past its old middle.
    scene.body.edges.remove(pieces[1])
    assert scene.adapter.entity_by_id(edge_id) is pieces[0]


@pytest.mark.asyncio
async def test_a_covered_point_and_a_moved_face_keep_the_id(scene: Scene) -> None:
    top = await scene.top_id()
    # A boss stands where the id's point was: no other piece is on the plane.
    scene.replace_top(scene.piece(b"covered", 0.005, 0.02))
    assert scene.adapter.entity_by_id(top).ref == b"covered"

    # The block made taller: the whole face is somewhere else.
    scene.part.old[scene.top.ref] = scene.piece(b"higher", -0.02, 0.02, y=0.03)
    assert scene.adapter.entity_by_id(top).ref == b"higher"


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["suppressed", "rolled_back"])
async def test_a_suppressed_features_face(scene: Scene, state: str) -> None:
    top = await scene.top_id()
    scene.replace_top()
    setattr(scene.feature, state, True)

    with pytest.raises(InputRefused, match="Boss-Extrude1, which made it, is supp"):
        scene.adapter.entity_by_id(top)


@pytest.mark.asyncio
@pytest.mark.parametrize("in_tree", [True, False])
async def test_a_face_cut_away(scene: Scene, in_tree: bool) -> None:
    top = await scene.top_id()
    scene.replace_top()
    if not in_tree:
        scene.part.features.clear()

    with pytest.raises(InputRefused, match=f"{top} no longer exists"):
        scene.adapter.entity_by_id(top)


@pytest.mark.asyncio
async def test_a_save_as_keeps_the_ids(scene: Scene) -> None:
    top = await scene.top_id()
    scene.part.title = "Plate"

    assert scene.adapter.entity_by_id(top) is scene.top


@pytest.mark.asyncio
async def test_selecting_an_id(scene: Scene) -> None:
    top = await scene.top_id()

    assert scene.adapter.select_by_id(top, "face") is scene.top
    assert scene.part.selected == [(2, scene.top)]

    scene.part.selectable = False
    with pytest.raises(LookupError, match=f"would not select the face {top}"):
        scene.adapter.select_by_id(top)


def test_the_fakes_hold_no_surprises(scene: Scene) -> None:
    """An unknown id never reaches SolidWorks."""
    calls: list[Any] = []
    scene.part.Extension.GetObjectByPersistReference3 = lambda *a: calls.append(a)
    with pytest.raises(InputRefused, match="F1 was never issued"):
        scene.adapter.entity_by_id("F1")
    assert calls == []
