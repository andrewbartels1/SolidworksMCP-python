"""The motion tools on the mock adapter (queue item 75). Spec: tools/motion-studies."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.motion import register_motion_tools


async def _tools(adapter: Any) -> dict[str, Any]:
    mcp: Any = FastMCP("motion")
    assert await register_motion_tools(mcp, adapter, {}) == 3
    return {t.name: t.fn for t in await mcp.list_tools()}


@pytest.fixture
async def tools() -> dict[str, Any]:
    """The tools over a mock assembly of two parts, with a study named Spin."""
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_assembly()
    await adapter.insert_component("wheel.sldprt")
    await adapter.insert_component("disc.sldprt")
    tools = await _tools(adapter)
    made = await tools["create_motion_study"]({"name": "Spin", "gravity": "-y"})
    assert (made["status"], made["study"], made["gravity"]) == ("success", "Spin", "-y")
    return tools


_MOTOR = {"study": "Spin", "component": "component-1", "face_point": [20, 0, 5]}


@pytest.mark.asyncio
async def test_a_wheel_turns_and_a_disc_falls(tools: dict[str, Any]) -> None:
    motor = await tools["add_motion_motor"]({**_MOTOR, "speed": 60})
    ran = await tools["measure_motion"](
        {"study": "Spin", "components": ["component-1", "component-2"], "samples": 5}
    )

    assert motor["motor"]["speed"] == 60
    wheel, disc = ran["components"].values()
    assert wheel["rotation_deg"] == pytest.approx(360)
    assert disc["displacement_mm"] == pytest.approx([0, -4903.325, 0])
    assert [f["time_s"] for f in disc["frames"]] == [0, 0.25, 0.5, 0.75, 1]


@pytest.mark.asyncio
async def test_a_linear_motor_and_a_part_with_nothing_to_move_it(
    tools: dict[str, Any],
) -> None:
    await tools["create_motion_study"]({"name": "Slide"})
    slide = {**_MOTOR, "study": "Slide", "motor_type": "linear", "speed": 20}
    await tools["add_motion_motor"](slide)
    ran = await tools["measure_motion"](
        {"study": "Slide", "components": ["component-1", "component-2"]}
    )

    moved = [went["displacement_mm"] for went in ran["components"].values()]
    assert moved == [[0, 0, 20], [0, 0, 0]]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "payload"),
    [
        ("create_motion_study", {"name": "Spin"}),
        ("create_motion_study", {"name": "Long", "duration_s": 31}),
        ("create_motion_study", {"name": "Up", "gravity": "up"}),
        ("add_motion_motor", _MOTOR),
        ("add_motion_motor", {**_MOTOR, "speed": 6, "face_point": [1, 2]}),
        ("add_motion_motor", {**_MOTOR, "speed": 6, "study": "Nope"}),
        ("measure_motion", {"study": "Spin", "components": []}),
        ("measure_motion", {"study": "Spin", "components": ["component-9"]}),
    ],
)
async def test_what_is_refused(
    tools: dict[str, Any], tool: str, payload: dict[str, Any]
) -> None:
    assert (await tools[tool](payload))["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_a_part_has_no_motion_study() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()

    reply = await (await _tools(adapter))["create_motion_study"]({"name": "Spin"})

    assert reply["error_type"] == "wrong_document_type"
