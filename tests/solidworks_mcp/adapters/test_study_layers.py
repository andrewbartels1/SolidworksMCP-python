"""The study operations through each adapter layer."""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.adapters.base import SolidWorksAdapter
from solidworks_mcp.adapters.circuit_breaker import CircuitBreakerAdapter
from solidworks_mcp.adapters.connection_pool import ConnectionPoolAdapter
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.adapters.pywin32_adapter import PyWin32Adapter
from solidworks_mcp.adapters.study_layers import STUDY_OPERATIONS


@pytest.mark.parametrize("name", STUDY_OPERATIONS)
def test_every_layer_has_every_operation(name: str) -> None:
    layers = (CircuitBreakerAdapter, ConnectionPoolAdapter, MockSolidWorksAdapter)
    for layer in (*layers, PyWin32Adapter):
        assert getattr(layer, name) is not getattr(SolidWorksAdapter, name)


@pytest.mark.asyncio
async def test_an_adapter_without_one_says_so() -> None:
    missing: Any = SolidWorksAdapter.run_study  # type: ignore[attr-defined]
    result = await missing(None, study="S")
    assert result.error == "run_study is not implemented by this adapter"


async def _part() -> MockSolidWorksAdapter:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    return adapter


@pytest.mark.asyncio
async def test_the_breaker_and_the_pool_pass_a_call_on() -> None:
    breaker: Any = CircuitBreakerAdapter(await _part())
    made = await breaker.create_study(name="S")
    part = await _part()
    pool: Any = ConnectionPoolAdapter(lambda: part, pool_size=1)
    await pool.connect()
    pooled = await pool.create_study(name="S")

    assert (made.data["name"], pooled.data["name"]) == ("S", "S")
