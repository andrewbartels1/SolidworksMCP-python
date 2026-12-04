"""The mock adapter's faces, edges and ids (queue item 45). Spec: tools/topology-queries."""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.adapters.base import (
    ExtrusionParameters,
    ListEdgesParameters,
    ListFacesParameters,
    RayParameters,
    SelectionParameters,
)
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter


async def new_block() -> MockSolidWorksAdapter:
    """A mock 40 x 40 x 10 block, its box from z 0 to 10."""
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    await adapter.create_sketch("Top")
    await adapter.add_rectangle(-20, -20, 20, 20)
    await adapter.exit_sketch()
    await adapter.create_extrusion(ExtrusionParameters(depth=10))
    return adapter


@pytest.mark.asyncio
async def test_a_blocks_faces_and_edges() -> None:
    block = await new_block()
    name = (await block.list_bodies()).data["bodies"][0]["name"]

    faces = (await block.list_faces(ListFacesParameters(body=name))).data
    edges = (await block.list_edges(ListEdgesParameters())).data
    front = (await block.list_faces(ListFacesParameters(side="front"))).data["faces"]
    around = (await block.list_edges(ListEdgesParameters(face=front[0]["id"]))).data

    assert (faces["count"], edges["count"], around["count"]) == (6, 12, 4)
    assert sorted(f["area_mm2"] for f in faces["faces"]) == [400] * 4 + [1600] * 2
    assert front[0]["normal"] == [0, 0, 1]
    assert front[0]["point_mm"] == [0, 0, 10]
    assert all(front[0]["id"] in e["faces"] for e in around["edges"])
    assert (await block.list_edges(ListEdgesParameters(curve="circle"))).data[
        "edges"
    ] == []


@pytest.mark.asyncio
async def test_a_ray_goes_in_and_out() -> None:
    block = await new_block()

    result = await block.list_ray_hits(
        RayParameters(origin=[5, 5, 50], direction=[0, 0, -1])
    )

    hits = result.data["hits"]
    assert [(h["distance_mm"], h["enters"]) for h in hits] == [(40, True), (50, False)]


@pytest.mark.asyncio
async def test_selection_by_id() -> None:
    block = await new_block()
    ids = [
        e["id"] for e in (await block.list_edges(ListEdgesParameters())).data["edges"]
    ]

    await block.set_selection(SelectionParameters(ids=ids[:1]))
    more = await block.set_selection(SelectionParameters(ids=ids[:2], append=True))
    bad = await block.set_selection(SelectionParameters(ids=["E99"]))

    assert more.data == {"selected": ids[:2], "count": 2}
    assert "E99 was never issued" in str(bad.error)


@pytest.mark.asyncio
async def test_an_id_goes_stale_with_its_body() -> None:
    block = await new_block()
    face = (await block.list_faces(ListFacesParameters())).data["faces"][0]["id"]
    block._bodies().clear()

    result = await block.set_selection(SelectionParameters(ids=[face]))
    empty = await block.list_faces(ListFacesParameters())

    assert f"{face} no longer exists" in str(result.error)
    assert "no solid body" in str(empty.error)


@pytest.mark.asyncio
async def test_no_document() -> None:
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()

    assert (await adapter.list_faces(ListFacesParameters())).error == "No active model"


@pytest.mark.asyncio
async def test_unknown_ids_are_refused_where_a_point_is_taken() -> None:
    block = await new_block()
    await block.create_sketch("Top")
    results: list[Any] = [
        await block.sketch_convert_entities(edge_points=["E99"]),
        await block.exit_sketch() and await block.create_sketch(None, "F99"),
        await block.add_fillet(1, ["E99"]),
        await block.create_reference_plane("", offset=5, face_point="F99"),
    ]

    for result in results:
        assert "99 was never issued" in str(result.error)


@pytest.mark.asyncio
async def test_a_flange_on_an_unknown_edge() -> None:
    from solidworks_mcp.adapters.mock_sheet_metal import MockSheetMetalMixin

    block: Any = await new_block()
    assert isinstance(block, MockSheetMetalMixin)
    block._sheet = lambda _: (object(), None)

    result = await block.add_edge_flange("E99", 10)

    assert "E99 was never issued" in str(result.error)
