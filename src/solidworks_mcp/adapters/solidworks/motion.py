"""Basic Motion studies: gravity, motors, and where the components go.

Every call runs inside ``_handle_com_operation``, on the connect thread. The motion
interfaces live in a type library of their own, so their methods are flagged by name.

Which COM calls a gravity, a motor and a frame need, and reading the frames through
``SetTime`` and ``Transform2``, are adapted from Anoymoboy's SolidworksMCP-python (MIT),
``adapters/solidworks/motion_study.py``, commits 515fa381 and 510c944f. That code solves
Motion Analysis; this solves Basic Motion, which every SolidWorks has.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from typing import Any, cast

from ...exceptions import InputRefused
from .. import motion_rules, sw_type_info, topology_rules
from ..base import (
    AdapterResult,
    MotionMotorParameters,
    MotionRunParameters,
    MotionStudyParameters,
)
from .com_utils import as_list, flag
from .face_selection import FaceEdgeSelector
from .io import _find_components

#: ``swDocumentTypes_e.swDocASSEMBLY``.
_ASSEMBLY = 2
#: ``swMotionStudyType_e.swMotionStudyTypePhysicalSimulation``: Basic Motion.
_BASIC_MOTION = 2
#: Motion Analysis, which needs SolidWorks Motion. The value is Anoymoboy's
#: (``motion_study.py`` ``MOTION_ANALYSIS``, commit 515fa381).
_MOTION_ANALYSIS = 4
#: ``CreateDefinition``'s ids for gravity and each motor.
_GRAVITY = 74
_MOTORS = {"linear": 77, "rotary": 78}
#: How often the solve is looked at, and how much longer than the study it may take.
_POLL_S = 0.05
_GRACE_S = 30.0
#: Read this far past a frame's time, so rounding can't fall to the one before.
_PAST_FRAME_S = 1e-4
_STUDY_METHODS = (
    "Activate",
    "Calculate",
    "CreateDefinition",
    "CreateFeature",
    "GetDuration",
    "GetMotionFeaturesCount",
    "SetDuration",
    "SetTime",
    "Stop",
)


class SolidWorksMotionMixin:
    """``create_motion_study``, ``add_motion_motor`` and ``measure_motion``."""

    def _motion_call(
        self, operation: str, build: Callable[[], dict[str, Any]]
    ) -> AdapterResult[dict[str, Any]]:
        """Run ``build`` on an open assembly."""
        adapter: Any = self

        def checked() -> dict[str, Any]:
            kind = adapter._get_attr_or_call(adapter.currentModel, "GetType")
            if kind != _ASSEMBLY:
                raise InputRefused(f"{operation} needs an assembly document.")
            return build()

        return cast(
            AdapterResult[dict[str, Any]], adapter._reference_call(operation, checked)
        )

    def _motion_manager(self) -> Any:
        """The assembly's ``IMotionStudyManager``."""
        adapter: Any = self
        extension = adapter.currentModel.Extension
        flag(adapter, extension, "GetMotionStudyManager")
        manager = extension.GetMotionStudyManager()
        flag(
            adapter,
            manager,
            "CreateMotionStudy",
            "GetMotionStudy",
            "GetMotionStudyNames",
        )
        return manager

    def _motion_study(self, name: str) -> Any:
        """The motion study named, made active.

        Raises:
            InputRefused: There is none, or it is an animation.
        """
        adapter: Any = self
        manager = self._motion_manager()
        names = [str(each) for each in as_list(manager.GetMotionStudyNames())]
        if name not in names:
            raise InputRefused(
                f"No motion study named '{name}'. There are: {', '.join(names)}."
            )
        study = manager.GetMotionStudy(name)
        flag(adapter, study, *_STUDY_METHODS)
        study.Activate()
        if int(study.StudyType) not in (_BASIC_MOTION, _MOTION_ANALYSIS):
            raise InputRefused(
                f"'{name}' is an animation, not Basic Motion or Motion Analysis. Make "
                "one with create_motion_study."
            )
        return study

    def _motion_components(self, names: list[str]) -> dict[str, Any]:
        """The components named, by name."""
        adapter: Any = self
        assembly = sw_type_info.flagged(adapter.currentModel, "IAssemblyDoc")
        return _find_components(adapter, assembly, names)

    async def create_motion_study(
        self, params: MotionStudyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Add a motion study, with gravity or without.

        Args:
            params: Its name, length, gravity and solver.

        Returns:
            AdapterResult[dict[str, Any]]: ``study``, ``duration_s``, ``gravity`` and
            ``analysis``.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            manager = self._motion_manager()
            names = [str(each) for each in as_list(manager.GetMotionStudyNames())]
            motion_rules.check_new_study(params.name, names)
            if params.analysis:
                adapter._load_motion_addin()
            solver = _MOTION_ANALYSIS if params.analysis else _BASIC_MOTION
            study = manager.CreateMotionStudy()
            flag(adapter, study, *_STUDY_METHODS)
            study.Name = params.name
            study.Activate()
            study.StudyType = solver
            study.SetDuration(params.duration_s)
            made = (int(study.StudyType), float(study.GetDuration()))
            if made[0] != solver or not math.isclose(
                made[1], params.duration_s, abs_tol=1e-6
            ):
                raise RuntimeError(
                    f"SolidWorks made the study with type and length {made}."
                )
            if params.gravity:
                gravity = study.CreateDefinition(_GRAVITY)
                gravity.Axis, gravity.ReverseDirection = motion_rules.GRAVITY[
                    params.gravity
                ]
                self._add_to_study(study, gravity, "gravity")
            return {
                "study": params.name,
                "duration_s": made[1],
                "gravity": params.gravity,
                "analysis": params.analysis,
            }

        return self._motion_call("create_motion_study", build)

    @staticmethod
    def _add_to_study(study: Any, definition: Any, what: str) -> None:
        """Add a feature. ``CreateFeature`` can hand back an older one, so they are counted.

        Raises:
            RuntimeError: The study holds no more features than before.
        """
        before = int(study.GetMotionFeaturesCount())
        study.CreateFeature(definition)
        if int(study.GetMotionFeaturesCount()) <= before:
            raise RuntimeError(f"SolidWorks did not add the {what} to the study.")

    async def add_motion_motor(
        self, params: MotionMotorParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Drive a component by one of its faces.

        Args:
            params: The study, the component's face and the motion.

        Returns:
            AdapterResult[dict[str, Any]]: The motor as given, without the unused inputs.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            motion_rules.check_motor(params)
            names = [params.component, *filter(None, [params.relative_to])]
            components = self._motion_components(names)
            driven = components[params.component]
            if driven.IsFixed():
                raise InputRefused(
                    f"'{params.component}' is fixed, so no motor can move it. Free it with "
                    "set_component_state, then mate it so only the motion is left."
                )
            study = self._motion_study(params.study)
            selector = FaceEdgeSelector(adapter)
            face = selector.face_at_point(
                selector.component_faces(driven), params.face_point
            )
            self._check_motor_face(params, face)
            motor = study.CreateDefinition(_MOTORS[params.motor_type])
            flag(
                adapter,
                motor,
                "ConstantSpeedMotor",
                "DistanceMotor",
                "OscillatingMotor",
            )
            motor.Location = face.handle
            motor.DirectionReference = face.handle
            if params.relative_to:
                motor.RelativeComponent = components[params.relative_to]
            self._set_motion(motor, params)
            self._add_to_study(study, motor, "motor")
            return params.model_dump(exclude_none=True)

        return self._motion_call("add_motion_motor", build)

    def _check_motor_face(self, params: MotionMotorParameters, face: Any) -> None:
        """Refuse a face the motor can't work on.

        Raises:
            InputRefused: A rotary motor needs a cylinder, a linear one a flat face.
        """
        if params.motor_type == "linear" and not face.is_planar:
            raise InputRefused(
                "A linear motor needs a flat face; it moves along its normal."
            )
        if params.motor_type == "rotary":
            adapter: Any = self
            flag(adapter, face.handle, "GetSurface")
            surface = face.handle.GetSurface()
            flag(adapter, surface, "Identity")
            if topology_rules.face_type(surface.Identity()) != "cylinder":
                raise InputRefused(
                    "A rotary motor needs a cylindrical face; it turns about its axis."
                )

    @staticmethod
    def _set_motion(motor: Any, params: MotionMotorParameters) -> None:
        """Give the motor its motion, in SI units; a negative one runs in reverse."""
        rotary = params.motor_type == "rotary"
        size = params.speed if params.motion == "constant" else params.distance
        amount = abs(size or 0.0)
        if params.motion == "constant":
            motor.ConstantSpeedMotor(
                amount * 2 * math.pi / 60 if rotary else amount / 1000.0
            )
        else:
            amount = math.radians(amount) if rotary else amount / 1000.0
            if params.motion == "distance":
                motor.DistanceMotor(amount, params.start_s or 0.0, params.duration_s)
            else:
                motor.OscillatingMotor(amount, params.frequency_hz)
        if (size or 0.0) < 0:
            motor.ReverseDirection = True

    async def measure_motion(
        self, params: MotionRunParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Solve a study and follow components through it.

        Args:
            params: The study, the components and the point followed on each.

        Returns:
            AdapterResult[dict[str, Any]]: ``study``, ``duration_s`` and, by name,
            ``components`` as ``motion_rules.follow`` gives them.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            components = self._motion_components(params.components)
            study = self._motion_study(params.study)
            duration = float(study.GetDuration())
            if duration > motion_rules.MAX_DURATION_S:
                raise InputRefused(
                    f"The study is {duration:g} s long and solves in real time; at most "
                    f"{motion_rules.MAX_DURATION_S:g} s can be run."
                )
            if not study.Calculate():
                raise RuntimeError(f"SolidWorks could not solve '{params.study}'.")
            self._wait_until_solved(study, duration)
            analysis = int(study.StudyType) == _MOTION_ANALYSIS
            times = motion_rules.frame_times(duration, analysis)
            placed: dict[str, list[list[float]]] = {name: [] for name in components}
            for time_s in times:
                study.SetTime(min(time_s + _PAST_FRAME_S, duration))
                for name, component in components.items():
                    placed[name].append(
                        [float(v) for v in component.Transform2.ArrayData]
                    )
            adapter._attempt(lambda: study.SetTime(0.0))
            return {
                "study": params.study,
                "duration_s": duration,
                "analysis": analysis,
                "components": {
                    name: motion_rules.follow(
                        transforms, times, params.point, params.samples
                    )
                    for name, transforms in placed.items()
                },
            }

        return self._motion_call("measure_motion", build)

    def _wait_until_solved(self, study: Any, duration: float) -> None:
        """Wait for the solve: ``Calculate`` returns before it, and frames read while it
        runs are out of order.

        Raises:
            RuntimeError: It didn't end in time.
        """
        adapter: Any = self
        deadline = time.monotonic() + duration + _GRACE_S
        while adapter._get_attr_or_call(study, "IsPlaying"):
            if time.monotonic() > deadline:
                adapter._attempt(lambda: study.Stop())
                raise RuntimeError("SolidWorks was still solving the motion study.")
            time.sleep(_POLL_S)
