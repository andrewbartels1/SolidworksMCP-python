"""Faces and edges by id (queue item 45), checked on real SolidWorks.

1. Reading a 40 x 40 x 10 mm block: six faces, twelve outside edges at 90
   degrees, and a ray down through it. Then a hole, a round boss and a slot:
   each is told apart by role, and the slot's floor edges are inside corners.
2. Ids in use: sketch on a face, colour it, and find it again after a boss and
   a Save As. On purpose: a slot splits the face and one of its edges, and
   both ids are refused.
3. Fillets by id, last in the tree: four selected edges, then every edge round
   the top face by the face's id. The fillets are listed as such.
4. Freeform faces: a wall drawn with a spline, and a lofted vase.
5. A thread cut from a hole's rim that SolidWorks doesn't store as a circle.
6. Coloured marks on the part at faces, edges and points, and off again.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_topology.py::test_reading_a_block

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.shown_points import showing_picks
from tests.live.test_live_sw_appearance_and_reference import _block, _iso, _ok
from tests.live.test_live_sw_appearance_and_reference import _tools as _base_tools

pytestmark = pytest.mark.asyncio

_THROUGH = {"depth": 10, "end_condition": "ThroughAllBoth"}
_BOTTOM_VIEW = 6  # swStandardViews_e.swBottomView


async def _tools(adapter: Any) -> dict[str, Any]:
    """The modelling and topology tools, and the feature list."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.file_management import register_file_management_tools
    from solidworks_mcp.tools.topology import register_topology_tools

    tools = await _base_tools(adapter)
    mcp: Any = FastMCP("topology-live")
    await register_topology_tools(mcp, adapter, {})
    await register_file_management_tools(mcp, adapter, {})
    tools.update({t.name: t.fn for t in await mcp.list_tools()})
    return showing_picks(tools)


async def _circle(tools: dict[str, Any], x: float, y: float, radius: float) -> None:
    """A closed sketch on the Top Plane with one circle."""
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    circle = {"center_x": x, "center_y": y, "radius": radius}
    await _ok(await tools["add_circle"](circle))
    await _ok(await tools["exit_sketch"]())


async def _slot(tools: dict[str, Any], x1: float, x2: float) -> None:
    """A slot 5 mm deep across the whole top, from x1 to x2."""
    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    await _ok(await tools["add_rectangle"]({"x1": x1, "y1": 5, "x2": x2, "y2": 30}))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_cut_extrude"](_THROUGH))


async def _faces(tools: dict[str, Any], **filters: Any) -> list[dict[str, Any]]:
    listed: list[dict[str, Any]] = (await _ok(await tools["list_faces"](filters)))[
        "faces"
    ]
    return listed


async def _edges(tools: dict[str, Any], **filters: Any) -> list[dict[str, Any]]:
    listed: list[dict[str, Any]] = (await _ok(await tools["list_edges"](filters)))[
        "edges"
    ]
    return listed


async def test_reading_a_block(scratch: Any) -> None:
    """Faces, edges and a ray, then a hole, a boss and a slot told apart."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _block(tools, "topology")
    _iso(adapter)

    faces = await _faces(tools)
    evidence(
        "six flat faces: two of 1,600 mm², four of 400",
        [{k: f[k] for k in ("id", "type", "area_mm2", "normal")} for f in faces],
        call="list_faces()",
    )
    assert sorted(round(f["area_mm2"]) for f in faces) == [400] * 4 + [1600] * 2
    assert {f["type"] for f in faces} == {"plane"}

    edges = await _edges(tools)
    evidence(
        "twelve outside edges at 90 degrees",
        [
            (e["id"], e["length_mm"], e["convexity"], e["dihedral_deg"], e["faces"])
            for e in edges
        ],
        call="list_edges()",
    )
    assert len(edges) == 12
    assert {(e["convexity"], round(e["dihedral_deg"])) for e in edges} == {
        ("convex", 90)
    }

    call = {"origin": [5, 50, 5], "direction": [0, -1, 0]}
    ray = await _ok(await tools["list_ray_hits"](call))
    evidence(
        "a line straight down: in at y 10, out at y 0",
        ray["hits"],
        call=f"list_ray_hits({call})",
    )
    ids = {tuple(round(c) for c in f["normal"]): f["id"] for f in faces}
    assert [h["id"] for h in ray["hits"]] == [ids[0, 1, 0], ids[0, -1, 0]]
    assert [h["enters"] for h in ray["hits"]] == [True, False]

    await _circle(tools, 12, -12, 5)
    await _ok(await tools["create_extrusion"]({"depth": 20}))
    await _circle(tools, 0, 0, 3)
    await _ok(await tools["create_cut_extrude"](_THROUGH))
    await _slot(tools, -14, -8)
    _iso(adapter)
    walls = await _faces(tools, type="cylinder")
    evidence(
        "the hole and the boss told apart",
        [{k: f.get(k) for k in ("id", "role", "radius_mm", "axis")} for f in walls],
        call="list_faces({'type': 'cylinder'})",
    )
    assert {f["role"]: round(f["radius_mm"], 3) for f in walls} == {
        "hole": 3,
        "boss": 5,
    }
    assert not any("angle_deg" in f for f in walls)  # both are full walls

    rims = [
        e for e in await _edges(tools, curve="circle") if round(e["radius_mm"], 3) == 3
    ]
    evidence(
        "the hole's two rims are full circles (SolidWorks may keep one as a curve)",
        [(e["id"], e["center_mm"], e["radius_mm"], e.get("fitted")) for e in rims],
        call="list_edges({'curve': 'circle'}), radius 3",
    )
    assert [(e["closed"], round(e["angle_deg"])) for e in rims] == [(True, 360)] * 2

    inside = await _edges(tools, convexity="concave", curve="line")
    evidence(
        "the slot's two floor edges are inside corners, 270 degrees",
        [(e["id"], e["start_mm"], e["end_mm"], e["dihedral_deg"]) for e in inside],
        call="list_edges({'convexity': 'concave', 'curve': 'line'})",
    )
    assert [round(e["dihedral_deg"]) for e in inside] == [270, 270]


async def test_ids_in_use(scratch: Any, tmp_path: Path) -> None:
    """An id survives a boss and a Save As, and is refused once split."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _block(tools, "topology_ids")
    (top,) = await _faces(tools, side="top")
    face = top["id"]
    front = next(
        e["id"]
        for e in await _edges(tools, face=face)
        if round(e["start_mm"][2]) == round(e["end_mm"][2]) == 20
    )
    # Away from the middle and from the point the face was listed with.
    slot = sorted((0.0, top["point_mm"][0]))
    boss_x = -14 if slot[1] > 0 else 14

    sketch = await _ok(await tools["create_sketch"]({"face_id": face}))
    await _ok(
        await tools["add_circle"]({"center_x": boss_x, "center_y": 0, "radius": 3})
    )
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 8}))
    call = {"face_id": face, "color": "#1f77b4"}
    await _ok(await tools["set_appearance"](call))
    _iso(adapter)
    again = [f["id"] for f in await _faces(tools, side="top")]
    evidence(
        f"a boss drawn on {face}, then {face} coloured: same id, same face",
        {"sketch": sketch["message"], "top faces now": again},
        call=f"set_appearance({call})",
    )
    assert face in again and len(again) == 2

    path = tmp_path / "topology_ids.SLDPRT"
    scratch.written_files.append(str(path))
    saved = await adapter.save_file(str(path))
    assert saved.is_success, saved.error
    shown = await _ok(await tools["get_appearance"]({"face_id": face}))
    evidence(
        f"after a Save As, {face} still works",
        shown["appearance"],
        call=f"get_appearance({{'face_id': '{face}'}})",
    )
    assert shown["appearance"]["hex"] == "#1f77b4"

    # On purpose: the slot cuts the face and its front edge in two.
    await _slot(tools, slot[0] - 2, slot[1] + 2)
    _iso(adapter)
    for entity in (face, front):
        refused = await tools["set_selection"]({"ids": [entity]})
        evidence(
            f"{entity} was split by the slot: refused, not guessed",
            refused,
            call=f"set_selection({{'ids': ['{entity}']}})",
        )
        assert refused["status"] == "error", refused
        assert refused["error_type"] == "invalid_input"
        assert f"{entity} no longer exists" in refused["message"]
    now = [f["id"] for f in await _faces(tools, side="top")]
    evidence("listing again gives each piece its own id", now)
    assert face not in now


async def test_fillets_by_id(scratch: Any) -> None:
    """Fillet selected edges, then a whole face's edges, and read them back."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _block(tools, "topology_fillets")
    upright = [
        e["id"] for e in await _edges(tools) if abs(round(e["direction"][1])) == 1
    ]
    call: dict[str, Any] = {"ids": upright}
    picked = await _ok(await tools["set_selection"](call))
    evidence("the four upright edges selected", picked, call=f"set_selection({call})")
    assert sorted(picked["selected"]) == sorted(upright) and len(upright) == 4

    await _ok(await tools["add_fillet"]({"radius": 5}))
    _iso(adapter)
    corners = await _faces(tools, type="cylinder")
    evidence(
        "four 5 mm fillets of 90 degrees",
        [
            {k: f.get(k) for k in ("id", "role", "radius_mm", "angle_deg")}
            for f in corners
        ],
        call="add_fillet({'radius': 5})",
    )
    assert [
        (f["role"], round(f["radius_mm"], 3), round(f["angle_deg"])) for f in corners
    ] == [("fillet", 5, 90)] * 4

    (top,) = await _faces(tools, side="top")
    call = {"radius": 1, "edge_names": [top["id"]]}
    await _ok(await tools["add_fillet"](call))
    _iso(adapter)
    (top,) = await _faces(tools, side="top")
    loop = await _edges(tools, face=top["id"])
    evidence(
        "every edge round the top face rounded; each lists its tangent chain",
        [(e["id"], e["convexity"], e["tangent_chain"]) for e in loop],
        call=f"add_fillet({call})",
    )
    assert len(loop) == 8
    assert all(e["convexity"] == "smooth" and e["tangent_chain"] for e in loop)


async def test_freeform_faces(scratch: Any) -> None:
    """A wall bent one way, its radius known, and a vase curved both ways."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _ok(await tools["create_part"]({"name": "topology_freeform"}))
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    points = [{"x": -20, "y": 0}, {"x": 0, "y": 12}, {"x": 20, "y": 0}]
    await _ok(await tools["add_spline"]({"points": points}))
    await _ok(await tools["add_line"]({"x1": -20, "y1": 0, "x2": 20, "y2": 0}))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 10}))

    # The vase: three circles, the middle one smaller and off to one side.
    profiles = []
    for height, x, radius in ((0, 60, 15), (20, 64, 8), (40, 60, 15)):
        plane = "Top"
        if height:
            made = await _ok(
                await tools["create_reference_plane"](
                    {"reference": "Top Plane", "offset": height}
                )
            )
            plane = made["plane"]["name"]
        sketch = await _ok(await tools["create_sketch"]({"plane": plane}))
        profiles.append(sketch["sketch"]["name"])
        circle = {"center_x": x, "center_y": 0, "radius": radius}
        await _ok(await tools["add_circle"](circle))
        await _ok(await tools["exit_sketch"]())
    loft = await _ok(await tools["create_loft"]({"profiles": profiles}))
    _iso(adapter)

    found = await _faces(tools, type="freeform")
    vase = [f for f in found if f["feature"] == loft["loft"]["name"]]
    (wall,) = [f for f in found if f not in vase]
    await _ok(await tools["set_point_marks"]({"ids": [f["id"] for f in found]}))
    evidence(
        "the spline wall bends one way; its tightest radius is 16.67 mm, at the peak",
        wall,
        call="list_faces({'type': 'freeform'})",
    )
    assert wall["curvature"]["shape"] == "ridge"
    assert wall["curvature"]["min_radius_mm"] == pytest.approx(50 / 3, rel=0.03)

    evidence("the vase's side curves both ways", vase)
    assert vase and {f["curvature"]["shape"] for f in vase} <= {"saddle", "mixed"}
    assert 4 < min(f["curvature"]["min_radius_mm"] for f in vase) < 9


async def test_a_thread_from_a_curved_rim(scratch: Any) -> None:
    """A rim SolidWorks keeps as a curve is refused; the hole's other rim threads."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.threads import register_thread_tools

    adapter = scratch.adapter
    tools = await _tools(adapter)
    mcp: Any = FastMCP("topology-threads")
    await register_thread_tools(mcp, adapter, {})
    added = {t.name: t.fn for t in await mcp.list_tools()}
    mark = {"set_point_marks": tools["set_point_marks"]}
    tools.update(showing_picks({**added, **mark}))
    await _block(tools, "topology_thread")
    await _circle(tools, 0, 0, 2.5)
    await _ok(await tools["create_cut_extrude"](_THROUGH))
    _iso(adapter)

    rims = await _edges(tools, curve="circle")
    evidence(
        "both rims of a 5 mm hole; the fitted one isn't stored as a circle",
        [(e["id"], e["center_mm"], e["radius_mm"], e.get("fitted")) for e in rims],
        call="list_edges({'curve': 'circle'})",
    )
    assert len(rims) == 2
    curved = [e["id"] for e in rims if e.get("fitted")]
    if not curved:
        pytest.skip("SolidWorks stored both rims as circles; nothing to prove")

    (good,) = [e["id"] for e in rims if not e.get("fitted")]
    call = {"kind": "internal", "size": "M6x1.0", "length": 6}
    refused = await tools["create_thread"]({**call, "edge_id": curved[0]})
    evidence("on purpose, a thread from the fitted rim is refused", refused)
    assert refused["error_type"] == "invalid_input"
    assert "other rim" in refused["message"]

    call["edge_id"] = good
    made = await _ok(await tools["create_thread"](call))
    evidence(
        "an M6 thread cut from the hole's other rim",
        made["thread"],
        call=f"create_thread({call})",
    )
    assert made["thread"]["volume_change"] < 0

    # From below, SolidWorks's own pick takes this point for the other rim.
    removed = await adapter.delete_feature(made["thread"]["name"])
    assert removed.is_success, removed.error
    adapter.currentModel.ShowNamedView2("", _BOTTOM_VIEW)
    del call["edge_id"]
    call["edge_point"] = [0, 10, 2.5]
    again = await _ok(await tools["create_thread"](call))
    _iso(adapter)
    evidence(
        "the same thread by a point on that rim, picked with the part seen from below",
        again["thread"],
        call=f"create_thread({call})",
    )
    assert again["thread"]["volume_change"] == pytest.approx(
        made["thread"]["volume_change"], rel=0.01
    )


async def _contents(tools: dict[str, Any]) -> dict[str, list[str]]:
    """The names of the part's features and of its solid bodies."""
    features = await _ok(await tools["list_features"]({}))
    bodies = await _ok(await tools["list_bodies"]())
    return {
        "features": [f["name"] for f in features["features"]],
        "bodies": [b["name"] for b in bodies["bodies"]],
    }


async def test_points_shown(scratch: Any) -> None:
    """Marks on a face, an edge, a rim and a point; the part itself unchanged."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _block(tools, "topology_marks")
    await _circle(tools, 0, 0, 3)
    await _ok(await tools["create_cut_extrude"](_THROUGH))
    _iso(adapter)
    before = await _contents(tools)
    (top,) = await _faces(tools, side="top")
    edges = await _edges(tools, face=top["id"])
    rim = next(e["id"] for e in edges if e["curve"] == "circle")
    line = next(e["id"] for e in edges if e["curve"] == "line")

    call: dict[str, Any] = {"ids": [top["id"], line, rim], "points": [[15, 10, 15]]}
    shown = await _ok(await tools["set_point_marks"](call))
    evidence(
        "blue on the top face, yellow at an edge's ends, green at the hole's "
        "centre, red at a given point",
        shown["marks"],
        call=f"set_point_marks({call})",
    )
    assert [m["color"] for m in shown["marks"]] == [
        "blue",
        "yellow",
        "yellow",
        "green",
        "red",
    ]

    await _ok(await tools["rebuild_model"]())
    after = await _contents(tools)
    evidence(
        "after a rebuild: are the marks still there? The part has no new feature or body",
        after,
    )
    assert after == before

    # On purpose: an id that was never issued.
    refused = await tools["set_point_marks"]({"ids": ["F999"]})
    evidence("an unknown id is refused, and the marks stay", refused)
    assert refused["error_type"] == "invalid_input", refused

    cleared = await _ok(await tools["set_point_marks"]({"clear": True}))
    evidence("the marks removed", cleared, call="set_point_marks({'clear': True})")
    assert cleared["count"] == 0
