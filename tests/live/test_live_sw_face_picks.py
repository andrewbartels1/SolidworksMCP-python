"""A face picked by a point, whatever the view (queue item 44), on real SolidWorks.

1. Holes: an angle bracket, 60 x 50 x 30 mm, walls 8 mm thick (#290). Seen from
   the front, where the base's top face is edge-on, a hole goes in that face.
   Seen from the top, a hole goes in the upright's inner face. On purpose: a
   point off the face an id names is refused.
2. Colours: a 40 x 10 x 40 mm block seen from the top. Its bottom face turns
   blue and its top face doesn't; a side face, edge-on, is measured.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_face_picks.py::test_holes_whatever_the_view

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _block, _iso, _ok
from tests.live.test_live_sw_topology import _faces, _tools

pytestmark = pytest.mark.asyncio

_FRONT, _TOP = 1, 5  # swStandardViews_e
_BRACKET = [(0, 0), (60, 0), (60, 8), (8, 8), (8, 50), (0, 50)]


def _look(adapter: Any, view: int) -> None:
    """Turn the camera (staging, not a tool call)."""
    adapter.currentModel.ShowNamedView2("", view)
    adapter._zoom_to_fit(adapter.currentModel)


async def test_holes_whatever_the_view(scratch: Any) -> None:
    """Two holes in an angle bracket, each in a face the view can't pick."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _ok(await tools["create_part"]({"name": "face_picks"}))
    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    for (x1, y1), (x2, y2) in zip(_BRACKET, [*_BRACKET[1:], _BRACKET[0]], strict=True):
        await _ok(await tools["add_line"]({"x1": x1, "y1": y1, "x2": x2, "y2": y2}))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 30}))
    box = (await _faces(tools, side="bottom"))[0]["box_mm"]
    z = (box[2] + box[5]) / 2

    for view, seen, point, normal, axis in (
        (_FRONT, "the front", [40, 8, z], [0, 1, 0], 1),
        (_TOP, "the top", [8, 30, z], [1, 0, 0], 0),
    ):
        _look(adapter, view)
        call = {"face_point": point, "hole_type": "simple", "size": "M6"}
        hole = (await _ok(await tools["create_hole"](call)))["hole"]
        _iso(adapter)
        walls = await _faces(tools, type="cylinder")
        made = next(w for w in walls if w["feature"] == hole["name"])
        evidence(
            f"seen from {seen}: an M6 clearance hole in the face at {point}",
            {
                "face_normal": hole["face_normal"],
                "volume_change": hole["volume_change"],
                "hole_axis": made["axis"],
                "hole_box_mm": made["box_mm"],
            },
            call=f"create_hole({call})",
        )
        assert hole["face_normal"] == normal
        assert abs(round(made["axis"][axis])) == 1
        low, high = made["box_mm"][:3], made["box_mm"][3:]
        for i in {0, 1, 2} - {axis}:
            assert (low[i] + high[i]) / 2 == pytest.approx(point[i], abs=0.01)

    # On purpose: the point is on the base, the id names its bottom face.
    bottom = (await _faces(tools, side="bottom"))[0]["id"]
    call = {"face_point": [40, 8, z], "face_id": bottom, "hole_type": "simple"}
    refused = await tools["create_hole"]({**call, "size": "M6"})
    evidence("a point off the named face is refused", refused)
    assert refused["error_type"] == "invalid_input", refused


async def test_a_face_the_view_hides(scratch: Any) -> None:
    """Seen from the top: the bottom face coloured, a side face measured."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _block(tools, "hidden_face")
    _look(adapter, _TOP)

    call: dict[str, Any] = {"face_point": [5, 0, 5], "color": "#1f77b4"}
    await _ok(await tools["set_appearance"](call))
    bottom = await _ok(await tools["get_appearance"]({"face_point": [5, 0, 5]}))
    top = await _ok(await tools["get_appearance"]({"face_point": [5, 10, 5]}))
    evidence(
        "seen from the top, the bottom face is blue and the top face isn't",
        {"bottom": bottom["appearance"], "top": top["appearance"]},
        call=f"set_appearance({call})",
    )
    assert (bottom["appearance"]["level"], bottom["appearance"]["hex"]) == (
        "face",
        "#1f77b4",
    )
    assert top["appearance"]["level"] != "face"

    call = {"face_point": [20, 5, 0]}
    side = await _ok(await tools["get_section_properties"](call))
    evidence(
        "a side face, edge-on: 40 x 10 = 400 mm²",
        side,
        call=f"get_section_properties({call})",
    )
    assert side["section"]["area_mm2"] == pytest.approx(400, rel=1e-4)
    _iso(adapter)
