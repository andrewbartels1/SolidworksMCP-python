"""The rules ``check_drawing`` applies, as plain functions on a drawing report.

The report comes from the adapter's ``drawing_report``: the sheet's size,
each view's name, type, outline and dimension count, the title block's
values, the model type, whether a BOM is on the sheet and how many
annotations dangle. Each rule returns findings with ``rule``, ``severity``
(``error`` or ``warning``), ``message`` and, where it applies, ``view``.
A drawing passes when no finding is an error.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any

from ..adapters.solidworks.dimension_layout import box_overlap

Finding = dict[str, Any]

#: Title-block fields the drawing standard fills, with their labels.
TITLE_BLOCK_REQUIRED = {
    "title": "title",
    "drawn_by": "drawn by",
    "revision": "revision",
}

#: Views that need no dimensions of their own.
UNDIMENSIONED_TYPES = {"detail", "sheet"}


def views_on_sheet(report: dict[str, Any]) -> list[Finding]:
    """Every view's outline lies within the sheet."""
    sheet = report.get("sheet_mm")
    if not sheet:
        return []
    found = []
    for view in report.get("views", []):
        box = view.get("outline_mm")
        if box and (
            box[0] < sheet[0]
            or box[1] < sheet[1]
            or box[2] > sheet[2]
            or box[3] > sheet[3]
        ):
            found.append(
                {
                    "rule": "view_off_sheet",
                    "severity": "error",
                    "view": view["name"],
                    "message": f"View '{view['name']}' ({list(box)} mm) runs past "
                    f"the {sheet[2]:g} x {sheet[3]:g} mm sheet; move it or rescale.",
                }
            )
    return found


def views_dimensioned(report: dict[str, Any]) -> list[Finding]:
    """Every view but isometrics and details has a dimension."""
    return [
        {
            "rule": "view_not_dimensioned",
            "severity": "warning",
            "view": view["name"],
            "message": f"View '{view['name']}' has no dimensions; use "
            "insert_model_dimensions, auto_dimension_view or add_dimension.",
        }
        for view in report.get("views", [])
        if not view.get("pictorial")
        and view.get("type") not in UNDIMENSIONED_TYPES
        and not view.get("dimensions")
    ]


def title_block_filled(report: dict[str, Any]) -> list[Finding]:
    """The title, drawn-by and revision fields have values."""
    values = report.get("title_block") or {}
    return [
        {
            "rule": "title_block_field_empty",
            "severity": "warning",
            "message": f"The title block's {label} is empty; set it with "
            f"update_title_block ({field}).",
        }
        for field, label in TITLE_BLOCK_REQUIRED.items()
        if not values.get(field)
    ]


def no_dangling(report: dict[str, Any]) -> list[Finding]:
    """No annotation has lost the geometry it was attached to."""
    count = int(report.get("dangling") or 0)
    if not count:
        return []
    return [
        {
            "rule": "dangling_annotation",
            "severity": "error",
            "message": f"{count} annotation(s) lost their reference (shown in "
            "SolidWorks' dangling colour); delete or reattach them.",
        }
    ]


def _norm(text: str) -> str:
    """Text compared without case or repeated whitespace."""
    return re.sub(r"\s+", " ", text).strip().casefold()


def duplicate_dimensions(report: dict[str, Any]) -> list[Finding]:
    """The same model dimension shown twice, in one view or across views."""
    rows = report.get("dimension_rows")
    if rows is None:
        return []
    groups: dict[tuple[str, float], list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("reference"):
            continue
        name = str(row.get("name") or "")
        if not name:
            continue
        key = (name, round(float(row.get("value") or 0.0), 4))
        groups.setdefault(key, []).append(row)
    found = []
    for (name, value), items in groups.items():
        if len(items) < 2:
            continue
        views = ", ".join(str(item.get("view")) for item in items)
        found.append(
            {
                "rule": "duplicate_dimension",
                "severity": "warning",
                "view": items[0].get("view"),
                "sheet": report.get("sheet"),
                "items": items,
                "message": (
                    f"Dimension {name} ({value:g}) is shown {len(items)} times "
                    f"({views}); keep one and delete the repeats."
                ),
            }
        )
    return found


def overlapping_annotations(report: dict[str, Any]) -> list[Finding]:
    """Notes, dimensions, balloons and tables whose boxes intersect."""
    items = report.get("annotations")
    if items is None:
        return []
    found = []
    boxed = [item for item in items if item.get("box_mm")]
    for i, left in enumerate(boxed):
        for right in boxed[i + 1 :]:
            a = tuple(left["box_mm"])
            b = tuple(right["box_mm"])
            if len(a) < 4 or len(b) < 4 or not box_overlap(a, b):
                continue
            found.append(
                {
                    "rule": "overlapping_annotations",
                    "severity": "warning",
                    "view": left.get("view"),
                    "sheet": report.get("sheet"),
                    "items": [left, right],
                    "positions_mm": [list(a), list(b)],
                    "message": (
                        f"{left.get('kind', 'annotation')} and "
                        f"{right.get('kind', 'annotation')} overlap on the sheet."
                    ),
                }
            )
    return found


def repeated_text(report: dict[str, Any]) -> list[Finding]:
    """The same title-block value or note shown more than once."""
    texts = report.get("texts")
    if texts is None:
        return []
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in texts:
        key = _norm(str(item.get("text") or ""))
        kind = (
            "title"
            if item.get("where") in {"title", "drawn_by", "revision"}
            else "note"
        )
        if key:
            groups.setdefault(f"{kind}:{key}", []).append(item)
    found = []
    for _key, items in groups.items():
        if len(items) < 2:
            continue
        found.append(
            {
                "rule": "title_block_duplicate_text",
                "severity": "warning",
                "sheet": report.get("sheet"),
                "items": items,
                "message": f"The text {items[0].get('text')!r} is repeated.",
            }
        )
    return found


def bom_part_numbers(report: dict[str, Any]) -> list[Finding]:
    """BOM part numbers that do not match the component property."""
    rows = report.get("bom_rows")
    parts = report.get("component_part_numbers")
    if rows is None or parts is None:
        return []
    prop = str(report.get("part_property") or "PartNo")
    found = []
    for row in rows:
        component = str(row.get("component") or "")
        actual = str(row.get("part_number") or "")
        expected = parts.get(component) or parts.get(actual)
        if expected is None:
            # A BOM that shows a file name matches no PartNo key; compare
            # against the only part number when the drawing has one model.
            if len(set(parts.values())) == 1:
                expected = next(iter(parts.values()))
            else:
                continue
        if str(expected) == actual:
            continue
        found.append(
            {
                "rule": "bom_part_number_mismatch",
                "severity": "warning",
                "sheet": report.get("sheet"),
                "items": [row],
                "expected": expected,
                "actual": actual,
                "message": (
                    f"BOM row {row.get('item', '?')} shows {actual!r}; "
                    f"{component} has {prop} {expected!r}."
                ),
            }
        )
    return found


def bom_present(report: dict[str, Any]) -> list[Finding]:
    """An assembly's drawing has a BOM table."""
    if report.get("model_type") != "assembly" or report.get("bom"):
        return []
    return [
        {
            "rule": "bom_missing",
            "severity": "warning",
            "message": "The drawing shows an assembly but has no BOM table; add "
            "one with insert_bom_table.",
        }
    ]


RULES: tuple[Callable[[dict[str, Any]], list[Finding]], ...] = (
    views_on_sheet,
    views_dimensioned,
    title_block_filled,
    no_dangling,
    bom_present,
    duplicate_dimensions,
    overlapping_annotations,
    repeated_text,
    bom_part_numbers,
)

#: New rules start as warnings so an existing drawing does not suddenly fail.
_NEW = {
    "duplicate_dimension",
    "overlapping_annotations",
    "title_block_duplicate_text",
    "bom_part_number_mismatch",
}

#: Report keys each new rule needs. A missing key means that check was incomplete.
_NEEDS = {
    "duplicate_dimension": "dimension_rows",
    "overlapping_annotations": "annotations",
    "title_block_duplicate_text": "texts",
    "bom_part_number_mismatch": "bom_rows",
}


def check(
    report: dict[str, Any],
    *,
    strict: bool = False,
    skip_rules: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Apply every rule: ``passed`` (no errors), ``findings`` and counts."""
    skipped = set(skip_rules or ())
    findings = [
        finding
        for rule in RULES
        for finding in rule(report)
        if finding["rule"] not in skipped
    ]
    if strict:
        for finding in findings:
            if finding["rule"] in _NEW:
                finding["severity"] = "error"
    incomplete = [
        rule
        for rule, key in _NEEDS.items()
        if rule not in skipped and report.get(key) is None
    ]
    if "bom_part_number_mismatch" not in skipped and report.get("bom_rows") is not None:
        if report.get("component_part_numbers") is None:
            incomplete.append("bom_part_number_mismatch")
    errors = sum(1 for f in findings if f["severity"] == "error")
    return {
        "passed": errors == 0,
        "errors": errors,
        "warnings": len(findings) - errors,
        "findings": findings,
        "views": [v["name"] for v in report.get("views", [])],
        "incomplete": incomplete,
    }
