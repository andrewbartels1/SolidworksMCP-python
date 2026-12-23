"""The mock adapter's modelled threads (queue item 43).

The mock has no thread profiles; it serves a few sizes of each standard, as
SolidWorks 2026's Die profiles name them, and the coarse pitches its Hole
Wizard library gives. A thread needs an open part with a body; the edge's
diameter is taken to be the one the size wants (the mock has no edges), and
the volume removed is the thread's groove: the basic depth over half the
circumference, times the length. A runout is sized by :mod:`runout_rules`
and removes, roughly, a third of the groove over the fade's length, or the
undercut's ring. Refusals use :mod:`thread_rules` and :mod:`runout_rules`.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from ..exceptions import InputRefused
from . import runout_rules
from . import thread_rules as rules
from .base import AdapterResult, AdapterResultStatus, ThreadParameters
from .body_rules import BodyState
from .entity_ids import Pick, pick_name

#: Sizes the mock's profiles hold.
MOCK_SIZES: dict[str, list[str]] = {
    "metric": [
        "M3x0.5",
        "M4x0.7",
        "M5x0.8",
        "M6x1.0",
        "M8x1.25",
        "M8x1.0",
        "M10x1.5",
        "M10x1.25",
    ],
    "inch": ["#4-40", "#10-24", "#10-32", "0.2500-20", "0.2500-28"],
}
#: Coarse pitches by diameter, as the Hole Wizard's plain rows give them.
MOCK_COARSE = {3.0: 0.5, 4.0: 0.7, 5.0: 0.8, 6.0: 1.0, 8.0: 1.25, 10.0: 1.5}


def _error(message: str) -> AdapterResult[Any]:
    """An error result."""
    return AdapterResult(status=AdapterResultStatus.ERROR, error=message)


def _refused(refusal: InputRefused) -> AdapterResult[Any]:
    """A refused input, flagged as the real adapter flags it."""
    return AdapterResult(
        status=AdapterResultStatus.ERROR, error=str(refusal), refused=True
    )


class MockThreadsMixin:
    """``list_thread_sizes``, ``create_thread`` and ``add_thread_size``, in memory."""

    _current_model: Any
    #: From :class:`MockBodiesMixin`: the active part's box bodies.
    _bodies: Callable[[], list[BodyState]]
    #: From :class:`MockTopologyMixin`: a point, or the middle of an id's entity.
    _picked_point: Callable[[Pick, str], list[float]]

    async def list_thread_sizes(self, standard: str) -> AdapterResult[dict[str, Any]]:
        """Mock: the sizes the mock's profiles hold.

        Args:
            standard: ``metric`` or ``inch``.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter's.
        """
        if standard not in rules.STANDARDS:
            return _error(f"standard must be one of {', '.join(rules.STANDARDS)}.")
        coarse = MOCK_COARSE if standard == "metric" else {}
        added = self._added_thread_sizes(standard)
        sizes = rules.size_table([*MOCK_SIZES[standard], *added], coarse)
        for entry in sizes:
            if entry["size"] in added:
                entry["added"] = True
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={
                "standard": standard,
                "profile": rules.PROFILES[(standard, "external")],
                "sizes": sizes,
                "count": len(sizes),
                "runout_basis": rules.RUNOUT_BASIS[standard],
            },
        )

    def _added_thread_sizes(self, standard: str) -> list[str]:
        """The sizes ``add_thread_size`` added to this mock, for a standard."""
        added: dict[str, list[str]] = self.__dict__.setdefault(
            "_mock_added_sizes", {name: [] for name in rules.STANDARDS}
        )
        return added[standard]

    def _mock_choose(
        self, standard: str, kind: str, wanted: str
    ) -> tuple[str, rules.ThreadSize]:
        """The profile and size: the mock's own, else one added (#288)."""
        profile = rules.PROFILES[(standard, kind)]
        try:
            return profile, rules.match_size(MOCK_SIZES[standard], wanted)
        except InputRefused:
            asked = rules.parse_size(wanted)
            for name in self._added_thread_sizes(standard):
                size = rules.parse_size(name)
                if size and asked and rules.same_size(size, asked):
                    return profile + rules.ADDED_SUFFIX, size
            raise

    async def add_thread_size(
        self, standard: str, size: str
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: add a size to the mock's own die and tap profiles.

        Args:
            standard: ``metric`` or ``inch``.
            size: The size as diameter and pitch.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter's.
        """
        if standard not in rules.STANDARDS:
            return _error(f"standard must be one of {', '.join(rules.STANDARDS)}.")
        try:
            wanted = rules.added_size(standard, size)
        except InputRefused as refused:
            return _refused(refused)
        held = [s for n in MOCK_SIZES[standard] if (s := rules.parse_size(n))]
        if any(rules.same_size(s, wanted) for s in held):
            profile = rules.PROFILES[(standard, "external")]
            return _refused(
                InputRefused(
                    f"SolidWorks's {profile} profile already holds {wanted.size}; "
                    "create_thread takes it as it is."
                )
            )
        added = self._added_thread_sizes(standard)
        new = wanted.size not in added
        if new:
            added.append(wanted.size)
        profiles = [
            {
                "kind": kind,
                "file": rules.PROFILES[(standard, kind)]
                + rules.ADDED_SUFFIX
                + ".SLDLFP",
                "added": new,
                **(
                    {"dimensions_mm": rules.profile_dimensions(wanted.pitch_mm, kind)}
                    if new
                    else {}
                ),
            }
            for kind in ("external", "internal")
        ]
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={
                "standard": standard,
                "size": wanted.size,
                "diameter_mm": wanted.diameter_mm,
                "pitch_mm": wanted.pitch_mm,
                "profiles": profiles,
            },
        )

    async def create_thread(
        self, params: ThreadParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: a modelled thread, its groove's volume removed.

        Args:
            params: The kind, standard, size, edge, length and hand.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter's.
        """
        if not self._current_model:
            return _error("No active model")
        try:
            rules.check_inputs(params)
            runout_rules.check_runout(params)
            profile, size = self._mock_choose(params.standard, params.kind, params.size)
            self._picked_point(params.edge_point, "edge")
            if not self._bodies():
                raise InputRefused(
                    f"No edge at {pick_name(params.edge_point)}; the part has no body."
                )
            runout = _mock_runout(params, size)
            lead = _mock_lead_in(params, size)
        except InputRefused as refused:
            return _refused(refused)
        diameter = rules.expected_diameter(size, params.kind)
        entry = rules.size_entry(size, "")
        depth = entry["basic_depth_mm"]
        removed = math.pi * diameter * depth / 2 * params.length
        removed -= runout["volume_change"] if runout else 0.0
        removed -= lead["volume_change"] if lead else 0.0
        before = sum(body.volume for body in self._bodies())
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={
                "runout": runout,
                "lead_in": lead,
                "name": "Thread1",
                "kind": params.kind,
                "standard": params.standard,
                "profile": profile,
                "size": size.size,
                "pitch_mm": size.pitch_mm,
                "basic_depth_mm": depth,
                "runout_mm": entry["runout_mm"],
                "runout_basis": rules.RUNOUT_BASIS[params.standard],
                "length_mm": params.length,
                "hand": params.hand,
                "edge_diameter_mm": diameter,
                "turns": round(params.length / size.pitch_mm, 2),
                "volume_before": before,
                "volume_after": before - removed,
                "volume_change": -removed,
            },
        )


def _mock_lead_in(
    params: ThreadParameters, size: rules.ThreadSize
) -> dict[str, Any] | None:
    """The lead-in the mock reports, or None without one.

    Its volume is the revolved triangle's: 2 pi times its centroid's radius
    times its area.
    """
    if not params.lead_in:
        return None
    lead = runout_rules.lead_in(size.pitch_mm, size.diameter_mm)
    side = lead.length_mm
    centroid = size.diameter_mm / 2 - side / 3
    return {
        **runout_rules.lead_in_reply(lead),
        "plane": "Front",
        "features": ["Sketch3", "Cut-Revolve2"],
        "volume_change": -round(2 * math.pi * centroid * side * side / 2, 4),
    }


def _mock_runout(
    params: ThreadParameters, size: rules.ThreadSize
) -> dict[str, Any] | None:
    """The runout the mock reports, or None for ``none``.

    Raises:
        InputRefused: An undercut the table has no row for, or one wider than
            the thread.
    """
    if params.runout == "none":
        return None
    depth = rules.BASIC_DEPTH * size.pitch_mm
    if params.runout == "fade":
        shape: dict[str, Any]
        if params.kind == "external":
            shape = runout_rules.fade_tangent(size.pitch_mm, size.diameter_mm)
            basis = runout_rules.TANGENT_BASIS
        else:
            shape = {"method": "arc", **runout_rules.fade_arc(size.pitch_mm)}
            basis = f"{runout_rules.BASIS} (x1)"
        groove = depth * size.pitch_mm / 2
        return {
            "style": "fade",
            "basis": basis,
            **shape,
            "features": ["3DSketch1", "Cut-Sweep1"],
            "volume_change": -round(groove * float(shape["length_mm"]) / 3, 4),
        }
    cut = runout_rules.undercut(size.pitch_mm, size.diameter_mm, params.runout)
    runout_rules.check_width(cut, params.length)
    ring = math.pi * ((size.diameter_mm / 2) ** 2 - (cut.diameter_mm / 2) ** 2)
    return {
        **runout_rules.undercut_reply(cut),
        "plane": "Front",
        "full_thread_mm": round(params.length - cut.width_mm, 4),
        "features": ["Sketch2", "Cut-Revolve1"],
        "volume_change": -round(ring * cut.bottom_mm, 4),
    }
