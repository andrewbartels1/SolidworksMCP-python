"""Basic Motion studies on fake COM objects (queue item 75).

Shaped like the calls measured on SolidWorks 2027 on 2026-12-26: ``Calculate`` answers
before the solve ends, ``IsPlaying`` is true until it does, and ``CreateFeature`` can hand
back an older feature. Spec: tools/motion-studies.
"""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import (
    MotionMotorParameters,
    MotionRunParameters,
    MotionStudyParameters,
)
from solidworks_mcp.adapters.solidworks import motion
from solidworks_mcp.adapters.solidworks.motion import SolidWorksMotionMixin

from .appearance_fakes import Harness

_CYLINDER, _PLANE = 4002, 4001


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging, the assembly's own components, its one face, and no waiting."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(
        motion,
        "_find_components",
        lambda _, model, names: {n: model.parts[n] for n in names},
    )
    monkeypatch.setattr(motion, "FaceEdgeSelector", Selector)
    monkeypatch.setattr(motion.time, "sleep", lambda _: None)


class Selector:
    """``FaceEdgeSelector`` for components that have one face."""

    def __init__(self, adapter: Any) -> None:
        pass

    def component_faces(self, component: Any) -> Any:
        return component.face

    def face_at_point(self, faces: Any, point: list[float]) -> Any:
        return faces


class Part:
    """IComponent2: turns a quarter each second of its study."""

    def __init__(self, model: Assembly, identity: int, fixed: bool = False) -> None:
        self.model, self.fixed = model, fixed
        surface = SimpleNamespace(Identity=lambda: identity)
        self.face = SimpleNamespace(
            is_planar=identity == _PLANE,
            handle=SimpleNamespace(GetSurface=lambda: surface),
        )

    def IsFixed(self) -> bool:
        return self.fixed

    @property
    def Transform2(self) -> Any:
        assert not self.model.IsPlaying, "read before the solve ended"
        angle = math.radians(90 * self.model.time)
        cos, sin = math.cos(angle), math.sin(angle)
        return SimpleNamespace(
            ArrayData=(cos, sin, 0, -sin, cos, 0, 0, 0, 1, 0, 0, 0, 1)
        )


class Definition:
    """A gravity's or motor's feature data."""

    def __init__(self, kind: int) -> None:
        self.kind = kind
        self.motion: tuple[Any, ...] = ()

    def ConstantSpeedMotor(self, *args: float) -> None:
        self.motion = ("constant", *args)

    def DistanceMotor(self, *args: float) -> None:
        self.motion = ("distance", *args)

    def OscillatingMotor(self, *args: float) -> None:
        self.motion = ("oscillating", *args)


class Assembly:
    """IAssemblyDoc, its motion study manager and its one study, in one."""

    def __init__(self) -> None:
        self.kind = 2
        self.parts = {
            "wheel-1": Part(self, _CYLINDER),
            "block-1": Part(self, _PLANE),
            "base-1": Part(self, _CYLINDER, fixed=True),
        }
        self.Extension = SimpleNamespace(GetMotionStudyManager=lambda: self)
        self.studies: dict[str, Any] = {"Motion Study 1": SimpleNamespace(StudyType=1)}
        self.studies["Motion Study 1"].Activate = lambda: None
        self.features: list[Definition] = []
        self.adds = self.solves = True
        self.length, self.keeps_length = 0.0, True
        self.time = 0.0
        self.polls = 0
        self.stopped = False
        self._name = ""

    def GetType(self) -> int:
        return self.kind

    # IMotionStudyManager
    def GetMotionStudyNames(self) -> tuple[str, ...]:
        return tuple(self.studies)

    def GetMotionStudy(self, name: str) -> Any:
        return self.studies[name]

    def CreateMotionStudy(self) -> Any:
        self.StudyType = 1
        return self

    # IMotionStudy
    @property
    def Name(self) -> str:
        return self._name

    @Name.setter
    def Name(self, name: str) -> None:
        self._name = name
        self.studies[name] = self

    def Activate(self) -> None:
        pass

    def SetDuration(self, seconds: float) -> None:
        self.length = seconds if self.keeps_length else 5.0

    def GetDuration(self) -> float:
        return self.length

    def CreateDefinition(self, kind: int) -> Definition:
        return Definition(kind)

    def CreateFeature(self, definition: Definition) -> Definition:
        if self.adds:
            self.features.append(definition)
        return self.features[0] if self.features else definition

    def GetMotionFeaturesCount(self) -> int:
        return len(self.features)

    def Calculate(self) -> bool:
        self.polls = 3
        return self.solves

    @property
    def IsPlaying(self) -> bool:
        self.polls = max(self.polls - 1, 0)
        return self.polls > 0

    def SetTime(self, seconds: float) -> bool:
        self.time = seconds
        return True

    def Stop(self) -> None:
        self.stopped = True


class Motion(SolidWorksMotionMixin, Harness):
    """The mixin on the fake assembly."""


async def _made(**given: Any) -> tuple[Assembly, Motion]:
    """An assembly with a study named Spin."""
    model = Assembly()
    adapter = Motion(model)
    params = MotionStudyParameters(**{"name": "Spin", **given})
    result = await adapter.create_motion_study(params)
    assert result.is_success, result.error
    return model, adapter


def _motor(**given: Any) -> MotionMotorParameters:
    base = {"study": "Spin", "component": "wheel-1", "face_point": [1, 0, 0]}
    return MotionMotorParameters(**{**base, **given})


@pytest.mark.asyncio
@pytest.mark.parametrize(("gravity", "axis"), [("-y", (1, True)), ("+z", (2, False))])
async def test_a_study_with_gravity(gravity: str, axis: tuple[int, bool]) -> None:
    model, _ = await _made(gravity=gravity, duration_s=2)

    (made,) = model.features
    assert (made.kind, made.Axis, made.ReverseDirection) == (74, *axis)  # type: ignore[attr-defined]
    assert (model.StudyType, model.length) == (2, 2)


@pytest.mark.asyncio
async def test_a_study_without_gravity_or_with_a_taken_name() -> None:
    model, adapter = await _made()

    again = await adapter.create_motion_study(MotionStudyParameters(name="Spin"))

    assert model.features == []
    assert "already has a motion study named 'Spin'" in str(again.error)


@pytest.mark.asyncio
async def test_a_study_solidworks_does_not_make() -> None:
    model = Assembly()
    model.keeps_length = False
    short = await Motion(model).create_motion_study(MotionStudyParameters(name="A"))
    model = Assembly()
    model.adds = False
    weightless = await Motion(model).create_motion_study(
        MotionStudyParameters(name="A", gravity="-y")
    )
    model.kind = 1
    part = await Motion(model).create_motion_study(MotionStudyParameters(name="B"))

    assert "type and length (2, 5.0)" in str(short.error)
    assert "did not add the gravity" in str(weightless.error)
    assert "needs an assembly" in str(part.error)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("given", "kind", "motion_set"),
    [
        ({"speed": 60}, 78, ("constant", 2 * math.pi)),
        ({"speed": -60}, 78, ("constant", 2 * math.pi)),
        (
            {"component": "block-1", "motor_type": "linear", "speed": 20},
            77,
            ("constant", 0.02),
        ),
        (
            {"motion": "distance", "distance": 180, "duration_s": 2},
            78,
            ("distance", math.pi, 0.0, 2),
        ),
        (
            {
                "component": "block-1",
                "motor_type": "linear",
                "motion": "oscillating",
                "distance": 10,
                "frequency_hz": 1,
                "relative_to": "wheel-1",
            },
            77,
            ("oscillating", 0.01, 1),
        ),
    ],
)
async def test_motors_in_si_units(
    given: dict[str, Any], kind: int, motion_set: tuple[Any, ...]
) -> None:
    model, adapter = await _made()

    result = await adapter.add_motion_motor(_motor(**given))

    assert result.is_success, result.error
    (made,) = model.features
    assert (made.kind, made.motion[0]) == (kind, motion_set[0])
    assert made.motion[1:] == pytest.approx(motion_set[1:])
    driven = model.parts[given.get("component", "wheel-1")]
    assert made.Location is made.DirectionReference is driven.face.handle  # type: ignore[attr-defined]
    assert getattr(made, "ReverseDirection", False) is (given.get("speed", 1) < 0)
    if "relative_to" in given:
        assert made.RelativeComponent is model.parts["wheel-1"]  # type: ignore[attr-defined]
    assert result.data is not None and "start_s" not in result.data


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("given", "says"),
    [
        ({"component": "base-1", "speed": 6}, "is fixed"),
        ({"component": "block-1", "speed": 6}, "needs a cylindrical face"),
        ({"motor_type": "linear", "speed": 6}, "needs a flat face"),
        ({"study": "Nope", "speed": 6}, "There are: Motion Study 1, Spin"),
        ({"study": "Motion Study 1", "speed": 6}, "isn't a Basic Motion study"),
        ({}, "needs speed"),
    ],
)
async def test_motors_refused(given: dict[str, Any], says: str) -> None:
    model, adapter = await _made()

    result = await adapter.add_motion_motor(_motor(**given))

    assert says in str(result.error)
    assert model.features == []


@pytest.mark.asyncio
async def test_a_run_waits_for_the_solve_then_reads_every_frame() -> None:
    model, adapter = await _made(duration_s=2)

    result = await adapter.measure_motion(
        MotionRunParameters(study="Spin", components=["wheel-1"], point=[10, 0, 0])
    )

    assert result.data is not None, result.error
    wheel = result.data["components"]["wheel-1"]
    assert wheel["rotation_deg"] == pytest.approx(180, abs=0.05)
    assert wheel["displacement_mm"] == pytest.approx([-20, 0, 0], abs=0.01)
    assert len(wheel["frames"]) == 20
    assert model.time == 0  # back where it started


@pytest.mark.asyncio
async def test_runs_that_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    run = MotionRunParameters(study="Spin", components=["wheel-1"])
    model, adapter = await _made()
    model.solves = False
    unsolved = await adapter.measure_motion(run)
    model.solves, model.length = True, 31.0
    long = await adapter.measure_motion(run)
    model.length = 1.0
    monkeypatch.setattr(motion, "_GRACE_S", -2.0)
    endless = await adapter.measure_motion(run)

    assert "could not solve 'Spin'" in str(unsolved.error)
    assert "at most 30 s" in str(long.error)
    assert "still solving" in str(endless.error)
    assert model.stopped
