"""Parts worth drawing, for the live drawing demos.

A plain block's front view is one rectangle, which shows nothing on a sheet.
The angle bracket here has an outline that changes from view to view and
holes that show as circles in one view and hidden lines in the others.

The stepped rail has steps so small that the dimensions SolidWorks imports
run into each other (#158).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

#: An 8 mm base 60 mm long and an 8 mm upright 40 mm tall, both 40 mm deep
#: (centred on the Front Plane), on the Front Plane's x and y.
_BASE = {"x1": 0, "y1": 0, "x2": 60, "y2": 8}
_UPRIGHT = {"x1": 0, "y1": 8, "x2": 8, "y2": 40}
#: Two M6 holes in the base's top face.
_BASE_HOLES = {
    "face_point": [40, 8, -10],
    "positions": [[40, 8, 10]],
    "hole_type": "simple",
    "size": "M6",
}
#: An M6 clearance hole (6.4 mm) through the upright, 26 mm up: a circle on
#: the Right Plane (its y is the model's y) cut through both ways.
_UPRIGHT_CIRCLE = {"center_x": 0, "center_y": 26, "radius": 3.2}
_THROUGH = {"depth": 10, "end_condition": "ThroughAllBoth"}
#: swStandardViews_e.swTopView: looking down on the base's top face.
_TOP_VIEW = 5


def _face_on(adapter: Any, view: int) -> None:
    """Look square at the face a hole goes on (staging, not a tool call).

    ``create_hole`` picks its face at a point along the view direction, so
    the face must face the camera: after a sketch on the Front Plane
    SolidWorks looks straight at Front, where the base's top face is
    edge-on. The upright's hole is a sketched cut instead, which no view
    affects.
    """
    model = adapter.currentModel
    adapter._attempt(lambda: model.ClearSelection2(True), default=None)
    adapter._attempt(lambda: model.ShowNamedView2("", view), default=None)
    adapter._zoom_to_fit(model)


async def _ok(reply: dict[str, Any]) -> dict[str, Any]:
    assert reply["status"] == "success", reply
    return reply


async def saved_bracket(scratch: Any, tools: dict[str, Any], path: Path) -> str:
    """Build the drilled angle bracket through the tools and save it.

    Args:
        scratch: The live scratch fixture (its adapter saves the part and its
            ``written_files`` list cleans the file up).
        tools: Registered tools, name -> fn; needs the modelling tools.
        path: Where to save the part.

    Returns:
        str: The saved part's path.
    """
    await _ok(await tools["create_part"]({"name": path.stem}))
    for outline in (_BASE, _UPRIGHT):
        await _ok(await tools["create_sketch"]({"plane": "Front"}))
        await _ok(await tools["add_rectangle"](outline))
        await _ok(await tools["exit_sketch"]())
        await _ok(
            await tools["create_extrusion"]({"depth": 40, "both_directions": True})
        )
    _face_on(scratch.adapter, _TOP_VIEW)
    await _ok(await tools["create_hole"](_BASE_HOLES))
    await _ok(await tools["create_sketch"]({"plane": "Right"}))
    await _ok(await tools["add_circle"](_UPRIGHT_CIRCLE))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_cut_extrude"](_THROUGH))
    saved = await scratch.adapter.save_file(str(path))
    assert saved.is_success, saved.error
    scratch.written_files.append(str(path))
    return str(path)


#: The rail's profile on the Front Plane, anticlockwise from the origin: 60 mm
#: long and 24 mm tall, with three 6 mm steps at its left end.
_RAIL = [
    (0, 0),
    (60, 0),
    (60, 6),
    (18, 6),
    (18, 12),
    (12, 12),
    (12, 18),
    (6, 18),
    (6, 24),
    (0, 24),
]
#: The profile's dimensioned sides, by index: the length, three risers,
#: two treads, the top, the height. The rest follow from these.
_RAIL_SIZED = {0: 60, 1: 6, 3: 6, 4: 6, 5: 6, 6: 6, 8: 6, 9: 24}
#: Two M5 holes through the rail's low part.
_RAIL_HOLES = {
    "face_point": [30, 6, 0],
    "positions": [[42, 6, 0]],
    "hole_type": "simple",
    "size": "M5",
}


async def saved_stepped_rail(scratch: Any, tools: dict[str, Any], path: Path) -> str:
    """Build the stepped rail, its sketch fully defined, and save it.

    Args:
        scratch: The live scratch fixture, as for :func:`saved_bracket`.
        tools: Registered tools, name -> fn; needs the modelling tools.
        path: Where to save the part.

    Returns:
        str: The saved part's path.
    """
    await _ok(await tools["create_part"]({"name": path.stem}))
    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    sides = []
    for (x1, y1), (x2, y2) in zip(_RAIL, [*_RAIL[1:], _RAIL[0]], strict=True):
        line = await _ok(
            await tools["add_line"]({"x1": x1, "y1": y1, "x2": x2, "y2": y2})
        )
        sides.append(line["line"]["id"])
    for side, size in _RAIL_SIZED.items():
        await _ok(
            await tools["add_sketch_dimension"](
                {"entity1": sides[side], "dimension_type": "linear", "value": size}
            )
        )
    closed = await _ok(await tools["exit_sketch"]())
    assert closed["definition"] == "fully_defined", closed
    await _ok(await tools["create_extrusion"]({"depth": 30, "both_directions": True}))
    _face_on(scratch.adapter, _TOP_VIEW)
    await _ok(await tools["create_hole"](_RAIL_HOLES))
    saved = await scratch.adapter.save_file(str(path))
    assert saved.is_success, saved.error
    scratch.written_files.append(str(path))
    return str(path)
