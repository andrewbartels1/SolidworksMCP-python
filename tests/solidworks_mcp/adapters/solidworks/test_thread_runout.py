"""A thread's runout on fake COM objects shaped like SolidWorks 2026's.

Spec: tools/threads, "The thread's runout, modelled". The calls are the ones
the probe of 2026-11-28 measured (design.md of the modelled-threads change).
"""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import runout_rules, sw_type_info
from solidworks_mcp.adapters.solidworks import thread_runout
from solidworks_mcp.exceptions import InputRefused
from tests.solidworks_mcp.adapters.solidworks import runout_fakes as fakes


class _Harness(thread_runout.SolidWorksThreadRunoutMixin):
    def __init__(self, model: Any) -> None:
        self.currentModel = model
        self.swApp = fakes.math_app()

    def _attempt(self, operation: Any, default: Any = None) -> Any:
        try:
            return operation()
        except Exception:
            return default


@pytest.fixture(autouse=True)
def _no_flagging(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(thread_runout, "entity_name", lambda adapter, name: name)


@pytest.mark.parametrize(
    ("centre", "axis", "plane"),
    [
        ([0, 0.025, 0], [0, -1, 0], "Front"),
        ([0, 0, 0.01], [1, 0, 0], "Top"),
        ([0, 0.01, 0.02], [0, 0, 1], "Right"),
    ],
)
def test_the_main_plane_that_holds_the_axis(
    centre: list[float], axis: list[float], plane: str
) -> None:
    name, radial = thread_runout.main_plane(centre, axis)

    assert name == plane
    assert sum(r * a for r, a in zip(radial, axis, strict=True)) == pytest.approx(0)


def test_an_axis_no_main_plane_holds_is_refused() -> None:
    with pytest.raises(InputRefused, match="none of them holds"):
        thread_runout.main_plane([0.01, 0.01, 0.01], [0, 1, 0])


def test_the_start_edge_gives_the_axis() -> None:
    curve = SimpleNamespace(
        IsCircle=lambda: True, CircleParams=(0, 0.025, 0, 0, -2, 0, 0.003)
    )
    edge = SimpleNamespace(GetCurve=lambda: curve)

    centre, axis = _Harness(fakes.Model())._thread_axis(edge)

    assert centre == [0, 0.025, 0] and axis == [0, -1, 0]


@pytest.mark.parametrize("sign", [1, -1])
def test_the_end_face_is_the_one_farthest_along(sign: int) -> None:
    centre, axis = fakes.START_AXIS

    face, toward = _Harness(fakes.Model())._end_face(
        fakes.thread(), centre, [sign * c for c in axis]
    )

    assert face is fakes.END
    assert toward == [0.0, -1.0, 0.0]


def test_a_thread_without_a_flat_end_is_refused() -> None:
    with pytest.raises(RuntimeError, match="no planar end face"):
        _Harness(fakes.Model())._end_face(fakes.thread([]), *fakes.START_AXIS)


def test_the_volume_now_unread_is_none() -> None:
    model = fakes.Model(volumes=[])

    assert _Harness(model)._volume_now() is None


def test_an_external_fade_sweeps_straight_along_the_helix_tangent() -> None:
    model = fakes.Model()

    made = _Harness(model)._fade(fakes.thread(), fakes.START_AXIS, 1.0, "external", 6.0)

    assert (made["style"], made["method"]) == ("fade", "tangent")
    assert made["length_mm"] == 1.72 and made["path_mm"] == 6.0
    assert made["basis"] == runout_rules.TANGENT_BASIS
    assert made["features"] == ["Sketch9", "Cut-Sweep1"]
    assert fakes.END.selected_with == 1
    assert ("Sketch9", "SKETCH", 4) in model.picked
    drawn = [name for name, _ in model.SketchManager.calls]
    assert "Create3PointArc" not in drawn
    line = next(
        args for name, args in model.SketchManager.calls if name == "CreateLine"
    )
    start, end = line[:3], line[3:6]
    # From the end face's middle, the rod's diameter down the groove (-z):
    # a straight line, no turn away from the axis.
    assert start[0] == pytest.approx(-0.0027295)
    assert math.dist(start, end) == pytest.approx(0.006)
    assert end[2] < start[2]


def test_an_internal_fade_turns_along_an_arc_towards_the_axis() -> None:
    model = fakes.Model()

    made = _Harness(model)._fade(fakes.thread(), fakes.START_AXIS, 1.0, "internal", 6.0)

    assert (made["method"], made["length_mm"]) == ("arc", 2.5)
    arc = next(
        args for name, args in model.SketchManager.calls if name == "Create3PointArc"
    )
    start, end = arc[:3], arc[3:6]
    assert start[0] == pytest.approx(-0.0027295)
    assert end[2] < start[2]
    assert end[0] > start[0]  # towards the axis (+x from this face)


def test_a_fade_solidworks_does_not_build_is_reported() -> None:
    made = _Harness(fakes.Model(made=False))._fade(
        fakes.thread(), fakes.START_AXIS, 1.0, "external", 6.0
    )

    assert "made no fade" in made["error"] and made["features"] == ["Sketch9"]


def test_an_undercut_revolves_din_76_1_form_a() -> None:
    model = fakes.Model()
    cut = runout_rules.undercut(1.0, 6.0, "undercut_a")

    made = _Harness(model)._undercut(fakes.thread(), fakes.START_AXIS, cut, 6.0, 12)

    assert made["plane"] == "Front" and made["full_thread_mm"] == 8.5
    assert made["features"] == ["Sketch9", "Cut-Revolve1"]
    assert ("Front", "PLANE", 0) in model.picked
    drawn = [name for name, _ in model.SketchManager.calls]
    assert drawn.count("CreateLine") == 5
    assert drawn.count("Create3PointArc") == 1
    assert drawn.count("CreateCenterLine") == 1
    # The shoulder side is 12 mm from the edge at y = 25: y = 13 mm.
    first = next(
        args for name, args in model.SketchManager.calls if name == "CreateLine"
    )
    assert first[1] == pytest.approx(0.013)


def test_an_undercut_solidworks_does_not_build_is_reported() -> None:
    cut = runout_rules.undercut(1.0, 6.0, "undercut_b")

    made = _Harness(fakes.Model(made=False))._undercut(
        fakes.thread(), fakes.START_AXIS, cut, 6.0, 12
    )

    assert "made no undercut" in made["error"]


def test_a_lead_in_revolves_a_45_degree_triangle_at_the_start() -> None:
    model = fakes.Model()
    lead = runout_rules.lead_in(1.0, 6.0)

    made = _Harness(model)._lead_in(fakes.START_AXIS, lead, 6.0)

    assert made["plane"] == "Front" and made["end_diameter_mm"] == 4.7
    assert made["features"] == ["Sketch9", "Cut-Revolve1"]
    drawn = [name for name, _ in model.SketchManager.calls]
    assert drawn.count("CreateLine") == 3 and "Create3PointArc" not in drawn


def test_a_lead_in_solidworks_does_not_build_is_reported() -> None:
    lead = runout_rules.lead_in(1.0, 6.0)

    made = _Harness(fakes.Model(made=False))._lead_in(fakes.START_AXIS, lead, 6.0)

    assert "made no lead-in" in made["error"] and made["features"] == ["Sketch9"]
