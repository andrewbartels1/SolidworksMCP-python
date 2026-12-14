"""Design-rule checks (queue item 65), checked on real SolidWorks.

One demo, on a 60 x 40 x 10 mm block built up from the Top Plane:

- a 19.4 x 20 mm window cut through it, 0.6 mm from the block's left side: a
  wall too thin, and four sharp inside corners running along the Top Plane's normal (Y or Z,
  whichever way the template puts it);
- a 6 mm hole through it, 1.5 mm from the back edge.

1. ``check_design_rules`` as ``machined``: ``min_wall``, ``hole_edge`` and
   ``inside_radius`` fail, each with the faces and edges named; ``draft`` is
   skipped;
2. ``set_selection`` on the thin wall's two face ids: the ids are real;
3. ``check_design_rules`` as ``moulded``: the side walls have no draft;
4. on purpose: the same call on a drawing is refused.

Run it with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        tests/live/test_live_sw_design_rules.py::test_a_part_checked_against_design_rules

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from tests.live.evidence import evidence, note, starting
from tests.live.test_live_sw_beta_tools import _sketch
from tests.live.test_live_sw_readme_demo import _tools

pytestmark = pytest.mark.asyncio

_THROUGH = {"depth": 10.0, "end_condition": "ThroughAllBoth"}


async def _all_tools(adapter: Any) -> dict[str, Any]:
    """The demo's tools, the topology tools added for ``set_selection``."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.topology import register_topology_tools

    tools = await _tools(adapter)
    mcp = FastMCP("design-rules-live")
    await register_topology_tools(mcp, adapter, {})
    return {**tools, **{t.name: t.fn for t in await mcp.list_tools()}}


def _summary(reply: dict[str, Any]) -> dict[str, Any]:
    """What a demo reader needs from a check: the rules and the findings."""
    return {
        "message": reply.get("message"),
        "rules": reply.get("rules"),
        "findings": [
            (f["rule"], f["value"], f["limit"], f["faces"], f["edges"])
            for f in reply.get("findings", [])
        ],
        "faces": reply.get("faces"),
        "not_checked": reply.get("not_checked"),
    }


def _by_rule(reply: dict[str, Any], rule: str) -> list[dict[str, Any]]:
    return [f for f in reply["findings"] if f["rule"] == rule]


@pytest.mark.timeout(900)  # paced for a demo: a hold on every step
async def test_a_part_checked_against_design_rules(scratch: Any) -> None:
    """A thin wall, a hole near an edge and sharp corners are found by id."""
    adapter = scratch.adapter
    tools = await _all_tools(adapter)
    note(
        "Prompt",
        "Can this block be machined? Check its walls, holes and inside corners, "
        "then whether it could be moulded.",
        seconds=4.0,
    )
    made = await tools["create_part"]({"name": "rules_block"})
    assert made["status"] == "success", made
    await _sketch(tools, "Top", {"x1": -30, "y1": -20, "x2": 30, "y2": 20})
    assert (await tools["create_extrusion"]({"depth": 10}))["status"] == "success"
    window = await _sketch(tools, "Top", {"x1": -29.4, "y1": -10, "x2": -10, "y2": 10})
    cut = await tools["create_cut_extrude"]({"sketch_name": window, **_THROUGH})
    assert cut["status"] == "success", cut
    hole = await _sketch(tools, "Top", {"center_x": 20, "center_y": 15.5, "radius": 3})
    drilled = await tools["create_cut_extrude"]({"sketch_name": hole, **_THROUGH})
    assert drilled["status"] == "success", drilled

    starting("1. machined", 'check_design_rules({"rule_set": "machined"})')
    began = time.perf_counter()
    machined = await tools["check_design_rules"]({"rule_set": "machined"})
    seconds = round(time.perf_counter() - began, 2)
    evidence(
        "1. machined",
        {**_summary(machined), "seconds": seconds},
        call='check_design_rules({"rule_set": "machined"})',
    )
    assert machined["status"] == "success", machined
    assert machined["passed"] is False
    walls = _by_rule(machined, "min_wall")
    assert walls and walls[0]["value"] == pytest.approx(0.6, abs=1e-3)
    assert len(walls[0]["faces"]) == 2
    (near,) = _by_rule(machined, "hole_edge")
    assert near["value"] == pytest.approx(1.5, abs=1e-3)
    assert near["limit"] == pytest.approx(3.0)
    corners = _by_rule(machined, "inside_radius")
    assert len(corners) == 4 and all(c["value"] == 0 for c in corners)
    rules = {r["rule"]: r for r in machined["rules"]}
    assert "skipped" in rules["draft"]

    picked = await tools["set_selection"]({"ids": walls[0]["faces"]})
    evidence(
        "2. the thin wall's faces, selected by their ids",
        picked,
        call=f"set_selection({{'ids': {walls[0]['faces']}}})",
    )
    assert picked["status"] == "success", picked

    starting("3. moulded", 'check_design_rules({"rule_set": "moulded"})')
    moulded = await tools["check_design_rules"]({"rule_set": "moulded"})
    evidence(
        "3. moulded: no draft on the side walls",
        _summary(moulded),
        call='check_design_rules({"rule_set": "moulded"})',
    )
    assert moulded["status"] == "success", moulded
    drafts = _by_rule(moulded, "draft")
    assert drafts and all(d["value"] == 0 for d in drafts)

    note("Next", "on purpose: the same check on a drawing.", seconds=3.0)
    assert (await adapter.create_drawing()).is_success
    refused = await tools["check_design_rules"]({})
    evidence("4. a drawing is refused", refused, call="check_design_rules({})")
    assert refused["status"] == "error"
