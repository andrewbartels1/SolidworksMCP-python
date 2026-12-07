"""Shapes sized as they are drawn, and sketches defined as they close (#302).

Spec: tools/sketch-definition.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.sketching import register_sketching_tools


def _done(data: Any) -> AdapterResult[Any]:
    return AdapterResult(status=AdapterResultStatus.SUCCESS, data=data)


class Sketching(MockSolidWorksAdapter):
    """The mock, with a 40 x 20 rectangle or a circle that takes dimensions."""

    def __init__(self) -> None:
        super().__init__({})
        self.sizes: list[tuple[str, str, Any]] = []
        self.half = [20.0, 10.0]
        self.radius = 3.0
        self.shape = ""
        self.result: AdapterResult[Any] = _done({"after": "fully_defined"})

    async def add_rectangle(self, *args: Any) -> AdapterResult[Any]:
        result = await super().add_rectangle(*args)
        self.shape = str(result.data)
        return result

    async def add_circle(self, *args: Any) -> AdapterResult[Any]:
        result = await super().add_circle(*args)
        self.shape = str(result.data)
        return result

    async def list_sketch_entities(
        self, sketch_name: str | None = None
    ) -> AdapterResult[dict[str, Any]]:
        x, y = self.half
        ends = [[-x, -y], [x, -y], [x, y], [-x, y], [-x, -y]]
        sides = [
            {"id": f"Line_{i}", "part_of": self.shape, "start": a, "end": b}
            for i, (a, b) in enumerate(zip(ends, ends[1:], strict=False))
        ]
        circle = {"id": self.shape, "radius_mm": self.radius}
        return _done({"entities": [circle, *sides]})

    async def add_sketch_dimension(
        self, entity1: str, entity2: str | None, dimension_type: str, value: float | str
    ) -> AdapterResult[str]:
        self.sizes.append((entity1, dimension_type, value))
        if dimension_type == "diameter":
            self.radius = 5.0
        else:
            self.half[0 if entity1 == "Line_0" else 1] = 30.0
        return _done("Dimension_1")

    async def sketch_fully_define(
        self, relations: bool = True, dimensions: bool = True
    ) -> AdapterResult[dict[str, Any]]:
        return self.result


async def _tools(adapter: MockSolidWorksAdapter) -> dict[str, Any]:
    """The sketching tools, with a sketch open and one variable, Width."""
    await adapter.connect()
    await adapter.create_part()
    await adapter.set_equation("Width", "60mm")
    await adapter.create_sketch("Front")
    mcp: Any = FastMCP("sizes")
    await register_sketching_tools(mcp, adapter, {})
    return {t.name: t.fn for t in await mcp.list_tools()}


PLATE = {"x1": 0, "y1": 0, "x2": 20, "y2": 10, "from_center": True}


async def test_a_rectangle_is_sized_as_it_is_drawn() -> None:
    adapter = Sketching()
    tools = await _tools(adapter)
    reply = await tools["add_rectangle"]({**PLATE, "width": "=Width", "height": 60})
    assert adapter.sizes == [
        ("Line_0", "linear", "=Width"),
        ("Line_1", "linear", 60),
    ]
    assert reply["rectangle"]["corner1"] == {"x": -30.0, "y": -30.0}
    assert [reply["rectangle"][k] for k in ("width", "height")] == [60.0, 60.0]


async def test_one_side_can_be_sized_alone() -> None:
    adapter = Sketching()
    tools = await _tools(adapter)
    await tools["add_rectangle"]({**PLATE, "height": 60})
    assert adapter.sizes == [("Line_1", "linear", 60)]


async def test_a_circle_is_sized_as_it_is_drawn() -> None:
    adapter = Sketching()
    tools = await _tools(adapter)
    circle = {"center_x": 0, "center_y": 0, "radius": 3, "diameter": 10}
    reply = await tools["add_circle"](circle)
    assert adapter.sizes == [(adapter.shape, "diameter", 10)]
    assert (reply["circle"]["radius"], reply["circle"]["diameter"]) == (5.0, 10.0)


async def test_an_unknown_variable_draws_nothing() -> None:
    adapter = Sketching()
    tools = await _tools(adapter)
    reply = await tools["add_rectangle"]({**PLATE, "width": "=Widht"})
    assert reply["error_type"] == "invalid_input"
    assert "No equation named 'Widht'; the model has Width" in reply["message"]
    assert adapter.shape == ""


async def test_sides_that_cannot_be_read_are_an_error() -> None:
    tools = await _tools(MockSolidWorksAdapter({}))
    reply = await tools["add_rectangle"]({**PLATE, "width": 60})
    assert "its sides can't be read" in reply["message"]


async def test_closing_a_sketch_defines_it() -> None:
    adapter = Sketching()
    added = [
        {"type": "distance", "dimension": "D1@Sketch1", "value_mm": 5, "entities": []},
        {"type": "horizontal", "entities": []},
    ]
    adapter.result = _done({"after": "fully_defined", "added": added})
    tools = await _tools(adapter)
    reply = await tools["exit_sketch"]()
    assert reply["definition"] == "fully_defined"
    assert reply["dimensions_added"] == [{"dimension": "D1@Sketch1", "value_mm": 5}]
    assert "definition_note" not in reply


@pytest.mark.parametrize(
    ("result", "note"),
    [
        (_done({"after": "under_defined"}), "isn't fully defined: under_defined"),
        (
            AdapterResult(status=AdapterResultStatus.ERROR, error="its solver failed"),
            "isn't fully defined: its solver failed",
        ),
    ],
)
async def test_a_sketch_that_stays_loose_still_closes(
    result: AdapterResult[Any], note: str
) -> None:
    adapter = Sketching()
    adapter.result = result
    tools = await _tools(adapter)
    reply = await tools["exit_sketch"]()
    assert reply["status"] == "success"
    assert note in reply["definition_note"]


async def test_a_fix_is_named_when_the_sketch_closes() -> None:
    adapter = Sketching()
    adapter.result = _done({"after": "fully_defined", "fixed": ["Circle_1"]})
    tools = await _tools(adapter)
    reply = await tools["exit_sketch"]()
    assert reply["status"] == "success"
    assert reply["fixed"] == ["Circle_1"]
    assert reply["defined_by_design"] is False
    assert reply["definition_note"].startswith(
        "Fully defined only by a Fix on Circle_1"
    )


class ReadBack(Sketching):
    """A sketch that reads back held by a Fix, or can't be read."""

    def __init__(self, readable: bool) -> None:
        super().__init__()
        self.readable = readable

    async def list_sketch_entities(
        self, sketch_name: str | None = None
    ) -> AdapterResult[dict[str, Any]]:
        if not self.readable:
            return AdapterResult(status=AdapterResultStatus.ERROR, error="gone")
        fix = {"type": "fix", "entities": ["Line_1"]}
        return _done({"definition": "fully_defined", "relations": [fix]})


async def test_defining_can_be_turned_off_and_the_sketch_is_still_read() -> None:
    adapter = ReadBack(readable=True)
    tools = await _tools(adapter)
    reply = await tools["exit_sketch"]({"fully_define": False})
    assert reply["definition"] == "fully_defined"
    assert "dimensions_added" not in reply
    assert reply["fixed"] == ["Line_1"] and reply["defined_by_design"] is False


async def test_a_sketch_that_cant_be_read_back_still_closes() -> None:
    tools = await _tools(ReadBack(readable=False))
    reply = await tools["exit_sketch"]({"fully_define": False})
    assert reply["status"] == "success"
    assert "definition" not in reply and "fixed" not in reply
