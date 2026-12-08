"""Exports and saves say whether they wrote the file (queue item 63), on real SolidWorks.

A block is exported to STEP at a new path: ``written_this_run`` is true and
``size_bytes`` matches the file on disk. A second export over the same file
is written again (a new time, a new header). The part is saved to a new
path, then, after an equation makes a change, saved in place: both are
written, and the in-place save found its path from ``list_open_documents``.

Run it with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        tests/live/test_live_sw_file_writes.py::test_an_export_says_it_wrote_the_file

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _ok
from tests.live.test_live_sw_beta_tools import _sketch

pytestmark = pytest.mark.asyncio


async def _tools(adapter: Any) -> dict[str, Any]:
    """The modeling, sketching, export, equation and file tools on ``adapter``."""
    from fastmcp import FastMCP

    from solidworks_mcp.tools.equations import register_equation_tools
    from solidworks_mcp.tools.export import register_export_tools
    from solidworks_mcp.tools.file_management import register_file_management_tools
    from solidworks_mcp.tools.modeling import register_modeling_tools
    from solidworks_mcp.tools.sketching import register_sketching_tools

    mcp = FastMCP("file-writes-live")
    for register in (
        register_modeling_tools,
        register_sketching_tools,
        register_export_tools,
        register_file_management_tools,
        register_equation_tools,
    ):
        await register(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


async def test_an_export_says_it_wrote_the_file(scratch: Any, tmp_path: Path) -> None:
    """New, overwritten and in-place files are each reported as written this run."""
    tools = await _tools(scratch.adapter)
    await _ok(await tools["create_part"]({"name": "written_block"}))
    await _sketch(tools, "Top", {"x1": -20, "y1": -20, "x2": 20, "y2": 20})
    await _ok(await tools["create_extrusion"]({"depth": 10}))

    step = str(tmp_path / "written_block.step")
    first = await _ok(await tools["export_step"]({"file_path": step}))
    evidence("a STEP export to a new path", first, call=f"export_step({step})")
    assert first["written_this_run"] is True
    assert first["size_bytes"] == os.path.getsize(step)

    again = await _ok(await tools["export_step"]({"file_path": step}))
    evidence("the same export again, over the first file", again)
    assert again["written_this_run"] is True

    part = str(tmp_path / "written_block.SLDPRT")
    scratch.written_files.append(part)
    saved = await _ok(await tools["save_file"]({"file_path": part}))
    evidence("saved to a new path", saved)
    assert saved["written_this_run"] is True

    await _ok(await tools["set_equation"]({"name": "Width", "expression": "40mm"}))
    in_place = await _ok(await tools["save_file"]({}))
    evidence("changed, then saved in place", in_place, call="save_file({})")
    assert in_place["written_this_run"] is True
    assert in_place["size_bytes"] == os.path.getsize(part)
