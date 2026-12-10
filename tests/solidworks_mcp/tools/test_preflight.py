"""Checks awaited before a tool runs (#313). Spec: server/connect-on-demand."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel

from solidworks_mcp.tools import preflight
from solidworks_mcp.tools.tool_boundary import ToolOperationError, tool_boundary


class _Input(BaseModel):
    depth: float


@pytest.mark.asyncio
async def test_a_check_runs_before_the_tool_and_can_stop_it() -> None:
    seen: list[str] = []

    async def note(name: str) -> None:
        seen.append(name)
        if name == "refused":
            raise ToolOperationError("SolidWorks is not running")

    async def refused() -> dict[str, Any]:
        raise AssertionError("must not run")

    async def runs() -> dict[str, Any]:
        seen.append("ran")
        return {"status": "success"}

    preflight.add(note)
    try:
        stopped = await tool_boundary(refused)()
        done = await tool_boundary(runs)()
    finally:
        preflight.remove(note)

    assert seen == ["refused", "runs", "ran"]
    assert stopped["error_type"] == "solidworks_unavailable"
    assert done == {"status": "success"}


@pytest.mark.asyncio
async def test_invalid_input_is_refused_before_any_check() -> None:
    seen: list[str] = []

    async def note(name: str) -> None:
        seen.append(name)

    async def tool(input_data: _Input) -> dict[str, Any]:
        return {"status": "success"}

    preflight.add(note)
    try:
        reply = await tool_boundary(tool)({"depth": "deep"})
    finally:
        preflight.remove(note)

    assert reply["error_type"] == "invalid_input"
    assert seen == []


@pytest.mark.asyncio
async def test_remove_is_safe_and_run_without_checks_does_nothing() -> None:
    async def never(name: str) -> None:
        raise AssertionError(name)

    preflight.remove(never)
    await preflight.run("create_part")
