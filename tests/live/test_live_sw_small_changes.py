"""Cuts far under 0.1% of the part are kept, and cuts of nothing still fail (#337).

A 100 x 100 x 50 mm block, 500,000 mm³. A pin 6 mm across standing 1 mm into it is
subtracted: 28.3 mm³, 0.006% of the block. The same shallow hole, cut, is mirrored to
the other side. On purpose: a subtract whose tool misses the block, and a mirror of a
hole that lies on the mirror plane, so its copy adds nothing. And a square block with an
off-centre hole is turned 90 degrees about its middle: its box stays, its hole moves.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_small_changes.py::test_a_shallow_subtract

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _block, _iso, _ok
from tests.live.test_live_sw_tool_options import (
    _circle,
    _mass,
    _rectangle,
    _sketch,
    _tools,
)

pytestmark = pytest.mark.asyncio

_BLOCK_MM3 = 500_000.0
_SHALLOW_MM3 = 9 * math.pi  # 6 mm across, 1 mm deep


async def _big_block(tools: dict[str, Any], name: str) -> str:
    """The block, its top at y = 50; the plane 1 mm under the top."""
    await _ok(await tools["create_part"]({"name": name}))
    await _sketch(tools, {"plane": "Top"}, _rectangle(-50, -50, 50, 50))
    await _ok(await tools["create_extrusion"]({"depth": 50}))
    plane = {"reference": "Top Plane", "offset": 49}
    made = await _ok(await tools["create_reference_plane"](plane))
    return str(made["plane"]["name"])


async def test_a_shallow_subtract(scratch: Any) -> None:
    """28.3 mm³ off 500,000 is a cut; a tool beside the block cuts nothing."""
    tools = await _tools(scratch.adapter)
    under = await _big_block(tools, "shallow_subtract")
    (block,) = (await _ok(await tools["list_bodies"]()))["bodies"]
    for x in (20, 80):
        await _sketch(tools, {"plane": under}, _circle(3, x, 0))
        pin = {"depth": 10, "merge_result": False}
        await _ok(await tools["create_extrusion"](pin))
    pins = [
        b
        for b in (await _ok(await tools["list_bodies"]()))["bodies"]
        if b["volume_mm3"] < 1000
    ]
    near, far = sorted(pins, key=lambda b: b["bounding_box_mm"]["min"][0])
    _iso(scratch.adapter)
    evidence("a block, a pin 1 mm into it and a pin beside it", [block, near, far])

    call = {"operation": "subtract", "main_body": block["name"]}
    missed = await tools["combine_bodies"]({**call, "tool_bodies": [far["name"]]})
    evidence("the pin beside the block cuts nothing: refused", missed)
    assert missed["status"] == "error", missed

    call["tool_bodies"] = [near["name"]]
    cut = await _ok(await tools["combine_bodies"](call))
    _iso(scratch.adapter)
    evidence(
        "the shallow one is kept: 28.3 mm³ of 500,000",
        cut["combine"],
        call=f"combine_bodies({call})",
    )
    bodies = (await _ok(await tools["list_bodies"]()))["bodies"]
    main = max(b["volume_mm3"] for b in bodies)
    assert _BLOCK_MM3 - main == pytest.approx(_SHALLOW_MM3, rel=0.01)


async def test_a_shallow_cut_mirrored(scratch: Any) -> None:
    """The mirrored hole takes 28.3 mm³; one on the plane itself takes nothing."""
    tools = await _tools(scratch.adapter)
    await _big_block(tools, "shallow_mirror")
    cuts = {}
    for x in (0, 30):
        await _sketch(tools, {"face_point": [40, 50, 40]}, _circle(3, x, 0))
        made = await _ok(await tools["create_cut_extrude"]({"depth": 1}))
        cuts[x] = made["cut_extrude"]["name"]
    before, _ = await _mass(tools)
    evidence("two holes 1 mm deep, one in the middle", {"volume_mm3": before})
    assert _BLOCK_MM3 - before == pytest.approx(2 * _SHALLOW_MM3, rel=0.01)

    call = {"mirror_plane": "Right Plane", "mirror_bodies": False}
    nothing = await tools["mirror_feature"]({**call, "features": [cuts[0]]})
    evidence("the middle hole's mirror is itself: refused", nothing)
    assert nothing["status"] == "error", nothing

    good = {**call, "features": [cuts[30]]}
    mirrored = await _ok(await tools["mirror_feature"](good))
    _iso(scratch.adapter)
    evidence(
        "the other one mirrored: 28.3 mm³ more",
        mirrored["mirror"],
        call=f"mirror_feature({good})",
    )
    assert mirrored["mirror"]["volume_change"] == pytest.approx(-_SHALLOW_MM3, rel=0.01)


async def test_a_block_turned_in_its_own_box(scratch: Any) -> None:
    """The box is the same after the turn; the hole goes from the x axis to the z axis."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "turned_in_place")
    await _sketch(tools, {"plane": "Top"}, _circle(5, 10, 0))
    through = {"depth": 10, "end_condition": "ThroughAllBoth"}
    await _ok(await tools["create_cut_extrude"](through))
    (body,) = (await _ok(await tools["list_bodies"]()))["bodies"]
    _, before = await _mass(tools)

    call = {"bodies": [body["name"]], "rotate": [0, 90, 0]}
    await _ok(await tools["move_copy_body"](call))
    _iso(scratch.adapter)
    (turned,) = (await _ok(await tools["list_bodies"]()))["bodies"]
    _, after = await _mass(tools)
    evidence(
        "turned a quarter in its own box",
        {"box": turned["bounding_box_mm"], "center_of_mass_mm": [before, after]},
        call=f"move_copy_body({call})",
    )
    for corner in ("min", "max"):
        assert turned["bounding_box_mm"][corner] == pytest.approx(
            body["bounding_box_mm"][corner], abs=1e-3
        )
    assert after[0] == pytest.approx(0, abs=1e-6)
    assert abs(after[2]) == pytest.approx(abs(before[0]), rel=1e-3)
