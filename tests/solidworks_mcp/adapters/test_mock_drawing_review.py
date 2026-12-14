"""The mock adapter's drawing read-back (queue item 64). Spec: tools/drawing-review."""

from __future__ import annotations

import pytest

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter


@pytest.mark.asyncio
async def test_a_drawing_reads_back_its_sheet_and_views() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_drawing()
    await adapter.create_drawing_view({"model_path": "plate.SLDPRT"})

    views = (await adapter.read_drawing()).data["views"]

    sheet, view = views
    assert sheet["notes"] == ["BREAK ALL EDGES"]
    assert sheet["tables"][0]["type"] == "bom"
    assert sheet["tables"][0]["cells"][2] == ["2", "Pin", "2"]
    assert view["name"] == "Drawing View1"
    assert view["dimensions"][0] == {
        "name": "D1@Sketch1",
        "kind": "length",
        "value": 40.0,
        "tolerance": {"type": "bilateral", "lower": -0.05, "upper": 0.1},
    }
    assert view["dimensions"][1]["value"] == 90.0


@pytest.mark.asyncio
async def test_a_part_is_refused() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()

    result = await adapter.read_drawing()

    assert not result.is_success
    assert "read_drawing" in str(result.error)
