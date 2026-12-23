"""Modelled threads (queue item 43), checked on real SolidWorks.

1. A bolt-like rod: the metric sizes listed (M3 to M6 coarse); a 6 mm rod
   25 mm long; on purpose, M10x1.5 on it is refused (the rod is 6 mm); then
   M6x1.0 cut 12 mm from its end with a lead-in: material removed, 12
   turns, runout 2.5 mm, the start chamfered 45° to 4.7 mm. And a 1/4-20
   inch thread on a 6.35 mm rod. Each thread is then seen side on (the Left
   view), both its ends in frame.
2. A tapped hole: a 20 x 20 x 15 mm block, an M6 tapped hole from
   ``create_hole`` (its 5 mm tap drill), and an internal M6x1.0 thread 10 mm
   into it.
3. Runouts: a faded M6; an M6 to a 10 mm collar ending in a DIN 76-1 Form A
   undercut there, its free end chamfered by a lead-in; on purpose, an
   undercut in a tapped hole is refused.
4. An added size (queue item 57, #288): M1x0.25, which SolidWorks's profiles
   don't hold, added with ``add_thread_size`` and cut on a 1 mm rod; its
   material removed against a native M2x0.4's is ISO 68-1's ratio within 3%.
   On purpose, M6x1.0 is refused (SolidWorks holds it) and M1x0.5 too (too
   coarse). The ``(MCP)`` profiles the test made are deleted afterwards.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_threads.py::test_a_bolt_like_rod

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_material_properties import _tools as _base_tools

pytestmark = pytest.mark.asyncio

_ISO_VIEW = 7  # swStandardViews_e.swIsometricView
_LEFT_VIEW = 3  # swStandardViews_e.swLeftView


async def _tools(adapter: Any) -> dict[str, Any]:
    """The modelling tools plus the thread tools."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.threads import register_thread_tools

    tools = await _base_tools(adapter)
    mcp = FastMCP("threads-live")
    await register_thread_tools(mcp, adapter, {})
    tools.update({t.name: t.fn for t in await mcp.list_tools()})
    return tools


async def _ok(reply: dict[str, Any]) -> dict[str, Any]:
    assert reply["status"] == "success", reply
    return reply


def _iso(adapter: Any) -> None:
    """Turn the camera isometric, zoomed to fit (staging, not a tool call)."""
    model = adapter.currentModel
    adapter._attempt(lambda: model.ClearSelection2(True), default=None)
    adapter._attempt(lambda: model.ShowNamedView2("", _ISO_VIEW), default=None)
    adapter._zoom_to_fit(model)


async def _rod(tools: dict[str, Any], name: str, radius: float, length: float) -> None:
    """A rod on the Top Plane, its end edge at y = length."""
    await _ok(await tools["create_part"]({"name": name}))
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    await _ok(
        await tools["add_circle"]({"center_x": 0, "center_y": 0, "radius": radius})
    )
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": length}))


def _both_ends(
    adapter: Any, label: str, radius: float, top: float, length: float
) -> None:
    """Side-on close-up of a rod's thread, its start and its end in frame."""
    _close_up(
        adapter,
        [-radius - 2, top - length - 3, -radius, radius + 2, top + 1, radius],
        view=_LEFT_VIEW,
    )
    evidence(
        f"{label}: the thread's start and end, side on",
        {"from_y_mm": top - length, "to_y_mm": top},
    )


async def test_a_bolt_like_rod(scratch: Any) -> None:
    """Metric sizes, a refused size, an M6 thread and a 1/4-20 thread."""
    adapter = scratch.adapter
    tools = await _tools(adapter)

    listed = await _ok(await tools["list_thread_sizes"]({"standard": "metric"}))
    common = [
        s for s in listed["sizes"] if s["diameter_mm"] in (3.0, 4.0, 5.0, 6.0, 8.0)
    ]
    evidence(
        "metric sizes M3 to M8 from SolidWorks's profile",
        {"count": listed["count"], "sizes": common, "runout": listed["runout_basis"]},
        call='list_thread_sizes({"standard": "metric"})',
    )
    by_size = {s["size"]: s for s in listed["sizes"]}
    assert by_size["M6x1.0"]["pitch_class"] == "coarse"
    assert by_size["M8x1.0"]["pitch_class"] == "fine"

    await _rod(tools, "m6-rod", 3, 25)
    _iso(adapter)

    # On purpose: a size the rod can't take.
    refused = await tools["create_thread"](
        {"size": "M10x1.5", "edge_point": [3, 25, 0], "length": 12}
    )
    evidence("M10 on a 6 mm rod is refused", refused)
    assert refused["status"] == "error" and refused["error_type"] == "invalid_input"

    call = {"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 12, "lead_in": True}
    made = await _ok(await tools["create_thread"](call))
    _iso(adapter)
    evidence(
        "M6x1.0 cut 12 mm from the rod's end, its start chamfered to 4.7 mm",
        made["thread"],
        call=f"create_thread({call})",
    )
    thread = made["thread"]
    assert thread["volume_change"] < 0
    assert thread["turns"] == pytest.approx(12)
    assert thread["runout_mm"]["normal"] == pytest.approx(2.5)
    assert thread["lead_in"]["end_diameter_mm"] == pytest.approx(4.7)
    assert thread["lead_in"]["volume_change"] < 0
    _both_ends(adapter, "M6x1.0", 3, 25, 12)

    await _rod(tools, "quarter-twenty", 3.175, 25)
    call = {
        "standard": "inch",
        "size": "1/4-20",
        "edge_point": [3.175, 25, 0],
        "length": 12.7,
    }
    inch = await _ok(await tools["create_thread"](call))
    _iso(adapter)
    evidence(
        "1/4-20 on a 6.35 mm rod (runout by the ISO rule on 1/20 in)",
        inch["thread"],
        call=f"create_thread({call})",
    )
    assert inch["thread"]["size"] == "0.2500-20"
    assert inch["thread"]["volume_change"] < 0
    _both_ends(adapter, "1/4-20", 3.175, 25, 12.7)


async def test_a_tapped_hole(scratch: Any) -> None:
    """create_hole's M6 tapped hole, then an internal M6x1.0 thread in it."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _ok(await tools["create_part"]({"name": "tapped-block"}))
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    await _ok(await tools["add_rectangle"]({"x1": -10, "y1": -10, "x2": 10, "y2": 10}))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 15}))
    hole = await _ok(
        await tools["create_hole"](
            {"face_point": [0, 15, 0], "hole_type": "tapped", "size": "M6"}
        )
    )
    _iso(adapter)
    evidence("an M6 tapped hole (its 5 mm tap drill)", hole["hole"])

    call = {
        "kind": "internal",
        "size": "M6x1.0",
        "edge_point": [2.5, 15, 0],
        "length": 10,
    }
    made = await _ok(await tools["create_thread"](call))
    _iso(adapter)
    evidence(
        "an internal M6x1.0 thread 10 mm into the hole",
        made["thread"],
        call=f"create_thread({call})",
    )
    assert made["thread"]["profile"] == "Metric Tap"
    assert made["thread"]["edge_diameter_mm"] == pytest.approx(5.0, abs=0.2)
    assert made["thread"]["volume_change"] < 0


def _close_up(adapter: Any, box_mm: list[float], view: int = _ISO_VIEW) -> None:
    """Zoom the camera onto a box of the part (staging, not a tool call)."""
    model = adapter.currentModel
    adapter._attempt(lambda: model.ClearSelection2(True), default=None)
    adapter._attempt(lambda: model.ShowNamedView2("", view), default=None)
    adapter._attempt(
        lambda: model.ViewZoomTo2(*(v / 1000 for v in box_mm)), default=None
    )


async def test_thread_runouts(scratch: Any) -> None:
    """A faded M6 runout; at a collar, a Form A undercut and a lead-in; a refusal.

    The runout is at the shoulder, where the die stops (DIN 76-1); the
    lead-in chamfers the free end, where the bolt starts in a nut (ISO 4753).
    """
    adapter = scratch.adapter
    tools = await _tools(adapter)

    await _rod(tools, "faded-m6", 3, 25)
    call = {"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 12, "runout": "fade"}
    faded = await _ok(await tools["create_thread"](call))
    _close_up(adapter, [-4, 10, -4, 4, 16, 4])
    evidence(
        "M6x1.0 whose groove fades out", faded["thread"], call=f"create_thread({call})"
    )
    fade = faded["thread"]["runout"]
    # The video's method: straight along the helix's tangent, tapering out.
    assert (fade["style"], fade["method"]) == ("fade", "tangent")
    assert fade["length_mm"] == pytest.approx(1.72)
    assert fade["volume_change"] < 0

    # A 6 mm rod on a 10 mm collar: the shoulder is at y = 0.
    await _rod(tools, "undercut-m6", 3, 25)
    await _ok(await tools["create_sketch"]({"plane": "Top"}))
    await _ok(await tools["add_circle"]({"center_x": 0, "center_y": 0, "radius": 5}))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 6, "reverse_direction": True}))
    call = {
        "size": "M6x1.0",
        "edge_point": [3, 25, 0],
        "length": 25,
        "runout": "undercut_a",
        "lead_in": True,
    }
    cut = await _ok(await tools["create_thread"](call))
    _close_up(adapter, [-6, -3, -6, 6, 8, 6])
    evidence(
        "M6x1.0 to the collar, ending in a DIN 76-1 Form A undercut there",
        cut["thread"],
        call=f"create_thread({call})",
    )
    undercut = cut["thread"]["runout"]
    assert undercut["diameter_mm"] == pytest.approx(4.4)
    assert undercut["width_mm"] == pytest.approx(3.5)
    assert undercut["radius_mm"] == pytest.approx(0.5)
    assert undercut["volume_change"] < 0
    lead = cut["thread"]["lead_in"]
    assert lead["end_diameter_mm"] == pytest.approx(4.7)
    assert lead["length_mm"] == pytest.approx(0.65)
    assert lead["volume_change"] < 0
    _close_up(adapter, [-5, 19, -5, 5, 26, 5])
    evidence(
        "its free end: the 45° lead-in that starts it in a nut",
        lead,
        call="(the same create_thread call: lead_in)",
    )
    _both_ends(adapter, "the bolt", 5, 25, 26)

    # On purpose: an undercut is for external threads.
    refused = await tools["create_thread"](
        {
            "kind": "internal",
            "size": "M6x1.0",
            "edge_point": [2.5, 15, 0],
            "length": 10,
            "runout": "undercut_a",
        }
    )
    evidence("an undercut in a tapped hole is refused", refused)
    assert refused["status"] == "error" and refused["error_type"] == "invalid_input"


#: ISO 68-1: an external thread's minor diameter is d - 2 x 0.61343 x P.
_ISO_DEPTH = 0.61343


def _iso_ring(diameter: float, pitch: float) -> float:
    """The thread's removed ring, up to a constant: d² - minor diameter²."""
    return diameter**2 - (diameter - 2 * _ISO_DEPTH * pitch) ** 2


@pytest.fixture
def made_profiles() -> Iterator[list[Path]]:
    """The ``(MCP)`` profiles a test made; deleted after its part is closed.

    Requested before ``scratch``, so it is torn down after it. In a demo the
    part stays open and SolidWorks may hold the file; it is then left.
    """
    made: list[Path] = []
    yield made
    for path in made:
        try:
            path.unlink(missing_ok=True)
        except PermissionError:
            evidence("left in place (SolidWorks holds it)", {"file": str(path)})


async def test_an_added_size(made_profiles: list[Path], scratch: Any) -> None:
    """M1x0.25 added and cut, against a native M2x0.4; two refusals."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    before = {
        name: adapter._find_profile(name)
        for name in ("Metric Die (MCP)", "Metric Tap (MCP)")
    }

    # On purpose: a size SolidWorks holds, and a pitch too coarse.
    held = await tools["add_thread_size"]({"size": "M6x1.0"})
    evidence("M6x1.0 is refused: SolidWorks's profile holds it", held)
    coarse = await tools["add_thread_size"]({"size": "M1x0.5"})
    evidence("M1x0.5 is refused: too coarse for 1 mm", coarse)
    for refused in (held, coarse):
        assert refused["status"] == "error"
        assert refused["error_type"] == "invalid_input"

    call = {"size": "M1x0.25"}
    added = await _ok(await tools["add_thread_size"](call))
    made_profiles.extend(
        Path(p["file"]) for p in added["thread_size"]["profiles"] if p["added"]
    )
    made_profiles[:] = [p for p in made_profiles if before[p.stem] is None]
    evidence(
        "M1x0.25 added to the server's own profiles",
        added["thread_size"],
        call=f"add_thread_size({call})",
    )
    listed = await _ok(await tools["list_thread_sizes"]({"standard": "metric"}))
    assert [s["size"] for s in listed["sizes"] if s.get("added")].count("M1x0.25") == 1

    await _rod(tools, "m2-rod", 1, 5)
    native = await _ok(
        await tools["create_thread"](
            {"size": "M2x0.4", "edge_point": [1, 5, 0], "length": 3}
        )
    )
    await _rod(tools, "m1-rod", 0.5, 5)
    call = {"size": "M1x0.25", "edge_point": [0.5, 5, 0], "length": 3}
    made = await _ok(await tools["create_thread"](call))
    _both_ends(adapter, "M1x0.25", 0.5, 5, 3)

    ratio = made["thread"]["volume_change"] / native["thread"]["volume_change"]
    expected = _iso_ring(1, 0.25) / _iso_ring(2, 0.4)
    evidence(
        "M1x0.25 cut 3 mm on a 1 mm rod, against a native M2x0.4",
        {
            "profile": made["thread"]["profile"],
            "removed_mm3": -made["thread"]["volume_change"],
            "native_M2x0.4_removed_mm3": -native["thread"]["volume_change"],
            "ratio": round(ratio, 4),
            "iso_68_1_ratio": round(expected, 4),
        },
        call=f"create_thread({call})",
    )
    assert made["thread"]["profile"] == "Metric Die (MCP)"
    assert math.isclose(ratio, expected, rel_tol=0.03)
