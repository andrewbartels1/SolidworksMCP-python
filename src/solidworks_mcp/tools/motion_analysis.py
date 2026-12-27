"""Springs, forces, torques and dampers in Motion Analysis: experimental.

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave and
with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``tools/simulation.py`` @ 1671cee5. ``adapters/solidworks/motion_analysis.py``
credits each SolidWorks call to its commit.

They need SolidWorks Motion, which the licence we test with refuses, so their
numbers are notional at best; ``support_levels.py`` says so on every tool.
"""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from pydantic import Field

from ..adapters.base import SolidWorksAdapter
from .document_target import DocumentInput
from .input_compat import CompatInput
from .simulation import Point, call_study_operation
from .tool_boundary import normalize_input, with_tool_boundary

_STUDY = "A create_motion_study study with analysis on"
_POINT = "[x, y, z] in mm on its {face}, in the component's own coordinates"


class _BetweenInput(CompatInput, DocumentInput):
    """What a spring and a damper share: two components.

    Attributes:
        study (str): The motion study.
        component_a (str): One end.
        face_point_a (list[float]): A point on its face.
        component_b (str): The other end.
        face_point_b (list[float]): A point on its face.
    """

    study: str = Field(description=_STUDY)
    component_a: str = Field(description="The component at one end")
    face_point_a: Point = Field(description=_POINT.format(face="face"))
    component_b: str = Field(description="The component at the other end")
    face_point_b: Point = Field(description=_POINT.format(face="face"))


class AddMotionSpringInput(_BetweenInput):
    """Input schema for a spring.

    Attributes:
        stiffness_n_mm (float): How stiff.
        free_length_mm (float): Its length at rest.
    """

    stiffness_n_mm: float = Field(gt=0, description="Stiffness, N/mm")
    free_length_mm: float = Field(
        gt=0, description="Length with no force in it, mm; shorter than the gap pulls"
    )


class AddMotionDamperInput(_BetweenInput):
    """Input schema for a damper.

    Attributes:
        damping_n_s_mm (float): How strong.
    """

    damping_n_s_mm: float = Field(gt=0, description="N for each mm/s of closing speed")


class _OnFaceInput(CompatInput, DocumentInput):
    """What a force and a torque share: one component.

    Attributes:
        study (str): The motion study.
        component (str): What it acts on.
    """

    study: str = Field(description=_STUDY)
    component: str = Field(description="The component it acts on")


class AddMotionForceInput(_OnFaceInput):
    """Input schema for a force.

    Attributes:
        face_point (list[float]): A point on a flat face.
        force_n (float): Its size.
    """

    face_point: Point = Field(description=_POINT.format(face="flat face"))
    force_n: float = Field(description="N out of the face; negative pushes into it")


class AddMotionTorqueInput(_OnFaceInput):
    """Input schema for a torque.

    Attributes:
        face_point (list[float]): A point on a cylindrical face.
        torque_n_m (float): Its size.
    """

    face_point: Point = Field(description=_POINT.format(face="cylindrical face"))
    torque_n_m: float = Field(description="N.m; negative turns the other way")


async def register_motion_analysis_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: dict[str, Any]
) -> int:
    """Register the Motion Analysis tools.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The SolidWorks adapter.
        config (dict[str, Any]): Server configuration.

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp)

    @mcp.tool()
    async def add_motion_spring(input_data: AddMotionSpringInput) -> dict[str, Any]:
        """Join two components with a linear spring in a Motion Analysis study.

        Then read the movement with `measure_motion`. Needs: a study made by
        `create_motion_study` with `analysis` on, and a licence with SolidWorks Motion.
        Changes: adds a spring to the study. Returns: `data` with the spring, as given.

        Args:
            input_data: `study`, the two components and face points,
                `stiffness_n_mm` and `free_length_mm`.

        Returns:
            dict[str, Any]: The spring.
        """
        data = normalize_input(input_data, AddMotionSpringInput)
        done = f"A spring joins {data.component_a} and {data.component_b}"
        return await call_study_operation(adapter, "add_motion_spring", data, done)

    @mcp.tool()
    async def add_motion_force(input_data: AddMotionForceInput) -> dict[str, Any]:
        """Push or pull a component with a steady force in a Motion Analysis study.

        Then read the movement with `measure_motion`: with nothing in the way it should
        be force times time squared over twice the mass. Needs: a study made by
        `create_motion_study` with `analysis` on, and a licence with SolidWorks Motion.
        Changes: adds a force to the study. Returns: `data` with the force, as given.

        Args:
            input_data: `study`, `component`, `face_point` and `force_n`.

        Returns:
            dict[str, Any]: The force.
        """
        data = normalize_input(input_data, AddMotionForceInput)
        done = f"{data.force_n:g} N acts on {data.component}"
        return await call_study_operation(adapter, "add_motion_force", data, done)

    @mcp.tool()
    async def add_motion_torque(input_data: AddMotionTorqueInput) -> dict[str, Any]:
        """Turn a component with a steady torque in a Motion Analysis study.

        It turns about the cylindrical face's axis; for a set speed use
        `add_motion_motor`. Needs: a study made by `create_motion_study` with `analysis`
        on, and a licence with SolidWorks Motion. Changes: adds a torque to the study.
        Returns: `data` with the torque, as given.

        Args:
            input_data: `study`, `component`, `face_point` and `torque_n_m`.

        Returns:
            dict[str, Any]: The torque.
        """
        data = normalize_input(input_data, AddMotionTorqueInput)
        done = f"{data.torque_n_m:g} N.m acts on {data.component}"
        return await call_study_operation(adapter, "add_motion_torque", data, done)

    @mcp.tool()
    async def add_motion_damper(input_data: AddMotionDamperInput) -> dict[str, Any]:
        """Slow two components' movement with a linear damper in a Motion Analysis study.

        Its force grows with their speed towards each other. Needs: a study made by
        `create_motion_study` with `analysis` on, and a licence with SolidWorks Motion.
        Changes: adds a damper to the study. Returns: `data` with the damper, as given.

        Args:
            input_data: `study`, the two components and face points, and
                `damping_n_s_mm`.

        Returns:
            dict[str, Any]: The damper.
        """
        data = normalize_input(input_data, AddMotionDamperInput)
        done = f"A damper joins {data.component_a} and {data.component_b}"
        return await call_study_operation(adapter, "add_motion_damper", data, done)

    return 4
