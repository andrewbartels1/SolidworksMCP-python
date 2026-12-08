"""Every export and save says whether it wrote its file. Spec: tools/file-writes."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools import register_tools
from solidworks_mcp.tools.file_writes import reports_writes


@pytest.fixture(scope="module")
def tools() -> dict[str, Any]:
    """Every registered tool function, by name."""

    async def _tools() -> list[Any]:
        mcp = FastMCP("writes")
        await register_tools(mcp, MockSolidWorksAdapter({}), {})
        return list(await mcp.list_tools())

    return {tool.name: tool.fn for tool in asyncio.run(_tools())}


def test_every_export_and_save_reports_its_file(tools) -> None:
    writers = {name for name in tools if name.startswith(("export_", "save_"))}

    assert len(writers) == 13
    assert sorted(name for name in writers if not reports_writes(tools[name])) == []


def test_no_other_tool_reports_a_write(tools) -> None:
    others = [
        name
        for name, fn in tools.items()
        if reports_writes(fn) and not name.startswith(("export_", "save_"))
    ]

    assert others == []


@pytest.mark.asyncio
async def test_the_mock_writes_nothing_and_says_so(tmp_path: Path) -> None:
    mcp = FastMCP("writes")
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await register_tools(mcp, adapter, {})
    await adapter.create_part(name="Plate")
    export = await mcp.get_tool("export_step")

    reply = await export.fn({"file_path": str(tmp_path / "plate.step")})

    assert reply["status"] == "success"
    assert reply["written_this_run"] is False
    assert "wasn't written during this call" in reply["warning"]
