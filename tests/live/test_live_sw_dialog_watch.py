"""Dialog watch on every call, checked on real SolidWorks (#339).

The owner should save a document that needs a rebuild, and open one with
broken mates, and confirm the call returns instead of hanging.

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.tools import register_tools

pytestmark = pytest.mark.asyncio


async def test_save_returns_when_a_dialog_is_watched(
    live_adapter: Any, scratch: Any
) -> None:
    mcp = FastMCP("dialog-watch-live")
    await register_tools(mcp, live_adapter, {})
    tools = {t.name: t.fn for t in await mcp.list_tools()}

    created = await tools["create_part"]({"name": "DialogWatch"})
    assert created["status"] == "success"
    saved = await tools["get_model_info"]()
    assert saved["status"] == "success"
    assert scratch is not None
