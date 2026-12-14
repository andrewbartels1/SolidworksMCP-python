"""Read a drawing back: dimensions, notes and tables on the active sheet (item 64).

One walk over the sheet's views (the sheet first) and each view's
annotations, sorted by ``IAnnotation.GetType``. Every read goes through
``_attempt``, so an annotation SolidWorks can't read leaves a gap instead of
failing the review. Runs inside ``_handle_com_operation``, on the connect
thread. Spec: tools/drawing-review.
"""

from __future__ import annotations

from typing import Any, cast

from .. import drawing_review_rules as rules
from .. import sw_type_info
from ..base import AdapterResult
from . import compat
from .documentation import _strip_document_suffix
from .drawing_pack import VIEW_TYPES

#: ``swAnnotationType_e``.
_DIMENSION, _NOTE, _TABLE = 4, 6, 14
#: Bounds on the walk, as ``drawing_report``'s.
_MAX_VIEWS, _MAX_ANNOTATIONS = 500, 5000


def _tolerance(adapter: Any, dimension: Any, param_type: Any) -> dict[str, Any] | None:
    """A dimension's tolerance, from ``IDimension.Tolerance``."""
    tol = adapter._attempt(
        lambda: sw_type_info.flagged(dimension.Tolerance, "IDimensionTolerance"),
        default=None,
    )
    if tol is None:
        return None
    return rules.tolerance(
        adapter._attempt(lambda: tol.Type, default=None),
        adapter._attempt(lambda: tol.GetMinValue(), default=None),
        adapter._attempt(lambda: tol.GetMaxValue(), default=None),
        param_type,
    )


def _dimension(adapter: Any, specific: Any) -> dict[str, Any] | None:
    """One display dimension's row, or None when it has no model dimension."""
    display = sw_type_info.flagged(specific, "IDisplayDimension")
    found = adapter._attempt(lambda: display.GetDimension2(0), default=None)
    if found is None:
        return None
    dimension = sw_type_info.flagged(found, "IDimension")
    param_type = adapter._attempt(lambda: dimension.GetType(), default=None)
    return rules.dimension_row(
        _strip_document_suffix(adapter._attempt(lambda: dimension.FullName, None)),
        param_type,
        adapter._attempt(lambda: dimension.SystemValue, default=None),
        _tolerance(adapter, dimension, param_type),
    )


def _note(adapter: Any, specific: Any) -> str:
    """A note's displayed text."""
    note = sw_type_info.flagged(specific, "INote")
    return str(adapter._attempt(lambda: note.GetText(), default="") or "")


def _cell(adapter: Any, table: Any, row: int, column: int) -> str:
    """One cell's displayed text; ``DisplayedText2`` is an indexed property."""
    text = adapter._attempt(
        lambda: compat.invoke(
            table, "DisplayedText2", row, column, False, interface="ITableAnnotation"
        ),
        default="",
    )
    return str(text or "")


def _table(adapter: Any, specific: Any) -> dict[str, Any]:
    """A table's type, size and displayed cells, capped."""
    table = sw_type_info.flagged(specific, "ITableAnnotation")
    rows = adapter._attempt(lambda: table.RowCount, default=None)
    columns = adapter._attempt(lambda: table.ColumnCount, default=None)
    read_rows, read_columns, truncated = rules.cell_window(rows, columns)
    return {
        "type": rules.table_name(adapter._attempt(lambda: table.Type, default=None)),
        "rows": rows if isinstance(rows, int) else None,
        "columns": columns if isinstance(columns, int) else None,
        "cells": [
            [_cell(adapter, table, row, column) for column in range(read_columns)]
            for row in range(read_rows)
        ],
        "truncated": truncated,
    }


def _view(adapter: Any, view: Any) -> dict[str, Any]:
    """One view's name, type, dimensions, notes and tables."""
    kind = adapter._attempt(lambda: view.Type, default=None)
    found: dict[str, Any] = {
        "name": str(adapter._attempt(lambda: view.GetName2(), default="") or ""),
        "type": VIEW_TYPES.get(kind, "unknown"),
        "dimensions": [],
        "notes": [],
        "tables": [],
    }
    annotation = adapter._attempt(lambda: view.GetFirstAnnotation3(), default=None)
    count = 0
    while annotation is not None and count < _MAX_ANNOTATIONS:
        count += 1
        an = sw_type_info.flagged(annotation, "IAnnotation")
        kind = adapter._attempt(lambda a=an: a.GetType(), default=None)
        specific = (
            adapter._attempt(lambda a=an: a.GetSpecificAnnotation(), default=None)
            if kind in (_DIMENSION, _NOTE, _TABLE)
            else None
        )
        if specific is not None and kind == _DIMENSION:
            row = _dimension(adapter, specific)
            if row is not None:
                found["dimensions"].append(row)
        elif specific is not None and kind == _NOTE:
            found["notes"].append(_note(adapter, specific))
        elif specific is not None:
            found["tables"].append(_table(adapter, specific))
        annotation = adapter._attempt(lambda a=an: a.GetNext3(), default=None)
    return found


class SolidWorksDrawingReviewMixin:
    """``read_drawing``."""

    async def read_drawing(self) -> AdapterResult[dict[str, Any]]:
        """Read the active sheet's dimensions, notes and tables, view by view.

        Returns:
            AdapterResult[dict[str, Any]]: ``views``, the sheet first, each
            with ``name``, ``type``, ``dimensions``, ``notes`` and ``tables``.
        """
        adapter: Any = self
        guard = adapter._require_drawing()
        if guard is not None:
            return cast("AdapterResult[dict[str, Any]]", guard)

        def build() -> dict[str, Any]:
            drawing = sw_type_info.flagged(adapter.currentModel, "IDrawingDoc")
            views: list[dict[str, Any]] = []
            view = adapter._attempt(lambda: drawing.GetFirstView(), default=None)
            while view is not None and len(views) < _MAX_VIEWS:
                flagged = sw_type_info.flagged(view, "IView")
                views.append(_view(adapter, flagged))
                view = adapter._attempt(lambda v=flagged: v.GetNextView(), default=None)
            return {"views": views}

        return cast(
            "AdapterResult[dict[str, Any]]",
            adapter._handle_com_operation("read_drawing", build),
        )
