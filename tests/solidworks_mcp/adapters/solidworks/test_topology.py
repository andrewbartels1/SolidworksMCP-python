"""Faces, edges, ray hits and selection by id on fake COM geometry (queue item 45).

Spec: tools/topology-queries. What SolidWorks returns is shaped by the probe of
2026-12-02 (design.md of the topology-queries change).
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import (
    ListEdgesParameters,
    ListFacesParameters,
    RayParameters,
    SelectionParameters,
)
from solidworks_mcp.adapters.solidworks import entity_refs, topology

from .topology_fakes import (
    Edge,
    Face,
    Feature,
    Part,
    Plane,
    Round,
    Saddle,
    Solid,
    TopologyHarness,
    block,
    line,
    rim,
)

BOSS = Feature("Boss-Extrude1", 10)


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging; arrays as they are."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(entity_refs, "byte_array", lambda ref: ref)
    monkeypatch.setattr(topology, "dispatch_array", list)
    monkeypatch.setattr(topology, "double_array", list)


async def faces(adapter: Any, **filters: Any) -> list[dict[str, Any]]:
    """The faces listed."""
    result = await adapter.list_faces(ListFacesParameters(**filters))
    assert result.is_success, result.error
    assert result.data["count"] == len(result.data["faces"])
    listed: list[dict[str, Any]] = result.data["faces"]
    return listed


async def edges(adapter: Any, **filters: Any) -> list[dict[str, Any]]:
    """The edges listed."""
    result = await adapter.list_edges(ListEdgesParameters(**filters))
    assert result.is_success, result.error
    listed: list[dict[str, Any]] = result.data["edges"]
    return listed


@pytest.mark.asyncio
async def test_a_blocks_six_faces() -> None:
    adapter = TopologyHarness(Part(block(BOSS)))

    listed = await faces(adapter)

    assert [f["id"] for f in listed] == ["F1", "F2", "F3", "F4", "F5", "F6"]
    assert sorted(f["area_mm2"] for f in listed) == [400] * 4 + [1600] * 2
    (top,) = await faces(adapter, side="top")
    assert top == {
        "id": next(f["id"] for f in listed if f["normal"] == [0, 1, 0]),
        "body": "Boss-Extrude1",
        "feature": "Boss-Extrude1",
        "type": "plane",
        "area_mm2": 1600,
        "point_mm": [0, 10, 0],
        "box_mm": [-20, 10, -20, 20, 10, 20],
        "normal": [0, 1, 0],
    }


@pytest.mark.asyncio
async def test_faces_of_one_body_and_a_cut_list() -> None:
    part = Part(block(BOSS), block(Feature("Boss2", 20), "Other"))
    adapter = TopologyHarness(part)

    assert {f["body"] for f in await faces(adapter, body="other")} == {"Other"}
    cut = await adapter.list_faces(ListFacesParameters(limit=4))
    assert (cut.data["count"], cut.data["total"], cut.data["truncated"]) == (
        4,
        12,
        True,
    )


def hole(feature: Feature = BOSS) -> Face:
    """A 6 mm hole's wall through the block."""
    return Face(
        b"wall",
        Round([0, 0, 0], 0.003),
        [-0.003, 0, -0.003, 0.003, 0.01, 0.003],
        feature,
        points=[[0.003, 0.005, 0]],
        reversed_=True,
    )


@pytest.mark.asyncio
async def test_a_holes_wall() -> None:
    adapter = TopologyHarness(Part(Solid("Body", [*block(BOSS).faces, hole()], [])))

    (wall,) = await faces(adapter, type="cylinder")

    assert (wall["radius_mm"], wall["axis"], wall["role"]) == (3, [0, 1, 0], "hole")
    assert "angle_deg" not in wall


@pytest.mark.asyncio
async def test_a_rounded_corner_is_a_fillet() -> None:
    # A corner drawn in the sketch: a quarter turn, smooth along both sides.
    r = 0.002
    corner = Face(
        b"corner",
        Round([0, 0, 0], r),
        [0, 0, 0, r, 0.01, r],
        BOSS,
        points=[[r * math.sqrt(0.5), 0.005, r * math.sqrt(0.5)]],
        turn=math.pi / 2,
    )
    side = Face(b"side", Plane([r, 0, 0], [1, 0, 0]), [r, 0, -0.01, r, 0.01, 0], BOSS)
    front = Face(b"front", Plane([0, 0, r], [0, 0, 1]), [-0.01, 0, r, 0, 0.01, r], BOSS)
    seams = [
        line(b"s1", [r, 0, 0], [r, 0.01, 0], [corner, side]),
        line(b"s2", [0, 0, r], [0, 0.01, r], [corner, front]),
    ]
    seams[0].tangent = [seams[1]]
    adapter = TopologyHarness(Part(Solid("Body", [corner, side, front], seams)))

    (found,) = await faces(adapter, type="cylinder")
    assert (found["role"], found["angle_deg"]) == ("fillet", 90)

    smooth = await edges(adapter, convexity="smooth")
    assert [e["dihedral_deg"] for e in smooth] == [180, 180]
    ids = {e["id"]: e["tangent_chain"] for e in smooth}
    assert sorted(len(chain) for chain in ids.values()) == [0, 1]
    assert next(chain[0] for chain in ids.values() if chain) in ids


class Arch(Plane):
    """ISurface: y = 0.012 - 30 x^2, the wall of the 2026-12-03 demo.

    Its tightest radius, 1 / 60 m, is at x = 0.
    """

    identity = 4006

    def EvaluateAtPoint(self, *point: float) -> list[float]:
        bend = 60 / (1 + (60 * point[0]) ** 2) ** 1.5
        return [0, 1, 0, 1, 0, 0, 0, 0, 1, bend, 0]

    def GetClosestPointOn(self, *point: float) -> list[float]:
        return [*point, 0, 0]


@pytest.mark.asyncio
async def test_a_freeform_faces_tightest_radius_is_found() -> None:
    """The largest triangles are the flat ends; the bend is between the small ones."""
    wall = Face(
        b"arch", Arch([0, 0, 0], [0, 1, 0]), [-0.02, 0, 0, 0.02, 0.012, 0.01], BOSS
    )
    triangles: list[float] = []
    for i in range(-100, 100):
        x, width = i * 2e-4, 1e-4 + abs(i) * 1e-6
        triangles += [x, 0.005, 0, x + width, 0.005, 0, x, 0.005, 0.01]
    wall.GetTessTriangles = lambda _: triangles  # type: ignore[method-assign]
    adapter = TopologyHarness(Part(Solid("Body", [wall], [])))

    (found,) = await faces(adapter, type="freeform")

    assert found["curvature"]["shape"] == "ridge"
    assert found["curvature"]["min_radius_mm"] == pytest.approx(16.667, rel=0.01)


@pytest.mark.asyncio
async def test_freeform_faces() -> None:
    spots = [[0.001 * i, 0, 0.001 * j] for i in range(2) for j in range(2)]
    saddle = Face(
        b"saddle", Saddle([0, 0, 0], [0, 1, 0]), [0, 0, 0, 1, 0, 1], BOSS, points=spots
    )
    ring = [[0.005 * math.cos(a), 0.001 * a, 0.005 * math.sin(a)] for a in range(5)]
    spline = Face(
        b"spline",
        Round([0, 0, 0], 0.005, identity=4006),
        [-0.005, 0, -0.005, 0.005, 0.01, 0.005],
        BOSS,
        points=ring,
    )
    flat = Saddle([0, 0, 0], [0, 1, 0])
    flat.EvaluateAtPoint = Plane.EvaluateAtPoint.__get__(flat)  # type: ignore[method-assign]
    level = Face(b"level", flat, [0, 0, 0, 1, 0, 1], BOSS, points=spots)
    adapter = TopologyHarness(Part(Solid("Body", [saddle, spline, level], [])))

    (free,) = await faces(adapter, type="freeform")
    assert free["curvature"] == {
        "shape": "saddle",
        "min_radius_mm": 10,
        "max_radius_mm": 10,
    }
    (wall,) = await faces(adapter, type="cylinder")
    assert (wall["fitted"], wall["role"], wall["radius_mm"]) == (True, "boss", 5)
    (plane,) = await faces(adapter, type="plane")
    assert (plane["fitted"], plane["normal"]) == (True, [0, 1, 0])


@pytest.mark.asyncio
async def test_a_blocks_twelve_edges() -> None:
    adapter = TopologyHarness(Part(block(BOSS)))

    listed = await edges(adapter)

    assert sorted(e["length_mm"] for e in listed) == [10] * 4 + [40] * 8
    assert {(e["convexity"], e["dihedral_deg"]) for e in listed} == {("convex", 90)}
    assert all(len(e["faces"]) == 2 and not e["closed"] for e in listed)
    (top,) = await faces(adapter, side="top")
    around = await edges(adapter, face=top["id"])
    assert len(around) == 4
    assert {e["start_mm"][1] for e in around} == {10}
    assert await edges(adapter, curve="circle") == []


@pytest.mark.asyncio
async def test_a_holes_rim_is_closed() -> None:
    body = block(BOSS)
    top = next(f for f in body.faces if f.surface.normal == [0, 1, 0])
    wall = hole()
    round_edge = rim(b"rim", [0, 0.01, 0], 0.003, [top, wall])
    # A sheet's boundary has one face, and some curves have no simple type.
    loose = Edge(b"loose", lambda u: [u, u * u, 0], [top, None], line=False)
    part = Part(Solid("Body", [*body.faces, wall], [round_edge, loose]))
    adapter = TopologyHarness(part)

    (found,) = await edges(adapter, curve="circle")
    assert found["closed"] is True
    assert "start_mm" not in found
    assert (found["radius_mm"], found["center_mm"]) == (3, [0, 10, 0])
    assert found["length_mm"] == pytest.approx(18.85, abs=0.01)
    assert found["angle_deg"] == 360
    assert "fitted" not in found
    (other,) = await edges(adapter, curve="other")
    assert "convexity" not in other


@pytest.mark.asyncio
async def test_a_rim_kept_as_a_curve_is_still_a_circle() -> None:
    """Seen live on 2026: one of a hole's two rims isn't stored as a circle."""
    body = block(BOSS)
    bottom = next(f for f in body.faces if f.surface.normal == [0, -1, 0])
    wall = hole()
    curve = rim(b"rim", [0, 0, 0], 0.003, [bottom, wall])
    curve.CircleParams, curve.length = None, 0.0188515
    # Across the wall at a slant: not a circle.
    slant = Edge(
        b"slant",
        lambda u: [0.003 * math.cos(u), 0.002 * u, 0.003 * math.sin(u)],
        [bottom, wall],
        line=False,
    )
    part = Part(Solid("Body", [*body.faces, wall], [curve, slant]))
    adapter = TopologyHarness(part)

    (found,) = await edges(adapter, curve="circle")
    assert (found["radius_mm"], found["center_mm"]) == (3, [0, 0, 0])
    assert (found["closed"], found["angle_deg"]) == (True, 360)
    assert found["fitted"] is True
    assert len(await edges(adapter, curve="other")) == 1


@pytest.mark.asyncio
async def test_a_ray_down_through_the_block() -> None:
    body = block(BOSS)
    part = Part(body)
    top, bottom = (
        next(f for f in body.faces if f.surface.normal == [0, way, 0])
        for way in (1, -1)
    )
    # As the probe read it, with a vertex added.
    part.ray = (
        [0, 0, 17, 0.005, 0.01, 0.005, 0, 1, 0]
        + [0, 0, 33, 0.005, 0, 0.005, 0, -1, 0]
        + [0, 0, 8, 0.005, -0.01, 0.005, 0, -1, 0],
        [top, bottom, None],
    )
    adapter = TopologyHarness(part)
    listed = {tuple(f["normal"]): f["id"] for f in await faces(adapter)}

    result = await adapter.list_ray_hits(
        RayParameters(origin=[5, 50, 5], direction=[0, -2, 0])
    )

    first, second, third = result.data["hits"]
    assert first == {
        "on": "face",
        "point_mm": [5, 10, 5],
        "distance_mm": 40,
        "enters": True,
        "exits": False,
        "id": listed[0, 1, 0],
    }
    assert (second["id"], second["exits"]) == (listed[0, -1, 0], True)
    assert third["on"] == "vertex" and "id" not in third


@pytest.mark.asyncio
async def test_a_hit_without_its_entity_has_no_id() -> None:
    """SolidWorks 2027 can name no entity for a hit, or return fewer than hits."""
    part = Part(block(BOSS))
    part.ray = (
        [0, 0, 17, 0.005, 0.01, 0.005, 0, 1, 0] + [0, 0, 33, 0.005, 0, 0.005, 0, -1, 0],
        [None],
    )
    adapter = TopologyHarness(part)

    result = await adapter.list_ray_hits(
        RayParameters(origin=[5, 50, 5], direction=[0, -1, 0])
    )

    first, second = result.data["hits"]
    assert first["on"] == second["on"] == "face"
    assert "id" not in first and "id" not in second
    assert second["distance_mm"] == 50


@pytest.mark.asyncio
async def test_selecting_by_id() -> None:
    part = Part(block(BOSS))
    adapter = TopologyHarness(part)
    first, second = (await edges(adapter))[:2]
    top = (await faces(adapter, side="top"))[0]["id"]

    one = await adapter.set_selection(SelectionParameters(ids=[first["id"]]))
    both = await adapter.set_selection(
        SelectionParameters(ids=[second["id"], top], append=True)
    )
    assert one.data == {"selected": [first["id"]], "count": 1}
    assert both.data["selected"] == [first["id"], second["id"], top]

    bad = await adapter.set_selection(SelectionParameters(ids=["E99", top, "F98"]))
    assert "E99 was never issued" in bad.error and "F98 was never" in bad.error
    assert len(part.selected) == 3  # left as it was

    part.selected.append((3, object()))  # a vertex: counted, but it has no id
    more = await adapter.set_selection(SelectionParameters(ids=[top], append=True))
    assert (len(more.data["selected"]), more.data["count"]) == (4, 5)

    cleared = await adapter.set_selection(SelectionParameters())
    assert cleared.data == {"selected": [], "count": 0}


@pytest.mark.asyncio
async def test_nothing_to_read() -> None:
    assert (await TopologyHarness(None).list_faces(ListFacesParameters())).error == (
        "No active model"
    )
    empty = await TopologyHarness(Part()).list_edges(ListEdgesParameters())
    assert "The part has no solid body" in (empty.error or "")
