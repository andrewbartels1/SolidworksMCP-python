"""Sketch tools, part two: read a sketch back, fully define it, and more curves."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from ..adapters import sketch_rules
from ..adapters.base import (
    AdapterResult,
    EquationCurveParameters,
    ParabolaParameters,
    SolidWorksAdapter,
)
from .document_target import DocumentInput
from .input_compat import CompatInput
from .sketch_sizes import fix_report
from .tool_boundary import (
    normalize_input,
    require_capability,
    require_success,
    with_tool_boundary,
)

_Point = Annotated[list[float], Field(min_length=2, max_length=2)]


class ListSketchEntitiesInput(CompatInput):
    """Input schema for reading a sketch.

    Attributes:
        sketch_name (str | None): A closed sketch.
    """

    sketch_name: str | None = Field(
        default=None,
        min_length=1,
        description="A closed sketch's name in the tree; leave out for the open one",
    )


class FullyDefineSketchInput(CompatInput, DocumentInput):
    """Input schema for fully defining the open sketch.

    Attributes:
        relations (bool): Add relations.
        dimensions (bool): Add dimensions.
    """

    relations: bool = Field(default=True, description="Add relations")
    dimensions: bool = Field(
        default=True, description="Add dimensions, measured from the origin"
    )

    def model_post_init(self, __context: Any) -> None:
        """Require something to define it with."""
        if not (self.relations or self.dimensions):
            raise ValueError("turn on relations, dimensions or both")


class AddParabolaInput(CompatInput, DocumentInput):
    """Input schema for a parabola, each point in sketch mm.

    Attributes:
        focus (list[float]): Its focus.
        vertex (list[float]): Its vertex.
        start (list[float]): One end.
        end (list[float]): The other end.
    """

    focus: _Point = Field(description="[x, y] of the focus, mm")
    vertex: _Point = Field(description="[x, y] of the vertex (the tip), mm")
    start: _Point = Field(description="[x, y] of one end, mm, on the parabola")
    end: _Point = Field(description="[x, y] of the other end, mm, on the parabola")

    def model_post_init(self, __context: Any) -> None:
        """Require a focus off the vertex."""
        if self.focus == self.vertex:
            raise ValueError("focus and vertex are the same point")


class AddEquationCurveInput(CompatInput, DocumentInput):
    """Input schema for a curve given by its equation.

    Attributes:
        x (str): The x coordinate.
        y (str): The y coordinate.
        t_start (float): Where ``t`` starts.
        t_end (float): Where ``t`` ends.
    """

    x: str = Field(default="t", min_length=1, description="x in mm, e.g. 't'")
    y: str = Field(min_length=1, description="y in mm, e.g. '5*sin(t/5)'")
    t_start: float = Field(description="Where t starts")
    t_end: float = Field(description="Where t ends")


def _reply(result: AdapterResult[dict[str, Any]], message: str) -> dict[str, Any]:
    """A success reply carrying the adapter's data."""
    return {
        "status": "success",
        "message": message,
        **(result.data or {}),
        "execution_time": result.execution_time,
    }


async def register_sketch_extras_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: Any
) -> int:
    """Register the sketch extras with FastMCP.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The adapter the tools call.
        config (Any): Configuration values (unused).

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp, adapter)

    @mcp.tool()
    async def list_sketch_entities(
        input_data: ListSketchEntitiesInput | None = None,
    ) -> dict[str, Any]:
        """List a sketch's lines, curves and points, and the relations and dimensions between them.

        Use it to find what still moves in an under-defined sketch, or the id of
        one side of a rectangle. In the open sketch every entity has an `id` the
        other sketch tools take; a closed sketch's go by `name`. Needs: an open
        part. Read-only. Returns: `sketch`, its `definition`, `entities` (each
        with `type`, its points in sketch mm, `length_mm`, `construction`,
        `definition`, and `part_of` for a rectangle's side), `relations` (each
        with `type`, `entities`, and a dimension's name and value), `fixed` (what
        a Fix relation holds) and `defined_by_design` (fully defined with nothing
        fixed; a Fix pins geometry instead of sizing it).

        Args:
            input_data: Optional `sketch_name`.

        Returns:
            dict[str, Any]: The sketch.
        """
        input_data = normalize_input(input_data or {}, ListSketchEntitiesInput)
        require_capability(
            adapter, "list_sketch_entities", "Active adapter can't read a sketch"
        )
        result = await adapter.list_sketch_entities(input_data.sketch_name)
        data = require_success(result, "Failed to read the sketch").data or {}
        state = str(data.get("definition"))
        fixed = sketch_rules.fixed_entities(data.get("relations", []))
        return {
            **_reply(
                result,
                f"{data.get('sketch')} is {state}: "
                f"{len(data.get('entities', []))} entities, "
                f"{len(data.get('relations', []))} relations",
            ),
            **fix_report(state, fixed),
        }

    @mcp.tool()
    async def sketch_fully_define(
        input_data: FullyDefineSketchInput | None = None,
    ) -> dict[str, Any]:
        """Add the relations and dimensions the open sketch lacks, so nothing in it can move.

        Use it to finish a sketch after adding the dimensions you care about with
        `add_sketch_dimension`; what it adds keeps the sizes as drawn. Needs: an
        open sketch (`create_sketch`). Changes: adds relations and dimensions.
        It never adds a Fix. Returns: the state `before` and `after`, what it
        `added`, `fixed` (what a Fix relation holds) and `defined_by_design`.

        Args:
            input_data: Optional `relations` and `dimensions`, both on by default.

        Returns:
            dict[str, Any]: What changed.
        """
        input_data = normalize_input(input_data or {}, FullyDefineSketchInput)
        require_capability(
            adapter, "sketch_fully_define", "Active adapter can't define a sketch"
        )
        result = await adapter.sketch_fully_define(
            input_data.relations, input_data.dimensions
        )
        data = require_success(result, "Failed to define the sketch").data or {}
        added = len(data.get("added", []))
        return {
            **_reply(result, f"The sketch is {data.get('after')}; {added} added"),
            **fix_report(str(data.get("after")), list(data.get("fixed", []))),
        }

    @mcp.tool()
    async def add_parabola(input_data: AddParabolaInput) -> dict[str, Any]:
        """Draw a parabola in the open sketch from its focus, vertex and two ends, in mm.

        Use it for reflectors and dishes: revolve it about the line through the
        focus and vertex. Needs: an open sketch (`create_sketch`). Changes: adds a
        parabola. Returns: its `id`, `start`, `end` and `length_mm`, as drawn.

        Args:
            input_data: `focus`, `vertex`, `start` and `end`, each `[x, y]`.

        Returns:
            dict[str, Any]: The parabola.
        """
        input_data = normalize_input(input_data, AddParabolaInput)
        require_capability(
            adapter, "add_parabola", "Active adapter can't draw a parabola"
        )
        params = ParabolaParameters(**input_data.model_dump())
        result = await adapter.add_parabola(params)
        require_success(result, "Failed to add the parabola")
        return _reply(result, "Added a parabola")

    @mcp.tool()
    async def add_equation_curve(input_data: AddEquationCurveInput) -> dict[str, Any]:
        """Draw a curve in the open sketch from an equation: x and y in mm as t runs over a range.

        Use it for waves, spirals, cams and involutes. For y = f(x), leave `x` as
        `t`. Expressions take t, pi, numbers, + - * / ^, brackets, sin, cos, tan,
        sqrt, exp and abs, with angles in radians. Draw a closed curve in two
        halves. Needs: an open sketch (`create_sketch`). Changes: adds a curve.
        Returns: its `id`, `start`, `end` and `length_mm`, as drawn.

        Args:
            input_data: `y`, `t_start` and `t_end`, and `x` (default `t`).

        Returns:
            dict[str, Any]: The curve.
        """
        input_data = normalize_input(input_data, AddEquationCurveInput)
        require_capability(
            adapter, "add_equation_curve", "Active adapter can't draw an equation curve"
        )
        params = EquationCurveParameters(**input_data.model_dump())
        result = await adapter.add_equation_curve(params)
        require_success(result, "Failed to add the curve")
        return _reply(result, "Added a curve")

    return 4
