"""The inputs of the beta tools no other live test uses, on real SolidWorks.

A tool is stable when every input is checked live with no known fault
(``tools/support_levels.py``). Each test here takes one family of beta tools
through the options its own demo leaves at their defaults, with values worked
out by hand:

1.  Helices: each way to define one, clockwise, reversed, tapered, flat.
2.  Swept cuts: a round groove with no profile sketch, and a twist.
3.  Revolved cuts: a named sketch, a named axis, a part turn, the other way.
4.  A lofted cut that follows a guide curve.
5.  Domes: into the part by a point on the face, and half an ellipsoid.
6.  A blind hole's faces deleted and filled.
7.  A feature moved before another; the rollback bar before a feature.
8.  Bodies: turned about a point, scaled per axis about the origin and about
    their middle, split by a sketch, deleted.
9.  Transparency, and an appearance read by feature and by body.
10. The bounding box with and without a hidden body.
11. Every orientation and display mode; a section the other way.
12. Sketches defined by relations only and by dimensions only; a curve with
    both x and y given.
13. Listings by body and with a limit; selections and marks added and cleared.
14. A left-hand thread, a short undercut, an inch lead-in, a fade in a hole.
15. An inch thread size added and cut.
16. Design rules with every limit replaced, and pulled along x.
17. A sheet by paper size and projection.
18. A cone, a sphere, a torus and an elliptical edge, each found by its type.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_tool_options.py::test_helix_options

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import cmath
import math
from pathlib import Path
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _block, _iso, _ok
from tests.live.test_live_sw_threads import made_profiles  # noqa: F401 - a fixture
from tests.live.test_live_sw_topology import _edges, _faces

pytestmark = [pytest.mark.asyncio, pytest.mark.timeout(1200)]

_THROUGH = {"depth": 10, "end_condition": "ThroughAllBoth"}
_BLOCK_MM3 = 16000.0


async def _tools(adapter: Any) -> dict[str, Any]:
    """Every tool the server has; name -> fn."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools import register_tools

    mcp: Any = FastMCP("options-live")
    await register_tools(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


async def _sketch(
    tools: dict[str, Any], where: dict[str, Any], *shapes: tuple[str, dict[str, Any]]
) -> str:
    """A closed sketch of ``(tool, arguments)`` shapes; its name."""
    made = await _ok(await tools["create_sketch"](where))
    for tool, arguments in shapes:
        await _ok(await tools[tool](arguments))
    closed = await _ok(await tools["exit_sketch"]())
    return str(closed.get("sketch", {}).get("name") or made["sketch"]["name"])


def _circle(radius: float, x: float = 0, y: float = 0) -> tuple[str, dict[str, Any]]:
    return "add_circle", {"center_x": x, "center_y": y, "radius": radius}


def _rectangle(
    x1: float, y1: float, x2: float, y2: float
) -> tuple[str, dict[str, Any]]:
    return "add_rectangle", {"x1": x1, "y1": y1, "x2": x2, "y2": y2}


def _line(x1: float, y1: float, x2: float, y2: float) -> tuple[str, dict[str, Any]]:
    return "add_line", {"x1": x1, "y1": y1, "x2": x2, "y2": y2}


async def _rod(
    tools: dict[str, Any], name: str, radius: float = 10, length: float = 40
) -> None:
    """A rod on the Top plane, from y = 0 to its length."""
    await _ok(await tools["create_part"]({"name": name}))
    await _sketch(tools, {"plane": "Top"}, _circle(radius))
    await _ok(await tools["create_extrusion"]({"depth": length}))


async def _mass(tools: dict[str, Any]) -> tuple[float, list[float]]:
    """The part's volume, mm³, and its centre of mass, mm."""
    mass = (await _ok(await tools["get_mass_properties"]()))["mass_properties"]
    centre = mass["center_of_mass"]
    return float(mass["volume"]["value"]), [float(centre[a]) for a in "xyz"]


async def _first_hit(
    tools: dict[str, Any], origin: list[float], direction: list[float]
) -> list[float]:
    """Where a ray first meets the part, mm."""
    ray = {"origin": origin, "direction": direction}
    hits = (await _ok(await tools["list_ray_hits"](ray)))["hits"]
    return [float(v) for v in hits[0]["point_mm"]]


async def _refused(
    tools: dict[str, Any], tool: str, call: dict[str, Any], label: str
) -> None:
    """A call made wrong on purpose is refused as bad input."""
    reply = await tools[tool](call)
    evidence(label, reply, call=f"{tool}({call})")
    assert reply["status"] == "error", reply
    assert reply["error_type"] == "invalid_input", reply


async def test_helix_options(scratch: Any) -> None:
    """Each pair of values, and each way a helix can wind, checked by its end point."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "helix_options"}))

    async def helix(label: str, **options: Any) -> dict[str, Any]:
        base = await _sketch(tools, {"plane": "Top"}, _circle(10))
        call = {"sketch": base, **options}
        made: dict[str, Any] = (await _ok(await tools["create_helix"](call)))["helix"]
        _iso(scratch.adapter)
        evidence(label, made, call=f"create_helix({call})")
        return made

    turns = await helix(
        "30 mm in 10 turns: a 3 mm pitch",
        defined_by="height_and_revolutions",
        height=30,
        revolutions=10,
    )
    assert turns["pitch_mm"] == pytest.approx(3)
    assert turns["end_point_mm"][1] == pytest.approx(30, abs=1e-3)

    by_pitch = {"defined_by": "pitch_and_revolutions", "pitch": 3, "revolutions": 2.25}
    plain = await helix("two and a quarter turns: 6.75 mm tall", **by_pitch)
    assert plain["height_mm"] == pytest.approx(6.75)
    assert plain["end_point_mm"][1] == pytest.approx(6.75, abs=1e-3)

    clockwise = await helix(
        "clockwise: it ends on the opposite side", **by_pitch, clockwise=True
    )
    assert clockwise["start_point_mm"] == pytest.approx(
        plain["start_point_mm"], abs=1e-3
    )
    for axis in (0, 2):
        assert clockwise["end_point_mm"][axis] == pytest.approx(
            -plain["end_point_mm"][axis], abs=1e-3
        )

    down = await helix("reversed: it grows downwards", **by_pitch, reverse=True)
    assert down["end_point_mm"][1] == pytest.approx(-6.75, abs=1e-3)

    change = 20 * math.tan(math.radians(10))
    for outward in (False, True):
        cone = await helix(
            "a 10 degree taper, " + ("wider" if outward else "narrower"),
            height=20,
            pitch=5,
            taper_angle=10,
            taper_outward=outward,
        )
        x, y, z = cone["end_point_mm"]
        assert y == pytest.approx(20, abs=1e-2)
        assert math.hypot(x, z) == pytest.approx(
            10 + (change if outward else -change), abs=1e-2
        )

    flat = await helix(
        "a flat spiral, 5 turns 3 mm apart: it ends 25 mm out",
        defined_by="spiral",
        pitch=3,
        revolutions=5,
    )
    x, y, z = flat["end_point_mm"]
    assert y == pytest.approx(0, abs=1e-3)
    assert math.hypot(x, z) == pytest.approx(25, abs=1e-2)
    assert flat["length_mm"] == pytest.approx(math.pi * 5 * (20 + 15), rel=5e-3)

    lacking = {"sketch": "Sketch1", "defined_by": "spiral", "pitch": 3}
    await _refused(
        tools, "create_helix", lacking, "a spiral without its turns is refused"
    )


async def test_cut_sweep_options(scratch: Any) -> None:
    """A round groove along the top, then a square hole twisted by 45 degrees."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "round_groove")
    lid = await _ok(
        await tools["create_reference_plane"]({"reference": "Top Plane", "offset": 10})
    )
    path = await _sketch(tools, {"plane": lid["plane"]["name"]}, _line(-20, 0, 20, 0))
    call: dict[str, Any] = {"path": path, "circular_profile_diameter": 6}
    groove = (await _ok(await tools["create_cut_sweep"](call)))["cut_sweep"]
    _iso(scratch.adapter)
    evidence(
        "a 6 mm round groove, no profile sketch: 40 x 9 pi / 2 = 565.5 mm³",
        groove,
        call=f"create_cut_sweep({call})",
    )
    assert groove["volume_change"] == pytest.approx(-180 * math.pi, rel=1e-3)

    await _block(tools, "twisted_hole")
    path = await _sketch(tools, {"plane": "Front"}, _line(0, 0, 0, 10))
    square = await _sketch(tools, {"plane": "Top"}, _rectangle(-5, -5, 5, 5))
    call = {
        "path": path,
        "profile": square,
        "twist_along_path": True,
        "twist_angle": 45,
    }
    hole = (await _ok(await tools["create_cut_sweep"](call)))["cut_sweep"]
    _iso(scratch.adapter)
    (top,) = await _faces(tools, side="top")
    corners = [
        e["start_mm"]
        for e in await _edges(tools, face=top["id"])
        if max(abs(e["start_mm"][0]), abs(e["start_mm"][2])) < 15
    ]
    reach = max(abs(corner[0]) for corner in corners)
    evidence(
        "a 10 mm square hole turned 45 degrees on its way up: 1000 mm³, and at the "
        "top a corner 7.07 mm out along x",
        {**hole, "corner_x_mm": reach},
        call=f"create_cut_sweep({call})",
    )
    assert hole["volume_change"] == pytest.approx(-1000, rel=1e-2)
    assert reach == pytest.approx(5 * math.sqrt(2), rel=1e-2)


async def test_cut_revolve_options(scratch: Any) -> None:
    """A quarter groove each way round, then a whole one about a named axis."""
    tools = await _tools(scratch.adapter)
    whole = 108 * math.pi  # pi x (100 - 64) x 3 mm

    centres = []
    for reverse in (False, True):
        await _rod(tools, "quarter_reversed" if reverse else "quarter_groove")
        groove = await _sketch(
            tools,
            {"plane": "Front"},
            _rectangle(8, 18, 12, 21),
            ("add_centerline", {"x1": 0, "y1": 0, "x2": 0, "y2": 40}),
        )
        # A later sketch, so the groove's has to be found by its name.
        await _sketch(tools, {"plane": "Front"}, _circle(2, 40, 0))
        call: dict[str, Any] = {"sketch_name": groove, "angle": 90}
        if reverse:
            call["reverse_direction"] = True
        cut = (await _ok(await tools["create_cut_revolve"](call)))["cut_revolve"]
        _iso(scratch.adapter)
        _, centre = await _mass(tools)
        evidence(
            "a quarter turn" + (" the other way" if reverse else "") + ": 84.8 mm³",
            {**cut, "center_of_mass_mm": centre},
            call=f"create_cut_revolve({call})",
        )
        assert cut["sketch"] == groove
        assert cut["volume_change"] == pytest.approx(-whole / 4, rel=1e-3)
        centres.append(centre)
    assert centres[0][2] == pytest.approx(-centres[1][2], rel=1e-3)
    assert abs(centres[0][2]) > 1e-4

    await _rod(tools, "groove_by_axis")
    axis = (await _ok(await tools["create_axis"]({"reference": "y"})))["axis"]["name"]
    groove = await _sketch(tools, {"plane": "Front"}, _rectangle(8, 18, 12, 21))
    call = {"sketch_name": groove, "axis_entity": axis}
    cut = (await _ok(await tools["create_cut_revolve"](call)))["cut_revolve"]
    _iso(scratch.adapter)
    evidence(
        "a whole turn about a reference axis: 339.3 mm³",
        cut,
        call=f"create_cut_revolve({call})",
    )
    assert cut["volume_change"] == pytest.approx(-whole, rel=1e-3)


async def test_a_funnel_that_follows_a_curve(scratch: Any) -> None:
    """The funnel's wall goes through the guide's middle point, 6 mm out at half height."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "guided_funnel")
    lid = await _ok(
        await tools["create_reference_plane"]({"reference": "Top Plane", "offset": 10})
    )
    small = await _sketch(tools, {"plane": "Top"}, _circle(5))
    large = await _sketch(tools, {"plane": lid["plane"]["name"]}, _circle(10))
    bend = {
        "kind": "three_point",
        "start_x": 5,
        "start_y": 0,
        "end_x": 10,
        "end_y": 10,
        "through_x": 6,
        "through_y": 5,
    }
    guide = await _sketch(tools, {"plane": "Front"}, ("add_arc", bend))

    call = {"profiles": [small, large], "guide_curves": [guide]}
    cut = (await _ok(await tools["create_cut_loft"](call)))["cut_loft"]
    _iso(scratch.adapter)
    # From just off the axis, along the guide's own plane. Straight sides would
    # be 7.5 mm out here.
    wall = await _first_hit(tools, [0, 5, 0.01], [1, 0, 0])
    evidence(
        "a funnel along a curved guide: its wall is 6 mm out at half height",
        {**cut, "wall_mm": wall},
        call=f"create_cut_loft({call})",
    )
    assert wall[0] == pytest.approx(6, abs=0.05)
    assert cut["volume_change"] < 0


async def test_dome_options(scratch: Any) -> None:
    """A rod's top sunk by 4 mm, and its bottom capped with half an ellipsoid."""
    tools = await _tools(scratch.adapter)
    await _rod(tools, "domes")

    call: dict[str, Any] = {"face_point": [0, 40, 0], "height": 4, "concave": True}
    sunk = (await _ok(await tools["add_dome"](call)))["dome"]
    _iso(scratch.adapter)
    floor = await _first_hit(tools, [0.5, 100, 0.5], [0, -1, 0])
    evidence(
        "the top sunk by 4 mm",
        {**sunk, "deepest_mm": floor},
        call=f"add_dome({call})",
    )
    assert floor[1] == pytest.approx(36, abs=0.05)
    # More than a cone of that depth, no more than half an ellipsoid.
    assert 400 * math.pi / 3 < -sunk["volume_change"] < 800 * math.pi / 3 * 1.001

    call = {"face_point": [0, 0, 0], "height": 4, "elliptical": True}
    cap = (await _ok(await tools["add_dome"](call)))["dome"]
    _iso(scratch.adapter)
    evidence(
        "the bottom capped with half an ellipsoid: 2/3 x pi x 100 x 4 = 837.8 mm³",
        cap,
        call=f"add_dome({call})",
    )
    assert cap["volume_change"] == pytest.approx(800 * math.pi / 3, rel=5e-3)


async def test_a_blind_hole_filled(scratch: Any) -> None:
    """The hole's wall and floor replaced by one flat face: a whole block."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "hole_filled")
    (top,) = await _faces(tools, side="top")
    await _sketch(tools, {"face_id": top["id"]}, _circle(6))
    await _ok(await tools["create_cut_extrude"]({"depth": 5}))
    _iso(scratch.adapter)
    (wall,) = await _faces(tools, type="cylinder")
    floor = min(await _faces(tools, side="top"), key=lambda f: f["area_mm2"])
    evidence("a blind hole, 12 mm across and 5 mm deep", [wall, floor])

    call = {"faces": [wall["id"], floor["id"]], "fill": True}
    filled = (await _ok(await tools["delete_faces"](call)))["feature"]
    _iso(scratch.adapter)
    evidence(
        "its two faces deleted and the gap filled: 16000 mm³ again",
        filled,
        call=f"delete_faces({call})",
    )
    assert filled["volume_after"] == pytest.approx(_BLOCK_MM3, rel=1e-3)
    assert not await _faces(tools, type="cylinder")


async def test_before_a_feature(scratch: Any) -> None:
    """The bar put before the boss, then a shell of both moved before it."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "before")
    await _sketch(tools, {"plane": "Top"}, _rectangle(20, -10, 40, 10))
    boss = (await _ok(await tools["create_extrusion"]({"depth": 20})))["extrusion"][
        "name"
    ]

    call: dict[str, Any] = {"feature": boss, "before": True}
    back = await _ok(await tools["set_rollback_bar"](call))
    _iso(scratch.adapter)
    volume, _ = await _mass(tools)
    evidence(
        "the bar before the boss: only the block",
        {**back, "volume_mm3": volume},
        call=f"set_rollback_bar({call})",
    )
    assert boss in back["rolled_back"]
    assert volume == pytest.approx(_BLOCK_MM3, rel=1e-4)
    end = await _ok(await tools["set_rollback_bar"]())
    assert end["rolled_back"] == []

    shell = (await _ok(await tools["create_shell"]({"thickness": 2})))["shell"]["name"]
    volume, _ = await _mass(tools)
    evidence("a shell after both: both are hollow", {"volume_mm3": volume})
    assert volume == pytest.approx(11744, rel=1e-3)

    call = {"name": shell, "target": boss, "before": True}
    moved = await _ok(await tools["move_feature"](call))
    _iso(scratch.adapter)
    volume, _ = await _mass(tools)
    evidence(
        "the shell before the boss: the boss is solid. 16000 - 7776 + 8000 = 16224 mm³",
        {**moved["move"], "volume_mm3": volume},
        call=f"move_feature({call})",
    )
    order = moved["move"]["order"]
    assert order.index(shell) < order.index(boss)
    assert volume == pytest.approx(16224, rel=1e-3)


async def test_body_options(scratch: Any) -> None:
    """A 20 x 20 x 10 mm block turned, scaled and split; its boxes worked out by hand."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "body_options"}))
    await _sketch(tools, {"plane": "Top"}, _rectangle(10, -10, 30, 10))
    await _ok(await tools["create_extrusion"]({"depth": 10}))

    async def body(label: str, call: str) -> dict[str, Any]:
        _iso(scratch.adapter)
        (only,) = (await _ok(await tools["list_bodies"]()))["bodies"]
        evidence(label, only, call=call)
        return dict(only)

    name = (await body("x from 10 to 30", "list_bodies()"))["name"]
    call: dict[str, Any] = {
        "bodies": [name],
        "rotate": [0, 90, 0],
        "rotation_point": [30, 0, 0],
    }
    await _ok(await tools["move_copy_body"](call))
    turned = await body(
        "a quarter turn about (30, 0, 0): x from 20 to 40, beside z = 0",
        f"move_copy_body({call})",
    )
    box = turned["bounding_box_mm"]
    assert [box["min"][0], box["max"][0]] == pytest.approx([20, 40], abs=1e-3)
    assert min(abs(box["min"][2]), abs(box["max"][2])) == pytest.approx(0, abs=1e-3)
    assert box["max"][2] - box["min"][2] == pytest.approx(20, abs=1e-3)

    call = {"scale_xyz": [2, 1, 1], "about": "origin"}
    await _ok(await tools["scale_body"](call))
    wide = await body(
        "twice as wide, measured from the origin: x from 40 to 80",
        f"scale_body({call})",
    )
    box = wide["bounding_box_mm"]
    assert [box["min"][0], box["max"][0]] == pytest.approx([40, 80], abs=1e-3)
    assert wide["volume_mm3"] == pytest.approx(8000, rel=1e-4)

    call = {"scale_xyz": [0.5, 1, 1], "about": "centroid"}
    await _ok(await tools["scale_body"](call))
    narrow = await body(
        "half as wide about its own middle: x from 50 to 70", f"scale_body({call})"
    )
    box = narrow["bounding_box_mm"]
    assert [box["min"][0], box["max"][0]] == pytest.approx([50, 70], abs=1e-3)

    both = {"scale": 2, "scale_xyz": [1, 2, 1]}
    await _refused(tools, "scale_body", both, "two kinds of scale are refused")

    await _block(tools, "split_by_sketch")
    line = await _sketch(tools, {"plane": "Top"}, _line(10, -40, 10, 40))
    split = (await _ok(await tools["split_body"]({"tool": line})))["split"]
    bodies = (await _ok(await tools["list_bodies"]()))["bodies"]
    _iso(scratch.adapter)
    evidence("split along a sketched line", bodies, call=f"split_body({line})")
    assert len(split["made"]) == 2
    small, large = sorted(bodies, key=lambda b: b["volume_mm3"])
    assert small["volume_mm3"] == pytest.approx(4000, rel=1e-4)
    assert large["volume_mm3"] == pytest.approx(12000, rel=1e-4)

    call = {"bodies": [small["name"]]}
    gone = (await _ok(await tools["delete_bodies"](call)))["delete"]
    _iso(scratch.adapter)
    evidence("the small piece deleted", gone, call=f"delete_bodies({call})")
    assert gone["volume_after_mm3"] == pytest.approx(12000, rel=1e-4)


async def test_appearance_options(scratch: Any) -> None:
    """A clear feature and an opaque body, each read back by name; a section by id."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "appearance_options")
    body = (await _ok(await tools["list_bodies"]()))["bodies"][0]["name"]

    call: dict[str, Any] = {
        "feature": "Boss-Extrude1",
        "color": "#1f77b4",
        "transparency": 0.6,
    }
    await _ok(await tools["set_appearance"](call))
    _iso(scratch.adapter)
    clear = await _ok(await tools["get_appearance"]({"feature": "Boss-Extrude1"}))
    evidence("a blue you can see through", clear, call=f"set_appearance({call})")
    assert clear["appearance"]["hex"] == "#1f77b4"
    assert clear["appearance"]["transparency"] == pytest.approx(0.6)

    call = {"body": body, "color": [242, 140, 26]}
    await _ok(await tools["set_appearance"](call))
    own = await _ok(await tools["get_appearance"]({"body": body}))
    evidence("the body's own orange, read by name", own, call=f"set_appearance({call})")
    assert own["appearance"]["color"] == [242, 140, 26]
    assert own["appearance"]["transparency"] == pytest.approx(0)

    call = {"color": "#ff0000", "transparency": 1.5}
    await _refused(tools, "set_appearance", call, "a transparency over 1 is refused")

    (top,) = await _faces(tools, side="top")
    call = {"face_id": top["id"]}
    section = (await _ok(await tools["get_section_properties"](call)))["section"]
    evidence(
        "the top's section, by id", section, call=f"get_section_properties({call})"
    )
    assert section["area_mm2"] == pytest.approx(1600, rel=1e-6)


async def test_a_box_round_a_hidden_body(scratch: Any) -> None:
    """The box leaves a hidden body out, unless asked to include it."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _block(tools, "hidden_body")
    await _sketch(tools, {"plane": "Top"}, _circle(5, 60, 0))
    await _ok(await tools["create_extrusion"]({"depth": 30, "merge_result": False}))
    # Staging: no tool hides a body.
    far = next(
        dispatch
        for state, dispatch in adapter._measure_bodies()
        if state.box_max[0] > 50
    )
    far.HideBody(True)
    _iso(adapter)

    box = (await _ok(await tools["create_bounding_box"]()))["bounding_box"]
    _iso(adapter)
    evidence("the block's box; the hidden pin is left out", box)
    assert box["size_mm"] == pytest.approx([40, 10, 40], abs=1e-3)
    await _ok(await tools["delete_feature"]({"name": box["name"]}))

    call = {"include_hidden": True}
    box = (await _ok(await tools["create_bounding_box"](call)))["bounding_box"]
    _iso(adapter)
    evidence(
        "with the hidden pin: 85 x 30 x 40", box, call=f"create_bounding_box({call})"
    )
    assert box["size_mm"] == pytest.approx([85, 30, 40], abs=1e-3)


def _camera(adapter: Any) -> tuple[float, ...]:
    """Which way the camera looks: the view's rotation, rounded."""
    view = sw_type_info.flagged(adapter.currentModel.ActiveView, "IModelView")
    return tuple(round(float(v), 3) for v in view.Orientation3.ArrayData[:9])


async def test_view_options(scratch: Any, tmp_path: Path) -> None:
    """Nine cameras, five display modes, and a section that hides the other half."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _block(tools, "view_options")
    await _sketch(tools, {"plane": "Top"}, _circle(5, 10, 0))
    await _ok(await tools["create_cut_extrude"](_THROUGH))

    names = "front back left right top bottom isometric trimetric dimetric".split()
    cameras = {}
    for name in names:
        await _ok(await tools["set_model_view"]({"orientation": name}))
        cameras[name] = _camera(adapter)
        evidence(f"the {name} view", cameras[name], quick=True)
    assert len(set(cameras.values())) == len(names), cameras

    for mode in (
        "wireframe",
        "hidden_lines_visible",
        "hidden_lines_removed",
        "shaded",
        "shaded_with_edges",
    ):
        await _ok(await tools["set_model_view"]({"display_mode": mode}))
        shown = (await _ok(await tools["get_model_view"]()))["view"]
        evidence(f"drawn {mode}", shown, quick=True)
        assert shown["display_mode"] == mode

    _iso(adapter)
    pictures = []
    for reverse in (None, False, True):
        call: dict[str, Any] = {"plane": "Right", "offset": 3}
        if reverse:
            call["reverse_direction"] = True
        if reverse is not None:
            cut = await _ok(await tools["set_model_section"](call))
            evidence("cut open", cut, call=f"set_model_section({call})")
        picture = tmp_path / f"section_{reverse}.png"
        await _ok(
            await tools["export_image"](
                {
                    "file_path": str(picture),
                    "view_orientation": "current",
                    "keep_zoom": True,
                }
            )
        )
        pictures.append(picture.read_bytes())
    assert len(set(pictures)) == 3, "not whole, one half and the other half"
    await _ok(await tools["set_model_section"]({"remove": True}))

    lacking = {"name": "Nope"}
    await _refused(
        tools, "set_display_state", lacking, "a display state that isn't there"
    )


async def test_sketch_options(scratch: Any) -> None:
    """Relations alone, dimensions alone, and a half circle from two equations."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "sketch_options"}))
    added = {}
    for keep, drop in (("relations", "dimensions"), ("dimensions", "relations")):
        await _ok(await tools["create_sketch"]({"plane": "Front"}))
        for tool, shape in (_rectangle(5, 5, 45, 30), _circle(6, 25, 17.5)):
            await _ok(await tools[tool](shape))
        call = {drop: False}
        added[keep] = await _ok(await tools["sketch_fully_define"](call))
        scratch.adapter._zoom_to_fit(scratch.adapter.currentModel)
        evidence(f"{keep} only", added[keep], call=f"sketch_fully_define({call})")
        await _ok(await tools["exit_sketch"]())
    assert added["dimensions"]["after"] == "fully_defined"
    # The rectangle's size can't come from relations alone.
    assert added["relations"]["after"] == "under_defined"

    await _ok(await tools["create_part"]({"name": "half_disc"}))
    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    curve = {"x": "10*cos(t)", "y": "10*sin(t)", "t_start": 0, "t_end": math.pi}
    made = await _ok(await tools["add_equation_curve"](curve))
    evidence("half a circle, x and y given", made, call=f"add_equation_curve({curve})")
    await _ok(await tools["add_line"]({"x1": -10, "y1": 0, "x2": 10, "y2": 0}))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 10}))
    _iso(scratch.adapter)
    volume, _ = await _mass(tools)
    evidence("half a disc: 500 pi = 1570.8 mm³", {"volume_mm3": volume})
    assert volume == pytest.approx(500 * math.pi, rel=1e-3)


async def test_listing_options(scratch: Any) -> None:
    """Two bodies listed apart, long lists cut short, picks and marks added up."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "listing_options")
    await _sketch(tools, {"plane": "Top"}, _circle(5, 60, 0))
    await _ok(await tools["create_extrusion"]({"depth": 30, "merge_result": False}))
    _iso(scratch.adapter)

    counts = {}
    for body in (await _ok(await tools["list_bodies"]()))["bodies"]:
        faces = await _faces(tools, body=body["name"])
        counts[round(body["volume_mm3"])] = len(faces)
    evidence("the block has six faces and the pin three", counts)
    assert counts == {16000: 6, round(750 * math.pi): 3}

    for tool, key, total in (("list_faces", "faces", 9), ("list_edges", "edges", 14)):
        short = await _ok(await tools[tool]({"limit": 2}))
        evidence(f"two of {total}", short, call=f"{tool}({{'limit': 2}})")
        assert (len(short[key]), short["total"]) == (2, total)
        assert short["truncated"] is True

    ids = [f["id"] for f in await _faces(tools, type="plane", limit=2)]
    first = await _ok(await tools["set_selection"]({"ids": ids[:1]}))
    call: dict[str, Any] = {"ids": ids[1:], "append": True}
    both = await _ok(await tools["set_selection"](call))
    evidence("a second face added", both, call=f"set_selection({call})")
    assert first["count"] == 1 and sorted(both["selected"]) == sorted(ids)
    none = await _ok(await tools["set_selection"]({"clear": True}))
    evidence("the selection cleared", none, call="set_selection({'clear': True})")
    assert none["count"] == 0

    adapter = scratch.adapter
    await _ok(await tools["set_point_marks"]({"points": [[15, 10, 15]]}))
    call = {"points": [[-15, 10, -15]], "append": True}
    added = await _ok(await tools["set_point_marks"](call))
    evidence("two marks shown", added, call=f"set_point_marks({call})")
    assert len(adapter.point_marks) == 2
    await _ok(await tools["set_point_marks"]({"points": [[0, 10, 0]]}))
    assert len(adapter.point_marks) == 1, "without append the old marks go"
    await _ok(await tools["set_point_marks"]({"clear": True}))
    assert len(adapter.point_marks) == 0


async def _groove_climb(tools: dict[str, Any], pitch: float) -> float:
    """How far the groove climbs from the +z side of the rod to the +x side, in pitches.

    Turning from +z to +x is a quarter turn about +y, so a right-hand thread
    climbs a quarter of its pitch and a left-hand one drops as much. The
    groove's height on each side is the phase of the radius along the rod.
    """
    phases = []
    for origin, direction in (
        ([0.01, 0.0, 10.0], [0, 0, -1]),
        ([10.0, 0.0, 0.01], [-1, 0, 0]),
    ):
        total = 0j
        for step in range(6):
            y = 18 + pitch * step / 6
            x, _, z = await _first_hit(tools, [origin[0], y, origin[2]], direction)
            total += math.hypot(x, z) * cmath.exp(-2j * math.pi * step / 6)
        phases.append(cmath.phase(total))
    climb = (phases[0] - phases[1]) / (2 * math.pi)
    return (climb + 0.5) % 1 - 0.5


async def test_thread_options(scratch: Any) -> None:
    """Left against right hand, a short undercut, an inch lead-in, a fade in a hole."""
    tools = await _tools(scratch.adapter)
    m6 = {"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 12}
    removed = {}
    for hand, climbs in (("right", 0.25), ("left", -0.25)):
        await _rod(tools, f"m6_{hand}", 3, 25)
        call: dict[str, Any] = {**m6, "hand": hand}
        thread = (await _ok(await tools["create_thread"](call)))["thread"]
        _iso(scratch.adapter)
        climb = await _groove_climb(tools, 1.0)
        evidence(
            f"M6 {hand}-hand: the groove climbs {climb:+.2f} of a pitch in a quarter turn",
            thread,
            call=f"create_thread({call})",
        )
        assert climb == pytest.approx(climbs, abs=0.05)
        removed[hand] = thread["volume_change"]
    assert removed["left"] == pytest.approx(removed["right"], rel=0.01)

    # A 6 mm rod on a 10 mm collar: the shoulder is at y = 0.
    await _rod(tools, "undercut_b", 3, 25)
    await _sketch(tools, {"plane": "Top"}, _circle(5))
    await _ok(await tools["create_extrusion"]({"depth": 6, "reverse_direction": True}))
    call = {**m6, "length": 25, "runout": "undercut_b"}
    thread = (await _ok(await tools["create_thread"](call)))["thread"]
    _iso(scratch.adapter)
    evidence(
        "a short DIN 76-1 Form B undercut: 2.5 mm wide, 4.4 mm across",
        thread,
        call=f"create_thread({call})",
    )
    assert thread["runout"]["width_mm"] == pytest.approx(2.5)
    assert thread["runout"]["diameter_mm"] == pytest.approx(4.4)

    await _rod(tools, "inch_lead_in", 3.175, 25)
    call = {
        "standard": "inch",
        "size": "1/4-20",
        "edge_point": [3.175, 25, 0],
        "length": 12.7,
        "lead_in": True,
    }
    thread = (await _ok(await tools["create_thread"](call)))["thread"]
    _iso(scratch.adapter)
    evidence(
        "1/4-20 with a lead-in: 6.35 - 1.22687 x 1.27, so 4.7 mm at its end",
        thread,
        call=f"create_thread({call})",
    )
    assert thread["lead_in"]["end_diameter_mm"] == pytest.approx(4.7)

    await _block(tools, "fade_in_a_hole")
    hole = {"face_point": [0, 10, 0], "hole_type": "tapped", "size": "M6"}
    await _ok(await tools["create_hole"](hole))
    call = {
        "kind": "internal",
        "size": "M6x1.0",
        "edge_point": [2.5, 10, 0],
        "length": 5,
        "runout": "fade",
    }
    thread = (await _ok(await tools["create_thread"](call)))["thread"]
    _iso(scratch.adapter)
    evidence("a thread fading out in a hole", thread, call=f"create_thread({call})")
    assert thread["runout"]["style"] == "fade"
    assert thread["runout"]["volume_change"] < 0

    wrong = {**m6, "size": "M6x9.0"}
    await _refused(tools, "create_thread", wrong, "a size nobody makes is refused")


async def test_an_inch_size_added(
    made_profiles: list[Path],  # noqa: F811 - the fixture imported above
    scratch: Any,
) -> None:
    """0.3 inch at 20 threads per inch, which no standard holds, added and cut."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    names = ("Inch Die (MCP)", "Inch Tap (MCP)")
    before = {name: adapter._find_profile(name) for name in names}

    call: dict[str, Any] = {"standard": "inch", "size": "0.3-20"}
    added = (await _ok(await tools["add_thread_size"](call)))["thread_size"]
    made_profiles.extend(
        path
        for path in (Path(p["file"]) for p in added["profiles"] if p["added"])
        if before.get(path.stem) is None
    )
    evidence(
        "0.3-20 added to the server's own profiles",
        added,
        call=f"add_thread_size({call})",
    )
    listed = await _ok(await tools["list_thread_sizes"]({"standard": "inch"}))
    mine = [s for s in listed["sizes"] if s.get("added")]
    evidence("it is listed as added", mine, call='list_thread_sizes("inch")')
    size = next(s["size"] for s in mine if s["size"].endswith("-20"))

    await _rod(tools, "inch_added", 3.81, 25)
    call = {
        "standard": "inch",
        "size": size,
        "edge_point": [3.81, 25, 0],
        "length": 12.7,
    }
    thread = (await _ok(await tools["create_thread"](call)))["thread"]
    _iso(adapter)
    evidence("and cut on a 0.3 inch rod", thread, call=f"create_thread({call})")
    assert thread["turns"] == pytest.approx(10)
    assert thread["volume_change"] < 0


async def test_design_rule_options(scratch: Any) -> None:
    """Every limit replaced, just under and just over what the part measures."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "rule_options"}))
    await _sketch(tools, {"plane": "Top"}, _rectangle(-30, -20, 30, 20))
    await _ok(await tools["create_extrusion"]({"depth": 10}))
    for shape in (_rectangle(-29.4, -10, -10, 10), _circle(3, 20, 15.5)):
        await _sketch(tools, {"plane": "Top"}, shape)
        await _ok(await tools["create_cut_extrude"](_THROUGH))
    _iso(scratch.adapter)

    async def judge(label: str, call: dict[str, Any]) -> dict[str, Any]:
        reply = await _ok(await tools["check_design_rules"](call))
        shown = {k: reply[k] for k in ("message", "rules")}
        evidence(label, shown, call=f"check_design_rules({call})")
        return {
            **{r["rule"]: r for r in reply["rules"]},
            "drafts": {
                face
                for f in reply["findings"]
                if f["rule"] == "draft"
                for face in f["faces"]
            },
        }

    under = {"min_wall_mm": 0.5, "hole_edge_mm": 1.4, "inside_radius_mm": 0.1}
    rules = await judge(
        "the 0.6 mm wall passes 0.5, and the hole's 1.5 mm passes 1.4",
        {"rule_set": "machined", "limits": {**under, "draft_deg": 1}},
    )
    assert rules["min_wall"]["passed"] and rules["min_wall"]["limit"] == 0.5
    assert rules["hole_edge"]["passed"] and rules["hole_edge"]["limit"] == 1.4
    assert not rules["inside_radius"]["passed"]  # sharp corners measure 0
    assert not rules["draft"]["passed"]  # judged now that it has a limit

    over = {"min_wall_mm": 0.7, "hole_edge_mm": 1.6}
    rules = await judge(
        "neither passes a limit just over it", {"rule_set": "machined", "limits": over}
    )
    assert not rules["min_wall"]["passed"] and not rules["hole_edge"]["passed"]

    rules = await judge(
        "sheet metal: a hole may be 2 x 0.6 mm from an edge",
        {"rule_set": "sheet_metal"},
    )
    assert rules["hole_edge"]["limit"] == pytest.approx(1.2)
    assert rules["hole_edge"]["passed"] and "skipped" in rules["min_wall"]

    up = await judge("moulded, pulled up", {"rule_set": "moulded"})
    along = await judge(
        "moulded, pulled along x: other walls lack draft",
        {"rule_set": "moulded", "direction": [1, 0, 0]},
    )
    (top,) = await _faces(tools, side="top")
    assert top["id"] in along["drafts"] and top["id"] not in up["drafts"]


async def test_sheet_options(scratch: Any) -> None:
    """A sheet format by its path, its paper by name, and the other projection."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_drawing"]({"name": "sheet-options"}))
    first = await _ok(await tools["add_sheet"]({"name": "Plain"}))
    plain = next(s for s in first["sheets"] if s["name"] == "Plain")
    evidence("an A3 sheet, its projection the first sheet's", plain)
    assert plain["paper_mm"] == pytest.approx([420, 297])

    for projection in ("first", "third"):
        call = {
            "name": f"A3 {projection}",
            "sheet_format": first["sheet_format"],
            "paper_size": "a3",
            "scale": "1:2",
            "projection": projection,
        }
        added = await _ok(await tools["add_sheet"](call))
        sheet = next(s for s in added["sheets"] if s["name"] == call["name"])
        evidence(f"{projection} angle, at 1:2", sheet, call=f"add_sheet({call})")
        assert sheet["projection"] == projection
        assert sheet["paper_mm"] == pytest.approx([420, 297])
        assert sheet["scale"] == "1:2"


async def test_face_and_edge_types(scratch: Any) -> None:
    """Three turned solids and a rod cut at 45 degrees; one face or edge of each type."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "face_types"}))
    axis = (await _ok(await tools["create_axis"]({"reference": "y"})))["axis"]["name"]
    half = {
        "kind": "three_point",
        "start_x": 0,
        "start_y": 40,
        "end_x": 0,
        "end_y": 60,
        "through_x": 10,
        "through_y": 50,
    }
    outlines = {
        "sphere": [("add_arc", half), _line(0, 60, 0, 40)],
        "torus": [_circle(3, 20, 0)],
        "cone": [_line(0, 20, 10, 20), _line(10, 20, 0, 35), _line(0, 35, 0, 20)],
    }
    for shapes in outlines.values():
        profile = await _sketch(tools, {"plane": "Front"}, *shapes)
        turn = {"sketch_name": profile, "axis_entity": axis, "angle": 360}
        await _ok(await tools["create_revolve"]({**turn, "merge_result": False}))
    _iso(scratch.adapter)

    areas = {
        "sphere": 4 * math.pi * 10**2,
        "torus": 4 * math.pi**2 * 20 * 3,
        "cone": math.pi * 10 * math.hypot(10, 15),
    }
    for kind, area in areas.items():
        found = await _faces(tools, type=kind)
        total = sum(f["area_mm2"] for f in found)
        evidence(f"the {kind}: {area:.1f} mm²", found)
        assert {f["type"] for f in found} == {kind}
        assert total == pytest.approx(area, rel=1e-3)

    await _rod(tools, "slanted_rod", 5, 30)
    corner = [_line(-10, 10, 10, 30), _line(10, 30, -10, 30), _line(-10, 30, -10, 10)]
    await _sketch(tools, {"plane": "Front"}, *corner)
    await _ok(await tools["create_cut_extrude"](_THROUGH))
    _iso(scratch.adapter)
    rim = await _edges(tools, curve="ellipse")
    # Semi-axes 5 and 5 x sqrt(2) mm: about 38.2 mm round (Ramanujan).
    a, b = 5 * math.sqrt(2), 5.0
    around = math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))
    evidence(f"the slanted end's rim: an ellipse {around:.1f} mm round", rim)
    assert sum(e["length_mm"] for e in rim) == pytest.approx(around, rel=1e-3)
