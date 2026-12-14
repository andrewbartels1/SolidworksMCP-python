"""Reading a drawing back (queue item 64), checked on real SolidWorks.

One demo, on a 60 x 40 x 10 mm plate whose 10 mm depth carries a bilateral
tolerance of +0.1 / -0.05 mm:

1. the plate's three standard views on a new drawing, its model dimensions
   shown, and the note "BREAK ALL EDGES";
2. ``get_drawing_contents``: the depth reads back as 10 mm with that
   tolerance, the sketch's distances from the origin (30, 30, 20 and 20 mm),
   and the note with its text;
3. on purpose: the same call with the part active is refused.

The tolerance is staged through COM (no tool sets one yet). The demo also
settles two open questions in the design: the sign of the deviations
``IDimensionTolerance.GetMinValue`` / ``GetMaxValue`` return, and whether
``DisplayedText2`` answers under late binding.

Run it with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        tests/live/test_live_sw_drawing_review.py::test_a_drawing_read_back

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.live.evidence import evidence, note, starting
from tests.live.test_live_sw_beta_tools import _sketch
from tests.live.test_live_sw_readme_demo import _tools

pytestmark = pytest.mark.asyncio

#: The extrusion's depth, the dimension given a tolerance.
_DEPTH = "D1@Boss-Extrude1"
#: ``swTolType_e.swTolBILAT``; the deviations in metres.
_BILATERAL, _LOWER, _UPPER = 2, -0.00005, 0.0001


def _stage_tolerance(adapter: Any) -> Any:
    """Give the plate's depth a +0.1 / -0.05 mm bilateral tolerance (staging)."""
    from solidworks_mcp.adapters.solidworks.io import _sw_type_info

    def stage() -> dict[str, Any]:
        model = adapter.currentModel
        dimension = _sw_type_info.flagged(model.Parameter(_DEPTH), "IDimension")
        tolerance = _sw_type_info.flagged(dimension.Tolerance, "IDimensionTolerance")
        # ``Type`` is a property; IDimensionTolerance has no SetType method.
        tolerance.Type = _BILATERAL
        valued = tolerance.SetValues(_LOWER, _UPPER)
        model.EditRebuild3()
        return {"type": int(tolerance.Type), "set_values": valued}

    staged = adapter._handle_com_operation("stage_tolerance", stage)
    assert staged.is_success, staged.error
    return staged.data


def _dimensions(reply: dict[str, Any]) -> dict[str, Any]:
    """Every dimension on the sheet by name (the first view showing it)."""
    found: dict[str, Any] = {}
    for view in reply["views"]:
        for dimension in view["dimensions"]:
            found.setdefault(dimension["name"], dimension)
    return found


@pytest.mark.timeout(900)  # paced for a demo: a hold on every step
async def test_a_drawing_read_back(scratch: Any, tmp_path: Any) -> None:
    """Values, a tolerance and a note read back; a part is refused."""
    from solidworks_mcp.adapters.solidworks import compat

    adapter = scratch.adapter
    tools = await _tools(adapter)
    note(
        "Prompt",
        "Read the plate's drawing back: every dimension with its tolerance, "
        "and the notes.",
        seconds=4.0,
    )
    assert (await tools["create_part"]({"name": "review_plate"}))["status"] == (
        "success"
    )
    await _sketch(tools, "Top", {"x1": -30, "y1": -20, "x2": 30, "y2": 20})
    assert (await tools["create_extrusion"]({"depth": 10}))["status"] == "success"
    evidence("the depth's tolerance, staged", _stage_tolerance(adapter))
    plate = str(tmp_path / "Review Plate.SLDPRT")
    assert (await adapter.save_file(plate)).is_success
    scratch.written_files.append(plate)

    assert (await adapter.create_drawing()).is_success
    laid = await adapter.create_technical_drawing({"model_path": plate})
    assert laid.is_success, laid.error
    shown = await tools["insert_model_dimensions"]({})
    assert shown["status"] == "success", shown
    noted = await tools["add_note"](
        {"text": "BREAK ALL EDGES", "position_x": 30, "position_y": 30}
    )
    assert noted["status"] == "success", noted

    starting("1. the drawing, read back", "get_drawing_contents()")
    reply = await tools["get_drawing_contents"]()
    evidence(
        "1. the drawing, read back",
        {
            "message": reply.get("message"),
            "views": [
                (v["name"], v["type"], len(v["dimensions"]), v["notes"])
                for v in reply.get("views", [])
            ],
            "dimensions": list(_dimensions(reply).values())
            if reply.get("status") == "success"
            else None,
            "fallbacks": sorted(compat.fallbacks),
        },
        call="get_drawing_contents()",
    )
    assert reply["status"] == "success", reply
    dimensions = _dimensions(reply)
    depth = dimensions["D1@Boss-Extrude1"]
    assert depth["kind"] == "length" and depth["value"] == pytest.approx(10.0)
    assert depth["tolerance"] == {"type": "bilateral", "lower": -0.05, "upper": 0.1}
    values = sorted(d["value"] for d in dimensions.values() if d["kind"] == "length")
    # The sketch is held by its sides' distances from the origin, not widths.
    assert values == pytest.approx([10.0, 20.0, 20.0, 30.0, 30.0])
    assert any("BREAK ALL EDGES" in text for v in reply["views"] for text in v["notes"])

    note("Next", "on purpose: the same read with the part active.", seconds=3.0)
    assert (await tools["create_part"]({"name": "not_a_drawing"}))["status"] == (
        "success"
    )
    refused = await tools["get_drawing_contents"]()
    evidence("2. a part is refused", refused, call="get_drawing_contents()")
    assert refused["status"] == "error"
