"""``run_batch`` on real SolidWorks (#349).

Opens a part, sketches and reads the model back in one batch, so the
session and the active document stay the same.

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.tools import register_tools

pytestmark = pytest.mark.asyncio


async def test_run_batch_keeps_the_document_across_calls(
    live_adapter: Any, scratch: Any
) -> None:
    mcp = FastMCP("run-batch-live")
    await register_tools(mcp, live_adapter, {})
    result = await mcp.call_tool(
        "run_batch",
        {
            "input_data": {
                "calls": [
                    {
                        "tool": "create_part",
                        "arguments": {"input_data": {"name": "BatchPlate"}},
                    },
                    {
                        "tool": "create_sketch",
                        "arguments": {"input_data": {"plane": "Top"}},
                    },
                    {"tool": "exit_sketch", "arguments": {}},
                    {"tool": "get_model_info", "arguments": {}},
                ]
            }
        },
    )
    reply = result.structured_content
    assert reply is not None

    assert reply["status"] == "success"
    assert [row["status"] for row in reply["results"]] == ["success"] * 4
    info = reply["results"][3]["result"]
    assert info["status"] == "success"
    assert info.get("model_info")
    assert scratch is not None
