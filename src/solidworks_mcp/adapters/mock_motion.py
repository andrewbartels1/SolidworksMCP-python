"""The mock adapter's motion studies: motors and free fall, by hand formula."""

from __future__ import annotations

import math
from typing import Any

from ..exceptions import InputRefused
from . import motion_rules
from .base import (
    AdapterResult,
    MotionMotorParameters,
    MotionRunParameters,
    MotionStudyParameters,
)


class MockMotionMixin:
    """What ``solidworks.motion`` does, in memory."""

    def _motion_studies(self) -> dict[str, dict[str, Any]]:
        """The open assembly's studies, by name.

        Raises:
            InputRefused: The open document isn't an assembly.
        """
        adapter: Any = self
        if adapter._current_model.type != "Assembly":
            raise InputRefused("A motion study needs an assembly document.")
        studies: dict[str, dict[str, Any]] = adapter.__dict__.setdefault(
            "_motion", {}
        ).setdefault(adapter._current_model.name, {})
        return studies

    def _mock_study(self, name: str, components: list[str]) -> dict[str, Any]:
        """A study by name, once every component is known to exist.

        Raises:
            InputRefused: There is no such study or component.
        """
        adapter: Any = self
        studies = self._motion_studies()
        if name not in studies:
            raise InputRefused(f"No motion study named '{name}'.")
        for component in components:
            if component not in adapter._components:
                raise InputRefused(f"No component named '{component}'.")
        return studies[name]

    async def create_motion_study(
        self, params: MotionStudyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: remember the study.

        Args:
            params: The study.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            studies = self._motion_studies()
            motion_rules.check_new_study(params.name, list(studies))
            studies[params.name] = {"params": params, "motors": {}}
            return {
                "study": params.name,
                "duration_s": params.duration_s,
                "gravity": params.gravity,
                "analysis": params.analysis,
            }

        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(build)
        return result

    async def add_motion_motor(
        self, params: MotionMotorParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: remember the motor.

        Args:
            params: The motor.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            motion_rules.check_motor(params)
            names = [params.component, *filter(None, [params.relative_to])]
            study = self._mock_study(params.study, names)
            study["motors"][params.component] = params
            return params.model_dump(exclude_none=True)

        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(build)
        return result

    async def measure_motion(
        self, params: MotionRunParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: motors turn about or slide along z; the rest falls.

        Args:
            params: The study and what to follow.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            study = self._mock_study(params.study, params.components)
            made: MotionStudyParameters = study["params"]
            times = motion_rules.frame_times(made.duration_s, made.analysis)
            return {
                "study": params.study,
                "duration_s": made.duration_s,
                "analysis": made.analysis,
                "components": {
                    name: motion_rules.follow(
                        [
                            _placed(study["motors"].get(name), made.gravity, t)
                            for t in times
                        ],
                        times,
                        params.point,
                        params.samples,
                    )
                    for name in params.components
                },
            }

        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(build)
        return result


def _placed(
    motor: MotionMotorParameters | None, gravity: str | None, time_s: float
) -> list[float]:
    """A component's transform at a time: driven by its motor, or falling."""
    angle, origin = 0.0, [0.0, 0.0, 0.0]
    if motor is not None:
        travel = motion_rules.motor_travel(motor, time_s)
        if motor.motor_type == "rotary":
            angle = math.radians(travel)
        else:
            origin[2] = travel / 1000.0
    elif gravity:
        axis, reverse = motion_rules.GRAVITY[gravity]
        fallen = motion_rules.GRAVITY_M_S2 * time_s**2 / 2
        origin[axis] = -fallen if reverse else fallen
    cos, sin = math.cos(angle), math.sin(angle)
    return [cos, sin, 0.0, -sin, cos, 0.0, 0.0, 0.0, 1.0, *origin]
