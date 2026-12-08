"""Act on the document you meant (queue item 62), checked on real SolidWorks.

Two parts are open. A change whose ``expect_document`` names the part that
isn't active is refused, and the active part gains no feature. Then the
SolidWorks window is switched to the other part outside the server, as a user
would: ``list_open_documents`` shows the active and working documents apart,
and a change naming the server's part is refused too. After
``activate_document`` the same change runs.

Run it with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        tests/live/test_live_sw_documents.py::test_a_change_meant_for_another_document

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _ok

pytestmark = pytest.mark.asyncio


async def _tools(adapter: Any) -> dict[str, Any]:
    """The modeling, sketching and file-management tools on ``adapter``."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.file_management import register_file_management_tools
    from solidworks_mcp.tools.modeling import register_modeling_tools
    from solidworks_mcp.tools.sketching import register_sketching_tools

    mcp = FastMCP("documents-live")
    for register in (
        register_modeling_tools,
        register_sketching_tools,
        register_file_management_tools,
    ):
        await register(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


async def _working(tools: dict[str, Any]) -> str:
    """The title of the document the server works on."""
    listed = await _ok(await tools["list_open_documents"]())
    return next(d["title"] for d in listed["documents"] if d["is_working"])


async def _feature_count(tools: dict[str, Any]) -> int:
    """How many features the working part has."""
    return int((await _ok(await tools["list_features"]({})))["count"])


def _switch_window(adapter: Any, title: str) -> None:
    """Activate a window the way a user would: not through the server (staging)."""
    from solidworks_mcp.adapters.solidworks.io import _byref_int

    adapter._attempt(lambda: adapter.swApp.ActivateDoc3(title, False, 0, _byref_int()))


async def test_a_change_meant_for_another_document(scratch: Any) -> None:
    """A change naming the inactive part is refused; after activate_document it runs."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "expected_plate"}))
    plate = await _working(tools)
    await _ok(await tools["create_part"]({"name": "other_bracket"}))
    bracket = await _working(tools)
    before = await _feature_count(tools)

    call = {"plane": "Top", "expect_document": plate}
    refused = await tools["create_sketch"](call)
    evidence(
        f"{bracket} is active: a sketch meant for {plate} is refused",
        refused,
        call=f"create_sketch({call})",
    )
    assert refused["error_type"] == "unexpected_document"
    assert await _feature_count(tools) == before

    _switch_window(scratch.adapter, plate)
    listed = await _ok(await tools["list_open_documents"]())
    evidence(
        "the window switched outside the server: active and working differ", listed
    )
    flags = {d["title"]: (d["is_active"], d["is_working"]) for d in listed["documents"]}
    assert flags[plate] == (True, False) and flags[bracket] == (False, True)
    switched = await tools["create_sketch"](
        {"plane": "Top", "expect_document": bracket}
    )
    evidence(f"a sketch meant for the server's {bracket} is refused too", switched)
    assert switched["error_type"] == "unexpected_document"

    await _ok(await tools["activate_document"]({"title_or_path": plate}))
    sketch = await tools["create_sketch"](call)
    circle = {"center_x": 0, "center_y": 0, "radius": 5, "expect_document": plate}
    await _ok(await tools["add_circle"](circle))
    closed = await tools["exit_sketch"]({"expect_document": plate})
    evidence(f"after activate_document, the sketch goes into {plate}", closed)
    assert sketch["status"] == "success" and closed["status"] == "success"
    assert await _working(tools) == plate
