"""The mock adapter's modelled threads (queue item 43). Spec: tools/threads."""

from __future__ import annotations

import math

import pytest

from solidworks_mcp.adapters.base import ExtrusionParameters, ThreadParameters
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter


async def _part(rod: bool) -> MockSolidWorksAdapter:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    if rod:
        await adapter.create_sketch("Top")
        await adapter.add_circle(0, 0, 3)
        await adapter.exit_sketch()
        await adapter.create_extrusion(ExtrusionParameters(depth=25))
    return adapter


@pytest.mark.asyncio
async def test_sizes() -> None:
    adapter = await _part(False)

    metric = await adapter.list_thread_sizes("metric")
    inch = await adapter.list_thread_sizes("inch")
    other = await adapter.list_thread_sizes("din")

    assert {e["size"]: e["pitch_class"] for e in metric.data["sizes"]}[
        "M8x1.0"
    ] == "fine"
    assert inch.data["profile"] == "Inch Die"
    assert "standard must be" in str(other.error)


@pytest.mark.asyncio
async def test_a_thread_removes_its_groove() -> None:
    adapter = await _part(True)

    result = await adapter.create_thread(
        ThreadParameters(size="M6x1.0", edge_point=[3, 25, 0], length=12)
    )

    groove = math.pi * 6 * 0.5413 / 2 * 12
    assert result.data["volume_change"] == pytest.approx(-groove)
    assert result.data["turns"] == 12


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("rod", "params", "words"),
    [
        (True, {"size": "M7"}, "No thread size"),
        (True, {"hand": "both"}, "hand must be"),
        (False, {}, "the part has no body"),
    ],
)
async def test_refusals(rod: bool, params: dict, words: str) -> None:
    adapter = await _part(rod)
    values = {"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 12, **params}

    result = await adapter.create_thread(ThreadParameters(**values))

    assert words in str(result.error)


@pytest.mark.asyncio
async def test_no_document() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()

    result = await adapter.create_thread(
        ThreadParameters(size="M6x1.0", edge_point=[3, 25, 0], length=12)
    )

    assert result.error == "No active model"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("runout", "style", "key"),
    [("fade", "fade", "path_mm"), ("undercut_b", "undercut_b", "width_mm")],
)
async def test_a_runout_is_reported_and_removes_more(
    runout: str, style: str, key: str
) -> None:
    adapter = await _part(True)
    plain = await adapter.create_thread(
        ThreadParameters(size="M6x1.0", edge_point=[3, 25, 0], length=12)
    )

    ended = await adapter.create_thread(
        ThreadParameters(size="M6x1.0", edge_point=[3, 25, 0], length=12, runout=runout)
    )

    assert plain.data["runout"] is None
    assert ended.data["runout"]["style"] == style and key in ended.data["runout"]
    assert ended.data["volume_change"] < plain.data["volume_change"]


@pytest.mark.asyncio
async def test_an_undercut_wider_than_the_thread_is_refused() -> None:
    adapter = await _part(True)

    result = await adapter.create_thread(
        ThreadParameters(
            size="M6x1.0", edge_point=[3, 25, 0], length=2, runout="undercut_a"
        )
    )

    assert "3.5 mm wide" in str(result.error)


@pytest.mark.asyncio
async def test_a_lead_in_is_reported_and_removes_more() -> None:
    adapter = await _part(True)
    plain = await adapter.create_thread(
        ThreadParameters(size="M6x1.0", edge_point=[3, 25, 0], length=12)
    )

    led = await adapter.create_thread(
        ThreadParameters(size="M6x1.0", edge_point=[3, 25, 0], length=12, lead_in=True)
    )

    assert plain.data["lead_in"] is None
    assert led.data["lead_in"]["end_diameter_mm"] == 4.7
    assert led.data["volume_change"] < plain.data["volume_change"]


@pytest.mark.asyncio
async def test_a_lead_in_in_a_tapped_hole_is_refused() -> None:
    adapter = await _part(True)

    result = await adapter.create_thread(
        ThreadParameters(
            kind="internal",
            size="M6x1.0",
            edge_point=[2.5, 15, 0],
            length=10,
            lead_in=True,
        )
    )

    assert "a countersink" in str(result.error)


@pytest.mark.asyncio
async def test_a_faded_tapped_hole_reports_the_arc() -> None:
    adapter = await _part(True)

    result = await adapter.create_thread(
        ThreadParameters(
            kind="internal",
            size="M6x1.0",
            edge_point=[2.5, 15, 0],
            length=10,
            runout="fade",
        )
    )

    assert result.data["runout"]["method"] == "arc"
    assert result.data["runout"]["length_mm"] == 2.5


@pytest.mark.asyncio
async def test_a_size_the_profile_lacks_is_overridden() -> None:
    adapter = await _part(True)
    values = {"size": "M6x0.75", "edge_point": [3, 25, 0], "length": 12}

    result = await adapter.create_thread(ThreadParameters(**values))

    assert result.data["size"] == "M6x0.75" and result.data["pitch_mm"] == 0.75
    assert result.data["override"] == {
        "base_size": "M6x1.0",
        "diameter_mm": 6.0,
        "pitch_mm": 0.75,
    }
