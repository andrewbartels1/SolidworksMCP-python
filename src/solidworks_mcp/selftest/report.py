"""The selftest's report: a line per area, a Markdown summary, and the issue link
printed only after the user confirms they mean to file a public issue."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from ..tools import live_checks
from .results import AreaResult, Check, Outcome

#: The compatibility issue form; ``summary`` is the field the link fills.
ISSUE_FORM_URL = (
    "https://github.com/andrewbartels1/SolidworksMCP-python/issues/new"
    "?template=compatibility.yml"
)
#: Longest link printed; GitHub refuses much longer ones.
MAX_LINK_LENGTH = 8000


def _value(value: Any) -> str:
    """A check value as the report shows it."""
    if value is None:
        return "not measured"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:,.2f}" if abs(value) >= 1 else f"{value:g}"
    if isinstance(value, list):
        return "[" + ", ".join(_value(v) for v in value) + "]"
    return str(value)


def _unit(unit: str) -> str:
    """A unit in plain ASCII, so a Windows console prints it."""
    return unit.replace("³", "3")


def _expected(check: Check) -> str:
    """A check's expected value with its unit, if it has one."""
    return f"{_value(check.expected)} {_unit(check.unit)}".rstrip()


def _tolerance(check: Check) -> str:
    """A check's tolerance: relative for a volume, absolute otherwise.

    A count is "exact"; a yes/no or a condition such as "> 0" has none.
    """
    if check.tolerance is None:
        return "-" if isinstance(check.expected, (bool, str)) else "exact"
    if "³" in check.unit:
        return f"{check.tolerance * 100:g} %"
    return f"{_value(check.tolerance)} {_unit(check.unit)}"


def area_line(result: AreaResult) -> str:
    """One line for an area: outcome, name, checks passed, and why if not PASS.

    Args:
        result: The area's result.

    Returns:
        str: e.g. ``PASS  part       8/8 checks``.
    """
    line = f"{result.outcome.value}  {result.name:<9}"
    if result.outcome is not Outcome.SKIP:
        line += f"  {result.passed_count}/{len(result.checks)} checks"
    if result.note:
        line += f"  {result.note}"
    return line


def _tools(calls: list[str]) -> str:
    """The tools an area called, in first-call order, with repeat counts."""
    counts = Counter(calls)
    return ", ".join(
        f"`{name}`" + (f" x{counts[name]}" if counts[name] > 1 else "")
        for name in dict.fromkeys(calls)
    )


def _templates(templates: dict[str, Any]) -> str:
    """The default templates by file name, marking any that are missing."""
    shown = []
    for kind in ("part", "assembly", "drawing"):
        entry = templates.get(kind) or {}
        name = entry.get("file_name") or "not set"
        missing = "" if entry.get("exists") else " (missing)"
        shown.append(f"{kind}: {name}{missing}")
    return "; ".join(shown)


def _listed(tools: dict[str, Any]) -> str:
    """How many tools the user's settings list, and the settings."""
    return (
        f"{_value(tools.get('listed'))} (toolsets {_value(tools.get('toolsets'))}, "
        f"{_value(tools.get('mode'))} mode)"
    )


def _checked_row(
    revision: str | None, calls: list[str], record: Mapping[str, list[str]]
) -> str:
    """The tools called that weren't checked live on this release, as a row."""
    label = live_checks.release(revision)
    if label is None:
        return "| Checked live on this release | release unknown |"
    unchecked = live_checks.missing(calls, label, record)
    if not unchecked:
        return f"| Checked live on {label} | every tool called |"
    return f"| Not yet checked live on {label} | {_tools(unchecked)} |"


def summary_markdown(
    environment: dict[str, Any],
    results: list[AreaResult],
    record: Mapping[str, list[str]] | None = None,
) -> str:
    """The summary to paste into a compatibility issue.

    Args:
        environment: From ``read_environment``.
        results: The areas' results.
        record: The releases each tool was checked live on; the package's
            ``live_checks.json`` by default.

    Returns:
        str: Markdown: the environment, then each area's checks and tools.
    """
    sw = environment.get("solidworks") or {}
    passed = sum(1 for r in results if r.outcome is Outcome.PASS)
    lines = [
        f"### Selftest: {passed} of {len(results)} areas passed",
        "",
        "| | |",
        "| --- | --- |",
        f"| SolidWorks | {_value(sw.get('revision'))} "
        f"(year {_value(sw.get('year'))}), {_value(sw.get('language'))} |",
        f"| Templates | {_templates(sw.get('templates') or {})} |",
        f"| Tools listed | {_listed(environment.get('tools') or {})} |",
        f"| OS | {_value(environment.get('os'))} |",
        f"| Python | {_value(environment.get('python'))}, "
        f"pywin32 {_value(environment.get('pywin32'))} |",
        f"| solidworks-mcp-python | {_value(environment.get('solidworks_mcp'))} |",
    ]
    # Since 2.2.0 (#265): name what this release answers another way.
    fallbacks = environment.get("com_fallbacks") or []
    if fallbacks:
        lines.append(
            "| COM calls this release answers another way | "
            + ", ".join(f"`{name}`" for name in fallbacks)
            + " |"
        )
    # Since #312: which tools this release is new territory for.
    lines.append(
        _checked_row(
            sw.get("revision"),
            [name for result in results for name in result.calls],
            live_checks.load() if record is None else record,
        )
    )
    for result in results:
        lines += ["", f"#### {result.name}: {result.outcome.value}"]
        if result.note:
            lines += ["", result.note]
        if result.checks:
            lines += [
                "",
                "| Check | Expected | Measured | Tolerance | Result |",
                "| --- | --- | --- | --- | --- |",
            ]
            lines += [
                f"| {c.name} | {_expected(c)} | "
                f"{_value(c.measured)} | {_tolerance(c)} | "
                f"{'pass' if c.passed else 'FAIL'} |"
                for c in result.checks
            ]
        if result.calls:
            lines += ["", f"Tools: {_tools(result.calls)}"]
    return "\n".join(lines) + "\n"


def issue_link(summary: str) -> str | None:
    """The issue-form link with ``summary`` filled in, if it's short enough.

    Args:
        summary: The Markdown summary.

    Returns:
        str | None: The link, or ``None`` when it would be too long.
    """
    link = f"{ISSUE_FORM_URL}&summary={quote(summary)}"
    return link if len(link) <= MAX_LINK_LENGTH else None


def render(
    environment: dict[str, Any], results: list[AreaResult], problems: list[str]
) -> str:
    """Everything the command prints after the run.

    Args:
        environment: From ``read_environment``.
        results: The areas' results.
        problems: Cleanup problems, printed but kept out of the summary.

    Returns:
        str: The area lines, any cleanup problems and the summary. The report
        form's link is not here: :func:`form_link_text` gives it, and the
        command prints it only after the user confirms (``cli.offer_issue``).
    """
    summary = summary_markdown(environment, results)
    parts = ["\n".join(area_line(r) for r in results)]
    if problems:
        parts.append("Cleanup:\n" + "\n".join(f"  {p}" for p in problems))
    parts.append("Summary:\n\n" + summary)
    return "\n\n".join(parts) + "\n"


#: What a user types to get the report form's link: filing is deliberate.
CONFIRM_PHRASE = "I'm submitting an issue with my setup"

#: Said before asking: filing is optional, public, and not needed to use the server.
FILING_NOTICE = (
    "You don't need to file anything: the server works without a report. "
    "A compatibility report is a PUBLIC GitHub issue that anyone can read. "
    "Send one only if you want to share this result with the project."
)


def confirmed(answer: str) -> bool:
    """Whether ``answer`` is :data:`CONFIRM_PHRASE`.

    Case, surrounding space, a closing full stop and a curly apostrophe are
    forgiven; any other wording is not.

    Args:
        answer: What the user typed.

    Returns:
        bool: True only for the confirmation sentence.
    """
    typed = answer.strip().rstrip(".").replace("\u2019", "'").casefold()
    return typed == CONFIRM_PHRASE.casefold()


def form_link_text(summary: str) -> str:
    """The report form's link, with the summary filled in when it fits.

    Args:
        summary: The Markdown summary.

    Returns:
        str: A line saying what to do, then the link.
    """
    link = issue_link(summary)
    if link:
        return f"Open the report form with this summary filled in:\n{link}"
    return "Open the report form and paste the summary above:\n" + ISSUE_FORM_URL
