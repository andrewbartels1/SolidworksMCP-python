"""Springs, forces, torques and dampers in a Motion Analysis study.

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/motion_study.py``. The comments below name the commit each
SolidWorks call comes from. The author measured them on SolidWorks 2025. They
have not run here: the licence we test with refuses Motion Analysis, and Basic
Motion takes the same features and gets them wrong (pitfall #50), so these
refuse a Basic Motion study.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from ...exceptions import InputRefused
from .. import topology_rules
from ..base import AdapterResult
from .com_utils import flag
from .face_selection import FaceEdgeSelector, FaceInfo
from .simulation_support import LOADED, addin_refusal, load_addin

#: The SolidWorks Motion add-in, in the install folder (@ 510c944f).
_ADDIN = "cmotionsw.dll"
#: ``CreateDefinition``'s ids: force and spring @ fcb25415, torque and damper
#: @ 8fb35d08.
_FORCE, _TORQUE, _SPRING, _DAMPER = 75, 76, 79, 83
#: ``swMotionStudyType_e``: Motion Analysis (@ 515fa381).
_MOTION_ANALYSIS = 4


class SolidWorksMotionAnalysisMixin:
    """``add_motion_spring``, ``_force``, ``_torque`` and ``_damper``."""

    def _load_motion_addin(self) -> None:
        """Load the SolidWorks Motion add-in, before a study is made for it.

        Raises:
            RuntimeError: SolidWorks refused it, usually for its licence.
        """
        # From motion_study.py:load_motion_addin @ 510c944f: a study only takes
        # StudyType 4 once ISldWorks.LoadAddIn has loaded cmotionsw.dll, which
        # sits beside ISldWorks.GetExecutablePath.
        reason = addin_refusal(self)
        if reason is None:
            _dll, code = load_addin(self, _ADDIN)
            if code not in LOADED:
                reason = f"the add-in did not load (LoadAddIn gave {code})"
        if reason is not None:
            raise RuntimeError(
                f"SOLIDWORKS Motion is not available: {reason}. It comes with SolidWorks Premium and "
                "SolidWorks Simulation, not with Makers. Leave 'analysis' off to use "
                "Basic Motion."
            )

    def _analysis_study(self, name: str) -> Any:
        """The Motion Analysis study named.

        Raises:
            InputRefused: There is none, or it is Basic Motion.
        """
        adapter: Any = self
        study = adapter._motion_study(name)
        if int(study.StudyType) != _MOTION_ANALYSIS:
            raise InputRefused(
                f"'{name}' is Basic Motion, which gets springs, forces, torques and "
                "dampers wrong. Make the study with create_motion_study, 'analysis' on."
            )
        return study

    def _motion_face(self, component: str, point: list[float]) -> FaceInfo:
        """A component's face at a point in its own coordinates."""
        adapter: Any = self
        found = adapter._motion_components([component])[component]
        selector = FaceEdgeSelector(adapter)
        return selector.face_at_point(selector.component_faces(found), point)

    def _add_to_analysis(
        self,
        operation: str,
        study: str,
        kind: int,
        values: dict[str, float],
        fill: Callable[[Any], None],
        reply: dict[str, Any],
    ) -> AdapterResult[dict[str, Any]]:
        """Define a feature, check SolidWorks took its values, and add it.

        Args:
            operation: The tool.
            study: The study.
            kind: The feature's ``CreateDefinition`` id.
            values: Its properties, in SI units.
            fill: Gives it its faces.
            reply: What to answer.

        Returns:
            AdapterResult[dict[str, Any]]: ``reply``.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            target = self._analysis_study(study)
            data = target.CreateDefinition(kind)
            fill(data)
            for name, value in values.items():
                setattr(data, name, value)
                # The author reads each value back before CreateFeature.
                read = adapter._attempt(lambda n=name: float(getattr(data, n)))
                if read is None or not math.isclose(read, value, rel_tol=1e-9):
                    raise RuntimeError(f"SolidWorks set {name} to {read}, not {value}.")
            adapter._add_to_study(target, data, operation.removeprefix("add_motion_"))
            return reply

        result: AdapterResult[dict[str, Any]] = adapter._motion_call(operation, build)
        return result

    def _between(self, ends: list[tuple[str, list[float]]]) -> Callable[[Any], None]:
        """Join a spring or damper to a face of each of two components."""
        adapter: Any = self

        def fill(data: Any) -> None:
            if ends[0][0] == ends[1][0]:
                raise InputRefused("component_a and component_b must differ.")
            faces = [self._motion_face(name, point).handle for name, point in ends]
            # From motion_study.py:add_motion_spring @ fcb25415:
            # ISimulationLinearSpringFeatureData.SetEndPoints takes the two faces;
            # ISimulationDamperFeatureData has the same method (@ 8fb35d08).
            flag(adapter, data, "SetEndPoints")
            data.SetEndPoints(faces[0], faces[1])

        return fill

    def _acting(
        self, component: str, point: list[float], cylinder: bool, reverse: bool
    ) -> Callable[[Any], None]:
        """Put a force on a flat face, or a torque on a cylindrical one."""
        adapter: Any = self

        def fill(data: Any) -> None:
            face = self._motion_face(component, point)
            if cylinder:
                flag(adapter, face.handle, "GetSurface")
                surface = face.handle.GetSurface()
                flag(adapter, surface, "Identity")
                fits = topology_rules.face_type(surface.Identity()) == "cylinder"
            else:
                fits = face.is_planar
            if not fits:
                raise InputRefused(
                    "A torque needs a cylindrical face; it turns about its axis."
                    if cylinder
                    else "A force needs a flat face; it acts along its normal."
                )
            # From motion_study.py:add_motion_force @ fcb25415 and
            # add_motion_torque @ 8fb35d08 (ISimulationForceFeatureData): the face
            # is both ActionLocation and ActionDirection; ActionType 0 is action
            # only, ForceFunctionType 0 a constant.
            data.ActionLocation = face.handle
            data.ActionDirection = face.handle
            data.ActionType = 0
            data.ForceFunctionType = 0
            if reverse:
                data.ReverseDirection = True

        return fill

    async def add_motion_spring(
        self,
        study: str,
        component_a: str,
        face_point_a: list[float],
        component_b: str,
        face_point_b: list[float],
        stiffness_n_mm: float,
        free_length_mm: float,
    ) -> AdapterResult[dict[str, Any]]:
        """Join two components with a linear spring.

        Args:
            study: The Motion Analysis study.
            component_a: One component.
            face_point_a: A point on its face, mm in its own coordinates.
            component_b: The other component.
            face_point_b: A point on its face.
            stiffness_n_mm: The spring's stiffness.
            free_length_mm: Its length with no force in it.

        Returns:
            AdapterResult[dict[str, Any]]: The spring, as given.
        """
        # From motion_study.py:add_motion_spring @ fcb25415: SpringConstant is in
        # N/m and FreeLength in m, 0 unless set (not the gap between the faces).
        return self._add_to_analysis(
            "add_motion_spring",
            study,
            _SPRING,
            {
                "SpringConstant": stiffness_n_mm * 1000.0,
                "FreeLength": free_length_mm / 1000.0,
            },
            self._between([(component_a, face_point_a), (component_b, face_point_b)]),
            {
                "study": study,
                "components": [component_a, component_b],
                "stiffness_n_mm": stiffness_n_mm,
                "free_length_mm": free_length_mm,
            },
        )

    async def add_motion_force(
        self, study: str, component: str, face_point: list[float], force_n: float
    ) -> AdapterResult[dict[str, Any]]:
        """Push a component along a flat face's outward normal.

        Args:
            study: The Motion Analysis study.
            component: The component.
            face_point: A point on its face, mm in its own coordinates.
            force_n: The force; negative pulls.

        Returns:
            AdapterResult[dict[str, Any]]: The force, as given.
        """
        # From motion_study.py:add_motion_force @ fcb25415: FunctionConstantValue
        # is in N and positive; ReverseDirection turns it round.
        return self._add_to_analysis(
            "add_motion_force",
            study,
            _FORCE,
            {"FunctionConstantValue": abs(force_n)},
            self._acting(component, face_point, False, force_n < 0),
            {"study": study, "component": component, "force_n": force_n},
        )

    async def add_motion_torque(
        self, study: str, component: str, face_point: list[float], torque_n_m: float
    ) -> AdapterResult[dict[str, Any]]:
        """Turn a component about a cylindrical face's axis.

        Args:
            study: The Motion Analysis study.
            component: The component.
            face_point: A point on its face, mm in its own coordinates.
            torque_n_m: The torque; negative turns the other way.

        Returns:
            AdapterResult[dict[str, Any]]: The torque, as given.
        """
        # From motion_study.py:add_motion_torque @ 8fb35d08: the same data as a
        # force, FunctionConstantValue in N.m.
        return self._add_to_analysis(
            "add_motion_torque",
            study,
            _TORQUE,
            {"FunctionConstantValue": abs(torque_n_m)},
            self._acting(component, face_point, True, torque_n_m < 0),
            {"study": study, "component": component, "torque_n_m": torque_n_m},
        )

    async def add_motion_damper(
        self,
        study: str,
        component_a: str,
        face_point_a: list[float],
        component_b: str,
        face_point_b: list[float],
        damping_n_s_mm: float,
    ) -> AdapterResult[dict[str, Any]]:
        """Join two components with a linear damper.

        Args:
            study: The Motion Analysis study.
            component_a: One component.
            face_point_a: A point on its face, mm in its own coordinates.
            component_b: The other component.
            face_point_b: A point on its face.
            damping_n_s_mm: The damping.

        Returns:
            AdapterResult[dict[str, Any]]: The damper, as given.
        """
        # From motion_study.py:add_motion_damper @ 8fb35d08: DampingConstant is in
        # N.s/m.
        return self._add_to_analysis(
            "add_motion_damper",
            study,
            _DAMPER,
            {"DampingConstant": damping_n_s_mm * 1000.0},
            self._between([(component_a, face_point_a), (component_b, face_point_b)]),
            {
                "study": study,
                "components": [component_a, component_b],
                "damping_n_s_mm": damping_n_s_mm,
            },
        )
