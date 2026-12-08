"""Equations and global variables (queue item 29), checked on real SolidWorks.

1. ``set_equation`` adds the global variable ``Depth`` = 30mm and makes the
   block's extrusion depth ``"Depth"``; the depth reads 30 mm, and 45 mm
   (volume 72,000 mm³) after ``Depth`` = 45mm. ``list_equations`` shows both
   with their values (confirming the units ``Value`` reports). An expression
   naming a variable that doesn't exist is refused as ``equation_refused``
   and the list is unchanged. Deleting the depth equation keeps 45 mm;
2. ``Depth`` = 50mm in ``Long`` only: ``Long`` is 50 mm deep, ``Default``
   stays 30 mm;
3. ``=Width`` typed into sketch dimensions, and ``=Width / 4`` into the depth: a
   60 x 30 x 10 mm plate, 80 x 30 x 20 once ``Width`` is 80mm. On purpose: a
   mistyped variable is refused and adds no dimension;
4. ``=Depth`` typed into the depth of a part with two configurations: 30 mm in
   ``Default``, 50 mm in ``Long`` once ``Depth`` is 50mm there. On purpose: the
   equation in ``Long`` only is refused and changes nothing;
5. a plate and its bore sized by variables as they are drawn, in a fully defined
   sketch: 60 x 30 x 10 mm, then 80 mm wide. On purpose: a mistyped variable is
   refused and draws nothing.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_equations.py::test_a_global_variable_drives_the_depth

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _iso, _ok
from tests.live.test_live_sw_beta_tools import _sketch
from tests.live.test_live_sw_part_features import _volume

pytestmark = pytest.mark.asyncio

DEPTH = "D1@Boss-Extrude1"


async def _tools(adapter: Any) -> dict[str, Any]:
    """The modeling, equation and file-management tools on ``adapter``."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.analysis import register_analysis_tools
    from solidworks_mcp.tools.engineering_data import register_engineering_data_tools
    from solidworks_mcp.tools.equations import register_equation_tools
    from solidworks_mcp.tools.file_management import register_file_management_tools
    from solidworks_mcp.tools.modeling import register_modeling_tools
    from solidworks_mcp.tools.sketch_extras import register_sketch_extras_tools
    from solidworks_mcp.tools.sketching import register_sketching_tools

    mcp = FastMCP("equations-live")
    for register in (
        register_modeling_tools,
        register_sketching_tools,
        register_file_management_tools,
        register_analysis_tools,
        register_engineering_data_tools,
        register_equation_tools,
        register_sketch_extras_tools,
    ):
        await register(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


async def _block(tools: dict[str, Any], name: str) -> None:
    """A 40 x 40 mm block, 20 mm deep, on the Top plane."""
    assert (await tools["create_part"]({"name": name}))["status"] == "success"
    await _sketch(tools, "Top", {"x1": -20, "y1": -20, "x2": 20, "y2": 20})
    assert (await tools["create_extrusion"]({"depth": 20}))["status"] == "success"


async def _depth(tools: dict[str, Any]) -> Any:
    """The extrusion depth in mm, as get_dimension reads it."""
    read = await tools["get_dimension"]({"name": DEPTH})
    return read.get("dimension", {}).get("value")


async def test_a_global_variable_drives_the_depth(scratch: Any) -> None:
    """Depth drives the extrusion; a bad expression is refused; delete keeps it."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "equations")

    variable = await tools["set_equation"]({"name": "Depth", "expression": "30mm"})
    driven = await tools["set_equation"]({"name": DEPTH, "expression": '"Depth"'})
    at_30 = await _depth(tools)
    changed = await tools["set_equation"]({"name": "Depth", "expression": "45mm"})
    at_45 = await _depth(tools)
    mass = await tools["get_mass_properties"]()
    volume = round(float(mass["mass_properties"]["volume"]["value"]), 1)
    listed = await tools["list_equations"]()
    refused = await tools["set_equation"](
        {"name": "Width", "expression": '"NoSuchVariable" * 2'}
    )
    after_refusal = await tools["list_equations"]()
    deleted = await tools["delete_equation"]({"name": DEPTH})
    kept = await _depth(tools)

    evidence(
        "Depth drives the extrusion depth",
        {
            "added": [variable.get("message"), driven.get("message")],
            "depth_at_30_then_45": [at_30, at_45],
            "changed": changed.get("equation"),
            "volume_mm3": volume,
            "listed": listed.get("equations"),
        },
    )
    evidence(
        "A bad expression is refused; deleting keeps the last depth",
        {
            "refused": [
                refused["status"],
                refused.get("error_type"),
                refused["message"],
            ],
            "unchanged": after_refusal.get("equations") == listed.get("equations"),
            "deleted": [deleted.get("deleted"), deleted.get("equations")],
            "depth_after_delete": kept,
        },
    )
    assert variable["status"] == "success", variable
    assert driven["status"] == "success", driven
    assert at_30 == pytest.approx(30.0, abs=1e-6)
    assert changed["equation"]["action"] == "changed"
    assert at_45 == pytest.approx(45.0, abs=1e-6)
    assert volume == pytest.approx(72000.0, rel=1e-3)
    kinds = {row["name"]: row["kind"] for row in listed["equations"]}
    assert kinds == {"Depth": "global_variable", DEPTH: "dimension"}
    assert refused["error_type"] == "equation_refused", refused
    assert after_refusal["equations"] == listed["equations"]
    assert deleted["equations"] == ["Depth"]
    assert kept == pytest.approx(45.0, abs=1e-6)


async def test_an_equation_in_one_configuration(scratch: Any) -> None:
    """Depth = 50mm in Long only; Default keeps 30 mm."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "equation_configs")
    made = await tools["create_configuration"]({"name": "Long"})
    assert made["status"] == "success", made
    assert (await tools["set_equation"]({"name": "Depth", "expression": "30mm"}))[
        "status"
    ] == "success"
    assert (await tools["set_equation"]({"name": DEPTH, "expression": '"Depth"'}))[
        "status"
    ] == "success"

    long_only = await tools["set_equation"](
        {"name": "Depth", "expression": "50mm", "configurations": ["Long"]}
    )
    default_depth = await _depth(tools)
    await tools["activate_configuration"]({"name": "Long"})
    long_depth = await _depth(tools)
    await tools["activate_configuration"]({"name": "Default"})

    evidence(
        "Depth = 50mm in Long only",
        {
            "set": long_only.get("equation", long_only.get("message")),
            "depth_default_long": [default_depth, long_depth],
        },
    )
    assert long_only["status"] == "success", long_only
    assert default_depth == pytest.approx(30.0, abs=1e-6)
    assert long_depth == pytest.approx(50.0, abs=1e-6)


async def test_a_variable_typed_into_a_dimension(scratch: Any) -> None:
    """=Width sizes the sketch, and resizes the part when Width changes."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "typed_variables"}))
    for name, size in (("Width", "60mm"), ("Height", "30mm")):
        await _ok(await tools["set_equation"]({"name": name, "expression": size}))
    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    corners = {"x1": 0, "y1": 0, "x2": 45, "y2": 20}
    await _ok(await tools["add_rectangle"](corners))
    drawn = await _ok(await tools["list_sketch_entities"]())
    sides = [e for e in drawn["entities"] if "part_of" in e]
    bottom = next(s for s in sides if s["start"][1] == s["end"][1] == 0)
    right = next(s for s in sides if s["start"][0] == s["end"][0] == 45)

    typo = {"entity1": bottom["id"], "value": "=Widht"}
    refused = await tools["add_sketch_dimension"](typo)
    after = await _ok(await tools["list_sketch_entities"]())
    evidence("a mistyped variable is refused, and adds nothing", refused)
    assert refused["error_type"] == "invalid_input", refused
    assert after["relations"] == drawn["relations"]

    for side, value in ((bottom, "=Width"), (right, "=Height")):
        call = {"entity1": side["id"], "value": value}
        added = await _ok(await tools["add_sketch_dimension"](call))
        scratch.adapter._zoom_to_fit(scratch.adapter.currentModel)
        evidence(f"{value} in a dimension", added, call=f"add_sketch_dimension({call})")
    sized = await _ok(await tools["list_sketch_entities"]())
    lengths = sorted(e["length_mm"] for e in sized["entities"] if "part_of" in e)
    evidence("the open sketch took the variables' sizes", {"sides_mm": lengths})
    assert lengths == pytest.approx([30, 30, 60, 60], abs=1e-3)

    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 10}))
    _iso(scratch.adapter)
    assert await _volume(tools) == pytest.approx(18000, rel=1e-3)
    call = {"name": DEPTH, "value": "=Width / 4"}
    depth = await _ok(await tools["set_dimension"](call))
    evidence("the depth follows Width too", depth, call=f"set_dimension({call})")
    assert depth["dimension_update"]["new_value"] == pytest.approx(15, abs=1e-6)

    await _ok(await tools["set_equation"]({"name": "Width", "expression": "80mm"}))
    _iso(scratch.adapter)
    volume = await _volume(tools)
    evidence("Width is 80mm: 80 x 30 x 20 = 48000 mm³", {"volume_mm3": volume})
    assert volume == pytest.approx(48000, rel=1e-3)


async def test_a_typed_variable_with_two_configurations(scratch: Any) -> None:
    """One =Depth, and a Depth of its own in each configuration."""
    tools = await _tools(scratch.adapter)
    await _block(tools, "typed_two_configurations")
    await _ok(await tools["create_configuration"]({"name": "Long"}))
    await _ok(await tools["set_equation"]({"name": "Depth", "expression": "30mm"}))

    one = {"name": DEPTH, "value": "=Depth", "configurations": ["Long"]}
    refused = await tools["set_dimension"](one)
    evidence("an equation in Long only is refused, and changes nothing", refused)
    assert refused["error_type"] == "invalid_input", refused
    assert await _depth(tools) == pytest.approx(20, abs=1e-6)

    call = {"name": DEPTH, "value": "=Depth"}
    typed = await _ok(await tools["set_dimension"](call))
    evidence("=Depth drives both", typed, call=f"set_dimension({call})")
    longer = {"name": "Depth", "expression": "50mm", "configurations": ["Long"]}
    await _ok(await tools["set_equation"](longer))
    default_depth = await _depth(tools)
    await _ok(await tools["activate_configuration"]({"name": "Long"}))
    _iso(scratch.adapter)
    depths = {"Default": default_depth, "Long": await _depth(tools)}
    evidence("Depth is 50mm in Long", depths, call=f"set_equation({longer})")
    assert depths == pytest.approx({"Default": 30, "Long": 50}, abs=1e-6)


async def test_a_plate_sized_as_it_is_drawn(scratch: Any) -> None:
    """Variables first, one sketch, nothing to go back for."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "sized_as_drawn"}))
    for name, size in (("Width", "60mm"), ("Height", "30mm"), ("Bore", "10mm")):
        await _ok(await tools["set_equation"]({"name": name, "expression": size}))
    await _ok(await tools["create_sketch"]({"plane": "Front"}))

    plate = {"x1": 0, "y1": 0, "x2": 20, "y2": 10, "from_center": True}
    typo = await tools["add_rectangle"]({**plate, "width": "=Widht"})
    evidence("a mistyped variable is refused, and draws nothing", typo)
    assert typo["error_type"] == "invalid_input", typo
    assert (await _ok(await tools["list_sketch_entities"]()))["entities"] == []

    call = {**plate, "width": "=Width", "height": "=Height"}
    drawn = (await _ok(await tools["add_rectangle"](call)))["rectangle"]
    evidence("a rectangle sized as it is drawn", drawn, call=f"add_rectangle({call})")
    assert [drawn["width"], drawn["height"]] == pytest.approx([60, 30], abs=1e-3)
    bore = {"center_x": 0, "center_y": 0, "radius": 3, "diameter": "=Bore"}
    circle = (await _ok(await tools["add_circle"](bore)))["circle"]
    assert circle["diameter"] == pytest.approx(10, abs=1e-3)

    closed = await _ok(await tools["exit_sketch"]())
    evidence("closed fully defined", closed, call="exit_sketch()")
    assert closed["definition"] == "fully_defined"
    await _ok(await tools["create_extrusion"]({"depth": 10}))
    await _ok(await tools["set_equation"]({"name": "Width", "expression": "80mm"}))
    _iso(scratch.adapter)
    volume = await _volume(tools)
    evidence("Width is 80mm: (80 x 30 - 25 pi) x 10 = 23214.6 mm³", volume)
    assert volume == pytest.approx(23214.6, rel=1e-3)


async def test_a_fixed_circle_is_named(scratch: Any) -> None:
    """A circle held by a Fix closes, but isn't defined by design; one sized by Bore is."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "fixed_circle"}))
    await _ok(await tools["set_equation"]({"name": "Bore", "expression": "10mm"}))

    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    loose = {"center_x": 15, "center_y": 10, "radius": 5}
    circle = (await _ok(await tools["add_circle"](loose)))["circle"]
    call = {"entity1": circle["id"], "relation_type": "fix"}
    await _ok(await tools["add_sketch_constraint"](call))
    held = await _ok(await tools["exit_sketch"]())
    evidence(
        "held by a Fix: black, but not defined by design", held, call="exit_sketch()"
    )
    assert held["definition"] == "fully_defined"
    assert held["fixed"] == [circle["id"]]
    assert held["defined_by_design"] is False
    assert "Fix on" in held["definition_note"]

    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    sized = {"center_x": 0, "center_y": 0, "radius": 3, "diameter": "=Bore"}
    await _ok(await tools["add_circle"](sized))
    defined = await _ok(await tools["exit_sketch"]())
    evidence("sized by Bore at the origin: defined by design", defined)
    assert defined["definition"] == "fully_defined"
    assert defined["fixed"] == [] and defined["defined_by_design"] is True
