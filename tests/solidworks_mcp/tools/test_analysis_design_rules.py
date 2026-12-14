"""The check_design_rules tool (queue item 65). Spec: tools/design-rules."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from solidworks_mcp.adapters.base import (
    AdapterResult,
    AdapterResultStatus,
    ExtrusionParameters,
)
from solidworks_mcp.adapters.mock_design_measure import _measured
from solidworks_mcp.tools.analysis import register_analysis_tools


async def _tool(mcp_server: Any, adapter: Any, mock_config: Any) -> Any:
    await register_analysis_tools(mcp_server, adapter, mock_config)
    return next(
        t.fn for t in await mcp_server.list_tools() if t.name == "check_design_rules"
    )


def _adapter(measured: dict[str, Any]) -> Mock:
    adapter = Mock()
    adapter.measure_design = AsyncMock(
        return_value=AdapterResult(status=AdapterResultStatus.SUCCESS, data=measured)
    )
    return adapter


@pytest.mark.asyncio
async def test_a_plate_fails_its_machining_rules(mcp_server, mock_config) -> None:
    adapter = _adapter(_measured([0.0, 1.0, 0.0]))
    tool = await _tool(mcp_server, adapter, mock_config)

    reply = await tool({"direction": [0, 0, 5], "limits": {"draft_deg": 0.5}})

    adapter.measure_design.assert_awaited_once_with([0.0, 0.0, 5.0])
    assert reply["status"] == "success"
    assert reply["passed"] is False
    assert reply["message"] == (
        "4 of 4 rule(s) failed: min_wall, hole_edge, inside_radius, draft; 5 finding(s)"
    )
    assert reply["rule_set"] == "machined"
    assert reply["faces"] == 12
    assert reply["truncated"] is False
    assert reply["not_checked"] == {"draft": 0}


@pytest.mark.asyncio
async def test_a_clean_part_passes(mcp_server, mock_config) -> None:
    adapter = _adapter({"walls": [{"thickness_mm": 5.0}]})
    tool = await _tool(mcp_server, adapter, mock_config)

    reply = await tool({"rule_set": "moulded"})

    # No direction given: the adapter takes the part's Top Plane normal.
    adapter.measure_design.assert_awaited_once_with(None)
    assert reply["message"] == "Passed all 4 rule(s) checked"
    assert reply["direction"] is None
    assert reply["not_checked"] == {}


@pytest.mark.asyncio
async def test_on_the_mock_adapter(mcp_server, mock_adapter, mock_config) -> None:
    await mock_adapter.create_part()
    await mock_adapter.create_sketch("Top")
    await mock_adapter.add_rectangle(-20, -20, 20, 20)
    await mock_adapter.exit_sketch()
    await mock_adapter.create_extrusion(ExtrusionParameters(depth=10))
    tool = await _tool(mcp_server, mock_adapter, mock_config)

    reply = await tool({"rule_set": "sheet_metal"})

    assert reply["status"] == "success"
    assert reply["rules"][0]["skipped"] == "the sheet's thickness is the wall"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad",
    [
        {"direction": [0, 0, 0]},
        {"direction": [0, 1]},
        {"rule_set": "cast"},
        {"limits": {"min_wall_mm": -1}},
        {"limits": {"wall": 1}},
    ],
)
async def test_bad_inputs_are_refused(mcp_server, mock_config, bad: dict) -> None:
    adapter = _adapter({})
    tool = await _tool(mcp_server, adapter, mock_config)

    reply = await tool(bad)

    assert reply["error_type"] == "invalid_input"
    adapter.measure_design.assert_not_called()


@pytest.mark.asyncio
async def test_refusals(mcp_server, mock_config) -> None:
    missing = await (await _tool(mcp_server, object(), mock_config))({})
    assert missing["error_type"] == "not_supported"


@pytest.mark.asyncio
async def test_a_failed_measurement(mcp_server, mock_config) -> None:
    adapter = Mock()
    adapter.measure_design = AsyncMock(
        return_value=AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="The part has no solid body; build one first.",
            refused=True,
        )
    )
    tool = await _tool(mcp_server, adapter, mock_config)

    reply = await tool({})

    assert reply["status"] == "error"
    assert "Failed to measure the part" in reply["message"]
