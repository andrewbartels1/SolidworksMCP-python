"""The design rules on plain measurements (queue item 65). Spec: tools/design-rules."""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.adapters.mock_design_measure import _measured
from solidworks_mcp.tools import design_rules as dr

UP = [0.0, 1.0, 0.0]
NO_LIMITS: dict[str, float | None] = {}


def _rules(report: dict[str, Any]) -> dict[str, Any]:
    return {r["rule"]: r for r in report["rules"]}


def test_a_machined_plate() -> None:
    report = dr.check(_measured(UP), "machined", NO_LIMITS)

    rules = _rules(report)
    assert report["passed"] is False
    assert rules["min_wall"] == {
        "rule": "min_wall",
        "limit": 1.0,
        "measured": 0.6,
        "checked": 2,
        "passed": False,
    }
    assert rules["hole_edge"]["limit"] == "0.5 x D"
    assert rules["hole_edge"]["passed"] is False
    # Both inside corners run along the cutter: both judged.
    assert rules["inside_radius"]["checked"] == 2
    assert rules["draft"] == {
        "rule": "draft",
        "skipped": "machined parts need no draft",
    }
    # Worst first, by value over limit: 0, 1.5/3, 0.6/1, 0.4/0.5.
    assert [(f["rule"], f["value"]) for f in report["findings"]] == [
        ("inside_radius", 0.0),
        ("hole_edge", 1.5),
        ("min_wall", 0.6),
        ("inside_radius", 0.4),
    ]
    assert report["findings"][0]["edges"] == ["E12"]
    assert report["findings"][1]["limit"] == 3.0
    assert report["findings"][1]["message"] == (
        "A 6 mm hole has 1.5 mm of material to the nearest edge, under 3 mm."
    )
    assert report["findings_total"] == 4


def test_a_machined_part_judges_only_corners_along_the_cutter() -> None:
    measured = _measured(UP)
    measured["inside_radii"][0]["direction"] = [1.0, 0.0, 0.0]
    del measured["inside_radii"][1]["axis"]

    rules = _rules(dr.check(measured, "machined", NO_LIMITS))

    assert rules["inside_radius"]["checked"] == 0
    assert rules["inside_radius"]["measured"] is None
    assert rules["inside_radius"]["passed"] is True


def test_sheet_metal_measures_against_the_thickness() -> None:
    measured = _measured(UP)

    report = dr.check(measured, "sheet_metal", NO_LIMITS)

    rules = _rules(report)
    assert rules["min_wall"]["skipped"] == "the sheet's thickness is the wall"
    assert rules["hole_edge"]["limit"] == 1.2  # 2 x T, T = 0.6
    assert rules["hole_edge"]["passed"] is True  # 1.5 mm >= 1.2 mm
    assert rules["inside_radius"]["limit"] == 0.6
    assert rules["draft"]["skipped"].startswith("sheet metal is bent")


def test_a_moulded_part_judges_draft() -> None:
    report = dr.check(_measured(UP), "moulded", NO_LIMITS)

    rules = _rules(report)
    assert rules["draft"]["limit"] == 1.0
    assert rules["draft"]["measured"] == 0.0
    drafts = [f for f in report["findings"] if f["rule"] == "draft"]
    assert [(f["faces"], f["value"]) for f in drafts] == [(["F2"], 0.0)]
    assert drafts[0]["message"] == "A side wall has 0 degrees of draft, under 1."
    assert rules["inside_radius"]["limit"] == 0.3  # 0.5 x T


def test_an_override_replaces_the_limit_and_turns_a_skipped_rule_on() -> None:
    limits: dict[str, float | None] = {"min_wall_mm": 0.5, "draft_deg": 0.5}

    rules = _rules(dr.check(_measured(UP), "machined", limits))

    assert rules["min_wall"]["limit"] == 0.5
    assert rules["min_wall"]["passed"] is True
    assert rules["draft"]["limit"] == 0.5
    assert rules["draft"]["passed"] is False


def test_an_overridden_inside_radius_judges_every_corner() -> None:
    measured = _measured(UP)
    measured["inside_radii"][0]["direction"] = [1.0, 0.0, 0.0]

    rules = _rules(dr.check(measured, "machined", {"inside_radius_mm": 0.2}))

    assert rules["inside_radius"]["checked"] == 2


def test_without_walls_a_thickness_rule_is_skipped() -> None:
    measured = _measured(UP)
    measured["walls"] = []

    rules = _rules(dr.check(measured, "sheet_metal", NO_LIMITS))

    assert rules["hole_edge"]["skipped"] == "no wall was measured, so T is unknown"
    assert dr.thinnest_wall(measured) is None


def test_a_clean_part_passes_and_findings_are_capped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clean = {"direction": UP, "walls": [{"thickness_mm": 5.0}]}
    assert dr.check(clean, "moulded", NO_LIMITS)["passed"] is True

    monkeypatch.setattr(dr, "MAX_FINDINGS", 1)
    report = dr.check(_measured(UP), "machined", NO_LIMITS)
    assert len(report["findings"]) == 1
    assert report["findings_total"] == 4


@pytest.mark.parametrize(
    ("rule", "item", "value", "text"),
    [
        ("min_wall", {}, 0.6, "A wall is 0.6 mm thick, under the 1 mm minimum."),
        ("inside_radius", {}, 0.0, "A sharp inside corner; round it to at least 1 mm."),
        ("inside_radius", {}, 0.4, "An inside radius of 0.4 mm, under 1 mm."),
    ],
)
def test_messages(rule: str, item: dict[str, Any], value: float, text: str) -> None:
    assert dr._message(rule, item, value, 1.0) == text
