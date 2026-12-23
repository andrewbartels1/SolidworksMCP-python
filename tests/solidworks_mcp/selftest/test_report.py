"""The area lines, the Markdown summary and the issue link."""

from __future__ import annotations

from urllib.parse import unquote

import pytest

from solidworks_mcp.selftest import report
from solidworks_mcp.selftest.results import AreaResult, Check, Outcome

_ENV = {
    "solidworks": {
        "revision": "34.4.0",
        "language": "english",
        "year": 2026,
        "templates": {
            "part": {"file_name": "Part.prtdot", "exists": True},
            "drawing": {"file_name": "Drawing.drwdot", "exists": False},
        },
    },
    "tools": {"toolsets": "core", "mode": "search", "listed": 4},
    "os": "Windows-11",
    "python": "3.13.13",
    "pywin32": "311",
    "solidworks_mcp": "1.5.0",
}

_PART = AreaResult(
    "part",
    Outcome.PASS,
    [
        Check("block: volume_mm3", 8000.0, 8000.004, 1e-4, "mm³", True),
        Check(
            "block: bounding_box_mm",
            [40.0, 10.0, 20.0],
            [40.0, 10.0, 20.0],
            0.01,
            "mm",
            True,
        ),
        Check("pin: solid", 0.5, None, None, "", None),
        Check("flag", True, False, None, "", False),
    ],
    ["create_part", "create_sketch", "create_part"],
)
_SKIPPED = AreaResult("assembly", Outcome.SKIP, note="needs the saved pin")


def test_area_lines() -> None:
    assert report.area_line(_PART) == "PASS  part       2/4 checks"
    assert report.area_line(_SKIPPED) == "SKIP  assembly   needs the saved pin"


def test_summary_shows_environment_checks_and_tools() -> None:
    summary = report.summary_markdown(_ENV, [_PART, _SKIPPED])

    assert summary.startswith("### Selftest: 1 of 2 areas passed")
    assert "| Tools listed | 4 (toolsets core, search mode) |" in summary
    assert "| SolidWorks | 34.4.0 (year 2026), english |" in summary
    assert (
        "| Templates | part: Part.prtdot; assembly: not set (missing); "
        "drawing: Drawing.drwdot (missing) |"
    ) in summary
    assert "| block: volume_mm3 | 8,000.00 mm3 | 8,000.00 | 0.01 % | pass |" in summary
    assert (
        "| [40.00, 10.00, 20.00] mm | [40.00, 10.00, 20.00] | 0.01 mm | pass |"
        in summary
    )
    assert "| pin: solid | 0.5 | not measured | exact | FAIL |" in summary
    assert "| flag | yes | no | - | FAIL |" in summary
    assert "Tools: `create_part` x2, `create_sketch`" in summary
    assert "#### assembly: SKIP\n\nneeds the saved pin" in summary


def test_the_link_fills_the_form_until_it_is_too_long() -> None:
    link = report.issue_link("### Selftest")
    assert link == report.ISSUE_FORM_URL + "&summary=%23%23%23%20Selftest"
    assert report.issue_link("x" * report.MAX_LINK_LENGTH) is None


def test_the_com_calls_that_differ_are_named_only_when_some_did() -> None:
    differ = {**_ENV, "com_fallbacks": ["IEquationMgr.GetCount", "Status"]}

    assert (
        "| COM calls this release answers another way | "
        "`IEquationMgr.GetCount`, `Status` |"
    ) in report.summary_markdown(differ, [_PART])
    assert "answers another way" not in report.summary_markdown(_ENV, [_PART])


def test_render_prints_lines_problems_and_summary_but_no_link() -> None:
    text = report.render(_ENV, [_PART], ["could not close Part2: busy"])

    assert text.startswith("PASS  part")
    assert "Cleanup:\n  could not close Part2: busy" in text
    assert text.rstrip().endswith(report.summary_markdown(_ENV, [_PART]).rstrip())
    assert "issues/new" not in text


def test_the_form_link_fills_the_summary_until_it_is_too_long(monkeypatch) -> None:
    summary = report.summary_markdown(_ENV, [_PART])
    link = report.form_link_text(summary).splitlines()[-1]
    assert unquote(link.split("&summary=")[1]) == summary

    monkeypatch.setattr(report, "MAX_LINK_LENGTH", 10)
    assert report.form_link_text(summary).endswith(
        "paste the summary above:\n" + report.ISSUE_FORM_URL
    )


@pytest.mark.parametrize(
    ("answer", "ok"),
    [
        ("I'm submitting an issue with my setup", True),
        ("  i'm SUBMITTING an issue with my setup.  ", True),
        ("I\u2019m submitting an issue with my setup", True),
        ("", False),
        ("y", False),
        ("I'm submitting an issue", False),
    ],
)
def test_only_the_confirmation_sentence_counts(answer, ok) -> None:
    assert report.confirmed(answer) is ok


def _with_revision(revision: str | None) -> dict:
    return {**_ENV, "solidworks": {**_ENV["solidworks"], "revision": revision}}


def test_the_tools_not_checked_on_this_release_are_named() -> None:
    record = {"create_part": ["2026 SP4.0"], "create_sketch": ["2025 SP2.0"]}

    on_2026 = report.summary_markdown(_ENV, [_PART], record)
    on_2025 = report.summary_markdown(_with_revision("33.2.0"), [_PART], record)
    on_2024 = report.summary_markdown(_with_revision("32.0.0"), [_PART], record)

    assert "| Not yet checked live on 2026 SP4.0 | `create_sketch` |" in on_2026
    assert "| Not yet checked live on 2025 SP2.0 | `create_part` |" in on_2025
    assert (
        "| Not yet checked live on 2024 SP0.0 | `create_part`, `create_sketch` |"
        in on_2024
    )


def test_every_tool_checked_or_the_release_unknown() -> None:
    record = {"create_part": ["2026 SP4.0"], "create_sketch": ["2026 SP4.0"]}

    checked = report.summary_markdown(_ENV, [_PART], record)
    unknown = report.summary_markdown(_with_revision(None), [_PART], record)

    assert "| Checked live on 2026 SP4.0 | every tool called |" in checked
    assert "| Checked live on this release | release unknown |" in unknown


def test_the_committed_record_is_read_by_default() -> None:
    summary = report.summary_markdown(_ENV, [_PART])

    assert "| Checked live on 2026 SP4.0 | every tool called |" in summary
