"""A part worth drawing, for the live drawing demos.

A plain block's front view is one rectangle, which shows nothing on a sheet.
The angle bracket here has an outline that changes from view to view and
holes that show as circles in one view and hidden lines in the others.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

#: An 8 mm base 60 mm long and an 8 mm upright 40 mm tall, both 40 mm deep
#: (centred on the Front Plane), on the Front Plane's x and y.
_BASE = {"x1": 0, "y1": 0, "x2": 60, "y2": 8}
_UPRIGHT = {"x1": 0, "y1": 8, "x2": 8, "y2": 40}
#: Two M6 holes in the base's top face and one in the upright's inner face.
_BASE_HOLES = {
    "face_point": [40, 8, -10],
    "positions": [[40, 8, 10]],
    "hole_type": "simple",
    "size": "M6",
}
_UPRIGHT_HOLE = {"face_point": [8, 26, 0], "hole_type": "simple", "size": "M6"}
#: swStandardViews_e: looking down on the base's top face, and at the
#: upright's inner face from +x.
_TOP_VIEW = 5
_RIGHT_VIEW = 4


def _face_on(adapter: Any, view: int) -> None:
    """Look square at the face a hole goes on (staging, not a tool call).

    ``create_hole`` picks its face at a point along the view direction, so
    the face must face the camera: after a sketch on the Front Plane
    SolidWorks looks straight at Front, where both faces are edge-on, and
    the isometric view sees the upright's face too obliquely to place its
    hole on the point.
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
    _face_on(scratch.adapter, _RIGHT_VIEW)
    await _ok(await tools["create_hole"](_UPRIGHT_HOLE))
    saved = await scratch.adapter.save_file(str(path))
    assert saved.is_success, saved.error
    scratch.written_files.append(str(path))
    return str(path)
