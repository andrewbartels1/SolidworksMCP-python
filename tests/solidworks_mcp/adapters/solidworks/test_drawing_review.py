"""Reading a drawing back on fake COM objects (queue item 64). Spec: tools/drawing-review."""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.solidworks.drawing_review import (
    SolidWorksDrawingReviewMixin,
)


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)


class Annotation:
    """An IAnnotation in a view's chain."""

    def __init__(self, kind: int, specific: Any) -> None:
        self.kind, self.specific = kind, specific
        self.next: Any = None

    def GetType(self) -> int:
        return self.kind

    def GetSpecificAnnotation(self) -> Any:
        if self.specific is Exception:
            raise RuntimeError("unreadable")
        return self.specific

    def GetNext3(self) -> Any:
        return self.next


def _chain(*annotations: Annotation) -> Annotation | None:
    for first, second in zip(annotations, annotations[1:], strict=False):
        first.next = second
    return annotations[0] if annotations else None


class View:
    """An IView with its annotations."""

    def __init__(self, name: str, kind: int, *annotations: Annotation) -> None:
        self.name, self.Type, self.next = name, kind, None
        self.first = _chain(*annotations)

    def GetName2(self) -> str:
        return self.name

    def GetFirstAnnotation3(self) -> Any:
        return self.first

    def GetNextView(self) -> Any:
        return self.next


def _dimension(name: str, kind: int, value: float, tol: Any) -> Any:
    dimension = SimpleNamespace(
        FullName=f"{name}@Part1.SLDPRT",
        SystemValue=value,
        GetType=lambda: kind,
        Tolerance=tol,
    )
    return SimpleNamespace(GetDimension2=lambda _index: dimension)


def _tolerance(kind: int, low: float, high: float) -> Any:
    return SimpleNamespace(Type=kind, GetMinValue=lambda: low, GetMaxValue=lambda: high)


class Table:
    """An ITableAnnotation whose cells are 'r,c'."""

    def __init__(self, rows: int, columns: int) -> None:
        self.RowCount, self.ColumnCount, self.Type = rows, columns, 2

    def DisplayedText2(self, row: int, column: int, hidden: bool) -> str:
        return "" if (row, column) == (0, 1) else f"{row},{column}"


class Drawing:
    """An IDrawingDoc with views in sheet order."""

    def __init__(self, *views: View) -> None:
        for first, second in zip(views, views[1:], strict=False):
            first.next = second
        self.first = views[0] if views else None

    def GetFirstView(self) -> Any:
        return self.first


class Reader(SolidWorksDrawingReviewMixin):
    """The mixin plus the PyWin32Adapter members it uses."""

    def __init__(self, model: Any, drawing: bool = True) -> None:
        self.currentModel, self.drawing = model, drawing

    def _require_drawing(self) -> Any:
        return (
            None
            if self.drawing
            else AdapterResult(
                status=AdapterResultStatus.ERROR,
                error="read_drawing requires an active drawing document",
            )
        )

    def _attempt(self, operation: Any, default: Any = None) -> Any:
        try:
            return operation()
        except Exception:
            return default

    def _handle_com_operation(self, name: str, operation: Any) -> AdapterResult[Any]:
        return AdapterResult(status=AdapterResultStatus.SUCCESS, data=operation())


@pytest.mark.asyncio
async def test_a_sheet_read_back() -> None:
    length = _dimension("D1@Sketch1", 0, 0.04, _tolerance(2, -0.00005, 0.0001))
    angle = _dimension("D2@Sketch1", 1, math.pi / 2, None)
    note = SimpleNamespace(GetText=lambda: "BREAK ALL EDGES")
    sheet = View("Sheet1", 1, Annotation(6, note), Annotation(14, Table(2, 2)))
    front = View(
        "Drawing View1",
        6,
        Annotation(4, length),
        Annotation(5, object()),  # a GD&T frame: not read
        Annotation(4, angle),
    )

    result = await Reader(Drawing(sheet, front)).read_drawing()

    first, second = result.data["views"]
    assert first == {
        "name": "Sheet1",
        "type": "sheet",
        "dimensions": [],
        "notes": ["BREAK ALL EDGES"],
        "tables": [
            {
                "type": "bom",
                "rows": 2,
                "columns": 2,
                "cells": [["0,0", ""], ["1,0", "1,1"]],
                "truncated": False,
            }
        ],
    }
    assert second["type"] == "standard"
    assert second["dimensions"] == [
        {
            "name": "D1@Sketch1",
            "kind": "length",
            "value": 40.0,
            "tolerance": {"type": "bilateral", "lower": -0.05, "upper": 0.1},
        },
        {"name": "D2@Sketch1", "kind": "angle", "value": 90.0, "tolerance": None},
    ]


@pytest.mark.asyncio
async def test_unreadable_annotations_leave_gaps() -> None:
    no_model = SimpleNamespace(GetDimension2=lambda _index: None)
    broken_tolerance = _dimension("D3@Sketch1", 0, 0.01, None)
    broken_tolerance.GetDimension2(0).Tolerance = property(lambda _: 1 / 0)
    odd = View(
        "Drawing View2",
        99,
        Annotation(4, no_model),
        Annotation(4, Exception),
        Annotation(6, SimpleNamespace(GetText=lambda: None)),
        Annotation(14, SimpleNamespace(RowCount=None, ColumnCount="x", Type=None)),
    )

    (view,) = (await Reader(Drawing(odd)).read_drawing()).data["views"]

    assert view["type"] == "unknown"
    assert view["dimensions"] == []
    assert view["notes"] == [""]
    assert view["tables"] == [
        {
            "type": "unknown",
            "rows": None,
            "columns": None,
            "cells": [],
            "truncated": False,
        }
    ]


@pytest.mark.asyncio
async def test_a_tolerance_that_cannot_be_read_is_none() -> None:
    class Unreadable:
        @property
        def Tolerance(self) -> Any:
            raise RuntimeError("no tolerance")

        FullName, SystemValue = "D1@Sketch1@Part1.SLDPRT", 0.02

        def GetType(self) -> int:
            return 0

    display = SimpleNamespace(GetDimension2=lambda _index: Unreadable())
    view = View("Drawing View1", 6, Annotation(4, display))

    (read,) = (await Reader(Drawing(view)).read_drawing()).data["views"]

    assert read["dimensions"][0]["tolerance"] is None
    assert read["dimensions"][0]["value"] == 20.0


@pytest.mark.asyncio
async def test_an_empty_drawing_has_no_views() -> None:
    assert (await Reader(Drawing()).read_drawing()).data == {"views": []}


@pytest.mark.asyncio
async def test_a_part_is_refused() -> None:
    result = await Reader(Drawing(), drawing=False).read_drawing()

    assert "requires an active drawing" in str(result.error)
