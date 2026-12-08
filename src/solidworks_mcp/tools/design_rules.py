"""The rules ``check_design_rules`` applies, as plain functions on measurements.

The measurements come from the adapter's ``measure_design``: ``walls``,
``holes``, ``inside_radii`` and ``drafts``, each entry with a value, its face
and edge ids and a point. Each rule set gives a starting limit per rule:
absolute, a multiple of a hole's diameter (D), or a multiple of the part's
thinnest wall (T). A call can replace any limit with an absolute one.
Spec: tools/design-rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..adapters.design_geometry import along

RULE_SET_NAMES = ("machined", "sheet_metal", "moulded")
#: The rules, in the order they're reported.
RULE_NAMES = ("min_wall", "hole_edge", "inside_radius", "draft")
#: Where each rule's measurements and value are.
_SOURCES = {
    "min_wall": ("walls", "thickness_mm"),
    "hole_edge": ("holes", "edge_distance_mm"),
    "inside_radius": ("inside_radii", "radius_mm"),
    "draft": ("drafts", "draft_deg"),
}
#: The ``limits`` field that overrides each rule.
OVERRIDES = {
    "min_wall": "min_wall_mm",
    "hole_edge": "hole_edge_mm",
    "inside_radius": "inside_radius_mm",
    "draft": "draft_deg",
}
#: The most findings a reply lists.
MAX_FINDINGS = 50


@dataclass(frozen=True)
class Limit:
    """One rule's starting limit in a rule set.

    Attributes:
        value: The number, or the factor for a relative limit.
        basis: ``""`` for absolute, ``"D"`` (the hole's diameter) or ``"T"``
            (the thinnest wall).
        skipped: Why the set doesn't apply the rule; None when it does.
    """

    value: float = 0.0
    basis: str = ""
    skipped: str | None = None

    def text(self) -> str:
        """The limit as written, e.g. ``0.5 x D``."""
        return f"{self.value:g} x {self.basis}"


RULE_SETS: dict[str, dict[str, Limit]] = {
    "machined": {
        "min_wall": Limit(1.0),
        "hole_edge": Limit(0.5, "D"),
        "inside_radius": Limit(0.5),
        "draft": Limit(skipped="machined parts need no draft"),
    },
    "sheet_metal": {
        "min_wall": Limit(skipped="the sheet's thickness is the wall"),
        "hole_edge": Limit(2.0, "T"),
        "inside_radius": Limit(1.0, "T"),
        "draft": Limit(skipped="sheet metal is bent, not pulled from a mould"),
    },
    "moulded": {
        "min_wall": Limit(0.8),
        "hole_edge": Limit(1.0, "D"),
        "inside_radius": Limit(0.5, "T"),
        "draft": Limit(1.0),
    },
}


def thinnest_wall(measured: dict[str, Any]) -> float | None:
    """T: the thinnest wall measured, mm."""
    walls = [w["thickness_mm"] for w in measured.get("walls", [])]
    return min(walls) if walls else None


def _items(
    rule: str, rule_set: str, measured: dict[str, Any], overridden: bool
) -> list[dict[str, Any]]:
    """The measurements a rule judges.

    A cutter's flat end leaves a floor's edges sharp, so a machined part's
    inside corners are judged only where they run along the cutter's axis.
    """
    source, _ = _SOURCES[rule]
    items = list(measured.get(source, []))
    if rule == "inside_radius" and rule_set == "machined" and not overridden:
        direction = measured.get("direction") or [0.0, 1.0, 0.0]
        items = [
            item
            for item in items
            if (way := item.get("direction") or item.get("axis")) is not None
            and along(way, direction)
        ]
    return items


def _message(rule: str, item: dict[str, Any], value: float, limit: float) -> str:
    """A finding in words."""
    if rule == "min_wall":
        return f"A wall is {value:g} mm thick, under the {limit:g} mm minimum."
    if rule == "hole_edge":
        return (
            f"A {item['diameter_mm']:g} mm hole has {value:g} mm of material to "
            f"the nearest edge, under {limit:g} mm."
        )
    if rule == "inside_radius":
        if value == 0:
            return f"A sharp inside corner; round it to at least {limit:g} mm."
        return f"An inside radius of {value:g} mm, under {limit:g} mm."
    return f"A side wall has {value:g} degrees of draft, under {limit:g}."


def judge_rule(
    rule: str,
    rule_set: str,
    measured: dict[str, Any],
    override: float | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """One rule's summary and its findings.

    Args:
        rule: One of :data:`RULE_NAMES`.
        rule_set: One of :data:`RULE_SET_NAMES`.
        measured: ``measure_design``'s reply.
        override: An absolute limit replacing the set's, or None.

    Returns:
        tuple[dict[str, Any], list[dict[str, Any]]]: The summary (``limit``,
        ``measured``, ``checked``, ``passed``, or ``skipped``) and findings.
    """
    start = RULE_SETS[rule_set][rule]
    if override is None and start.skipped:
        return {"rule": rule, "skipped": start.skipped}, []
    thin = thinnest_wall(measured)
    if override is None and start.basis == "T" and thin is None:
        return {"rule": rule, "skipped": "no wall was measured, so T is unknown"}, []
    items = _items(rule, rule_set, measured, override is not None)
    _, key = _SOURCES[rule]
    findings = []
    values = []
    for item in items:
        value = abs(float(item[key]))
        values.append(value)
        if override is not None:
            limit = override
        elif start.basis == "D":
            limit = start.value * float(item["diameter_mm"])
        elif start.basis == "T":
            limit = start.value * float(thin or 0.0)
        else:
            limit = start.value
        limit = round(limit, 4)
        if value < limit:
            findings.append(
                {
                    "rule": rule,
                    "value": value,
                    "limit": limit,
                    "faces": item.get("faces", []),
                    "edges": item.get("edges", []),
                    "point_mm": item.get("point_mm"),
                    "message": _message(rule, item, value, limit),
                }
            )
    summary: dict[str, Any] = {
        "rule": rule,
        "limit": override if override is not None else _limit(start, thin),
        "measured": min(values) if values else None,
        "checked": len(items),
        "passed": not findings,
    }
    return summary, findings


def _limit(start: Limit, thin: float | None) -> float | str:
    """A rule's limit as reported: the number, or the formula for D."""
    if start.basis == "D":
        return start.text()
    if start.basis == "T":
        return round(start.value * float(thin or 0.0), 4)
    return start.value


def check(
    measured: dict[str, Any], rule_set: str, limits: dict[str, float | None]
) -> dict[str, Any]:
    """Judge a part's measurements against a rule set.

    Args:
        measured: ``measure_design``'s reply.
        rule_set: One of :data:`RULE_SET_NAMES`.
        limits: Overrides by :data:`OVERRIDES` field; None keeps the set's.

    Returns:
        dict[str, Any]: ``passed``, ``rules``, ``findings`` (worst first,
        capped) and ``findings_total``.
    """
    rules, findings = [], []
    for rule in RULE_NAMES:
        summary, found = judge_rule(
            rule, rule_set, measured, limits.get(OVERRIDES[rule])
        )
        rules.append(summary)
        findings += found
    findings.sort(key=lambda f: f["value"] / f["limit"])
    return {
        "passed": all(r.get("passed", True) for r in rules),
        "rules": rules,
        "findings": findings[:MAX_FINDINGS],
        "findings_total": len(findings),
    }
