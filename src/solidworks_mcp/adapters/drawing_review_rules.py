"""What ``read_drawing`` reports, from the raw values SolidWorks gives (spec: tools/drawing-review).

Pure functions: the adapter reads the COM values and these turn them into the
reply, so the real and mock adapters can't disagree on units or names.
"""

from __future__ import annotations

import math
from typing import Any

#: ``swDimensionParamType_e.swDimensionParamTypeDoubleAngular``.
ANGULAR = 1

#: ``swTolType_e`` by value. 7 is both ``swTolMETRIC`` and ``swTolFIT``.
TOLERANCE_TYPES: dict[int, str] = {
    0: "none",
    1: "basic",
    2: "bilateral",
    3: "limit",
    4: "symmetric",
    5: "min",
    6: "max",
    7: "fit",
    8: "fit_with_tolerance",
    9: "fit_tolerance_only",
    10: "block",
    11: "general",
}

#: Tolerance types with no deviations of their own to report.
_NO_VALUES = frozenset({"basic", "block", "general"})

#: ``swTableAnnotationType_e`` by value.
TABLE_TYPES: dict[int, str] = {
    0: "general",
    1: "hole",
    2: "bom",
    3: "revision",
    4: "cut_list",
    5: "title_block",
    6: "weld",
    7: "bend",
    8: "punch",
    9: "general_tolerance",
    10: "family",
}

#: The most table cells a reply carries: rows, then columns.
MAX_ROWS, MAX_COLUMNS = 100, 20


def in_units(system_value: Any, param_type: Any) -> float | None:
    """A system value (metres or radians) in mm or degrees, rounded.

    Args:
        system_value: SolidWorks' ``SystemValue`` or a tolerance value.
        param_type: ``IDimension.GetType()``; angular gives degrees.

    Returns:
        float | None: The value, or None when SolidWorks gave none.
    """
    if not isinstance(system_value, (int, float)):
        return None
    scaled = (
        math.degrees(system_value) if param_type == ANGULAR else system_value * 1000
    )
    return round(scaled, 6)


def tolerance(
    tol_type: Any, lower: Any, upper: Any, param_type: Any
) -> dict[str, Any] | None:
    """A dimension's tolerance, as the reply shows it.

    Args:
        tol_type: ``IDimensionTolerance.Type`` (``swTolType_e``).
        lower: ``GetMinValue()``, in system units.
        upper: ``GetMaxValue()``, in system units.
        param_type: The dimension's ``GetType()``, for the unit.

    Returns:
        dict[str, Any] | None: None for no tolerance; else ``type``, plus
        ``lower`` and ``upper`` for a type with deviations.
    """
    if not isinstance(tol_type, int) or tol_type == 0:
        return None
    name = TOLERANCE_TYPES.get(tol_type, f"type {tol_type}")
    if name in _NO_VALUES:
        return {"type": name}
    return {
        "type": name,
        "lower": in_units(lower, param_type),
        "upper": in_units(upper, param_type),
    }


def dimension_row(
    name: Any,
    param_type: Any,
    system_value: Any,
    tol: dict[str, Any] | None,
) -> dict[str, Any]:
    """One dimension of a view.

    Args:
        name: ``IDimension.FullName`` without the document suffix, or None.
        param_type: ``IDimension.GetType()``.
        system_value: ``IDimension.SystemValue``.
        tol: :func:`tolerance`'s result.

    Returns:
        dict[str, Any]: ``name``, ``kind`` (``length`` or ``angle``),
        ``value`` and ``tolerance``.
    """
    return {
        "name": name,
        "kind": "angle" if param_type == ANGULAR else "length",
        "value": in_units(system_value, param_type),
        "tolerance": tol,
    }


def table_name(kind: Any) -> str:
    """A table's type name.

    Args:
        kind: ``ITableAnnotation.Type``.

    Returns:
        str: e.g. ``bom``; ``unknown`` when unreadable.
    """
    return TABLE_TYPES.get(kind, "unknown") if isinstance(kind, int) else "unknown"


def cell_window(rows: Any, columns: Any) -> tuple[int, int, bool]:
    """How many rows and columns of a table to read, and whether that cuts it.

    Args:
        rows: ``ITableAnnotation.RowCount``.
        columns: ``ITableAnnotation.ColumnCount``.

    Returns:
        tuple[int, int, bool]: The rows and columns to read, and ``truncated``.
    """
    total_rows = rows if isinstance(rows, int) and rows > 0 else 0
    total_columns = columns if isinstance(columns, int) and columns > 0 else 0
    read_rows, read_columns = min(total_rows, MAX_ROWS), min(total_columns, MAX_COLUMNS)
    return (
        read_rows,
        read_columns,
        (read_rows, read_columns) != (total_rows, total_columns),
    )
