"""What a Basic Motion study can hold, and how its frames are read.

SolidWorks solves Basic Motion in steps of 1/16 s and keeps one frame for each
(measured on 2027), so what a step can't show is refused here.

The motor's motions, the summed rotation and the path measurement are adapted from
Anoymoboy's SolidworksMCP-python (MIT), ``adapters/solidworks/motion_study.py``,
commits 515fa381, 510c944f and 45e3b7f7.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise
from typing import Any

from ..exceptions import InputRefused
from .base import MotionMotorParameters

#: Frames Basic Motion keeps for each second.
STEPS_PER_SECOND = 16
#: Frames Motion Analysis keeps, as Anoymoboy measured on SolidWorks 2025
#: (``motion_study.py`` ``FPS``, commit 515fa381).
ANALYSIS_STEPS_PER_SECOND = 25
#: A solve runs in real time, so a longer study would hold the server up.
MAX_DURATION_S = 30.0
#: 150 degrees a step; past 180 the turn can't be told from one the other way.
MAX_RPM = 400.0
#: Eight steps a swing.
MAX_FREQUENCY_HZ = 2.0
#: Gravity, m/s2, as SolidWorks sets it.
GRAVITY_M_S2 = 9.80665
#: Gravity's direction to ``Axis`` and ``ReverseDirection``.
GRAVITY: dict[str, tuple[int, bool]] = {
    "+x": (0, False),
    "-x": (0, True),
    "+y": (1, False),
    "-y": (1, True),
    "+z": (2, False),
    "-z": (2, True),
}
#: The inputs each motion needs.
_NEEDS = {
    "constant": ("speed",),
    "distance": ("distance", "duration_s"),
    "oscillating": ("distance", "frequency_hz"),
}
#: The inputs each motion may have as well.
_MAY = {"constant": (), "distance": ("start_s",), "oscillating": ()}
_PROFILE = ("speed", "distance", "start_s", "duration_s", "frequency_hz")

#: A turn in one step above this may have been one the other way.
_FAST_DEG = 150.0

Transform = Sequence[float]


def check_new_study(name: str, existing: Sequence[str]) -> None:
    """Refuse a study name that is taken.

    Args:
        name: The new study's name.
        existing: The assembly's studies.

    Raises:
        InputRefused: There is one of that name.
    """
    if name in existing:
        raise InputRefused(
            f"The assembly already has a motion study named '{name}'. Give another name."
        )


def check_motor(params: MotionMotorParameters) -> None:
    """Refuse a motor whose inputs don't fit its motion, or that is too fast.

    Args:
        params: The motor.

    Raises:
        InputRefused: Naming what is missing, extra or past the limit.
    """
    needs = _NEEDS[params.motion]
    given = {name for name in _PROFILE if getattr(params, name) is not None}
    missing = [name for name in needs if name not in given]
    extra = sorted(given - {*needs, *_MAY[params.motion]})
    if missing or extra:
        raise InputRefused(
            f"A {params.motion} motor needs {' and '.join(needs)}"
            + (f"; {', '.join(extra)} doesn't apply." if extra else ".")
        )
    if params.speed == 0 or params.distance == 0:
        raise InputRefused("The motor's speed or distance can't be 0.")
    if params.motor_type == "rotary" and abs(params.speed or 0) > MAX_RPM:
        raise InputRefused(
            f"Basic Motion takes {STEPS_PER_SECOND} steps a second, too few to follow "
            f"more than {MAX_RPM:g} rpm."
        )
    if (params.frequency_hz or 0) > MAX_FREQUENCY_HZ:
        raise InputRefused(
            f"Basic Motion takes {STEPS_PER_SECOND} steps a second, too few to follow "
            f"more than {MAX_FREQUENCY_HZ:g} Hz."
        )
    if params.relative_to == params.component:
        raise InputRefused("relative_to must be another component.")


def motor_travel(params: MotionMotorParameters, time_s: float) -> float:
    """How far a motor has driven its component, in degrees or mm.

    Args:
        params: The motor.
        time_s: The time since the study began.

    Returns:
        float: Degrees for a rotary motor, mm for a linear one.
    """
    distance = params.distance or 0.0
    if params.motion == "constant":
        per_second = 6.0 if params.motor_type == "rotary" else 1.0
        return (params.speed or 0.0) * per_second * time_s
    if params.motion == "distance":
        x = (time_s - (params.start_s or 0.0)) / (params.duration_s or 1.0)
        x = min(max(x, 0.0), 1.0)
        return distance * (3 * x**2 - 2 * x**3)
    swing = 1 - math.cos(2 * math.pi * (params.frequency_hz or 0.0) * time_s)
    return distance * swing / 2


def frame_times(duration_s: float, analysis: bool = False) -> list[float]:
    """The times of the frames a study keeps, first and last included.

    Args:
        duration_s: The study's length.
        analysis: It is Motion Analysis, not Basic Motion.

    Returns:
        list[float]: Seconds from 0.
    """
    if analysis:
        # From Anoymoboy's SolidworksMCP-python: motion_study.py:frame_times @
        # 515fa381. Motion Analysis fits ceil(25 t) equal frames into the study.
        frames = max(1, math.ceil(duration_s * ANALYSIS_STEPS_PER_SECOND - 1e-9))
        return [duration_s * frame / frames for frame in range(frames + 1)]
    frames = math.floor(duration_s * STEPS_PER_SECOND + 1e-6)
    return [frame / STEPS_PER_SECOND for frame in range(frames + 1)]


def place(transform: Transform, point_mm: Sequence[float]) -> list[float]:
    """A component's point in the assembly.

    Args:
        transform: ``IMathTransform.ArrayData``: three rotation rows, then the origin (m).
        point_mm: The point in the component's own coordinates.

    Returns:
        list[float]: The point in assembly mm.
    """
    return [
        sum(point_mm[row] * transform[3 * row + axis] for row in range(3))
        + transform[9 + axis] * 1000.0
        for axis in range(3)
    ]


def turn(before: Transform, after: Transform) -> tuple[float, list[float]]:
    """The turn from one placement to the next.

    Args:
        before: The first ``ArrayData``.
        after: The second.

    Returns:
        tuple[float, list[float]]: Degrees (0 to 180), and the right-handed unit axis in
        the assembly; the axis is all zero when nothing turned.
    """
    r = [
        [sum(before[3 * k + i] * after[3 * k + j] for k in range(3)) for j in range(3)]
        for i in range(3)
    ]
    axis = [r[1][2] - r[2][1], r[2][0] - r[0][2], r[0][1] - r[1][0]]
    size = math.hypot(*axis)
    # atan2 keeps small turns exact, where acos of the trace loses them.
    angle = math.degrees(math.atan2(size, r[0][0] + r[1][1] + r[2][2] - 1))
    if size < 1e-9:
        return angle, [0.0, 0.0, 0.0]
    return angle, [value / size for value in axis]


def _picked(rows: list[dict[str, Any]], samples: int) -> list[dict[str, Any]]:
    """At most ``samples`` rows, evenly spread, the first and last among them."""
    if len(rows) <= samples:
        return rows
    step = (len(rows) - 1) / (samples - 1)
    return [rows[round(index * step)] for index in range(samples)]


def follow(
    transforms: Sequence[Transform],
    times: Sequence[float],
    point_mm: Sequence[float],
    samples: int,
) -> dict[str, Any]:
    """What a component did over a study.

    Args:
        transforms: Its placement at each frame.
        times: The frames' times.
        point_mm: The point followed, in its own coordinates.
        samples: The most frames to list.

    Returns:
        dict[str, Any]: ``displacement_mm``, ``path_length_mm``, ``rotation_deg`` about
        ``rotation_axis`` (None when it didn't turn), ``frames``, and a ``note`` when it
        turned too fast to count.
    """
    total, fastest, axis = 0.0, 0.0, [0.0, 0.0, 0.0]
    places = [place(transform, point_mm) for transform in transforms]
    turned = [0.0]
    for before, after in pairwise(transforms):
        angle, about = turn(before, after)
        fastest = max(fastest, angle)
        if angle > 1e-6 and not any(axis):
            axis = about
        along = sum(a * b for a, b in zip(about, axis, strict=True))
        total += math.copysign(angle, along) if any(about) else 0.0
        turned.append(total)
    rows = [
        {
            "time_s": round(time_s, 4),
            "position_mm": [round(value, 3) + 0.0 for value in where],
            "rotation_deg": round(degrees, 3) + 0.0,
        }
        for time_s, where, degrees in zip(times, places, turned, strict=True)
    ]
    moved = [b - a for a, b in zip(places[0], places[-1], strict=True)]
    note = (
        {
            "note": "It turned over 150 degrees between two frames; rotation_deg may be off."
        }
        if fastest > _FAST_DEG
        else {}
    )
    return {
        "displacement_mm": [round(value, 3) + 0.0 for value in moved],
        "path_length_mm": round(sum(math.dist(a, b) for a, b in pairwise(places)), 3),
        "rotation_deg": rows[-1]["rotation_deg"],
        "rotation_axis": [round(v, 4) + 0.0 for v in axis] if any(axis) else None,
        "frames": _picked(rows, samples),
        **note,
    }
