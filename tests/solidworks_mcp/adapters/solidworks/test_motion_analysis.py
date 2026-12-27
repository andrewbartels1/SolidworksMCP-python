"""Springs, forces, torques and dampers on fake COM objects.

The calls and units follow Anoymoboy's ``motion_study.py`` (MIT), measured on SolidWorks
2025; see ``motion_analysis.py``. Spec: tools/motion-studies.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import MotionRunParameters, MotionStudyParameters
from solidworks_mcp.adapters.solidworks import motion, motion_analysis
from solidworks_mcp.adapters.solidworks.motion import SolidWorksMotionMixin
from solidworks_mcp.adapters.solidworks.motion_analysis import (
    SolidWorksMotionAnalysisMixin,
)

from .appearance_fakes import Harness
from .test_motion import Assembly, Definition, Selector


class Feature(Definition):
    """A spring's, damper's or force's data; ``stuck`` values don't change."""

    stuck = False

    def __setattr__(self, name: str, value: Any) -> None:
        if self.stuck and name in ("SpringConstant", "FunctionConstantValue"):
            value = 0.0
        super().__setattr__(name, value)

    def SetEndPoints(self, first: Any, second: Any) -> None:
        self.ends = (first, second)


class Bench(Assembly):
    """The assembly, giving out :class:`Feature` definitions."""

    def CreateDefinition(self, kind: int) -> Definition:
        return Feature(kind)


class Analysis(SolidWorksMotionAnalysisMixin, SolidWorksMotionMixin, Harness):
    """Both mixins on the fake assembly, with an app whose add-in loads or not."""

    def __init__(self, model: Any, code: int = 0, path: str = r"C:\SW") -> None:
        super().__init__(model)
        self.loads: list[str] = []

        def load(dll: str) -> int:
            self.loads.append(dll)
            return code

        self.swApp = SimpleNamespace(
            LoadAddIn=load, GetExecutablePath=lambda: path, GetProcessID=lambda: 42
        )


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging, the assembly's own components, and each one's one face."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(
        motion,
        "_find_components",
        lambda _, model, names: {n: model.parts[n] for n in names},
    )
    monkeypatch.setattr(motion_analysis, "FaceEdgeSelector", Selector)
    monkeypatch.setattr(motion.time, "sleep", lambda _: None)


async def _bench(analysis: bool = True) -> tuple[Bench, Analysis]:
    model = Bench()
    adapter = Analysis(model)
    params = MotionStudyParameters(name="Bounce", analysis=analysis)
    result = await adapter.create_motion_study(params)
    assert result.is_success, result.error
    assert result.data["analysis"] is analysis
    return model, adapter


_ENDS: dict[str, Any] = {
    "study": "Bounce",
    "component_a": "wheel-1",
    "face_point_a": [0, 0, 0],
    "component_b": "block-1",
    "face_point_b": [1, 0, 0],
}


@pytest.mark.asyncio
@pytest.mark.parametrize("path", [r"C:\SW", r"C:\SW\SLDWORKS.exe"])
async def test_the_motion_add_in_is_loaded_before_the_study(path: str) -> None:
    model = Bench()
    adapter = Analysis(model, code=2, path=path)

    made = await adapter.create_motion_study(
        MotionStudyParameters(name="Bounce", analysis=True)
    )

    assert made.is_success, made.error
    assert (adapter.loads, model.StudyType) == ([r"C:\SW\cmotionsw.dll"], 4)


@pytest.mark.asyncio
async def test_a_refused_licence_leaves_no_study() -> None:
    model = Bench()
    adapter = Analysis(model, code=-1)

    made = await adapter.create_motion_study(
        MotionStudyParameters(name="Bounce", analysis=True)
    )

    assert "SOLIDWORKS Motion is not available" in str(made.error)
    assert list(model.studies) == ["Motion Study 1"]

    again = await adapter.create_motion_study(
        MotionStudyParameters(name="Bounce", analysis=True)
    )

    assert "restart SolidWorks first" in str(again.error)
    assert len(adapter.loads) == 1


@pytest.mark.asyncio
async def test_basic_motion_loads_no_add_in() -> None:
    _, adapter = await _bench(analysis=False)
    assert adapter.loads == []


@pytest.mark.asyncio
async def test_a_spring_and_a_damper_join_two_faces() -> None:
    model, adapter = await _bench()

    sprung = await adapter.add_motion_spring(
        **_ENDS, stiffness_n_mm=2, free_length_mm=50
    )
    damped = await adapter.add_motion_damper(**_ENDS, damping_n_s_mm=0.05)

    assert sprung.is_success, sprung.error
    assert sprung.data["components"] == ["wheel-1", "block-1"]
    assert damped.is_success, damped.error
    spring, damper = model.features
    faces = tuple(model.parts[n].face.handle for n in ("wheel-1", "block-1"))
    assert (spring.kind, spring.SpringConstant, spring.FreeLength) == (79, 2000, 0.05)
    assert (damper.kind, damper.DampingConstant) == (83, 50)
    assert spring.ends == damper.ends == faces


@pytest.mark.asyncio
async def test_a_force_on_a_flat_face_and_a_torque_on_a_round_one() -> None:
    model, adapter = await _bench()

    pushed = await adapter.add_motion_force("Bounce", "block-1", [0, 0, 0], -25)
    turned = await adapter.add_motion_torque("Bounce", "wheel-1", [0, 0, 0], 0.5)

    assert pushed.is_success, pushed.error
    assert turned.is_success, turned.error
    force, torque = model.features
    assert (force.kind, force.FunctionConstantValue, force.ReverseDirection) == (
        75,
        25,
        True,
    )
    assert (torque.kind, torque.FunctionConstantValue) == (76, 0.5)
    assert not hasattr(torque, "ReverseDirection")
    assert force.ActionLocation is force.ActionDirection
    assert (force.ActionType, force.ForceFunctionType) == (0, 0)


@pytest.mark.asyncio
async def test_what_a_motion_analysis_feature_refuses() -> None:
    model, adapter = await _bench()
    round_ = await adapter.add_motion_force("Bounce", "wheel-1", [0, 0, 0], 5)
    flat = await adapter.add_motion_torque("Bounce", "block-1", [0, 0, 0], 5)
    same = await adapter.add_motion_damper(
        **{**_ENDS, "component_b": "wheel-1"}, damping_n_s_mm=1
    )
    _, basic = await _bench(analysis=False)
    ignored = await basic.add_motion_force("Bounce", "block-1", [0, 0, 0], 5)

    assert "needs a flat face" in str(round_.error)
    assert "needs a cylindrical face" in str(flat.error)
    assert "must differ" in str(same.error)
    assert "is Basic Motion" in str(ignored.error)
    assert model.features == []


@pytest.mark.asyncio
async def test_a_value_solidworks_does_not_take(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model, adapter = await _bench()
    monkeypatch.setattr(Feature, "stuck", True)

    lost = await adapter.add_motion_force("Bounce", "block-1", [0, 0, 0], 5)

    assert "set FunctionConstantValue to 0.0, not 5" in str(lost.error)
    assert model.features == []


@pytest.mark.asyncio
async def test_motion_analysis_is_read_at_25_frames_a_second() -> None:
    _, adapter = await _bench()

    ran = await adapter.measure_motion(
        MotionRunParameters(study="Bounce", components=["wheel-1"], samples=500)
    )

    assert ran.is_success, ran.error
    assert ran.data["analysis"] is True
    assert len(ran.data["components"]["wheel-1"]["frames"]) == 26
