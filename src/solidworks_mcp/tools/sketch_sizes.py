"""Smart dimensions added while a shape is drawn, and a sketch defined as it closes.

So a part's sizes and variables are in its sketches from the start (#302).
"""

from __future__ import annotations

from typing import Any

from ..adapters import sketch_rules
from ..adapters.base import SolidWorksAdapter
from ..adapters.solidworks.equations import unknown_variable
from .dimension_values import DimensionValue
from .tool_boundary import InvalidInputError, ToolOperationError, require_success

Size = DimensionValue | None


async def require_variables(adapter: SolidWorksAdapter, *sizes: Size) -> None:
    """Refuse an equation that names an unknown variable, before anything is drawn.

    Args:
        adapter: The connected adapter.
        sizes: Numbers, equations, or None.

    Raises:
        InvalidInputError: One does.
    """
    equations = [size for size in sizes if isinstance(size, str)]
    if not equations:
        return
    listed = await adapter.list_equations()
    require_success(listed, context="Failed to read the variables")
    rows = listed.data or []
    names = [row["name"] for row in rows if row["kind"] == "global_variable"]
    for equation in equations:
        problem = unknown_variable(equation, names)
        if problem:
            raise InvalidInputError(problem)


async def _entities(adapter: SolidWorksAdapter) -> list[dict[str, Any]]:
    """The open sketch's entities."""
    listed = await adapter.list_sketch_entities()
    require_success(listed, context="Failed to read the sketch")
    entities: list[dict[str, Any]] = (listed.data or {}).get("entities", [])
    return entities


async def _size(
    adapter: SolidWorksAdapter, entity: str, kind: str, size: DimensionValue
) -> None:
    """Add one smart dimension."""
    result = await adapter.add_sketch_dimension(entity, None, kind, size)
    require_success(result, context=f"The shape is drawn, but not sized {size}")


async def size_circle(
    adapter: SolidWorksAdapter, circle: str, diameter: DimensionValue
) -> float:
    """Dimension a circle.

    Args:
        adapter: The connected adapter.
        circle: The circle's id.
        diameter: Its diameter, mm or an equation.

    Returns:
        float: The radius it has now, in mm.
    """
    await _size(adapter, circle, "diameter", diameter)
    rows = await _entities(adapter)
    return float(next(row["radius_mm"] for row in rows if row.get("id") == circle))


async def size_rectangle(
    adapter: SolidWorksAdapter, rectangle: str, width: Size, height: Size
) -> tuple[list[float], list[float]]:
    """Dimension an upright rectangle's sides.

    Args:
        adapter: The connected adapter.
        rectangle: The rectangle's id.
        width: Its size along x, mm or an equation; None for no dimension.
        height: Its size along y.

    Returns:
        tuple[list[float], list[float]]: Its lowest and highest corners now, in mm.

    Raises:
        ToolOperationError: The rectangle's sides can't be read.
    """

    async def sides() -> list[dict[str, Any]]:
        rows = await _entities(adapter)
        found = [row for row in rows if row.get("part_of") == rectangle]
        if not found:
            raise ToolOperationError(
                "The rectangle is drawn, but its sides can't be read to size it."
            )
        return found

    drawn = await sides()
    # A horizontal side keeps its y, and is the width.
    for level, size in ((1, width), (0, height)):
        if size is not None:
            side = next(s for s in drawn if s["start"][level] == s["end"][level])
            await _size(adapter, side["id"], "linear", size)
    ends = [end for side in await sides() for end in (side["start"], side["end"])]
    xs, ys = zip(*ends, strict=True)
    return [min(xs), min(ys)], [max(xs), max(ys)]


def fix_report(state: str, fixed: list[str]) -> dict[str, Any]:
    """``fixed`` and ``defined_by_design``, and a note when only a Fix defines it.

    Args:
        state: The sketch's definition, as SolidWorks reports it.
        fixed: The entities a Fix relation holds.

    Returns:
        dict[str, Any]: The keys to add to a reply.
    """
    report: dict[str, Any] = {
        "fixed": fixed,
        "defined_by_design": sketch_rules.defined_by_design(state, fixed),
    }
    if fixed and state == "fully_defined":
        report["definition_note"] = sketch_rules.fix_note(fixed)
    return report


async def read_fix_report(
    adapter: SolidWorksAdapter, sketch_name: str | None
) -> dict[str, Any]:
    """Read a sketch back for its definition and what a Fix holds.

    Args:
        adapter: The connected adapter.
        sketch_name: A closed sketch; None for the open one.

    Returns:
        dict[str, Any]: ``definition`` and :func:`fix_report`'s keys; empty when
        the sketch can't be read back.
    """
    result = await adapter.list_sketch_entities(sketch_name)
    if not result.is_success:
        return {}
    data = result.data or {}
    state = str(data.get("definition", "unknown"))
    fixed = sketch_rules.fixed_entities(data.get("relations", []))
    return {"definition": state, **fix_report(state, fixed)}


async def define_open_sketch(adapter: SolidWorksAdapter) -> dict[str, Any]:
    """Add what the open sketch lacks to be fully defined.

    Args:
        adapter: The connected adapter.

    Returns:
        dict[str, Any]: ``definition``, ``dimensions_added``, ``fixed``,
        ``defined_by_design`` and, when it is not fully defined or only a Fix
        defines it, ``definition_note``.
    """
    result = await adapter.sketch_fully_define()
    data = result.data or {}
    state = data.get("after", "unknown")
    added = [
        {key: row[key] for key in ("dimension", "value_mm", "value_deg") if key in row}
        for row in data.get("added", [])
        if "dimension" in row
    ]
    reply: dict[str, Any] = {
        "definition": state,
        "dimensions_added": added,
        **fix_report(state, list(data.get("fixed", []))),
    }
    if state != "fully_defined":
        reply["definition_note"] = (
            f"The sketch isn't fully defined: {result.error or state}. Open it again "
            "in SolidWorks, or undo and add the dimensions or relations it lacks."
        )
    return reply
