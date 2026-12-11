"""Connecting to SolidWorks on demand (#313), on the real server.

The server is built with ``connect="on_demand"`` and driven through an MCP
client, as a client would drive it. A lookup leaves it unconnected; the first
tool that needs SolidWorks connects it, once.

SolidWorks is already open for a live run (it is never relaunched here), so
the connection attaches to it. The full check, with SolidWorks closed, is done
by hand: see ``openspec/changes/connect-on-demand/tasks.md`` 2.2.

Run it with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_connect_on_demand.py

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows (see
``tests/live/conftest.py``).
"""

from __future__ import annotations

import pytest
from fastmcp import Client

from solidworks_mcp.config import SolidWorksMCPConfig
from solidworks_mcp.server import SolidWorksMCPServer
from tests.live.conftest import _require_running_solidworks
from tests.live.evidence import evidence


@pytest.mark.asyncio
async def test_a_lookup_leaves_solidworks_alone_and_a_model_tool_connects() -> None:
    """A lookup doesn't connect; ``get_model_info`` connects; the next call reuses it."""
    _require_running_solidworks()
    server = SolidWorksMCPServer(
        SolidWorksMCPConfig(mock_solidworks=False, connect="on_demand")
    )
    await server.setup()
    await server.prepare_connection()
    try:
        async with Client(server.mcp) as client:
            lookup = await client.call_tool(
                "lookup_api_method",
                {"input_data": {"interface": "ISldWorks", "method": "NewDocument"}},
                raise_on_error=False,
            )
            evidence(
                "after lookup_api_method",
                {
                    "status": (lookup.structured_content or {}).get("status"),
                    "connected": server.state.is_connected,
                },
            )
            assert server.state.is_connected is False

            first = await client.call_tool("get_model_info", {}, raise_on_error=False)
            second = await client.call_tool("get_model_info", {}, raise_on_error=False)
            evidence(
                "after get_model_info, twice",
                {
                    "first": (first.structured_content or {}).get("status"),
                    "second": (second.structured_content or {}).get("status"),
                    "connected": server.state.is_connected,
                },
            )
            assert server.state.is_connected is True
    finally:
        await server.stop()
