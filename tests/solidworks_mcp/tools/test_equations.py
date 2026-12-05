"""The equation tools, through the error boundary, on the mock adapter.

Spec: tools/equations.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.equations import register_equation_tools
from solidworks_mcp.tools.modeling import register_modeling_tools
from solidworks_mcp.tools.sketching import register_sketching_tools

pytestmark = pytest.mark.asyncio


async def _tools(adapter: Any = None) -> dict[str, Any]:
    if adapter is None:
        adapter = MockSolidWorksAdapter({})
        await adapter.connect()
        await adapter.create_part()
    mcp = FastMCP("equations")
    assert await register_equation_tools(mcp, adapter, {}) == 3
    return {t.name: t.fn for t in await mcp.list_tools()}


async def test_set_list_and_delete() -> None:
    tools = await _tools()
    added = await tools["set_equation"]({"name": " Width ", "expression": "60mm"})
    driven = await tools["set_equation"](
        {"name": "D1@Sketch1", "expression": '"Width" / 2', "configurations": "this"}
    )
    listed = await tools["list_equations"]()
    deleted = await tools["delete_equation"]({"name": "D1@Sketch1"})

    assert added["message"] == "Added Width = 60mm"
    assert driven["equation"]["value"] == 30.0
    assert listed["count"] == 2
    assert [row["kind"] for row in listed["equations"]] == [
        "global_variable",
        "dimension",
    ]
    assert deleted["message"] == "Deleted equation D1@Sketch1"
    assert deleted["equations"] == ["Width"]


async def test_a_refused_expression_is_equation_refused() -> None:
    tools = await _tools()
    result = await tools["set_equation"]({"name": "X", "expression": '"Nope" * 2'})
    assert result["status"] == "error"
    assert result["error_type"] == "equation_refused"
    assert "list_equations" in result["hint"]


@pytest.mark.parametrize(
    ("call", "payload"),
    [
        ("set_equation", {"name": "D9@Nowhere", "expression": "1"}),
        ("delete_equation", {"name": "Ghost"}),
    ],
)
async def test_unknown_names_are_invalid_input(
    call: str, payload: dict[str, Any]
) -> None:
    result = await (await _tools())[call](payload)
    assert result["error_type"] == "invalid_input", result
    assert "list_" in result["hint"]


@pytest.mark.parametrize(
    "payload",
    [
        {"name": " ", "expression": "1"},
        {"name": '"Width"', "expression": "1"},
        {"name": "A=B", "expression": "1"},
        {"name": "Width", "expression": " "},
        {"name": "Width", "expression": "1\n2"},
        {"name": "Width", "expression": "1", "configurations": []},
    ],
)
async def test_bad_inputs_are_refused_before_anything_runs(
    payload: dict[str, Any],
) -> None:
    result = await (await _tools())["set_equation"](payload)
    assert result["status"] == "error"
    assert result["error_type"] == "invalid_input"


async def test_a_blank_name_to_delete_is_refused() -> None:
    result = await (await _tools())["delete_equation"]({"name": "  "})
    assert result["error_type"] == "invalid_input"


async def test_no_open_document_is_no_active_document() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    result = await (await _tools(adapter))["list_equations"]()
    assert result["error_type"] == "no_active_document"


async def test_set_dimension_takes_an_equation() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    mcp = FastMCP("dimensions")
    await register_modeling_tools(mcp, adapter, {})
    tools = {t.name: t.fn for t in await mcp.list_tools()}
    await adapter.set_equation("Width", "60mm")

    change = {"name": "D1@Sketch1", "value": "=Width / 2"}
    with patch.object(adapter, "set_equation", wraps=adapter.set_equation) as given:
        reply = await tools["set_dimension"](change)
        await tools["set_dimension"]({**change, "configurations": "this"})
    assert [call.args[2] for call in given.call_args_list] == ["all", "this"]
    typo = await tools["set_dimension"]({"name": "D1@Sketch1", "value": '="Widht"'})
    text = await tools["set_dimension"]({"name": "D1@Sketch1", "value": "Width"})

    assert reply["dimension_update"]["new_value"] == 30.0
    assert reply["message"] == 'Set dimension D1@Sketch1 = "Width" / 2'
    assert typo["error_type"] == "equation_refused"
    assert text["error_type"] == "invalid_input"


async def test_add_sketch_dimension_takes_an_equation() -> None:
    adapter = MockSolidWorksAdapter({})
    given: list[Any] = []

    async def add(*args: Any) -> AdapterResult[str]:
        given.append(args)
        return AdapterResult(status=AdapterResultStatus.SUCCESS, data="Dimension_1")

    adapter.add_sketch_dimension = add  # type: ignore[method-assign]
    mcp = FastMCP("dimensions")
    await register_sketching_tools(mcp, adapter, {})
    tools = {t.name: t.fn for t in await mcp.list_tools()}

    driven = {"entity1": "Line_1", "value": "=Width"}
    reply = await tools["add_sketch_dimension"](driven)

    assert given == [("Line_1", None, "linear", "=Width")]
    assert reply["message"] == "Added linear dimension =Width to Line_1"
