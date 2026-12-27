"""Tests for the MCP tool error boundary (spec: tools/error-boundary)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastmcp import FastMCP
from pydantic import BaseModel, ValidationError

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.tools.document_target import DocumentInput
from solidworks_mcp.tools.error_classifier import RPC_S_SERVER_UNAVAILABLE
from solidworks_mcp.tools.modeling import CreateAssemblyInput
from solidworks_mcp.tools.support_levels import Support, SupportLevel
from solidworks_mcp.tools.tool_boundary import (
    InvalidInputError,
    ToolOperationError,
    ToolRegistrar,
    describe_validation_error,
    model_parameters,
    normalize_input,
    require_success,
    tool_boundary,
)
from solidworks_mcp.tools.tool_hints import ToolHints


class _Input(BaseModel):
    radius: float
    name: str = "x"


class _Defaults(BaseModel):
    name: str = "default"


class _PostInitInput(BaseModel):
    value: int

    def model_post_init(self, _context: Any) -> None:
        if self.value < 0:
            raise ValueError("value must be >= 0")


class _ComError(Exception):
    """Stand-in for ``pywintypes.com_error``."""


# ---- normalize_input -------------------------------------------------------


def test_normalize_input_passes_a_model_through() -> None:
    model = _Input(radius=1)

    assert normalize_input(model, _Input) is model


def test_normalize_input_validates_a_mapping() -> None:
    assert normalize_input({"radius": "2.5"}, _Input).radius == 2.5


def test_normalize_input_treats_none_as_all_defaults() -> None:
    assert normalize_input(None, _Defaults) == _Defaults()


def test_normalize_input_converts_model_dump_carriers() -> None:
    class _Carrier:
        def model_dump(self) -> dict[str, Any]:
            return {"radius": 4}

    assert normalize_input(_Carrier(), _Input).radius == 4


def test_normalize_input_rejects_plain_objects() -> None:
    class _Plain:
        radius = 1.0

    with pytest.raises(InvalidInputError):
        normalize_input(_Plain(), _Input)


def test_normalize_input_names_the_missing_field() -> None:
    with pytest.raises(InvalidInputError, match="radius: Field required"):
        normalize_input({}, _Input)


def test_normalize_input_wraps_post_init_value_errors() -> None:
    with pytest.raises(InvalidInputError, match="value must be >= 0"):
        normalize_input({"value": -1}, _PostInitInput)


def test_describe_validation_error_falls_back_to_input_for_empty_loc() -> None:
    try:
        _Input.model_validate("not a mapping")
    except ValidationError as exc:
        assert describe_validation_error(exc).startswith("input:")


# ---- require_success --------------------------------------------------------


def test_require_success_returns_a_successful_result() -> None:
    ok = AdapterResult(status=AdapterResultStatus.SUCCESS, data=1)

    assert require_success(ok) is ok


@pytest.mark.parametrize(
    ("status", "error", "expected"),
    [
        (AdapterResultStatus.ERROR, "No active model", "No active model"),
        (AdapterResultStatus.TIMEOUT, None, "Export failed"),
        (AdapterResultStatus.WARNING, "careful", "careful"),
    ],
)
def test_require_success_raises_for_errors_and_timeouts(
    status: AdapterResultStatus, error: str | None, expected: str
) -> None:
    result = AdapterResult(status=status, error=error, execution_time=0.5)

    with pytest.raises(ToolOperationError, match=expected) as info:
        require_success(result, "Export failed")

    assert info.value.execution_time == 0.5


# ---- tool_boundary ----------------------------------------------------------


@pytest.mark.asyncio
async def test_success_payload_is_returned_unchanged() -> None:
    payload = {"status": "success", "message": "done", "data": {"a": 1}}

    @tool_boundary
    async def tool() -> dict[str, Any]:
        return payload

    assert await tool() is payload


@pytest.mark.asyncio
async def test_invalid_input_never_reaches_the_adapter() -> None:
    adapter = AsyncMock()

    @tool_boundary
    async def tool(input_data: Any) -> dict[str, Any]:
        normalize_input(input_data, _Input)
        await adapter.do_work()
        return {"status": "success"}

    payload = await tool({})

    assert payload["status"] == "error"
    assert payload["error_type"] == "invalid_input"
    assert "radius" in payload["message"]
    assert isinstance(payload["execution_time"], float)
    adapter.do_work.assert_not_called()


@pytest.mark.asyncio
async def test_raw_validation_error_is_invalid_input() -> None:
    @tool_boundary
    async def tool() -> dict[str, Any]:
        _Input.model_validate({})
        return {"status": "success"}

    payload = await tool()

    assert payload["error_type"] == "invalid_input"
    assert payload["message"] == "Invalid input: radius: Field required"


@pytest.mark.asyncio
async def test_adapter_failure_is_classified_with_timing() -> None:
    @tool_boundary
    async def tool() -> dict[str, Any]:
        require_success(
            AdapterResult(
                status=AdapterResultStatus.ERROR,
                error="No active sketch",
                execution_time=0.25,
            )
        )
        return {"status": "success"}

    payload = await tool()

    assert payload == {
        "status": "error",
        "message": "No active sketch",
        "error_type": "no_active_sketch",
        "hint": payload["hint"],
        "execution_time": 0.25,
    }
    assert "sketch" in payload["hint"]


@pytest.mark.asyncio
async def test_untimed_adapter_guard_failure_gets_the_tool_wall_time() -> None:
    @tool_boundary
    async def tool() -> dict[str, Any]:
        require_success(
            AdapterResult(
                status=AdapterResultStatus.ERROR,
                error="This operation requires a drawing document",
            )
        )
        return {"status": "success"}

    payload = await tool()

    assert payload["error_type"] == "wrong_document_type"
    assert isinstance(payload["execution_time"], float)
    assert payload["execution_time"] >= 0.0


def test_require_success_prefixes_context() -> None:
    failed = AdapterResult(status=AdapterResultStatus.ERROR, error="boom")

    with pytest.raises(ToolOperationError, match="^Failed to create part: boom$"):
        require_success(failed, context="Failed to create part")


@pytest.mark.asyncio
async def test_an_input_the_adapter_refused_is_invalid_input_whatever_it_says() -> None:
    @tool_boundary
    async def tool() -> dict[str, Any]:
        require_success(
            AdapterResult(
                status=AdapterResultStatus.ERROR,
                error="[40, 8, 15] mm is not on F1",
                refused=True,
            )
        )
        raise AssertionError("not reached")

    assert (await tool())["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_unrecognised_adapter_failure_is_operation_failed() -> None:
    @tool_boundary
    async def tool() -> dict[str, Any]:
        raise ToolOperationError("Failed to create extrusion")

    payload = await tool()

    assert payload["error_type"] == "operation_failed"
    assert payload["message"] == "Failed to create extrusion"


@pytest.mark.asyncio
async def test_unexpected_exception_is_internal_and_names_the_tool() -> None:
    @tool_boundary
    async def explode() -> dict[str, Any]:
        raise ZeroDivisionError("division by zero")

    payload = await explode()

    assert payload["error_type"] == "internal"
    assert payload["message"] == "explode failed: ZeroDivisionError: division by zero"


@pytest.mark.asyncio
async def test_unexpected_com_error_is_classified_by_hresult() -> None:
    @tool_boundary
    async def tool() -> dict[str, Any]:
        raise _ComError(RPC_S_SERVER_UNAVAILABLE, "The RPC server is unavailable.")

    payload = await tool()

    assert payload["error_type"] == "solidworks_unavailable"


# ---- ToolRegistrar ----------------------------------------------------------


class _Args(BaseModel):
    name: str


#: Hints for the stand-in tools these tests register.
_TEST_HINTS = {
    name: ToolHints(name.title(), read_only=False, destructive=False, idempotent=False)
    for name in ("body", "renamed", "second", "positional")
}
#: Support levels for the same stand-in tools: all stable.
_TEST_LEVELS = {name: Support(SupportLevel.STABLE) for name in _TEST_HINTS}


@pytest.mark.asyncio
async def test_registrar_keeps_the_schema_and_applies_the_boundary() -> None:
    plain, wrapped = FastMCP("plain"), FastMCP("wrapped")
    registrar = ToolRegistrar(wrapped, hints=_TEST_HINTS, levels=_TEST_LEVELS)

    async def body(input_data: _Args) -> dict[str, Any]:
        raise ToolOperationError("Feature not found: X")

    plain.tool()(body)
    registrar.tool()(body)

    (plain_tool,) = await plain.list_tools()
    (wrapped_tool,) = await wrapped.list_tools()
    assert wrapped_tool.parameters == plain_tool.parameters

    result = await wrapped.call_tool("body", {"input_data": {"name": "a"}})
    assert result.structured_content["error_type"] == "not_found"


@pytest.mark.asyncio
async def test_registrar_applies_the_title_hints_and_family_tag() -> None:
    mcp = FastMCP("t")
    hints = {
        "body": ToolHints("Body", read_only=True, destructive=False, idempotent=True)
    }

    @ToolRegistrar(mcp, hints=hints, levels=_TEST_LEVELS).tool()
    async def body() -> dict[str, Any]:
        return {"status": "success"}

    (tool,) = await mcp.list_tools()
    assert tool.title == "Body"
    assert tool.annotations is not None
    assert tool.annotations.read_only_hint is True
    assert tool.annotations.destructive_hint is False
    assert tool.annotations.idempotent_hint is True
    assert tool.tags == {
        "test_tool_boundary",
        "level:stable",
        "needs:running",
        "license:any",
    }


@pytest.mark.asyncio
async def test_registrar_keeps_explicit_metadata_and_merges_tags() -> None:
    mcp = FastMCP("t")
    explicit = ToolHints("Explicit", read_only=True, destructive=False, idempotent=True)

    @ToolRegistrar(mcp, hints=_TEST_HINTS, levels=_TEST_LEVELS).tool(
        title="Mine", annotations=explicit.annotations(), tags={"extra"}
    )
    async def body() -> dict[str, Any]:
        return {"status": "success"}

    (tool,) = await mcp.list_tools()
    assert tool.title == "Mine"
    assert tool.annotations is not None
    assert tool.annotations.title == "Explicit"
    assert tool.tags == {
        "extra",
        "test_tool_boundary",
        "level:stable",
        "needs:running",
        "license:any",
    }


@pytest.mark.asyncio
async def test_registrar_reads_a_positional_name() -> None:
    mcp = FastMCP("t")

    @ToolRegistrar(mcp, hints=_TEST_HINTS, levels=_TEST_LEVELS).tool("positional")
    async def body() -> dict[str, Any]:
        return {"status": "success"}

    (tool,) = await mcp.list_tools()
    assert (tool.name, tool.title) == ("positional", "Positional")


def test_registrar_refuses_a_tool_with_no_hints_entry() -> None:
    registrar = ToolRegistrar(FastMCP("t"), hints={})

    async def unlisted() -> dict[str, Any]:
        return {"status": "success"}

    with pytest.raises(
        KeyError, match="'unlisted' has no entry in tools/tool_hints.py"
    ):
        registrar.tool()(unlisted)
    with pytest.raises(KeyError, match="unlisted"):
        registrar.tool(unlisted)


@pytest.mark.asyncio
async def test_registrar_forwards_tool_kwargs_and_bare_decorator() -> None:
    mcp = FastMCP("t")
    registrar = ToolRegistrar(mcp, hints=_TEST_HINTS, levels=_TEST_LEVELS)

    @registrar.tool(name="renamed")
    async def first() -> dict[str, Any]:
        return {"status": "success"}

    @registrar.tool
    async def second() -> dict[str, Any]:
        raise RuntimeError("x")

    names = {t.name for t in await mcp.list_tools()}
    assert names == {"renamed", "second"}
    result = await mcp.call_tool("second", {})
    assert result.structured_content["error_type"] == "internal"


def test_registrar_refuses_a_tool_with_no_level_entry() -> None:
    registrar = ToolRegistrar(FastMCP("t"), hints=_TEST_HINTS, levels={})

    async def body() -> dict[str, Any]:
        return {"status": "success"}

    with pytest.raises(
        KeyError, match="'body' has no entry in tools/support_levels.py"
    ):
        registrar.tool()(body)


@pytest.mark.asyncio
async def test_a_beta_tool_tags_its_level_and_warns_on_success_only() -> None:
    mcp = FastMCP("t")
    beta = Support(SupportLevel.BETA, "one input is ignored.")
    registrar = ToolRegistrar(
        mcp, hints=_TEST_HINTS, levels={"body": beta, "second": beta}
    )

    @registrar.tool()
    async def body() -> dict[str, Any]:
        """Do the thing."""
        return {"status": "success", "message": "done", "data": {"x": 1}}

    @registrar.tool()
    async def second() -> dict[str, Any]:
        raise ToolOperationError("Feature not found: X")

    listed = {t.name: t for t in await mcp.list_tools()}
    assert listed["body"].description == (
        "Beta: one input is ignored.\n\nDo the thing."
    )
    assert listed["second"].description == "Beta: one input is ignored."
    tags = {name: t.tags for name, t in listed.items()}
    ok = (await mcp.call_tool("body", {})).structured_content
    failed = (await mcp.call_tool("second", {})).structured_content
    assert tags["body"] == {
        "test_tool_boundary",
        "level:beta",
        "needs:running",
        "license:any",
    }
    assert ok == {
        "status": "success",
        "message": "done",
        "data": {"x": 1},
        "warning": "Beta: one input is ignored.",
    }
    assert failed["status"] == "error" and "warning" not in failed


@pytest.mark.asyncio
async def test_a_tools_own_warning_comes_before_its_level() -> None:
    mcp = FastMCP("t")
    beta = Support(SupportLevel.BETA, "one input is ignored.")

    @ToolRegistrar(mcp, hints=_TEST_HINTS, levels={"body": beta}).tool()
    async def body() -> dict[str, Any]:
        return {"status": "success", "warning": "The cut removed nothing."}

    result = (await mcp.call_tool("body", {})).structured_content

    assert result["warning"] == ("The cut removed nothing. Beta: one input is ignored.")


@pytest.mark.asyncio
async def test_a_stable_tool_result_has_no_warning() -> None:
    mcp = FastMCP("t")

    @ToolRegistrar(mcp, hints=_TEST_HINTS, levels=_TEST_LEVELS).tool()
    async def body() -> dict[str, Any]:
        return {"status": "success"}

    assert (await mcp.call_tool("body", {})).structured_content == {"status": "success"}


def test_registrar_forwards_other_attributes() -> None:
    mcp = FastMCP("forward-me")

    assert ToolRegistrar(mcp).name == "forward-me"


@pytest.mark.asyncio
async def test_every_registered_tool_runs_inside_the_boundary(mock_adapter) -> None:
    """Guard: a tool module that skips ``with_tool_boundary`` fails here."""
    from solidworks_mcp.tools import register_tools
    from solidworks_mcp.tools.tool_boundary import has_tool_boundary

    mcp = FastMCP("all-tools")
    count = await register_tools(mcp, mock_adapter, {})
    tools = await mcp.list_tools()

    unwrapped = sorted(t.name for t in tools if not has_tool_boundary(t.fn))
    assert count == len(tools) > 100
    assert unwrapped == []


def test_registrar_of_is_idempotent() -> None:
    registrar = ToolRegistrar(FastMCP("x"))

    assert ToolRegistrar.of(registrar) is registrar


@pytest.mark.asyncio
async def test_failure_data_is_returned_when_requested() -> None:
    failed = AdapterResult(
        status=AdapterResultStatus.ERROR,
        error="Rebuild failed: Fillet1",
        data={"error_count": 1},
        execution_time=0.1,
    )

    @tool_boundary
    async def with_data() -> dict[str, Any]:
        require_success(failed, with_data=True)
        return {"status": "success"}

    @tool_boundary
    async def without_data() -> dict[str, Any]:
        require_success(failed)
        return {"status": "success"}

    assert (await with_data())["data"] == {"error_count": 1}
    assert "data" not in await without_data()


# ---- plain dicts --------------------------------------------------------------


class _Payload(BaseModel):
    depth: float


@pytest.mark.asyncio
async def test_a_dict_is_validated_as_the_tools_model() -> None:
    seen: list[Any] = []

    async def body(input_data: _Payload) -> dict[str, Any]:
        seen.append(input_data)
        return {"status": "success"}

    wrapped = tool_boundary(body)

    assert (await wrapped({"depth": 2})) == {"status": "success"}
    assert (await wrapped(input_data={"depth": 3})) == {"status": "success"}
    assert seen == [_Payload(depth=2), _Payload(depth=3)]


@pytest.mark.asyncio
async def test_a_bad_dict_is_invalid_input() -> None:
    async def body(input_data: _Payload | None = None) -> dict[str, Any]:
        return {"status": "success"}

    result = await tool_boundary(body)({"depth": "deep"})

    assert result["error_type"] == "invalid_input"
    assert "depth" in result["message"]


def test_model_parameters_finds_models_alone_or_optional() -> None:
    async def body(
        a: _Payload, b: _Payload | None, c: dict[str, Any], d: int | str
    ) -> dict[str, Any]:
        return {}

    assert model_parameters(body) == {"a": _Payload, "b": _Payload}


def test_model_parameters_is_empty_when_annotations_cannot_resolve() -> None:
    async def body(input_data: NoSuchModel) -> dict[str, Any]:  # noqa: F821
        return {}

    assert model_parameters(body) == {}


@pytest.mark.asyncio
async def test_a_removed_input_is_refused_before_the_tool_runs() -> None:
    """Model or dict, a removed field is invalid input and the body never runs."""
    ran: list[Any] = []

    async def body(input_data: CreateAssemblyInput) -> dict[str, Any]:
        ran.append(input_data)
        return {"status": "success"}

    wrapped = tool_boundary(body)
    from_dict = await wrapped({"name": "a", "components": ["p.sldprt"]})
    from_model = await wrapped(
        input_data=CreateAssemblyInput(name="a", components=["p.sldprt"])
    )
    kept = await wrapped({"name": "a", "colour": "red"})  # unknown extras pass

    for result in (from_dict, from_model):
        assert result["error_type"] == "invalid_input"
        assert "`components` is no longer an input" in result["message"]
    assert kept == {"status": "success"}
    assert len(ran) == 1


# ---- expect_document (spec: tools/document-target) -------------------------


class _Change(DocumentInput):
    depth: float = 1.0


def _documents(active: str, working: str) -> AsyncMock:
    """An adapter whose open documents are Plate and Bracket."""
    adapter = AsyncMock()
    adapter.list_open_documents.return_value = AdapterResult(
        status=AdapterResultStatus.SUCCESS,
        data=[
            {
                "title": title,
                "path": f"C:/p/{title}",
                "is_active": title == active,
                "is_working": title == working,
            }
            for title in ("Plate.SLDPRT", "Bracket.SLDPRT")
        ],
    )
    return adapter


def _recording() -> tuple[list[Any], Any]:
    """A tool that records each call."""
    calls: list[Any] = []

    async def change(input_data: _Change) -> dict[str, Any]:
        calls.append(input_data)
        return {"status": "success"}

    return calls, change


@pytest.mark.asyncio
async def test_a_call_for_the_active_document_runs() -> None:
    calls, change = _recording()
    adapter = _documents("Plate.SLDPRT", "Plate.SLDPRT")

    result = await tool_boundary(change, adapter=adapter)(
        {"expect_document": "C:/p/plate.sldprt"}
    )

    assert result == {"status": "success"}
    assert len(calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("active", "working"),
    [("Bracket.SLDPRT", "Bracket.SLDPRT"), ("Bracket.SLDPRT", "Plate.SLDPRT")],
)
async def test_a_call_for_another_document_changes_nothing(
    active: str, working: str
) -> None:
    calls, change = _recording()

    result = await tool_boundary(change, adapter=_documents(active, working))(
        {"expect_document": "Plate.SLDPRT"}
    )

    assert calls == []
    assert result["error_type"] == "unexpected_document"
    assert f"active document is '{active}'" in result["message"]
    assert "activate_document" in result["hint"]


@pytest.mark.asyncio
async def test_no_expected_document_reads_nothing() -> None:
    calls, change = _recording()
    adapter = _documents("Bracket.SLDPRT", "Bracket.SLDPRT")

    await tool_boundary(change, adapter=adapter)({"depth": 2})

    assert len(calls) == 1
    adapter.list_open_documents.assert_not_called()


@pytest.mark.asyncio
async def test_a_free_dictionary_names_the_document_too() -> None:
    seen: list[Any] = []

    async def polygon(input_data: dict[str, Any]) -> dict[str, Any]:
        seen.append(input_data)
        return {"status": "success"}

    adapter = _documents("Plate.SLDPRT", "Plate.SLDPRT")
    wrapped = tool_boundary(polygon, adapter=adapter)

    await wrapped({"sides": 6, "expect_document": "Plate.SLDPRT"})
    refused = await wrapped({"sides": 6, "expect_document": "Bracket.SLDPRT"})

    assert seen == [{"sides": 6}]
    assert refused["error_type"] == "unexpected_document"


@pytest.mark.asyncio
async def test_without_an_adapter_the_document_cannot_be_checked() -> None:
    calls, change = _recording()

    result = await tool_boundary(change)({"expect_document": "Plate.SLDPRT"})

    assert calls == []
    assert result["error_type"] == "invalid_input"
    assert "can't be checked" in result["message"]


@pytest.mark.asyncio
async def test_unreadable_documents_change_nothing() -> None:
    calls, change = _recording()
    adapter = AsyncMock()
    adapter.list_open_documents.return_value = AdapterResult(
        status=AdapterResultStatus.ERROR, error="Not connected to SolidWorks"
    )

    result = await tool_boundary(change, adapter=adapter)(
        {"expect_document": "Plate.SLDPRT"}
    )

    assert calls == []
    assert result["message"].startswith("Failed to check expect_document")


@pytest.mark.asyncio
async def test_the_registrar_gives_its_tools_the_adapter() -> None:
    calls, change = _recording()
    mcp = FastMCP("t")
    registrar = ToolRegistrar(
        mcp,
        _documents("Bracket.SLDPRT", "Bracket.SLDPRT"),
        hints=_TEST_HINTS,
        levels=_TEST_LEVELS,
    )

    registrar.tool(name="body")(change)
    tool = await mcp.get_tool("body")
    result = await tool.fn({"expect_document": "Plate.SLDPRT"})

    assert ToolRegistrar.of(registrar) is registrar
    assert calls == []
    assert result["error_type"] == "unexpected_document"
