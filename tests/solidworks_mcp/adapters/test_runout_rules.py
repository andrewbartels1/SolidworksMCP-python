"""The rules for a modelled thread runout. Spec: tools/threads."""

from __future__ import annotations

import math
from typing import Any

import pytest

from solidworks_mcp.adapters import runout_rules as rules
from solidworks_mcp.adapters.base import ThreadParameters
from solidworks_mcp.exceptions import InputRefused


def test_the_table_is_din_76_1_for_m6_and_m10() -> None:
    m6 = rules.undercut(1.0, 6.0, "undercut_a")
    m10 = rules.undercut(1.5, 10.0, "undercut_b")

    assert (m6.diameter_mm, m6.width_mm, m6.g1_mm, m6.radius_mm) == (4.4, 3.5, 2.1, 0.5)
    assert (m10.diameter_mm, m10.width_mm, m10.g1_mm) == (7.7, 3.8, 1.8)


def test_the_bottom_is_the_width_less_the_30_degree_flank() -> None:
    cut = rules.undercut(1.0, 6.0, "undercut_a")

    assert cut.bottom_mm == pytest.approx(3.5 - 0.8 * math.sqrt(3), abs=1e-4)


def test_the_bottom_is_never_shorter_than_g1() -> None:
    cut = rules.undercut(0.2, 1.0, "undercut_b")

    assert cut.bottom_mm == cut.g1_mm


def test_a_pitch_the_table_lacks_is_refused() -> None:
    with pytest.raises(InputRefused, match="no undercut for a 1.27 mm pitch"):
        rules.undercut(1.27, 6.35, "undercut_a")


@pytest.mark.parametrize(("pitch", "length"), [(1.0, 2.5), (1.27, 3.17)])
def test_the_fade_runs_over_x1_or_2_5p(pitch: float, length: float) -> None:
    arc = rules.fade_arc(pitch)

    assert arc["length_mm"] == length
    rise, radius = arc["rise_mm"], arc["radius_mm"]
    assert radius - math.sqrt(radius**2 - length**2) == pytest.approx(rise, abs=1e-3)


def test_the_profile_closes_from_the_shoulder_to_past_the_flank() -> None:
    cut = rules.undercut(1.0, 6.0, "undercut_a")

    points, centre = rules.undercut_profile(cut, 6.0)

    assert points[0] == (3.0, 0.0)
    assert points[2] == (2.2, 0.5) and centre == (2.7, 0.5)
    assert points[4] == (3.0, 3.5)
    assert points[5][0] == 3.0 + rules.OVERSHOOT_MM


def _params(**change: Any) -> ThreadParameters:
    values: dict[str, Any] = {"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 12}
    values.update(change)
    return ThreadParameters(**values)


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"runout": "taper"}, "runout must be one of"),
        ({"runout": "undercut_a", "kind": "internal"}, "external metric"),
        ({"runout": "undercut_b", "standard": "inch"}, "external metric"),
        ({"lead_in": True, "kind": "internal"}, "a countersink"),
    ],
)
def test_runouts_that_cannot_be_built(change: dict[str, Any], words: str) -> None:
    with pytest.raises(InputRefused, match=words):
        rules.check_runout(_params(**change))


@pytest.mark.parametrize("runout", ["none", "fade", "undercut_a"])
def test_runouts_that_can(runout: str) -> None:
    rules.check_runout(_params(runout=runout))


def test_an_undercut_as_wide_as_the_thread_is_refused() -> None:
    cut = rules.undercut(1.0, 6.0, "undercut_a")

    rules.check_width(cut, 3.6)
    with pytest.raises(InputRefused, match="3.5 mm wide"):
        rules.check_width(cut, 3.5)


def test_the_reply_names_the_form_and_its_basis() -> None:
    reply = rules.undercut_reply(rules.undercut(1.0, 6.0, "undercut_b"))

    assert reply["style"] == "undercut_b" and reply["basis"] == rules.BASIS
    assert reply["flank_deg"] == 30.0


@pytest.mark.parametrize(
    ("pitch", "diameter", "end", "length"),
    [(1.0, 6.0, 4.7, 0.65), (1.27, 6.35, 4.7, 0.825), (1.25, 8.0, 6.4, 0.8)],
)
def test_the_lead_in_ends_just_under_the_minor_diameter(
    pitch: float, diameter: float, end: float, length: float
) -> None:
    lead = rules.lead_in(pitch, diameter)

    assert (lead.end_diameter_mm, lead.length_mm) == (end, length)
    assert lead.end_diameter_mm <= diameter - rules.MINOR_FACTOR * pitch


def test_the_lead_in_outline_is_45_degrees_through_both_diameters() -> None:
    lead = rules.lead_in(1.0, 6.0)

    (r0, a0), (r1, a1), (r2, a2) = rules.lead_in_profile(lead, 6.0)

    assert r1 == r2 == 3.5 and a0 == a1 == -0.5
    assert (a2 - a0) == pytest.approx(r2 - r0)  # 45 degrees
    # The slope passes through the end diameter at the face (along 0).
    assert r0 + 0.5 == pytest.approx(lead.end_diameter_mm / 2)


def test_the_lead_in_reply_names_its_basis() -> None:
    reply = rules.lead_in_reply(rules.lead_in(1.0, 6.0))

    assert reply == {
        "basis": rules.LEAD_IN_BASIS,
        "angle_deg": 45.0,
        "end_diameter_mm": 4.7,
        "length_mm": 0.65,
    }


@pytest.mark.parametrize(
    ("pitch", "diameter", "length"), [(1.0, 6.0, 1.72), (4.0, 39.0, 8.93)]
)
def test_a_tangent_fade_runs_out_where_the_root_leaves_the_rod(
    pitch: float, diameter: float, length: float
) -> None:
    fade = rules.fade_tangent(pitch, diameter)

    assert fade == {"method": "tangent", "length_mm": length, "path_mm": diameter}
    root = diameter / 2 - rules.BASIC_DEPTH * pitch
    assert math.hypot(root, length) == pytest.approx(diameter / 2, abs=0.01)
