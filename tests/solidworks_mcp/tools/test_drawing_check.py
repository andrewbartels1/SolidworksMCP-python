"""The drawing check's rules, on plain reports. Spec: tools/drawing-check."""

from __future__ import annotations

from typing import Any

from solidworks_mcp.tools.drawing_check import check


def _report(**changes: Any) -> dict[str, Any]:
    report = {
        "sheet_mm": (0.0, 0.0, 420.0, 297.0),
        "views": [
            {
                "name": "Front",
                "type": "standard",
                "pictorial": False,
                "outline_mm": (20.0, 150.0, 120.0, 230.0),
                "dimensions": 3,
            },
            {
                "name": "Iso",
                "type": "named",
                "pictorial": True,
                "outline_mm": (250.0, 150.0, 350.0, 230.0),
                "dimensions": 0,
            },
            {
                "name": "Detail View A (2 : 1)",
                "type": "detail",
                "pictorial": False,
                "outline_mm": None,
                "dimensions": 0,
            },
        ],
        "title_block": {"title": "Plate", "drawn_by": "AB", "revision": "A"},
        "model_type": "part",
        "bom": False,
        "dangling": 0,
    }
    report.update(changes)
    return report


def test_a_finished_drawing_passes_with_no_findings() -> None:
    verdict = check(_report())

    assert verdict == {
        "passed": True,
        "errors": 0,
        "warnings": 0,
        "findings": [],
        "views": ["Front", "Iso", "Detail View A (2 : 1)"],
        "incomplete": [
            "duplicate_dimension",
            "overlapping_annotations",
            "title_block_duplicate_text",
            "bom_part_number_mismatch",
        ],
    }


def test_a_view_off_the_sheet_fails() -> None:
    report = _report()
    report["views"][0]["outline_mm"] = (380.0, 150.0, 480.0, 230.0)

    verdict = check(report)

    assert verdict["passed"] is False
    assert verdict["findings"][0]["rule"] == "view_off_sheet"
    assert verdict["findings"][0]["view"] == "Front"


def test_warnings_do_not_fail_the_drawing() -> None:
    report = _report(model_type="assembly", title_block={"title": "Plate"})
    report["views"][0]["dimensions"] = 0

    verdict = check(report)

    assert verdict["passed"] is True
    assert [f["rule"] for f in verdict["findings"]] == [
        "view_not_dimensioned",
        "title_block_field_empty",
        "title_block_field_empty",
        "bom_missing",
    ]
    assert verdict["warnings"] == 4


def test_dangling_annotations_fail() -> None:
    verdict = check(_report(dangling=2))

    assert verdict["passed"] is False
    assert "2 annotation(s) lost their reference" in verdict["findings"][0]["message"]


def test_an_assembly_with_a_bom_and_no_sheet_size() -> None:
    verdict = check(_report(model_type="assembly", bom=True, sheet_mm=None))

    assert verdict["findings"] == []


def _complete(**changes: object) -> dict:
    report = _report(
        dimension_rows=[],
        annotations=[],
        texts=[],
        bom_rows=[],
        component_part_numbers={},
        sheet="Sheet1",
    )
    report.update(changes)
    return report


def test_a_clean_drawing_has_none_of_the_new_findings() -> None:
    verdict = check(_complete())

    assert verdict["findings"] == []
    assert verdict["incomplete"] == []


def test_the_same_dimension_twice_is_flagged_and_equal_values_are_not() -> None:
    same = check(
        _complete(
            dimension_rows=[
                {"name": "D1@Sketch1", "value": 27.0, "view": "Front"},
                {"name": "D1@Sketch1", "value": 27.0, "view": "Top"},
            ]
        )
    )
    other = check(
        _complete(
            dimension_rows=[
                {"name": "D1@Sketch1", "value": 27.0, "view": "Front"},
                {"name": "D2@Sketch2", "value": 27.0, "view": "Front"},
            ]
        )
    )
    reference = check(
        _complete(
            dimension_rows=[
                {
                    "name": "D1@Sketch1",
                    "value": 27.0,
                    "view": "Front",
                    "reference": True,
                },
                {"name": "D1@Sketch1", "value": 27.0, "view": "Top", "reference": True},
            ]
        )
    )

    assert same["findings"][0]["rule"] == "duplicate_dimension"
    assert other["findings"] == []
    assert reference["findings"] == []


def test_overlapping_boxes_are_reported_with_positions() -> None:
    verdict = check(
        _complete(
            annotations=[
                {"kind": "note", "view": "Sheet1", "box_mm": [10, 10, 40, 20]},
                {"kind": "bom", "view": "Sheet1", "box_mm": [30, 15, 80, 40]},
            ]
        )
    )

    assert verdict["findings"][0]["rule"] == "overlapping_annotations"
    assert verdict["findings"][0]["positions_mm"]


def test_repeated_title_text_ignores_case_and_space() -> None:
    verdict = check(
        _complete(
            texts=[
                {"where": "note", "text": "Steel  Plate"},
                {"where": "note", "text": "steel plate"},
            ]
        )
    )

    assert verdict["findings"][0]["rule"] == "title_block_duplicate_text"


def test_a_bom_file_name_does_not_match_partno() -> None:
    verdict = check(
        _complete(
            bom_rows=[
                {"item": "1", "component": "Housing-1", "part_number": "Housing.SLDPRT"}
            ],
            component_part_numbers={"Housing-1": "GB-100"},
        )
    )

    finding = verdict["findings"][0]
    assert finding["rule"] == "bom_part_number_mismatch"
    assert finding["expected"] == "GB-100"
    assert finding["actual"] == "Housing.SLDPRT"


def test_strict_mode_makes_the_new_rules_errors_and_a_rule_can_be_skipped() -> None:
    report = _complete(
        texts=[{"text": "A"}, {"text": "A"}],
    )

    strict = check(report, strict=True)
    skipped = check(report, skip_rules=["title_block_duplicate_text"])

    assert strict["passed"] is False
    assert skipped["findings"] == []


def test_reference_and_unnamed_dimensions_are_not_duplicates() -> None:
    verdict = check(
        _complete(
            dimension_rows=[
                {"name": "D1@Sketch1", "value": 27.0, "view": "Front"},
                {
                    "name": "D1@Sketch1",
                    "value": 27.0,
                    "view": "Top",
                    "reference": True,
                },
                {"name": "", "value": 12.0, "view": "Front"},
                {"value": 12.0, "view": "Top"},
            ]
        )
    )

    assert verdict["findings"] == []


def test_boxes_too_short_to_compare_are_left_out() -> None:
    verdict = check(
        _complete(
            annotations=[
                {"kind": "note", "view": "Sheet1", "box_mm": [10, 10, 40]},
                {"kind": "note", "view": "Sheet1", "box_mm": [10, 10, 40, 20]},
                {"kind": "bom", "view": "Sheet1"},
            ]
        )
    )

    assert verdict["findings"] == []


def test_a_bom_row_matching_no_component_uses_the_only_part_number() -> None:
    one = check(
        _complete(
            bom_rows=[
                {"item": "1", "component": "Plate.SLDPRT", "part_number": "Plate"}
            ],
            component_part_numbers={"Bracket": "GB-004"},
        )
    )
    several = check(
        _complete(
            bom_rows=[
                {"item": "1", "component": "Plate.SLDPRT", "part_number": "Plate"}
            ],
            component_part_numbers={"Bracket": "GB-004", "Cover": "GB-005"},
        )
    )
    same = check(
        _complete(
            bom_rows=[{"item": "1", "component": "Housing-1", "part_number": "GB-001"}],
            component_part_numbers={"Housing-1": "GB-001"},
        )
    )

    assert [f["rule"] for f in one["findings"]] == ["bom_part_number_mismatch"]
    assert one["findings"][0]["expected"] == "GB-004"
    assert several["findings"] == []
    assert same["findings"] == []


def test_a_bom_without_component_part_numbers_is_incomplete() -> None:
    report = _complete(bom_rows=[{"item": "1", "component": "A", "part_number": "A"}])
    del report["component_part_numbers"]

    verdict = check(report)
    skipped = check(report, skip_rules=["bom_part_number_mismatch"])

    assert verdict["incomplete"] == ["bom_part_number_mismatch"]
    assert skipped["incomplete"] == []


def test_blank_text_is_not_a_repeat() -> None:
    verdict = check(
        _complete(
            texts=[
                {"where": "note", "text": "   "},
                {"where": "note", "text": ""},
                {"where": "note", "text": "Only once"},
            ]
        )
    )

    assert verdict["findings"] == []
