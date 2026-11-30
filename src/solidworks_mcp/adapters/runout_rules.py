"""The rules for a modelled thread runout, shared by the adapter and the mock.

Two runouts end a thread the way a machined part does, instead of the
Thread feature's square end:

- ``fade``: the groove runs out over DIN 76-1's normal runout x1, its end
  face swept along an arc tangent to the helix that leaves the material;
- ``undercut_a`` / ``undercut_b``: DIN 76-1's external thread undercut,
  Form A (normal) or Form B (short), a revolved groove at the thread's end.

The other end, where the thread starts, can take a lead-in: ISO 4753's
chamfered end, 45° to just under the minor diameter, so the part starts in
a nut.

Pure functions:

- :func:`check_runout` refuses a style that can't be built, before anything
  is;
- :func:`fade_arc` gives the fade's length, rise, radius and turn;
- :func:`undercut` gives a Form A or B undercut's dimensions for a pitch;
- :func:`undercut_profile` gives its outline in the axial half-plane;
- :func:`lead_in` and :func:`lead_in_profile` give the lead-in's size and
  outline.

Source: DIN 76-1:2025-10 Table 1 (external threads), as transcribed by
zencnc.com (research note ``openspec/research/modelled-threads.md``). The
table's values are used, not the factors (g2 ≈ 3.5P / 2.5P, r ≈ 0.5P,
x1 ≈ 2.5P), which differ from it by rounding.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..exceptions import InputRefused
from .base import ThreadParameters
from .thread_rules import BASIC_DEPTH

#: The runout styles ``create_thread`` takes.
STYLES = ("none", "fade", "undercut_a", "undercut_b")
#: DIN 76-1 Table 1, external threads:
#: pitch -> (d - dg, g1 min A, g1 min B, g2 max A, g2 max B, r, x1).
DIN_76_1: dict[float, tuple[float, float, float, float, float, float, float]] = {
    0.2: (0.3, 0.45, 0.25, 0.7, 0.5, 0.1, 0.5),
    0.25: (0.4, 0.55, 0.25, 0.9, 0.6, 0.1, 0.6),
    0.3: (0.5, 0.6, 0.3, 1.1, 0.8, 0.2, 0.8),
    0.35: (0.6, 0.7, 0.4, 1.2, 0.9, 0.2, 0.9),
    0.4: (0.7, 0.8, 0.5, 1.4, 1.0, 0.2, 1.0),
    0.45: (0.7, 1.0, 0.5, 1.6, 1.1, 0.2, 1.1),
    0.5: (0.8, 1.1, 0.5, 1.8, 1.3, 0.3, 1.3),
    0.6: (1.0, 1.2, 0.6, 2.1, 1.5, 0.3, 1.5),
    0.7: (1.1, 1.5, 0.8, 2.5, 1.8, 0.4, 1.8),
    0.75: (1.2, 1.6, 0.9, 2.6, 1.9, 0.4, 1.9),
    0.8: (1.3, 1.7, 0.9, 2.8, 2.0, 0.4, 2.0),
    1.0: (1.6, 2.1, 1.1, 3.5, 2.5, 0.5, 2.5),
    1.25: (2.0, 2.7, 1.5, 4.4, 3.1, 0.6, 3.1),
    1.5: (2.3, 3.2, 1.8, 5.3, 3.8, 0.8, 3.8),
    1.75: (2.6, 3.9, 2.1, 6.1, 4.4, 0.9, 4.4),
    2.0: (3.0, 4.5, 2.5, 7.0, 5.0, 1.0, 5.0),
    2.5: (3.6, 5.6, 3.2, 8.8, 6.3, 1.3, 6.3),
    3.0: (4.4, 6.7, 3.7, 10.5, 7.5, 1.5, 7.5),
    3.5: (5.0, 7.7, 4.7, 12.3, 9.0, 1.8, 8.8),
    4.0: (5.7, 9.0, 5.0, 14.0, 10.0, 2.0, 10.0),
    4.5: (6.4, 10.5, 5.5, 15.8, 11.3, 2.3, 11.3),
    5.0: (7.0, 11.5, 6.5, 17.5, 12.5, 2.5, 12.5),
    5.5: (7.7, 12.5, 7.5, 19.3, 13.8, 2.8, 13.8),
    6.0: (8.3, 14.0, 8.0, 21.0, 15.0, 3.0, 15.0),
}
#: Where the dimensions come from.
BASIS = "DIN 76-1:2025-10 Table 1"
#: The undercut's flank on the thread side, to the axis.
FLANK_DEG = 30.0
#: Where an external thread's fade comes from (design.md 17).
TANGENT_BASIS = (
    "the thread's end face swept straight along the helix's tangent, out "
    "past the rod, so the groove runs out of the round rod by itself"
)
#: How far the fade rises, over the basic depth, so the cut leaves the material.
FADE_RISE = 1.1
#: How far the undercut's outline reaches past the major diameter, mm.
OVERSHOOT_MM = 0.5
#: ISO 724: an external thread's minor diameter is d3 = d - 1.22687P.
MINOR_FACTOR = 1.22687
#: The lead-in's chamfer angle, to the axis.
LEAD_IN_DEG = 45.0
#: Where the lead-in comes from.
LEAD_IN_BASIS = (
    "ISO 4753 chamfered end: 45° to just under the minor diameter (d3 = d - "
    "1.22687P, ISO 724, rounded down to 0.1 mm); a reasoned default, as the "
    "standard's table is not free"
)


@dataclass(frozen=True)
class Undercut:
    """A DIN 76-1 external thread undercut.

    Attributes:
        form: ``A`` or ``B``.
        diameter_mm: The groove's diameter dg.
        width_mm: Its width g2 at the major diameter.
        bottom_mm: Its flat bottom, g2 less the flank, at least g1.
        g1_mm: The table's least bottom length g1.
        radius_mm: The radius r at the shoulder.
        depth_mm: (d - dg) / 2.
    """

    form: str
    diameter_mm: float
    width_mm: float
    bottom_mm: float
    g1_mm: float
    radius_mm: float
    depth_mm: float


@dataclass(frozen=True)
class LeadIn:
    """A 45° lead-in chamfer at a thread's start.

    Attributes:
        end_diameter_mm: The diameter at the end face, just under d3.
        length_mm: The chamfer's length along the axis (and its depth).
    """

    end_diameter_mm: float
    length_mm: float


def _row(pitch_mm: float) -> tuple[float, ...] | None:
    """The table's row for a pitch, matched to 0.001 mm."""
    for pitch, row in DIN_76_1.items():
        if abs(pitch - pitch_mm) < 1e-3:
            return row
    return None


def fade_length(pitch_mm: float) -> float:
    """DIN 76-1's normal runout x1 for a pitch; 2.5P where it has no row."""
    row = _row(pitch_mm)
    return row[6] if row else round(2.5 * pitch_mm, 2)


def fade_tangent(pitch_mm: float, diameter_mm: float) -> dict[str, float | str]:
    """An external thread's fade: straight along the helix's tangent.

    The groove's deepest point, at r - h from the axis, leaves the rod of
    radius r after sqrt(r² - (r - h)²); the path runs the rod's diameter,
    well past that.

    Args:
        pitch_mm: The thread's pitch.
        diameter_mm: The start edge's diameter.

    Returns:
        dict: ``method`` (``tangent``), ``length_mm`` (where the groove runs
        out) and ``path_mm``.
    """
    radius = diameter_mm / 2
    depth = BASIC_DEPTH * pitch_mm
    return {
        "method": "tangent",
        "length_mm": round(math.sqrt(radius**2 - (radius - depth) ** 2), 2),
        "path_mm": diameter_mm,
    }


def fade_arc(pitch_mm: float) -> dict[str, float]:
    """The fade's arc: its length (x1), rise, radius and turn.

    The arc is tangent to the helix at the thread's end and rises
    ``FADE_RISE`` times the basic depth over x1, so the cut leaves the
    material: R = (x1² + h²) / 2h, turned asin(x1 / R).

    Args:
        pitch_mm: The thread's pitch.

    Returns:
        dict[str, float]: ``length_mm``, ``rise_mm``, ``radius_mm`` and
        ``turn_deg``.
    """
    length = fade_length(pitch_mm)
    rise = FADE_RISE * BASIC_DEPTH * pitch_mm
    radius = (length**2 + rise**2) / (2 * rise)
    return {
        "length_mm": length,
        "rise_mm": round(rise, 4),
        "radius_mm": round(radius, 4),
        "turn_deg": round(math.degrees(math.asin(length / radius)), 3),
    }


def undercut(pitch_mm: float, diameter_mm: float, style: str) -> Undercut:
    """A Form A or B undercut's dimensions for a pitch and diameter.

    Args:
        pitch_mm: The thread's pitch.
        diameter_mm: Its major (nominal) diameter.
        style: ``undercut_a`` or ``undercut_b``.

    Returns:
        Undercut: The groove's dimensions.

    Raises:
        InputRefused: The table has no row for the pitch.
    """
    row = _row(pitch_mm)
    if row is None:
        pitches = ", ".join(f"{p:g}" for p in DIN_76_1)
        raise InputRefused(
            f"{BASIS} has no undercut for a {pitch_mm:g} mm pitch; it covers "
            f"{pitches} mm. Use runout 'fade' instead."
        )
    offset, g1a, g1b, g2a, g2b, radius, _ = row
    form = "A" if style == "undercut_a" else "B"
    g1, g2 = (g1a, g2a) if form == "A" else (g1b, g2b)
    depth = offset / 2
    flank = depth / math.tan(math.radians(FLANK_DEG))
    return Undercut(
        form=form,
        diameter_mm=round(diameter_mm - offset, 4),
        width_mm=g2,
        bottom_mm=round(max(g2 - flank, g1), 4),
        g1_mm=g1,
        radius_mm=radius,
        depth_mm=depth,
    )


def undercut_profile(
    cut: Undercut, diameter_mm: float
) -> tuple[list[tuple[float, float]], tuple[float, float]]:
    """The undercut's closed outline in the axial half-plane.

    Each point is ``(radius, along)`` in mm: ``along`` is measured from the
    shoulder side (the thread's end) back towards the thread's start. The
    flank runs out past the major diameter by ``OVERSHOOT_MM`` so the cut
    leaves no skin.

    Args:
        cut: The undercut.
        diameter_mm: The thread's major diameter.

    Returns:
        tuple: The six corner points in order (the arc runs from the second
        to the third) and the arc's centre.
    """
    outer = diameter_mm / 2
    bottom = cut.diameter_mm / 2
    r = cut.radius_mm
    slope = math.tan(math.radians(FLANK_DEG))
    flank_start = cut.width_mm - cut.depth_mm / slope
    # The shoulder side stops at the major diameter: past it the outline
    # would lie on a collar's face and split it.
    points = [
        (outer, 0.0),
        (bottom + r, 0.0),
        (bottom, r),
        (bottom, flank_start),
        (outer, cut.width_mm),
        (outer + OVERSHOOT_MM, cut.width_mm + OVERSHOOT_MM / slope),
    ]
    return points, (bottom + r, r)


def lead_in(pitch_mm: float, diameter_mm: float) -> LeadIn:
    """The lead-in for a thread: 45° down to d3 rounded down to 0.1 mm.

    Args:
        pitch_mm: The thread's pitch.
        diameter_mm: Its major diameter.

    Returns:
        LeadIn: The end diameter and the chamfer's length.
    """
    minor = diameter_mm - MINOR_FACTOR * pitch_mm
    end = math.floor(round(minor * 10, 6)) / 10
    return LeadIn(
        end_diameter_mm=round(end, 4), length_mm=round((diameter_mm - end) / 2, 4)
    )


def lead_in_profile(lead: LeadIn, diameter_mm: float) -> list[tuple[float, float]]:
    """The lead-in's closed outline in the axial half-plane.

    Each point is ``(radius, along)`` in mm: ``along`` is measured from the
    end face into the part. The triangle's 45° side passes through the end
    diameter at the face and the major diameter ``length_mm`` in, and runs
    ``OVERSHOOT_MM`` past both so the cut leaves no skin.

    Args:
        lead: The lead-in.
        diameter_mm: The thread's major diameter.

    Returns:
        list[tuple[float, float]]: The triangle's three corners.
    """
    over = OVERSHOOT_MM
    outer = diameter_mm / 2 + over
    return [
        (lead.end_diameter_mm / 2 - over, -over),
        (outer, -over),
        (outer, lead.length_mm + over),
    ]


def lead_in_reply(lead: LeadIn) -> dict[str, float | str]:
    """A lead-in's dimensions as the reply gives them."""
    return {
        "basis": LEAD_IN_BASIS,
        "angle_deg": LEAD_IN_DEG,
        "end_diameter_mm": lead.end_diameter_mm,
        "length_mm": lead.length_mm,
    }


def check_runout(params: ThreadParameters) -> None:
    """Refuse a runout or lead-in that can't be built, before anything is.

    Args:
        params: The thread, with its ``runout`` and ``lead_in``.

    Raises:
        InputRefused: An unknown style, an undercut on an internal or an
            inch thread, or a lead-in on an internal thread.
    """
    if params.runout not in STYLES:
        raise InputRefused(f"runout must be one of {', '.join(STYLES)}.")
    if params.lead_in and params.kind != "external":
        raise InputRefused(
            "A lead-in chamfers an external thread's free end (ISO 4753); a "
            "tapped hole's lead-in is a countersink at its opening."
        )
    if not params.runout.startswith("undercut"):
        return
    if params.kind != "external" or params.standard != "metric":
        raise InputRefused(
            f"{BASIS} gives undercuts for external metric threads only; use "
            "runout 'fade' for an internal or an inch thread."
        )


def check_width(cut: Undercut, length_mm: float) -> None:
    """Refuse an undercut as wide as the thread or wider.

    Raises:
        InputRefused: g2 is not shorter than the thread.
    """
    if cut.width_mm >= length_mm:
        raise InputRefused(
            f"The Form {cut.form} undercut is {cut.width_mm:g} mm wide, as long as "
            f"the {length_mm:g} mm thread or longer; make the thread longer."
        )


def undercut_reply(cut: Undercut) -> dict[str, float | str]:
    """An undercut's dimensions as the reply gives them."""
    return {
        "style": f"undercut_{cut.form.lower()}",
        "form": cut.form,
        "basis": BASIS,
        "diameter_mm": cut.diameter_mm,
        "width_mm": cut.width_mm,
        "bottom_mm": cut.bottom_mm,
        "radius_mm": cut.radius_mm,
        "flank_deg": FLANK_DEG,
    }
