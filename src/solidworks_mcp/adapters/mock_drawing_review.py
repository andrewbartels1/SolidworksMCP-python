"""The mock ``read_drawing``: a fixed sheet built through the real rules.

The sheet carries a note and a two-row BOM; every view the mock drawing has
shows a 40 mm length (+0.1/-0.05 mm) and a 90 degree angle. Spec:
tools/drawing-review.
"""

from __future__ import annotations

import math
from typing import Any

from . import drawing_review_rules as rules
from .base import AdapterResult, AdapterResultStatus

#: ``swDimensionParamType_e``: linear and angular.
_LINEAR, _ANGULAR = 0, 1
#: ``swTolType_e.swTolBILAT``.
_BILATERAL = 2

#: The BOM on the mock sheet, as displayed.
_BOM = [
    ["ITEM NO.", "PART NUMBER", "QTY."],
    ["1", "Plate", "1"],
    ["2", "Pin", "2"],
]


def _mock_view(name: str) -> dict[str, Any]:
    """A drawing view showing a toleranced length and an angle."""
    length = rules.dimension_row(
        "D1@Sketch1",
        _LINEAR,
        0.04,
        rules.tolerance(_BILATERAL, -0.00005, 0.0001, _LINEAR),
    )
    angle = rules.dimension_row("D2@Sketch1", _ANGULAR, math.pi / 2, None)
    return {
        "name": name,
        "type": "standard",
        "dimensions": [length, angle],
        "notes": [],
        "tables": [],
    }


class MockDrawingReviewMixin:
    """``read_drawing`` on the mock."""

    _drawing_views: list[str]

    async def read_drawing(self) -> AdapterResult[dict[str, Any]]:
        """The mock sheet's content, or an error unless a drawing is active."""
        guard: AdapterResult[dict[str, Any]] | None = self._mock_doc_error(  # type: ignore[attr-defined]
            {"Drawing"}, "read_drawing"
        )
        if guard is not None:
            return guard
        rows, columns, truncated = rules.cell_window(len(_BOM), len(_BOM[0]))
        sheet = {
            "name": "Sheet1",
            "type": "sheet",
            "dimensions": [],
            "notes": ["BREAK ALL EDGES"],
            "tables": [
                {
                    "type": rules.table_name(2),
                    "rows": rows,
                    "columns": columns,
                    "cells": [row[:columns] for row in _BOM[:rows]],
                    "truncated": truncated,
                }
            ],
        }
        views = [sheet, *(_mock_view(name) for name in self._drawing_views)]
        return AdapterResult(status=AdapterResultStatus.SUCCESS, data={"views": views})
