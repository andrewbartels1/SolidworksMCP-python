"""What a Basic Motion study can hold, and how its frames are read.

Spec: tools/motion-studies.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from solidworks_mcp.adapters import motion_rules as rules
from solidworks_mcp.adapters.base import MotionMotorParameters
from solidworks_mcp.exceptions import InputRefused


def motor(**given: Any) -> MotionMotorParameters:
    """A motor on ``wheel-1``."""
    return MotionMotorParameters(
        study="Spin", component="wheel-1", face_point=[0, 0, 0], **given
    )


def turned(degrees: float, x_mm: float = 0.0, axis: int = 2) -> list[float]:
    """A transform turned right-handed about an axis, moved along x."""
    cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    second, third = (axis + 1) % 3, (axis + 2) % 3
    rows = [[float(i == j) for j in range(3)] for i in range(3)]
    rows[second][second], rows[second][third] = cos, sin
    rows[third][second], rows[third][third] = -sin, cos
    return [*rows[0], *rows[1], *rows[2], x_mm / 1000.0, 0.0, 0.0]


@pytest.mark.parametrize(
    ("given", "says"),
    [
        ({}, "needs speed"),
        ({"motion": "distance", "distance": 5}, "needs distance and duration_s"),
        ({"motion": "oscillating", "distance": 5}, "frequency_hz"),
        ({"speed": 5, "frequency_hz": 1}, "frequency_hz doesn't apply"),
        ({"speed": 0}, "can't be 0"),
        ({"speed": -401}, "400 rpm"),
        ({"motion": "oscillating", "distance": 5, "frequency_hz": 2.1}, "2 Hz"),
        ({"speed": 5, "relative_to": "wheel-1"}, "another component"),
    ],
)
def test_motors_refused(given: dict[str, Any], says: str) -> None:
    with pytest.raises(InputRefused, match=says):
        rules.check_motor(motor(**given))


@pytest.mark.parametrize(
    "given",
    [
        {"speed": 400},
        {"speed": 900, "motor_type": "linear"},
        {"motion": "distance", "distance": -90, "duration_s": 1, "start_s": 0.5},
        {"motion": "oscillating", "distance": 5, "frequency_hz": 2},
    ],
)
def test_motors_taken(given: dict[str, Any]) -> None:
    rules.check_motor(motor(**given))


def test_how_far_each_motion_goes() -> None:
    """As measured on SolidWorks 2027."""
    assert rules.motor_travel(motor(speed=60), 0.5) == 180
    slide = motor(speed=-20, motor_type="linear")
    assert rules.motor_travel(slide, 0.5) == -10
    ramp = motor(motion="distance", distance=20, start_s=0.25, duration_s=0.5)
    assert [rules.motor_travel(ramp, t) for t in (0, 0.375, 0.5, 2)] == [
        0,
        3.125,
        10,
        20,
    ]
    swing = motor(motion="oscillating", distance=10, frequency_hz=1)
    assert rules.motor_travel(swing, 0.5) == pytest.approx(10)
    assert rules.motor_travel(swing, 1) == pytest.approx(0)


def test_a_frame_every_sixteenth() -> None:
    assert rules.frame_times(0.2) == [0, 0.0625, 0.125, 0.1875]
    assert (len(rules.frame_times(1)), rules.frame_times(1)[-1]) == (17, 1.0)


def test_a_point_is_placed_in_the_assembly() -> None:
    assert rules.place(turned(90, x_mm=100), [20, 0, 5]) == pytest.approx([100, 20, 5])


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_a_turn_is_right_handed(axis: int) -> None:
    angle, about = rules.turn(turned(10, axis=axis), turned(55, axis=axis))

    assert angle == pytest.approx(45)
    assert about == pytest.approx([float(i == axis) for i in range(3)])


def test_no_turn_has_no_axis() -> None:
    assert rules.turn(turned(30), turned(30)) == (pytest.approx(0), [0, 0, 0])


def test_a_rotation_is_summed_past_full_turns_and_back() -> None:
    angles = [*range(0, 451, 45), 405, 360]
    times = [i / 16 for i in range(len(angles))]

    went = rules.follow([turned(a) for a in angles], times, [10, 0, 0], samples=4)

    assert went["rotation_deg"] == pytest.approx(360)
    assert went["rotation_axis"] == [0, 0, 1]
    assert went["displacement_mm"] == pytest.approx([0, 0, 0], abs=1e-3)
    assert went["path_length_mm"] == pytest.approx(
        12 * 20 * math.sin(math.pi / 8), abs=1e-3
    )
    assert [f["time_s"] for f in went["frames"]] == [0, 0.25, 0.5, 0.75]
    assert "note" not in went


def test_a_slide_does_not_turn() -> None:
    went = rules.follow(
        [turned(0), turned(0, x_mm=5)], [0, 0.0625], [0, 0, 0], samples=20
    )

    assert (went["displacement_mm"], went["rotation_axis"]) == ([5, 0, 0], None)
    assert [f["position_mm"] for f in went["frames"]] == [[0, 0, 0], [5, 0, 0]]


def test_a_turn_too_fast_to_count_is_said() -> None:
    went = rules.follow([turned(0), turned(170)], [0, 0.0625], [0, 0, 0], samples=2)

    assert "150 degrees" in went["note"]
