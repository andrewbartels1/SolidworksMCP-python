"""Connecting to SolidWorks at startup or on demand (#313).

Spec: server/connect-on-demand.
"""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest
import typer
from pydantic import BaseModel, ValidationError

from solidworks_mcp.config import DeploymentMode, SolidWorksMCPConfig
from solidworks_mcp.server import SolidWorksMCPServer, cli
from solidworks_mcp.tools import preflight
from solidworks_mcp.tools.tool_boundary import tool_boundary


class _PartInput(BaseModel):
    width: int


def _server(mock_config: SolidWorksMCPConfig, connect: str) -> SolidWorksMCPServer:
    server = SolidWorksMCPServer(mock_config.model_copy(update={"connect": connect}))
    server.config.deployment_mode = DeploymentMode.LOCAL
    server.setup = AsyncMock()  # type: ignore[method-assign]
    server._run_local_stdio = AsyncMock()  # type: ignore[method-assign]
    server.adapter = Mock()
    server.adapter.connect = AsyncMock(return_value=None)
    server.adapter.disconnect = AsyncMock(return_value=None)
    return server


async def _tool(name: str) -> dict[str, Any]:
    """A tool called ``name`` through the boundary, as the server runs it."""

    async def tool() -> dict[str, Any]:
        return {"status": "success"}

    tool.__name__ = name
    return await tool_boundary(tool)()


@pytest.mark.asyncio
async def test_startup_connects_when_the_server_starts(mock_config) -> None:
    server = _server(mock_config, "startup")

    await server.start()

    server.adapter.connect.assert_awaited_once()
    assert server.state.is_connected is True


@pytest.mark.asyncio
async def test_on_demand_connects_at_the_first_tool_that_needs_solidworks(
    mock_config,
) -> None:
    server = _server(mock_config, "on_demand")
    await server.start()
    try:
        assert server.state.is_connected is False
        server.adapter.connect.assert_not_awaited()

        for name in ("generate_vba_code", "lookup_api_method", "list_hole_sizes"):
            assert (await _tool(name))["status"] == "success"
        server.adapter.connect.assert_not_awaited()

        assert (await _tool("create_part"))["status"] == "success"
        assert (await _tool("create_sketch"))["status"] == "success"
    finally:
        await server.stop()

    server.adapter.connect.assert_awaited_once()


@pytest.mark.asyncio
async def test_a_failed_connect_fails_the_call_and_the_next_call_retries(
    mock_config,
) -> None:
    server = _server(mock_config, "on_demand")
    server.adapter.connect = AsyncMock(
        side_effect=[RuntimeError("no SolidWorks"), None]
    )
    await server.start()
    try:
        failed = await _tool("create_part")
        worked = await _tool("create_part")
    finally:
        await server.stop()

    assert failed["status"] == "error"
    assert failed["error_type"] == "solidworks_unavailable"
    assert "couldn't be connected for create_part: no SolidWorks" in failed["message"]
    assert worked["status"] == "success"
    assert server.adapter.connect.await_count == 2


@pytest.mark.asyncio
async def test_calls_during_a_connect_wait_for_it(mock_config) -> None:
    server = _server(mock_config, "on_demand")
    gate = asyncio.Event()

    async def slow_connect() -> None:
        await gate.wait()

    server.adapter.connect = AsyncMock(side_effect=slow_connect)
    await server.start()
    try:
        calls = [asyncio.create_task(_tool("create_part")) for _ in range(3)]
        await asyncio.sleep(0)
        gate.set()
        replies = await asyncio.gather(*calls)
    finally:
        await server.stop()

    assert all(r["status"] == "success" for r in replies)
    server.adapter.connect.assert_awaited_once()


@pytest.mark.asyncio
async def test_invalid_input_is_refused_before_connecting(mock_config) -> None:
    server = _server(mock_config, "on_demand")

    async def create_part(input_data: _PartInput) -> dict[str, Any]:
        return {"status": "success"}

    await server.start()
    try:
        reply = await tool_boundary(create_part)(input_data={"width": "wide"})
    finally:
        await server.stop()

    assert reply["status"] == "error"
    server.adapter.connect.assert_not_awaited()


@pytest.mark.asyncio
async def test_without_an_adapter_nothing_connects(mock_config) -> None:
    server = _server(mock_config, "on_demand")
    await server.start()
    server.adapter = None
    try:
        assert (await _tool("create_part"))["status"] == "success"
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_stop_removes_the_check(mock_config) -> None:
    server = _server(mock_config, "on_demand")
    await server.start()
    await server.stop()

    await _tool("create_part")

    server.adapter.connect.assert_not_awaited()
    assert preflight._checks == []


def test_the_setting_is_checked() -> None:
    assert SolidWorksMCPConfig(connect=" On_Demand ").connect == "on_demand"
    assert SolidWorksMCPConfig().connect == "startup"
    with pytest.raises(ValidationError, match="startup, on_demand"):
        SolidWorksMCPConfig(connect="ondemand")


def test_the_cli_refuses_a_misspelt_connect() -> None:
    with (
        patch("solidworks_mcp.server.load_config", return_value=SolidWorksMCPConfig()),
        pytest.raises(typer.BadParameter, match="startup, on_demand"),
    ):
        cli(
            config=None,
            mode=None,
            host="localhost",
            port=8000,
            debug=False,
            mock=False,
            year=None,
            connect="ondemand",
        )
