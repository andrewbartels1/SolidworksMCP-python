"""Listeners on every tool reply (queue item 66). Spec: tools/live-checked-versions."""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.tools import call_log
from solidworks_mcp.tools.tool_boundary import ToolOperationError, tool_boundary


def test_listening_collects_calls_and_stops_after() -> None:
    with call_log.listening() as calls:
        call_log.notify("create_part", {"status": "success"})
        call_log.notify("add_fillet", {"status": "error"})
    call_log.notify("export_step", {"status": "success"})

    assert calls == [("create_part", "success"), ("add_fillet", "error")]
    assert call_log.listeners == []


def test_a_listener_is_removed_even_when_the_block_raises() -> None:
    with pytest.raises(RuntimeError), call_log.listening():
        raise RuntimeError("boom")

    assert call_log.listeners == []


@pytest.mark.asyncio
async def test_the_boundary_notifies_successes_and_errors() -> None:
    async def works() -> dict[str, Any]:
        return {"status": "success"}

    async def fails() -> dict[str, Any]:
        raise ToolOperationError("no")

    with call_log.listening() as calls:
        await tool_boundary(works)()
        await tool_boundary(fails)()

    assert calls == [("works", "success"), ("fails", "error")]
