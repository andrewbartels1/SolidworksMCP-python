"""The mock adapter's design measurements (queue item 65). Spec: tools/design-rules."""

from __future__ import annotations

import pytest

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter

from .test_mock_topology import new_block


@pytest.mark.asyncio
async def test_a_block_is_measured() -> None:
    adapter = await new_block()

    measured = (await adapter.measure_design([0.0, 2.0, 0.0])).data

    assert measured["direction"] == [0.0, 1.0, 0.0]
    assert measured["walls"][1]["thickness_mm"] == 0.6
    assert measured["holes"][0]["edge_distance_mm"] == 1.5
    assert [r["radius_mm"] for r in measured["inside_radii"]] == [0.0, 0.4]


@pytest.mark.asyncio
async def test_no_direction_is_the_mocks_top_plane_normal() -> None:
    adapter = await new_block()

    measured = (await adapter.measure_design(None)).data

    assert measured["direction"] == [0.0, 1.0, 0.0]


@pytest.mark.asyncio
async def test_a_part_without_a_body_is_refused() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()

    result = await adapter.measure_design([0.0, 1.0, 0.0])

    assert result.refused
    assert "no solid body" in str(result.error)


@pytest.mark.asyncio
async def test_a_drawing_is_refused() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_drawing()

    result = await adapter.measure_design([0.0, 1.0, 0.0])

    assert not result.is_success
    assert "measure_design" in str(result.error)
