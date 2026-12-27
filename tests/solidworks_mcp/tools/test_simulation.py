"""The stress study tools on the mock adapter. Spec: tools/simulation-studies."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.simulation import register_simulation_tools


async def _tools(kind: str) -> dict[str, Any]:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await getattr(adapter, f"create_{kind}")()
    mcp: Any = FastMCP("simulation")
    count = await register_simulation_tools(mcp, adapter, {})
    tools = {t.name: t.fn for t in await mcp.list_tools()}
    assert len(tools) == count
    return tools


@pytest.fixture
async def part() -> dict[str, Any]:
    """The tools over an open mock part."""
    return await _tools("part")


@pytest.fixture
async def assembly() -> dict[str, Any]:
    """The tools over an open mock assembly."""
    return await _tools("assembly")


async def _ok(reply: Any) -> Any:
    got = await reply
    assert got["status"] == "success", got
    return got["data"]


async def _bent(tools: dict[str, Any], study_type: str = "static") -> None:
    """A bar held at one end and pushed at the other with 1 kN."""
    await _ok(tools["create_study"]({"name": "Bend", "study_type": study_type}))
    await _ok(tools["set_study_material"]({"material_name": "AISI 1020"}))
    await _ok(tools["add_fixture"]({"faces": [[0, 5, 5]]}))
    load = {"faces": [[200, 5, 5]], "load_type": "force", "value": 1000}
    await _ok(tools["add_load"](load))


@pytest.mark.asyncio
async def test_a_static_study_from_start_to_finish(part: dict[str, Any]) -> None:
    await _bent(part)
    (listed,) = (await _ok(part["list_studies"]()))["studies"]
    assert (listed["fixture_count"], listed["load_count"]) == (1, 1)
    assert (listed["active"], listed["has_results"]) == (True, False)

    solved = await _ok(part["run_study"]({}))
    results = await _ok(part["get_study_results"]({}))
    quick = await _ok(part["get_study_results"]({"reactions": False}))
    at = await _ok(part["measure_study_points"]({"points": [[100, 5, 5]]}))

    assert solved["meshed_with_defaults"] is True
    assert results["von_mises_mpa"]["max"]["value"] == 10
    assert results["reaction_force_n"] == {"x": -1000, "y": 0, "z": 0}
    assert quick["reaction_force_n"] is None
    assert at["points"][0]["von_mises_mpa"] == 10


@pytest.mark.asyncio
async def test_other_loads_meshes_and_deleting_an_item(part: dict[str, Any]) -> None:
    await _ok(part["create_study"]({"name": "S"}))
    torque = {"faces": ["pr1:a"], "load_type": "torque", "value": 5}
    twist = await _ok(part["add_load"](torque))
    along = {"beams": "all", "load_type": "force", "value": 50, "per_length": True}
    spread = await _ok(part["add_load"]({**along, "direction": "Top Plane"}))
    remote = await _ok(
        part["add_remote_load"](
            {
                "faces": [[0, 0, 0]],
                "force_n": [0, -10, 0],
                "location_mm": [50, 0, 0],
                "connection": "rigid",
            }
        )
    )
    first = await _ok(part["add_gravity"]({}))
    second = await _ok(part["add_gravity"]({"acceleration_m_s2": 1.62}))
    control = {"edges": [[0, 0, 0]], "element_size_mm": 0.5}
    finer = await _ok(part["add_mesh_control"](control))
    mesh = await _ok(part["create_study_mesh"]({"element_size_mm": 3}))
    gone = await _ok(part["delete_study_item"]({"name": "Force-1"}))
    left = await _ok(part["list_study_setup"]({"study": "S"}))

    assert (twist["units"], twist["axis"]["created"]) == ("N·m", True)
    assert (spread["units"], spread["beams"]) == ("N/m", "all")
    assert remote["force_n"] == [0, -10, 0]
    assert (first["replaced"], second["replaced"]) == (False, True)
    assert (finer["ratio"], mesh["element_size_mm"]) == (1.5, 3)
    assert gone["removed"]["type"] == "force"
    assert left["counts"]["load"] == 3


@pytest.mark.asyncio
async def test_a_frame_s_members(part: dict[str, Any]) -> None:
    await _ok(part["create_study"]({"name": "Frame"}))
    beams = await _ok(part["set_study_beams"]({}))
    solid = await _ok(part["set_study_beams"]({"element": "solid"}))
    assert (beams["beam_count"], solid["beam_count"]) == (1, 0)


@pytest.mark.asyncio
@pytest.mark.parametrize(("study_type", "count"), [("frequency", 5), ("buckling", 1)])
async def test_modes(part: dict[str, Any], study_type: str, count: int) -> None:
    await _bent(part, study_type)
    await _ok(part["run_study"]({}))
    results = await _ok(part["get_study_results"]({}))
    assert results["study_type"] == study_type
    assert len(results["modes"]) == count


@pytest.mark.asyncio
async def test_a_thermal_study_steady_and_over_time(part: dict[str, Any]) -> None:
    await _ok(part["create_study"]({"name": "Warm", "study_type": "thermal"}))
    await _ok(part["set_study_material"]({"material_name": "AISI 1020"}))
    early = await part["run_study"]({})
    cooled = {"faces": ["pr1:a"], "load_type": "convection", "value": 25}
    held = await _ok(part["add_thermal_load"]({**cooled, "ambient_c": 20}))
    times = {"total_time_s": 60, "time_step_s": 5, "initial_temperature_c": 90}
    over = await _ok(part["set_thermal_transient"](times))
    await _ok(part["run_study"]({}))
    results = await _ok(part["get_study_results"]({}))

    assert "a temperature or convection" in early["message"]
    assert (held["thermal_loads"], over["steps"]) == (["convection"], 12)
    assert results["temperature_c"]["max"] == 60


@pytest.mark.asyncio
async def test_fatigue_repeats_a_static_study(part: dict[str, Any]) -> None:
    await _bent(part)
    await _ok(part["create_study"]({"name": "Life", "study_type": "fatigue"}))
    early = await part["run_study"]({})
    event = {"static_study": "Bend", "cycles": 100000}
    added = await _ok(part["add_fatigue_event"](event))
    await _ok(part["run_study"]({}))
    results = await _ok(part["get_study_results"]({}))

    assert "a fatigue event" in early["message"]
    assert (added["event"], added["cycles"]) == ("Event-1", 100000)
    assert results["damage_percent"]["max"] == 10


def _at(component: str) -> dict[str, Any]:
    return {"component": component, "point_mm": [1, 2, 3]}


@pytest.mark.asyncio
async def test_components_touching_bolted_and_pinned(assembly: dict[str, Any]) -> None:
    await _ok(assembly["create_study"]({"name": "Joint"}))
    metal = {"material_name": "Alloy Steel", "component": "a-1"}
    assert (await _ok(assembly["set_study_material"](metal)))["component"] == "a-1"
    sides = {"faces_a": [_at("a-1")], "faces_b": [_at("b-1")]}
    contact = await _ok(assembly["add_contact_set"](sides))
    pin = await _ok(assembly["add_pin_connector"]({**sides, "keyed": True}))
    rims = {"head_edge": _at("a-1"), "nut_edge": _at("b-1"), "shank_diameter_mm": 8}
    bolt = await _ok(assembly["add_bolt_connector"](rims))
    load = {"faces": [_at("a-1")], "load_type": "force", "value": 100}
    await _ok(assembly["add_load"](load))
    await _ok(assembly["add_fixture"]({"faces": [_at("b-1")]}))
    await _ok(assembly["run_study"]({}))
    at = await _ok(assembly["measure_study_points"]({"points": [_at("a-1")]}))

    assert contact["contact_type"] == "no_penetration"
    assert (pin["keyed"], bolt["preload_type"]) == (True, "axial")
    assert at["points"][0]["node_mm"] == [1, 2, 3]
    copied = await assembly["create_solid_copy"]({})
    assert copied["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_a_solid_copy(part: dict[str, Any]) -> None:
    asked = await _ok(part["create_solid_copy"]({"output_path": "C:/t/x.sldprt"}))
    beside = await _ok(part["create_solid_copy"]({}))
    assert asked["parasolid_path"] == "C:/t/x.x_t"
    assert beside["path"].endswith("_solid.sldprt")


@pytest.mark.asyncio
async def test_what_is_refused(part: dict[str, Any]) -> None:
    none = await part["run_study"]({})
    await _ok(part["create_study"]({"name": "S"}))
    held = {"faces": ["pr1:a"], "load_type": "temperature", "value": 20}
    warm = {"name": "T", "study_type": "thermal", "adaptive": "h"}
    refused = {
        "There is no study": none,
        "already exists": await part["create_study"]({"name": "S"}),
        "No study named 'T'": await part["run_study"]({"study": "T"}),
        "a material (set_study_material)": await part["run_study"]({}),
        "has no results": await part["get_study_results"]({}),
        "no item named": await part["delete_study_item"]({"name": "Force-9"}),
        "not a thermal study": await part["add_thermal_load"](held),
        "static": await part["create_study"](warm),
    }
    for words, reply in refused.items():
        assert words in reply["message"]
        assert reply["error_type"] == "invalid_input", reply


@pytest.mark.asyncio
async def test_a_drawing_has_no_studies() -> None:
    tools = await _tools("drawing")
    reply = await tools["list_studies"]()
    assert "needs an open part or assembly" in reply["message"]


@pytest.mark.asyncio
async def test_a_result_with_no_load_has_no_safety_factor(part: dict[str, Any]) -> None:
    await _ok(part["create_study"]({"name": "Weight"}))
    await _ok(part["set_study_material"]({"material_name": "AISI 1020"}))
    await _ok(part["add_fixture"]({"faces": ["pr1:a"]}))
    await _ok(part["add_gravity"]({}))
    await _ok(part["run_study"]({}))
    results = await _ok(part["get_study_results"]({}))
    assert results["factor_of_safety"]["min"] is None
