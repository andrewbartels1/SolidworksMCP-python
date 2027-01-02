"""Every tool call watches SolidWorks dialogs (#339)."""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.tools.tool_boundary import ToolOperationError, tool_boundary
from tests.solidworks_mcp.adapters.solidworks.test_dialog_watch import FakeWindows


class _Adapter:
    def __init__(self, windows: FakeWindows) -> None:
        self.dialog_pid = 42
        self.dialog_windows = windows


@pytest.mark.asyncio
async def test_a_cancel_dialog_is_answered_and_listed() -> None:
    windows = FakeWindows(
        {
            1: (
                "SOLIDWORKS",
                [
                    (201, "Static", "Overwrite?"),
                    (101, "Button", "OK"),
                    (102, "Button", "Cancel"),
                ],
            )
        }
    )

    async def save_file() -> dict[str, Any]:
        return {"status": "success", "message": "saved"}

    wrapped = tool_boundary(save_file, adapter=_Adapter(windows))
    reply = await wrapped()

    assert reply["status"] == "success"
    assert reply["dialogs"][0]["answer"] == "Cancel"
    assert windows.posted


@pytest.mark.asyncio
async def test_a_single_button_dialog_is_answered() -> None:
    windows = FakeWindows({1: ("SOLIDWORKS", [(102, "Button", "OK")])})

    async def save_file() -> dict[str, Any]:
        return {"status": "success", "message": "saved"}

    wrapped = tool_boundary(save_file, adapter=_Adapter(windows))
    reply = await wrapped()

    assert reply["status"] == "success"
    assert reply["dialogs"][0]["answer"] == "OK"


@pytest.mark.asyncio
async def test_a_yes_no_dialog_fails_the_call_and_names_it() -> None:
    windows = FakeWindows(
        {1: ("Save?", [(101, "Button", "&Yes"), (102, "Button", "&No")])}
    )

    async def save_file() -> dict[str, Any]:
        return {"status": "success", "message": "saved"}

    wrapped = tool_boundary(save_file, adapter=_Adapter(windows))
    reply = await wrapped()

    assert reply["status"] == "error"
    assert reply["error_type"] == "dialog_waiting"
    assert "Save?" in reply["message"]
    assert reply["dialogs"][0]["title"] == "Save?"
    assert windows.posted == []


@pytest.mark.asyncio
async def test_a_yes_no_dialog_opened_during_the_call_fails_it() -> None:
    windows = FakeWindows({})

    async def save_file() -> dict[str, Any]:
        windows.open[1] = ("Save?", [(101, "Button", "&Yes"), (102, "Button", "&No")])
        return {"status": "success", "message": "saved"}

    wrapped = tool_boundary(save_file, adapter=_Adapter(windows))
    reply = await wrapped()

    assert reply["status"] == "error"
    assert reply["error_type"] == "dialog_waiting"
    assert reply["dialogs"][0]["title"] == "Save?"
    assert windows.posted == []


@pytest.mark.asyncio
async def test_a_failed_call_keeps_its_own_error_and_lists_the_dialog() -> None:
    windows = FakeWindows({})

    async def save_file() -> dict[str, Any]:
        windows.open[1] = ("Save?", [(101, "Button", "&Yes"), (102, "Button", "&No")])
        return {"status": "error", "message": "Save failed", "error_type": "x"}

    wrapped = tool_boundary(save_file, adapter=_Adapter(windows))
    reply = await wrapped()

    assert reply["status"] == "error"
    assert reply["message"] == "Save failed"
    assert reply["dialogs"][0]["answer"] is None


@pytest.mark.asyncio
async def test_a_nested_call_that_raises_lists_its_dialog() -> None:
    windows = FakeWindows({})

    async def inner() -> dict[str, Any]:
        windows.open[1] = (
            "SOLIDWORKS",
            [(201, "Static", "Done"), (102, "Button", "OK")],
        )
        raise ToolOperationError("inner failed")

    adapter = _Adapter(windows)
    wrapped_inner = tool_boundary(inner, adapter=adapter)

    async def outer() -> dict[str, Any]:
        reply = await wrapped_inner()
        assert reply["status"] == "error"
        assert reply["message"] == "inner failed"
        assert [d["answer"] for d in reply["dialogs"]] == ["OK"]
        return {"status": "success", "message": "done"}

    reply = await tool_boundary(outer, adapter=adapter)()
    assert [d["answer"] for d in reply["dialogs"]] == ["OK"]
