"""The Motion Analysis tools on the mock adapter. Spec: tools/motion-studies."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.motion import register_motion_tools
from solidworks_mcp.tools.motion_analysis import register_motion_analysis_tools

_ENDS = {
    "study": "Bounce",
    "component_a": "component-1",
    "face_point_a": [0, 0, 0],
    "component_b": "component-2",
    "face_point_b": [0, 0, 5],
}
_ON = {"study": "Bounce", "component": "component-1", "face_point": [0, 0, 0]}
_SPRING = {**_ENDS, "stiffness_n_mm": 2, "free_length_mm": 50}


@pytest.fixture
async def tools() -> dict[str, Any]:
    """The motion tools over two parts, with a study of each kind."""
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_assembly()
    await adapter.insert_component("base.sldprt")
    await adapter.insert_component("mass.sldprt")
    mcp: Any = FastMCP("motion")
    await register_motion_tools(mcp, adapter, {})
    assert await register_motion_analysis_tools(mcp, adapter, {}) == 4
    tools = {t.name: t.fn for t in await mcp.list_tools()}
    made = await tools["create_motion_study"]({"name": "Bounce", "analysis": True})
    assert made["analysis"] is True
    await tools["create_motion_study"]({"name": "Basic"})
    return tools


@pytest.mark.asyncio
async def test_each_feature_is_added(tools: dict[str, Any]) -> None:
    spring = await tools["add_motion_spring"](_SPRING)
    damper = await tools["add_motion_damper"]({**_ENDS, "damping_n_s_mm": 0.1})
    force = await tools["add_motion_force"]({**_ON, "force_n": -25})
    torque = await tools["add_motion_torque"]({**_ON, "torque_n_m": 0.5})

    assert spring["data"]["components"] == ["component-1", "component-2"]
    assert damper["data"]["damping_n_s_mm"] == 0.1
    assert (force["data"]["force_n"], torque["data"]["torque_n_m"]) == (-25, 0.5)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"study": "Basic"}, "is Basic Motion"),
        ({"study": "Nope"}, "No motion study"),
        ({"component_b": "component-1"}, "must differ"),
        ({"stiffness_n_mm": 0}, "greater than 0"),
    ],
)
async def test_what_is_refused(
    tools: dict[str, Any], change: dict[str, Any], words: str
) -> None:
    reply = await tools["add_motion_spring"]({**_SPRING, **change})
    assert (reply["error_type"], words in reply["message"]) == ("invalid_input", True)
