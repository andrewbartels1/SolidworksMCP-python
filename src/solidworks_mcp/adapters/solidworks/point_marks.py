"""Coloured marks on the part, to confirm a pick with the user (queue item 45).

A mark is a temporary body: SolidWorks draws it, but it is not in the feature
tree, is never saved and can't be picked. It shows until ``IBody2.Hide``, so the
adapter keeps each one with the document it is shown in.

While one shows, SolidWorks 2026 stops drawing the part when a feature is built,
until the marks are hidden; no redraw call helps (measured 2026-12-03). So they
are hidden and shown again after each operation that changed the part.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from .. import point_mark_rules as rules
from ..base import AdapterResult, PointMarksParameters
from ..entity_ids import id_kind
from .com_utils import attempt, double_array, flag
from .topology import TopologyReader

#: ``swTempBodySelectOptions_e.swTempBodySelectOptionNone``.
_NOT_SELECTABLE = 0


@dataclass
class ShownMark:
    """A mark on the part.

    Attributes:
        model: The document it is shown in.
        body: Its temporary body.
        colour: As a COLORREF.
        stamp: The document's ``GetUpdateStamp`` when it was last shown.
    """

    model: Any
    body: Any
    colour: int
    stamp: int = -1

    def show(self) -> None:
        """Draw it."""
        self.body.Display3(self.model, self.colour, _NOT_SELECTABLE)
        self.stamp = self.model.GetUpdateStamp()

    def hide(self) -> None:
        """Stop drawing it."""
        self.body.Hide(self.model)

    def part_changed(self) -> bool:
        """Whether the part changed since, and no sketch is open in it."""
        return (
            self.model.GetUpdateStamp() != self.stamp
            and self.model.SketchManager.ActiveSketch is None
        )


class SolidWorksPointMarksMixin:
    """``set_point_marks``."""

    #: The marks shown.
    point_marks: list[ShownMark]

    async def set_point_marks(
        self, params: PointMarksParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Show coloured marks on the active part, or clear them.

        Args:
            params: The faces, edges and points to mark; nothing clears.

        Returns:
            AdapterResult[dict[str, Any]]: ``marks`` and ``count``.
        """
        adapter: Any = self

        def show(reader: TopologyReader) -> dict[str, Any]:
            # Resolved first, so a bad id leaves the marks as they were.
            marks = _marks(reader, params)
            if not params.append:
                self.hide_point_marks()
            if marks:
                self._draw(marks)
            flag(adapter, adapter.currentModel, "GraphicsRedraw2")
            adapter.currentModel.GraphicsRedraw2()
            return rules.reply(marks)

        return cast(
            AdapterResult[dict[str, Any]],
            adapter._topology_call("set_point_marks", show),
        )

    def hide_point_marks(self) -> None:
        """Remove every mark; one whose document is gone is only forgotten."""
        for mark in self.point_marks:
            attempt(self, mark.hide)
        self.point_marks.clear()

    def refresh_point_marks(self) -> None:
        """Hide and show the marks on a part that changed, so it is drawn."""
        changed = [m for m in self.point_marks if attempt(self, m.part_changed)]
        for mark in changed:
            attempt(self, mark.hide)
        for mark in changed:
            attempt(self, mark.show)

    def _draw(self, marks: list[rules.Mark]) -> None:
        """Show a cube centred on each mark's point.

        Raises:
            RuntimeError: SolidWorks made no cube.
        """
        adapter: Any = self
        model = adapter.currentModel
        side = rules.mark_size([s for s, _ in adapter._measure_bodies()]) / 1000
        flag(adapter, adapter.swApp, "GetModeler")
        modeler = adapter.swApp.GetModeler()
        flag(adapter, modeler, "CreateBodyFromBox3")
        flag(adapter, model, "GetUpdateStamp")
        for mark in marks:
            x, y, z = (c / 1000 for c in mark.point_mm)
            # The base's centre, the way up, then width, length and height.
            box = double_array([x, y, z - side / 2, 0, 0, 1, side, side, side])
            body = modeler.CreateBodyFromBox3(box)
            if body is None:
                raise RuntimeError(f"SolidWorks made no mark at {mark.point_mm} mm.")
            flag(adapter, body, "Display3", "Hide")
            red, green, blue = rules.COLOURS[mark.shows][1]
            shown = ShownMark(model, body, red | green << 8 | blue << 16)
            self.point_marks.append(shown)
            shown.show()


def _marks(reader: TopologyReader, params: PointMarksParameters) -> list[rules.Mark]:
    """The marks asked for.

    Raises:
        InputRefused: An id can't be resolved.
    """
    marks = []
    entities = reader.refs.resolve_all(params.ids)
    for entity_id, entity in zip(params.ids, entities, strict=True):
        kind = str(id_kind(entity_id))
        if kind == "face":
            marks.append(rules.Mark("face", reader.face_point(entity), entity_id))
        else:
            point = [c * 1000 for c in reader.refs.inner_point(kind, entity)]
            edge = reader.edge("", entity).reply
            marks += rules.edge_marks(entity_id, edge, point)
    return marks + [rules.Mark("point", point) for point in params.points]
