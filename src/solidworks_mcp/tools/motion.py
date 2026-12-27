"""Tools that move a mechanism: a Basic Motion study, its motors, and where things go."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from pydantic import Field

from ..adapters.base import (
    MotionMotorParameters,
    MotionRunParameters,
    MotionStudyParameters,
    SolidWorksAdapter,
)
from ..adapters.motion_rules import MAX_DURATION_S
from .document_target import DocumentInput
from .input_compat import CompatInput
from .tool_boundary import (
    normalize_input,
    require_capability,
    require_success,
    with_tool_boundary,
)

Point = Annotated[list[float], Field(min_length=3, max_length=3)]


class CreateMotionStudyInput(CompatInput, DocumentInput):
    """Input schema for a new motion study.

    Attributes:
        name (str): The study's name.
        duration_s (float): Its length.
        gravity (str | None): The axis things fall along.
        analysis (bool): Motion Analysis instead of Basic Motion.
    """

    name: str = Field(min_length=1, description="The new study's name")
    duration_s: float = Field(
        default=1.0,
        ge=0.1,
        le=MAX_DURATION_S,
        description="Length, seconds (at most 30: it solves in real time)",
    )
    gravity: Literal["-x", "+x", "-y", "+y", "-z", "+z"] | None = Field(
        default=None,
        description="Assembly axis things fall along, usually -y; omit for none",
    )
    analysis: bool = Field(
        default=False,
        description="Motion Analysis, for forces and springs: needs SolidWorks Motion "
        "(license:motion), and its numbers are notional at best. Off: Basic Motion",
    )


class AddMotionMotorInput(CompatInput, DocumentInput):
    """Input schema for a motor.

    Attributes:
        study (str): The motion study.
        component (str): The component driven.
        face_point (list[float]): A point on its face.
        motor_type (Literal): ``rotary`` or ``linear``.
        motion (Literal): The kind of motion.
        speed (float | None): For ``constant``.
        distance (float | None): For ``distance`` and ``oscillating``.
        start_s (float | None): For ``distance``.
        duration_s (float | None): For ``distance``.
        frequency_hz (float | None): For ``oscillating``.
        relative_to (str | None): Another component.
    """

    study: str = Field(description="The study, from create_motion_study")
    component: str = Field(description="The component to drive, e.g. 'wheel-1'")
    face_point: Point = Field(
        description="[x, y, z] in mm on its face, in the component's own coordinates: "
        "cylindrical for rotary (turns about it), flat for linear (moves along its normal)"
    )
    motor_type: Literal["rotary", "linear"] = Field(
        default="rotary", description="Turn or slide"
    )
    motion: Literal["constant", "distance", "oscillating"] = Field(
        default="constant",
        description="constant speed; a distance, then held; or a swing out and back",
    )
    speed: float | None = Field(
        default=None,
        description="constant: rpm (at most 400) or mm/s; negative reverses",
    )
    distance: float | None = Field(
        default=None,
        description="distance, oscillating: degrees or mm from the start; negative reverses",
    )
    start_s: float | None = Field(
        default=None, ge=0, description="distance: when it starts, s (default 0)"
    )
    duration_s: float | None = Field(
        default=None, gt=0, description="distance: how long it takes, s"
    )
    frequency_hz: float | None = Field(
        default=None, gt=0, description="oscillating: swings a second (at most 2)"
    )
    relative_to: str | None = Field(
        default=None,
        description="Component the motion is relative to; default the assembly. If it moves too, this "
        "starts up to 1/16 s late",
    )


class MeasureMotionInput(CompatInput, DocumentInput):
    """Input schema for solving a study.

    Attributes:
        study (str): The motion study.
        components (list[str]): What to follow.
        point (list[float]): The point followed on each.
        samples (int): The most frames to return.
    """

    study: str = Field(description="The study, from create_motion_study")
    components: list[str] = Field(
        min_length=1, description="Components to follow, as list_components names them"
    )
    point: Point = Field(
        default_factory=lambda: [0.0, 0.0, 0.0],
        description="[x, y, z] in mm followed on each, in its own coordinates (default its origin)",
    )
    samples: int = Field(
        default=20, ge=2, le=500, description="Most frames to return for each"
    )


async def register_motion_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: dict[str, Any]
) -> int:
    """Register the motion tools.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The SolidWorks adapter.
        config (dict[str, Any]): Server configuration.

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp)

    @mcp.tool()
    async def create_motion_study(
        input_data: CreateMotionStudyInput,
    ) -> dict[str, Any]:
        """Add a motion study to the open assembly, to see a mechanism move.

        Parts move as their mates allow; fixed ones stay. Then `add_motion_motor` and
        `measure_motion`. It is SolidWorks's Basic Motion, which needs no extra licence
        and gets gravity and motors right. Springs, forces, torques and dampers need
        `analysis`: SolidWorks Motion. Needs: an open assembly. Changes: adds a study.
        Returns: `study`, `duration_s`, `gravity` and `analysis`.

        Args:
            input_data: `name`; optional `duration_s`, `gravity` and `analysis`.

        Returns:
            dict[str, Any]: The study.
        """
        input_data = normalize_input(input_data, CreateMotionStudyInput)
        require_capability(
            adapter, "create_motion_study", "Active adapter can't make motion studies"
        )
        params = MotionStudyParameters(
            **input_data.model_dump(include=set(MotionStudyParameters.model_fields))
        )
        result = await adapter.create_motion_study(params)
        require_success(result, context="Failed to create the motion study")
        return {
            "status": "success",
            "message": f"Motion study '{params.name}' made, {params.duration_s:g} s long",
            **(result.data or {}),
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def add_motion_motor(input_data: AddMotionMotorInput) -> dict[str, Any]:
        """Add a rotary or linear motor to a motion study, by a point on a component's face.

        `constant` needs `speed`; `distance` needs `distance` and `duration_s`;
        `oscillating` needs `distance` and `frequency_hz`. Leave the component only the
        freedom the motor drives: a concentric and a coincident mate make a hinge. Needs:
        a study from `create_motion_study` and a component that isn't fixed. Changes:
        adds a motor to the study. Returns: `motor`, as set.

        Args:
            input_data: `study`, `component`, `face_point` and the motion.

        Returns:
            dict[str, Any]: The motor.
        """
        input_data = normalize_input(input_data, AddMotionMotorInput)
        require_capability(
            adapter, "add_motion_motor", "Active adapter can't add motors"
        )
        params = MotionMotorParameters(
            **input_data.model_dump(include=set(MotionMotorParameters.model_fields))
        )
        result = await adapter.add_motion_motor(params)
        require_success(result, context="Failed to add the motor")
        return {
            "status": "success",
            "message": f"A {params.motor_type} motor drives {params.component}",
            "motor": result.data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def measure_motion(input_data: MeasureMotionInput) -> dict[str, Any]:
        """Solve a motion study and return where components went over time.

        It solves in real time: a 5 s study takes about 5 s. There are 16 frames a
        second (25 in Motion Analysis); check one against a hand value, such as 6 degrees a second for each rpm.
        Needs: a study from `create_motion_study`. Changes: the study's results only; the
        model returns to its start. Returns: `components`, each with `displacement_mm`,
        `path_length_mm`, `rotation_deg` about `rotation_axis`, and `frames` (`time_s`,
        `position_mm` in the assembly, `rotation_deg`).

        Args:
            input_data: `study` and `components`; optional `point` and `samples`.

        Returns:
            dict[str, Any]: The motion of each component.
        """
        input_data = normalize_input(input_data, MeasureMotionInput)
        require_capability(
            adapter, "measure_motion", "Active adapter can't measure motion"
        )
        params = MotionRunParameters(
            **input_data.model_dump(include=set(MotionRunParameters.model_fields))
        )
        result = await adapter.measure_motion(params)
        require_success(result, context="Failed to run the motion study")
        return {
            "status": "success",
            "message": f"Solved '{params.study}'",
            **(result.data or {}),
            "execution_time": result.execution_time,
        }

    return 3
