"""Modeling tools for SolidWorks MCP Server.

Provides tools for creating and manipulating SolidWorks models, including parts,
assemblies, drawings, and features like extrusions, revolves, etc.
"""

import re
from typing import Any, Literal, cast

from fastmcp import FastMCP
from pydantic import BaseModel, Field, model_validator

from ..adapters.base import (
    AdapterResult,
    ExtrusionParameters,
    HelixParameters,
    LoftParameters,
    RevolveParameters,
    SolidWorksAdapter,
    SweepParameters,
)
from ..adapters.entity_ids import Pick
from .dimension_values import DimensionValue
from .document_target import DocumentInput
from .entity_picks import id_field, pick, require_one_pick
from .input_compat import CompatInput
from .tool_boundary import (
    normalize_input,
    require_capability,
    require_success,
    with_tool_boundary,
)

# Input schemas using Python 3.14 built-in types


def _result_value(data: Any, *keys: str, default: Any = None) -> Any:
    """Build internal result value.

    Args:
        data (Any): The data value.
        *keys (str): Additional positional arguments forwarded to the call.
        default (Any): Fallback value returned when the operation fails. Defaults to None.

    Returns:
        Any: The result produced by the operation.
    """
    if isinstance(data, dict):
        for key in keys:
            if key in data and data[key] is not None:
                return data[key]
        return default

    for key in keys:
        if hasattr(data, key):
            value = getattr(data, key)
            if value is not None:
                return value
    return default


async def _read_summary(adapter: Any) -> AdapterResult[dict[str, Any]] | None:
    """Read the geometry summary, or ``None`` if the adapter has no such read.

    Args:
        adapter: The active adapter.

    Returns:
        AdapterResult[dict[str, Any]] | None: The summary result.
    """
    reader = getattr(adapter, "get_model_geometry_summary", None)
    if reader is None:
        return None
    result: AdapterResult[dict[str, Any]] = await reader()
    return result


def _box_size(summary: dict[str, Any]) -> Any:
    """Return a summary's bounding-box size ``[x, y, z]``, or ``None``."""
    box = summary.get("bounding_box_mm")
    return box.get("size") if isinstance(box, dict) else None


def _attach_measured_change(
    reply: dict[str, Any],
    before: AdapterResult[dict[str, Any]] | None,
    after: AdapterResult[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Add the feature's measured volume and size change to its reply.

    Best-effort: when the "before" read failed (or the adapter has none) the
    reply is returned unchanged; anything else unmeasurable is ``None`` with a
    ``note``. A feature that succeeded without changing the volume gets a
    ``warning``, since that is how SolidWorks reports a silent no-op.

    Args:
        reply: The feature tool's success reply.
        before: Summary read before the feature.
        after: Summary read after the feature.

    Returns:
        dict[str, Any]: ``reply``, with ``measured_change`` when measurable.
    """
    if before is None or not before.is_success:
        return reply
    old = before.data or {}
    new = (after.data or {}) if after is not None and after.is_success else None
    volume_before = old.get("volume_mm3")
    volume_after = new.get("volume_mm3") if new is not None else None
    numbers = (int, float)
    delta = (
        round(volume_after - volume_before, 4)
        if isinstance(volume_before, numbers) and isinstance(volume_after, numbers)
        else None
    )
    change: dict[str, Any] = {
        "volume_before_mm3": volume_before,
        "volume_after_mm3": volume_after,
        "volume_delta_mm3": delta,
        "bounding_box_before_mm": _box_size(old),
        "bounding_box_after_mm": _box_size(new) if new is not None else None,
        "solid_body_count_before": old.get("solid_body_count"),
        "solid_body_count_after": (
            new.get("solid_body_count") if new is not None else None
        ),
    }
    if new is None:
        error = after.error if after is not None else None
        change["note"] = f"Could not read the model after the feature: {error}"
    elif delta is None:
        change["note"] = "Volume is not determinable with the active adapter"
    reply["measured_change"] = change
    if delta == 0:
        reply["warning"] = (
            "The feature reported success but changed no volume; SolidWorks "
            "may have accepted it without doing anything. Check the sketch, "
            "the direction and the depth."
        )
    return reply


class OpenModelInput(BaseModel):
    """Input schema for opening a SolidWorks model.

    Attributes:
        file_path (str): The file path value.
    """

    file_path: str = Field(
        description="Full path to the SolidWorks file (.sldprt, .sldasm, .slddrw)"
    )


class CreatePartInput(CompatInput):
    """Input schema for creating a new SolidWorks part.

    Attributes:
        material (str | None): The material value.
        name (str): The name value.
        template (str | None): The template value.
        units (str | None): The units value.
    """

    name: str = Field(
        description=(
            "A label for your own reference; SolidWorks names the new part "
            "itself (Part1, ...) and the file takes the name of the path "
            "you save it to with save_part"
        )
    )
    template: str | None = Field(
        default=None,
        description=(
            "Part template (.prtdot) path; omit to use the SolidWorks default"
        ),
    )
    units: str | None = Field(default=None, description="Document units")
    material: str | None = Field(default=None, description="Material name")

    def model_post_init(self, __context: Any) -> None:
        """Provide model post init support for the create part input.

        Args:
            __context (Any): The context value.

        Returns:
            None: None.

        Raises:
            ValueError: Name is required.
        """
        if not self.name.strip():
            raise ValueError("name is required")


class CreateExtrusionInput(CompatInput, DocumentInput):
    """Input schema for creating an extrusion feature.

    Attributes:
        both_directions (bool): The both directions value.
        depth (float): The depth value.
        draft_angle (float): The draft angle value.
        end_condition (str): The end condition value.
        merge_result (bool): The merge result value.
        reverse (bool | None): The reverse value.
        reverse_direction (bool): The reverse direction value.
        sketch_name (str | None): The sketch to extrude; None for the last closed.
        thin_feature (bool): The thin feature value.
        thin_thickness (float | None): The thin thickness value.
        thin_side (str): The side a thin wall grows on.
    """

    sketch_name: str | None = Field(
        default=None,
        description=(
            'Sketch to use, by its name in the feature tree (e.g. "Sketch2"); omit to use the sketch `exit_sketch` closed last'
        ),
    )
    depth: float = Field(description="Extrusion depth in millimeters")
    reverse: bool | None = Field(default=None, description="Reverse direction alias")
    draft_angle: float = Field(default=0.0, description="Draft angle in degrees")
    reverse_direction: bool = Field(
        default=False, description="Reverse extrusion direction"
    )
    both_directions: bool = Field(
        default=False,
        description=(
            "Extrude symmetrically about the sketch plane (mid-plane): `depth` is "
            "the total thickness, half on each side"
        ),
    )
    thin_feature: bool = Field(
        default=False,
        description=(
            "Make a thin wall of `thin_thickness` from the sketch's outline; the "
            "sketch may be an open chain (a bent plate's centreline)"
        ),
    )
    thin_thickness: float | None = Field(
        default=None, description="Wall thickness in mm; required with thin_feature"
    )
    thin_side: Literal["one_side", "other_side", "mid_plane"] = Field(
        default="one_side",
        description=(
            "Which side of the sketch line the thin wall grows on: one_side, "
            "other_side, or mid_plane (half each side)"
        ),
    )
    end_condition: str = Field(default="Blind", description="End condition type")
    merge_result: bool = Field(default=True, description="Merge with existing geometry")

    def model_post_init(self, __context: Any) -> None:
        """Provide model post init support for the create extrusion input.

        Args:
            __context (Any): The context value.

        Returns:
            None: None.

        Raises:
            ValueError: A non-positive depth, or a thin wall without thickness.
        """
        if self.depth <= 0:
            raise ValueError("depth must be positive")
        if self.reverse is not None:
            self.reverse_direction = self.reverse
        if self.thin_feature and not (self.thin_thickness and self.thin_thickness > 0):
            raise ValueError("thin_feature needs a positive thin_thickness (mm)")


class CreateRevolveInput(CompatInput, DocumentInput):
    """Input schema for creating a revolve feature.

    Attributes:
        angle (float): The angle value.
        axis_entity (str | None): A sketch line's id or a reference axis to
            revolve about.
        both_directions (bool): The both directions value.
        merge_result (bool): The merge result value.
        reverse_direction (bool): The reverse direction value.
        sketch_name (str | None): The sketch to revolve; None for the last closed.
        thin_feature (bool): The thin feature value.
        thin_thickness (float | None): The thin thickness value.
    """

    sketch_name: str | None = Field(
        default=None,
        description=(
            'Sketch to use, by its name in the feature tree (e.g. "Sketch2"); omit to use the sketch `exit_sketch` closed last'
        ),
    )
    axis_entity: str | None = Field(
        default=None,
        description=(
            "The axis to revolve about: the id `add_centerline` (or "
            '`add_line`) returned, e.g. "Centerline_1", or a reference axis by '
            'its name in the feature tree, e.g. "Axis1" from `create_axis`; '
            "omit to use the centreline drawn in the sketch"
        ),
    )
    angle: float = Field(description="Revolve angle in degrees")
    reverse_direction: bool = Field(
        default=False, description="Reverse revolve direction"
    )
    both_directions: bool = Field(
        default=False, description="Revolve in both directions"
    )
    thin_feature: bool = Field(default=False, description="Create as thin wall feature")
    thin_thickness: float | None = Field(
        default=None, description="Thickness for thin wall feature in mm"
    )
    merge_result: bool = Field(default=True, description="Merge with existing geometry")

    def model_post_init(self, __context: Any) -> None:
        """Provide model post init support for the create revolve input.

        Args:
            __context (Any): The context value.

        Returns:
            None: None.

        Raises:
            ValueError: Angle must be positive.
        """
        if self.angle <= 0:
            raise ValueError("angle must be positive")


class CreateSweepInput(DocumentInput):
    """Input schema for a sweep that adds material.

    Attributes:
        path (str): The path: a sketch, or a curve such as a helix.
        profile (str | None): The profile sketch's name.
        circular_profile_diameter (float | None): Sweep a circle this wide, mm.
        twist_along_path (bool): Twist the profile at a constant rate.
        twist_angle (float): The twist, degrees.
        merge_result (bool): Merge with the existing bodies.
    """

    path: str = Field(
        description="The path: a sketch's name, or a curve's such as "
        "'Helix/Spiral1' from create_helix"
    )
    profile: str | None = Field(
        default=None,
        description="The closed profile sketch's name; when omitted, the sketch "
        "closed last that isn't the path",
    )
    circular_profile_diameter: float | None = Field(
        default=None,
        gt=0,
        description="Sweep a circle this wide, mm, with no profile sketch "
        "(a spring's wire); overrides profile",
    )
    twist_along_path: bool = Field(default=False, description="Twist along path")
    twist_angle: float = Field(default=0.0, description="Twist angle in degrees")
    merge_result: bool = Field(default=True, description="Merge with existing geometry")


class CreateCutSweepInput(DocumentInput):
    """Input schema for a sweep that removes material.

    Attributes:
        path (str): The path: a sketch, or a curve such as a helix.
        profile (str | None): The profile sketch's name.
        circular_profile_diameter (float | None): Sweep a circle this wide, mm.
        twist_along_path (bool): Twist the profile at a constant rate.
        twist_angle (float): The twist, degrees.
    """

    path: str = Field(
        description="The path: a sketch's name, or a curve's such as "
        "'Helix/Spiral1' from create_helix"
    )
    profile: str | None = Field(
        default=None,
        description="The closed profile sketch's name; when omitted, the sketch "
        "closed last that isn't the path",
    )
    circular_profile_diameter: float | None = Field(
        default=None,
        gt=0,
        description="Cut a round groove this wide, mm, with no profile sketch; "
        "overrides profile",
    )
    twist_along_path: bool = Field(default=False, description="Twist along path")
    twist_angle: float = Field(default=0.0, description="Twist angle in degrees")


#: The values each helix ``defined_by`` needs.
_HELIX_NEEDS: dict[str, tuple[str, str]] = {
    "height_and_pitch": ("height", "pitch"),
    "height_and_revolutions": ("height", "revolutions"),
    "pitch_and_revolutions": ("pitch", "revolutions"),
    "spiral": ("pitch", "revolutions"),
}


class CreateHelixInput(CompatInput, DocumentInput):
    """Input schema for a helix or a flat spiral.

    Attributes:
        sketch (str): The base sketch, holding exactly one circle.
        defined_by (str): Which two values define it.
        height (float | None): The height, mm.
        pitch (float | None): The distance between turns, mm.
        revolutions (float | None): The number of turns.
        clockwise (bool): Wind clockwise.
        reverse (bool): Grow from the other side of the sketch.
        start_angle (float): Where on the circle it starts, degrees.
        taper_angle (float | None): A taper, degrees.
        taper_outward (bool): The taper widens rather than narrows.
    """

    sketch: str = Field(
        description="The base sketch's name: one circle, whose diameter and "
        "centre are the helix's; the helix's axis is normal to that sketch"
    )
    defined_by: Literal[
        "height_and_pitch", "height_and_revolutions", "pitch_and_revolutions", "spiral"
    ] = Field(
        default="height_and_pitch",
        description="Which two values define it; 'spiral' is flat, in the "
        "sketch's plane, and takes pitch and revolutions",
    )
    height: float | None = Field(default=None, gt=0, description="Height, mm")
    pitch: float | None = Field(
        default=None, gt=0, description="Distance between turns, mm"
    )
    revolutions: float | None = Field(
        default=None, gt=0, description="Number of turns, e.g. 8 or 2.5"
    )
    clockwise: bool = Field(default=False, description="Wind clockwise")
    reverse: bool = Field(
        default=False, description="Grow from the other side of the sketch"
    )
    start_angle: float = Field(
        default=0.0,
        description="Where on the circle it starts, degrees; the reply gives "
        "the start point",
    )
    taper_angle: float | None = Field(
        default=None, gt=0, lt=90, description="A taper, degrees (a cone spring)"
    )
    taper_outward: bool = Field(
        default=False, description="The taper widens rather than narrows"
    )

    @model_validator(mode="after")
    def _two_values(self) -> "CreateHelixInput":
        """The two values ``defined_by`` names are given.

        Raises:
            ValueError: One of them is missing.
        """
        missing = [
            name
            for name in _HELIX_NEEDS[self.defined_by]
            if getattr(self, name) is None
        ]
        if missing:
            raise ValueError(
                f"defined_by '{self.defined_by}' needs {' and '.join(missing)}"
            )
        return self


class CreateLoftInput(DocumentInput):
    """Input schema for creating a loft feature.

    Attributes:
        end_tangent (str | None): The end tangent value.
        guide_curves (list[str] | None): The guide curves value.
        merge_result (bool): The merge result value.
        profiles (list[str]): The profiles value.
        start_tangent (str | None): The start tangent value.
    """

    profiles: list[str] = Field(description="List of profile names or IDs")
    guide_curves: list[str] | None = Field(
        default=None, description="List of guide curve names or IDs"
    )
    start_tangent: str | None = Field(
        default=None, description="Start tangent condition"
    )
    end_tangent: str | None = Field(default=None, description="End tangent condition")
    merge_result: bool = Field(default=True, description="Merge with existing geometry")


class GetDimensionInput(CompatInput):
    """Input schema for getting a dimension value.

    Attributes:
        dimension_name (str | None): The dimension name value.
        name (str | None): The name value.
    """

    name: str | None = Field(
        default=None,
        description="Dimension name (e.g., 'D1@Sketch1', 'D1@Boss-Extrude1')",
    )
    dimension_name: str | None = Field(default=None, description="Dimension name alias")

    def model_post_init(self, __context: Any) -> None:
        """Provide model post init support for the get dimension input.

        Args:
            __context (Any): The context value.

        Returns:
            None: None.

        Raises:
            ValueError: Name is required.
        """
        if self.name is None:
            self.name = self.dimension_name
        if not self.name:
            raise ValueError("name is required")


def _check_configurations(configurations: str | list[str]) -> None:
    """A list of configuration names must name at least one, each non-blank.

    Raises:
        ValueError: For an empty list or a blank name.
    """
    if isinstance(configurations, list) and (
        not configurations or any(not str(n).strip() for n in configurations)
    ):
        raise ValueError(
            "configurations is 'this', 'all' or a list of configuration names"
        )


def _configurations_named(data: Any) -> list[str]:
    """The configuration names an adapter reply says a change applied to."""
    if isinstance(data, dict) and isinstance(data.get("configurations"), list):
        return [str(n) for n in data["configurations"]]
    return []


class SetDimensionInput(CompatInput, DocumentInput):
    """Input schema for setting a dimension value.

    Attributes:
        dimension_name (str | None): The dimension name value.
        name (str | None): The name value.
        units (str | None): The units value.
        value (float): The value value.
        configurations (str | list[str]): "this", "all" or configuration names.
    """

    name: str | None = Field(
        default=None,
        description="Dimension name (e.g., 'D1@Sketch1', 'D1@Boss-Extrude1')",
    )
    dimension_name: str | None = Field(default=None, description="Dimension name alias")
    value: DimensionValue = Field(
        description="New value in millimeters, or an equation: '=Width', '=Width / 2'"
    )
    units: str | None = Field(default=None, description="Units alias")
    configurations: Literal["this", "all"] | list[str] = Field(
        default="this",
        description="Where a number applies: 'this' (the active configuration), 'all', "
        "or a list of names from `list_configurations`. Leave it out for an equation",
    )

    def model_post_init(self, __context: Any) -> None:
        """Provide model post init support for the set dimension input.

        Args:
            __context (Any): The context value.

        Returns:
            None: None.

        Raises:
            ValueError: Name is required.
        """
        if self.name is None:
            self.name = self.dimension_name
        if not self.name:
            raise ValueError("name is required")
        _check_configurations(self.configurations)


async def _drive_dimension(
    adapter: SolidWorksAdapter,
    name: str,
    expression: str,
    configurations: str | list[str],
) -> dict[str, Any]:
    """Give a dimension an equation; ``set_dimension``'s reply.

    Args:
        adapter: The connected adapter.
        name: The dimension, e.g. ``D1@Sketch1``.
        expression: E.g. ``=Width / 2``.
        configurations: Where it applies.

    Returns:
        dict[str, Any]: The old and new values, and the equation.
    """
    before = await adapter.get_dimension(name)
    result = await adapter.set_equation(name, expression, configurations)
    require_success(result, context="Failed to set dimension")
    after = await adapter.get_dimension(name)
    equation = result.data or {}
    return {
        "status": "success",
        "message": f"Set dimension {name} = {equation.get('expression')}",
        "dimension_update": {
            "name": name,
            "old_value": _result_value(before.data, "value"),
            "new_value": _result_value(after.data, "value"),
            "units": _result_value(after.data, "units"),
            "expression": equation.get("expression"),
            "configurations": equation.get("configurations", []),
        },
        "execution_time": result.execution_time,
    }


class SetUnitsInput(CompatInput, DocumentInput):
    """Input schema for setting the active document's unit system.

    Attributes:
        unit_system (str): Target linear unit - ``mm``, ``cm``, ``m``, ``in``
            or ``ft`` (aliases such as ``inch`` / ``millimeters`` accepted).
    """

    unit_system: str = Field(description="Linear unit system: mm, cm, m, in, or ft")

    def model_post_init(self, __context: Any) -> None:
        if not self.unit_system.strip():
            raise ValueError("unit_system is required")


class CloseModelInput(DocumentInput):
    """Input schema for closing a model.

    Attributes:
        save (bool): The save value.
    """

    save: bool = Field(default=False, description="Save the model before closing")


class CreateCutExtrudeInput(CompatInput, DocumentInput):
    """Input schema for creating a cut-extrude feature.

    Attributes:
        depth (float): Cut depth in millimeters.
        draft_angle (float): Draft angle in degrees.
        end_condition (str): End condition type.
        reverse_direction (bool): Reverse cut direction.
        both_directions (bool): Cut both ways: mid-plane when Blind.
        sketch_name (str | None): Sketch to cut from.
    """

    depth: float = Field(description="Cut depth in millimeters")
    draft_angle: float = Field(default=0.0, description="Draft angle in degrees")
    reverse_direction: bool = Field(
        default=False,
        description=(
            "Cut against the sketch normal instead of along it. Usually not "
            "needed: if the requested direction finds no material, the cut is "
            "retried the other way and the reply sets direction_flipped"
        ),
    )
    end_condition: str = Field(
        default="Blind",
        description=(
            "'Blind' (cut 'depth' mm), 'ThroughAll' (through the body, one "
            "way) or 'ThroughAllBoth' (through the body both ways, for a "
            "sketch inside the body)"
        ),
    )
    both_directions: bool = Field(
        default=False,
        description=(
            "Cut both ways from the sketch plane: with 'Blind', a mid-plane "
            "cut 'depth' mm in total, centred on the plane (a slot either side "
            "of it); with 'ThroughAll', through the body both ways (same as "
            "'ThroughAllBoth')"
        ),
    )
    sketch_name: str | None = Field(
        default=None,
        description=(
            "Sketch to cut from, e.g. 'Sketch3'. If omitted, the sketch most "
            "recently created/exited in this session is used, but only if it "
            "still exists in the model — there is no other fallback. Pass "
            "this explicitly whenever more than one unconsumed sketch could "
            "exist, or after any operation that might have changed the "
            "active sketch."
        ),
    )

    def model_post_init(self, __context: Any) -> None:
        if self.depth <= 0:
            raise ValueError("depth must be positive")


class AddFilletInput(CompatInput, DocumentInput):
    """Input schema for adding a fillet feature.

    Attributes:
        edge_names (list[str]): Edge names to fillet.
        radius (float): Fillet radius in millimeters.
    """

    radius: float = Field(description="Fillet radius in millimeters")
    edge_names: list[str] = Field(
        default_factory=list,
        description=(
            "Edges (or faces) to fillet. Accepts an id from list_edges "
            "('E7') or list_faces (every edge round it), a topology name (e.g. "
            "'Edge<1>'), a coordinate hint in metres ('x,y,z') to select the "
            "nearest edge, or 'face:x,y,z' to select a whole face — which "
            "fillets every edge bounding it in one call. Prefer 'face:' over "
            "a coordinate on an edge that sits exactly on a shared boundary "
            "between two faces (e.g. a hole rim flush with a flat face): the "
            "nearest-edge match there can silently resolve to a different, "
            "unrelated edge. Leave empty to use whatever is *currently "
            "selected* in the live SolidWorks UI (e.g. entities read back "
            "via get_selected_entities and left selected) without touching "
            "the selection — this is the most reliable option when the user "
            "has hand-picked specific edges, since it never round-trips "
            "through coordinates. Falls back to filleting all edges only if "
            "nothing at all is selected."
        ),
    )

    def model_post_init(self, __context: Any) -> None:
        if self.radius <= 0:
            raise ValueError("radius must be positive")


class AddChamferInput(CompatInput, DocumentInput):
    """Input schema for adding a chamfer feature.

    Attributes:
        distance (float): Chamfer distance in millimeters.
        edge_names (list[str]): Edge names to chamfer.
        angle (float): Chamfer angle in degrees.
        flip (bool): Measure the distance along the other face.
    """

    distance: float = Field(
        description="Chamfer distance in millimeters, along one of the edge's faces"
    )
    angle: float = Field(
        default=45.0,
        description=(
            "Chamfer angle in degrees, between 0 and 90; 45 makes both legs "
            "equal to distance"
        ),
    )
    flip: bool = Field(
        default=False,
        description=(
            "Measure distance along the edge's other face (swaps the long and "
            "short legs of an angled chamfer)"
        ),
    )
    edge_names: list[str] = Field(
        default_factory=list,
        description=(
            "Edges (or faces) to chamfer. Accepts an id from list_edges "
            "('E7') or list_faces (every edge round it), a topology name (e.g. "
            "'Edge<1>'), a coordinate hint in metres ('x,y,z') to select the "
            "nearest edge, or 'face:x,y,z' to select a whole face — which "
            "chamfers every edge bounding it in one call. Prefer 'face:' over "
            "a coordinate on an edge that sits exactly on a shared boundary "
            "between two faces (e.g. a hole rim flush with a flat face): the "
            "nearest-edge match there can silently resolve to a different, "
            "unrelated edge. Leave empty to use whatever is *currently "
            "selected* in the live SolidWorks UI (e.g. entities read back "
            "via get_selected_entities and left selected) without touching "
            "the selection — this is the most reliable option when the user "
            "has hand-picked specific edges, since it never round-trips "
            "through coordinates. Falls back to chamfering all edges only if "
            "nothing at all is selected."
        ),
    )

    def model_post_init(self, __context: Any) -> None:
        if self.distance <= 0:
            raise ValueError("distance must be positive")
        if not 0 < self.angle < 90:
            raise ValueError("angle must be between 0 and 90 degrees")


class CreateAssemblyInput(CompatInput):
    """Input schema for creating a new assembly.

    Attributes:
        name (str): The name value.
        template (str | None): The template value.
    """

    name: str = Field(
        description=(
            "A label for your own reference; SolidWorks names the new assembly "
            "itself (Assem1, ...) and the file takes the name of the path "
            "you save it to with save_assembly"
        )
    )
    template: str | None = Field(
        default=None,
        description=(
            "Assembly template (.asmdot) path; omit to use the SolidWorks default"
        ),
    )


class InsertComponentInput(CompatInput, DocumentInput):
    """Input schema for inserting a component into an assembly.

    Attributes:
        file_path (str): Path to the part or sub-assembly.
        x (float): X of the component's centre (its bounding box's middle, not its origin), in mm.
        y (float): Y of the component's centre (its bounding box's middle, not its origin), in mm.
        z (float): Z of the component's centre (its bounding box's middle, not its origin), in mm.
    """

    file_path: str = Field(
        description="Absolute path to the .sldprt or .sldasm to insert"
    )
    x: float = Field(
        default=0.0,
        description="X of the component's centre (its bounding box's middle, not its origin), in mm",
    )
    y: float = Field(
        default=0.0,
        description="Y of the component's centre (its bounding box's middle, not its origin), in mm",
    )
    z: float = Field(
        default=0.0,
        description="Z of the component's centre (its bounding box's middle, not its origin), in mm",
    )

    def model_post_init(self, __context: Any) -> None:
        if not self.file_path.strip():
            raise ValueError("file_path is required")


class DeleteFeatureInput(CompatInput, DocumentInput):
    """Input schema for deleting a feature.

    Attributes:
        name (str): Feature or sketch name to delete.
    """

    name: str = Field(
        description="Feature or sketch name, e.g. 'Boss-Extrude1' or 'Sketch1'"
    )


class SuppressFeatureInput(CompatInput, DocumentInput):
    """Input schema for suppressing or unsuppressing a feature.

    Attributes:
        name (str): Feature name to toggle.
        suppress (bool): True to suppress, False to unsuppress.
        configurations (str | list[str]): "this", "all" or configuration names.
    """

    name: str = Field(description="Feature name, e.g. 'Fillet1'")
    suppress: bool = Field(
        default=True, description="True to suppress, False to unsuppress"
    )
    configurations: Literal["this", "all"] | list[str] = Field(
        default="this",
        description="Where it applies: 'this' (the active configuration), 'all', "
        "or a list of configuration names from `list_configurations`",
    )

    def model_post_init(self, __context: Any) -> None:
        _check_configurations(self.configurations)


class RenameFeatureInput(CompatInput, DocumentInput):
    """Input schema for renaming a feature.

    Attributes:
        old_name (str): Current feature name.
        new_name (str): New feature name.
    """

    old_name: str = Field(description="Current feature name, e.g. 'Fillet1'")
    new_name: str = Field(description="New feature name, e.g. 'MountingEdgeFillet'")

    def model_post_init(self, __context: Any) -> None:
        if not self.old_name.strip():
            raise ValueError("old_name is required")
        if not self.new_name.strip():
            raise ValueError("new_name is required")


class SelectFeatureInput(CompatInput, DocumentInput):
    """Input schema for selecting a named feature.

    Attributes:
        feature_name (str): Feature, sketch, plane or component name.
        append (bool): Add to the current selection instead of replacing it.
    """

    feature_name: str = Field(
        description="Feature, sketch, plane or component name, e.g. "
        "'Boss-Extrude1', 'Sketch1', 'Front Plane' (an '@Part1' suffix is ok)"
    )
    append: bool = Field(
        default=False,
        description="Add to the current selection instead of replacing it",
    )

    def model_post_init(self, __context: Any) -> None:
        self.feature_name = self.feature_name.strip()
        if not self.feature_name:
            raise ValueError("feature_name is required")


class SelectFaceEdgesInput(CompatInput, DocumentInput):
    """Input schema for multi-selecting every edge of one face.

    Attributes:
        point (list[float] | None): A point on the face, [x, y, z] in mm.
        side (str | None): Which way the face points.
        plane (str | None): Reference plane the face lies on.
        edge_type (str): Edge filter: all, linear or circular.
        append (bool): Add to the current selection instead of replacing it.
    """

    point: list[float] | None = Field(
        default=None, description="A point on the face, [x, y, z] in mm"
    )
    side: str | None = Field(
        default=None,
        description="Outward direction of the face: +X/-X/+Y/-Y/+Z/-Z or "
        "right/left/top/bottom/front/back (top=+Y, front=+Z, right=+X, as in "
        "SolidWorks' default views); picks the furthest flat face that way",
    )
    plane: str | None = Field(
        default=None,
        description="Reference plane name, e.g. 'Front Plane'; picks the body "
        "face(s) lying on it",
    )
    edge_type: str = Field(
        default="all", description="'all', 'linear' or 'circular' (e.g. hole rims)"
    )
    append: bool = Field(
        default=False,
        description="Add to the current selection instead of replacing it",
    )

    def model_post_init(self, __context: Any) -> None:
        from ..adapters.solidworks.face_selection import validate_face_query

        self.edge_type = str(self.edge_type or "all").strip().lower()
        problem = validate_face_query(self.point, self.side, self.plane, self.edge_type)
        if problem:
            raise ValueError(problem)


class RebuildModelInput(CompatInput, DocumentInput):
    """Input schema for forcing a model rebuild.

    Attributes:
        top_level_only (bool): Rebuild only the top level of an assembly.
    """

    top_level_only: bool = Field(
        default=False,
        description="Rebuild only the top level of an assembly (default: full "
        "rebuild including sub-assemblies)",
    )


class UndoInput(CompatInput, DocumentInput):
    """Input schema for undoing model operations.

    Attributes:
        count (int): Number of operations to undo.
    """

    count: int = Field(default=1, ge=1, description="Number of operations to undo")


class AddMateInput(CompatInput, DocumentInput):
    """Input schema for mating two assembly components.

    Attributes:
        component_a (str): First component instance name.
        component_b (str): Second component instance name.
        entity_a (str): Named feature on the first component.
        entity_b (str): Named feature on the second component.
        mate_type (str): Mate type.
        alignment (str): Mate alignment.
        distance (float): Distance in millimetres for a distance mate.
        angle (float): Angle in degrees for an angle mate.
    """

    component_a: str = Field(
        description="First component instance name, as reported by list_components"
    )
    component_b: str = Field(description="Second component instance name")
    entity_a: str | None = Field(
        default=None,
        description=(
            "Named reference plane or axis on the first component, e.g. 'Front "
            "Plane'; defaults to 'Front Plane' when face_a is not given either"
        ),
    )
    entity_b: str | None = Field(
        default=None,
        description=(
            "Named reference plane or axis on the second component; defaults "
            "to 'Front Plane' when face_b is not given either"
        ),
    )
    face_a: list[float] | None = Field(
        default=None,
        description=(
            "[x, y, z] in mm on a face of the first component, in that part's "
            "own coordinates (as it was modelled), instead of entity_a: e.g. a "
            "point on a pin's round face for a concentric mate"
        ),
    )
    face_b: list[float] | None = Field(
        default=None,
        description=(
            "[x, y, z] in mm on a face of the second component, in its own "
            "part coordinates, instead of entity_b"
        ),
    )
    mate_type: str = Field(
        default="coincident",
        description=(
            "coincident, concentric, perpendicular, parallel, tangent, "
            "distance or angle"
        ),
    )
    alignment: str = Field(
        default="aligned",
        description=(
            "aligned, anti_aligned or closest. For flat faces it compares their "
            "outward normals; for concentric it compares the cylinders' axis "
            "directions, which depend on how each feature was built, so use "
            "closest there"
        ),
    )
    distance: float = Field(
        default=0.0, description="Distance in millimetres, for a distance mate"
    )
    angle: float = Field(default=0.0, description="Angle in degrees, for an angle mate")

    def model_post_init(self, __context: Any) -> None:
        if not self.component_a.strip() or not self.component_b.strip():
            raise ValueError("component_a and component_b are required")
        for side in ("a", "b"):
            entity, face = (
                getattr(self, f"entity_{side}"),
                getattr(self, f"face_{side}"),
            )
            if entity and face is not None:
                raise ValueError(f"give entity_{side} or face_{side}, not both")
            if face is not None and len(face) != 3:
                raise ValueError(f"face_{side} must be [x, y, z] in millimetres")


class SetComponentStateInput(CompatInput, DocumentInput):
    """Input schema for fixing, floating and flexing a component.

    Attributes:
        component (str): Component instance name.
        fixed (bool | None): True fixes it, False floats it.
        flexible (bool | None): True flexible, False rigid.
    """

    component: str = Field(
        description="Component instance name, as reported by list_components"
    )
    fixed: bool | None = Field(
        default=None,
        description=(
            "true fixes the component in place; false floats it so mates can "
            "move it; leave it out to keep it as it is"
        ),
    )
    flexible: bool | None = Field(
        default=None,
        description=(
            "For a sub-assembly: true lets its own mates move inside this "
            "assembly (a crank that turns); false makes it rigid; leave it out "
            "to keep it as it is"
        ),
    )
    visible: bool | None = Field(
        default=None,
        description="false hides the component (to see inside), true shows it",
    )
    transparent: bool | None = Field(
        default=None, description="true shows it see-through, false opaque"
    )

    def model_post_init(self, __context: Any) -> None:
        if not self.component.strip():
            raise ValueError("component is required")
        if all(
            v is None
            for v in (self.fixed, self.flexible, self.visible, self.transparent)
        ):
            raise ValueError("give fixed, flexible, visible or transparent")


class CreateReferencePlaneInput(CompatInput, DocumentInput):
    """Input schema for creating a reference plane.

    Attributes:
        reference (str): Name of the reference plane.
        face_point (list[float] | None): A point on a flat face to use instead.
        face_id (str | None): That face's id instead of a point.
        offset (float): Offset distance in millimetres.
        angle (float): Angle in degrees.
        axis (str | None): Axis to rotate about, for an angle.
        flip (bool): Reverse the offset or angle direction.
    """

    reference: str = Field(
        default="",
        description=(
            "Name of the reference plane, e.g. 'Front Plane' or 'Plane1'; leave "
            "it out when giving face_point"
        ),
    )
    face_point: list[float] | None = Field(
        default=None,
        description=(
            "[x, y, z] in mm on a flat face of the part (sloped or not), to use "
            "that face as the reference instead of a named plane"
        ),
    )
    face_id: str | None = id_field("face")
    offset: float = Field(
        default=0.0,
        description=(
            "Offset distance in millimetres. Non-zero for a named plane; 0 with "
            "face_point puts the plane on the face"
        ),
    )
    angle: float = Field(
        default=0.0,
        description="Angle in degrees between the new plane and the reference, about axis",
    )
    axis: str | None = Field(
        default=None,
        description=(
            "Name of the axis the plane rotates about, e.g. 'Axis1' from "
            "create_axis; required with angle"
        ),
    )
    flip: bool = Field(
        default=False, description="Reverse the offset side or the angle direction"
    )

    def model_post_init(self, __context: Any) -> None:
        require_one_pick(self, "face", optional=True)
        if bool(self.reference.strip()) == (pick(self, "face") is not None):
            raise ValueError(
                "give exactly one of reference or face_point (or its face_id)"
            )
        if self.face_point is not None and len(self.face_point) != 3:
            raise ValueError("face_point must be [x, y, z] in millimetres")
        if self.angle and not self.axis:
            raise ValueError("an angled plane needs axis, the axis to rotate about")


class CreateAxisInput(CompatInput, DocumentInput):
    """Input schema for creating a reference axis.

    Attributes:
        reference (str): Principal axis direction.
    """

    reference: str = Field(
        description="Principal axis direction: 'x', 'y' or 'z' "
        "(case-insensitive; a leading +/- is stripped)"
    )

    def model_post_init(self, __context: Any) -> None:
        if not self.reference.strip():
            raise ValueError("reference is required")


class CreateReferencePointInput(CompatInput, DocumentInput):
    """Input schema for creating a reference point.

    Attributes:
        mode (str): "along_curve" or "face_center".
        x (float): X of a point on the target edge/face, in millimetres.
        y (float): Y of a point on the target edge/face, in millimetres.
        z (float): Z of a point on the target edge/face, in millimetres.
        distance (float | None): For "along_curve", offset from the edge
            start in millimetres.
        percent (float | None): For "along_curve", position as 0-100 of the
            edge length.
    """

    mode: str = Field(
        description="'along_curve' (a point on an edge) or 'face_center' "
        "(the centroid of a face)"
    )
    x: float = Field(description="X of a point on the target edge/face, in mm")
    y: float = Field(description="Y of a point on the target edge/face, in mm")
    z: float = Field(description="Z of a point on the target edge/face, in mm")
    distance: float | None = Field(
        default=None,
        description="along_curve only: offset from the edge start in mm "
        "(give exactly one of distance or percent)",
    )
    percent: float | None = Field(
        default=None,
        description="along_curve only: position as 0-100 of the edge length",
    )

    def model_post_init(self, __context: Any) -> None:
        if str(self.mode or "").strip().lower() not in (
            "along_curve",
            "face_center",
        ):
            raise ValueError("mode must be 'along_curve' or 'face_center'")


class MirrorFeatureInput(CompatInput, DocumentInput):
    """Input schema for mirroring solid bodies or features.

    Attributes:
        features (list[str]): Body or feature names to mirror.
        mirror_plane (str): Plane name to mirror about.
        merge (bool): Merge the mirrored result with the original.
        mirror_bodies (bool): Mirror whole bodies rather than features.
    """

    features: list[str] = Field(
        default_factory=list,
        description="Body or feature names to mirror. At least one required. "
        "For a body mirror these are the names as they appear under Solid "
        "Bodies, which for a lofted wing is the loft's own name",
    )
    mirror_plane: str = Field(
        description="Plane name to mirror about, e.g. 'Right Plane'"
    )
    merge: bool = Field(
        default=True,
        description="Merge the mirrored result with the original body",
    )
    mirror_bodies: bool = Field(
        default=True,
        description="Mirror whole solid bodies rather than individual "
        "features. Defaults to True, which is what works for anything "
        "built from a loft or sweep - a feature mirror only resolves when "
        "the feature's own sketch sits on the mirror plane",
    )

    def model_post_init(self, __context: Any) -> None:
        if not self.features:
            raise ValueError("features must contain at least one name")
        if not self.mirror_plane.strip():
            raise ValueError("mirror_plane is required")


class PatternCircularInput(CompatInput, DocumentInput):
    """Input schema for patterning features around an axis.

    Attributes:
        features (list[str]): Names of the features to pattern.
        axis (str): Name of the axis to rotate about.
        count (int): Total number of instances including the original.
        angle (float): Total angle in degrees to spread instances over.
        equal_spacing (bool): Space instances evenly across angle.
    """

    features: list[str] = Field(
        default_factory=list,
        description="Names of the features to pattern. At least one required.",
    )
    axis: str = Field(
        description="Name of the axis to rotate about, e.g. 'Axis1' as "
        "created by create_axis"
    )
    count: int = Field(
        description="Total number of instances including the original. "
        "Must be at least 2 - a pattern of one is just the original feature"
    )
    angle: float = Field(
        default=360.0,
        description="Total angle in degrees to spread the instances over. "
        "Defaults to a full 360",
    )
    equal_spacing: bool = Field(
        default=True,
        description="Space instances evenly across 'angle'",
    )

    def model_post_init(self, __context: Any) -> None:
        if not self.features:
            raise ValueError("features must contain at least one name")
        if not self.axis.strip():
            raise ValueError("axis is required")
        if self.count < 2:
            raise ValueError("count must be at least 2")


class CreateDrawingInput(CompatInput):
    """Input schema for creating a new drawing.

    Attributes:
        name (str): The name value.
        template (str | None): The template value.
    """

    name: str = Field(
        description=(
            "A label for your own reference; SolidWorks names the new drawing "
            "itself (Draw1, ...) and the file takes the name of the path "
            "you save it to with save_file"
        )
    )
    template: str | None = Field(
        default=None,
        description=(
            "Drawing template (.drwdot) path; omit to use the SolidWorks default"
        ),
    )


def metric_diameter(size: str) -> float | None:
    """The nominal diameter in mm of a metric size such as ``M6`` or ``M10x1.5``.

    Args:
        size: The size as SolidWorks lists it.

    Returns:
        The diameter, or ``None`` when ``size`` isn't metric.
    """
    match = re.match(r"^\s*M(\d+(?:\.\d+)?)", size, re.IGNORECASE)
    return float(match.group(1)) if match else None


HoleStandard = Literal["iso", "ansi_inch", "ansi_metric", "din", "jis"]
HoleKind = Literal["simple", "counterbore", "countersink", "tapped"]

Point3 = list[float]


def _point(value: list[float], name: str) -> list[float]:
    """Check a point is ``[x, y, z]`` in mm."""
    if len(value) != 3:
        raise ValueError(f"{name} must be [x, y, z] in mm")
    return value


class PatternLinearInput(CompatInput, DocumentInput):
    """Input schema for repeating features along one or two directions.

    Attributes:
        features (list[str]): Names of the features to repeat.
        direction (list[float] | str): A point in mm on a straight edge, or
            the name of an axis or edge, giving the first direction.
        count (int): Instances along it, the original included.
        spacing (float): Distance between instances, mm.
        direction2 (list[float] | str | None): The second direction, if any.
        count2 (int): Instances along the second direction.
        spacing2 (float): Spacing along the second direction, mm.
        reverse (bool): Flip the first direction.
        reverse2 (bool): Flip the second direction.
    """

    features: list[str] = Field(
        default_factory=list,
        description="Names of the features to repeat. At least one required.",
    )
    direction: list[float] | str = Field(
        description="First direction: [x, y, z] in mm on a straight edge, or an "
        "axis name such as 'Axis1'"
    )
    count: int = Field(
        description="Instances along the first direction, original included (2+)"
    )
    spacing: float = Field(gt=0, description="Distance between instances, mm")
    direction2: list[float] | str | None = Field(
        default=None, description="Second direction, as `direction`; omit for one row"
    )
    count2: int = Field(default=1, description="Instances along the second direction")
    spacing2: float = Field(
        default=0.0, ge=0, description="Spacing along the second direction, mm"
    )
    reverse: bool = Field(default=False, description="Flip the first direction")
    reverse2: bool = Field(default=False, description="Flip the second direction")

    def model_post_init(self, __context: Any) -> None:
        if not [f for f in self.features if f.strip()]:
            raise ValueError("features must contain at least one name")
        if self.count < 2:
            raise ValueError("count must be at least 2")
        if isinstance(self.direction, list):
            _point(self.direction, "direction")
        if self.direction2 is not None:
            if isinstance(self.direction2, list):
                _point(self.direction2, "direction2")
            if self.count2 < 2 or self.spacing2 <= 0:
                raise ValueError(
                    "a second direction needs count2 of 2+ and spacing2 > 0"
                )


class CreateShellInput(CompatInput, DocumentInput):
    """Input schema for hollowing a body.

    Attributes:
        thickness (float): Wall thickness, mm.
        faces (list[list[float]]): A point in mm on each face to remove.
        outward (bool): Add the wall outside the body.
    """

    thickness: float = Field(gt=0, description="Wall thickness, mm")
    faces: list[list[float]] = Field(
        default_factory=list,
        description="[x, y, z] in mm on each face to remove (open the shell "
        "there); empty for a closed, hollow body",
    )
    outward: bool = Field(default=False, description="Add the wall outside the body")

    def model_post_init(self, __context: Any) -> None:
        for point in self.faces:
            _point(point, "each face point")


class AddDraftInput(CompatInput, DocumentInput):
    """Input schema for drafting faces.

    Attributes:
        angle (float): Draft angle, degrees.
        faces (list[list[float]]): A point in mm on each face to draft.
        neutral_face (list[float]): A point in mm on the neutral face.
        reverse (bool): Draft the other way.
    """

    angle: float = Field(gt=0, lt=90, description="Draft angle, degrees")
    faces: list[list[float]] = Field(
        default_factory=list, description="[x, y, z] in mm on each face to draft"
    )
    neutral_face: list[float] = Field(
        description="[x, y, z] in mm on the neutral face the draft pivots on, "
        "e.g. the bottom face"
    )
    reverse: bool = Field(default=False, description="Draft the other way")

    def model_post_init(self, __context: Any) -> None:
        if not self.faces:
            raise ValueError("faces must contain at least one point")
        for point in self.faces:
            _point(point, "each face point")
        _point(self.neutral_face, "neutral_face")


class CreateBaseFlangeInput(CompatInput, DocumentInput):
    """Input schema for a sheet-metal base flange.

    Attributes:
        thickness (float): Sheet thickness, mm.
        bend_radius (float): Inside bend radius, mm.
        k_factor (float): The bend allowance's K-factor.
        depth (float | None): How far an open profile is extruded, mm.
        sketch (str | None): The profile's sketch; the last closed one when omitted.
        reverse (bool): Thicken to the other side of the sketch.
    """

    thickness: float = Field(gt=0, description="Sheet thickness, mm, e.g. 2")
    bend_radius: float = Field(gt=0, description="Inside bend radius, mm")
    k_factor: float = Field(
        default=0.5, gt=0, lt=1, description="The bend allowance's K-factor"
    )
    depth: float | None = Field(
        default=None,
        gt=0,
        description="How far an open profile (a line or an L) is extruded, mm; "
        "required for one, not used for a closed profile",
    )
    sketch: str | None = Field(
        default=None,
        description="The profile's sketch; the last closed one when omitted",
    )
    reverse: bool = Field(
        default=False, description="Thicken to the other side of the sketch"
    )


class AddEdgeFlangeInput(CompatInput, DocumentInput):
    """Input schema for an edge flange.

    Attributes:
        edge_point (list[float] | None): ``[x, y, z]`` mm on the edge.
        edge_id (str | None): Its id instead.
        length (float): The flange's length from the edge, mm.
        angle (float): The flange's angle from the sheet, degrees.
        bend_radius (float | None): Inside bend radius, mm; the sheet's when omitted.
        flip (bool): Put the flange on the other side.
    """

    edge_point: list[float] | None = Field(
        default=None,
        min_length=3,
        max_length=3,
        description="[x, y, z] mm on the sheet's edge",
    )
    edge_id: str | None = id_field("edge")
    length: float = Field(gt=0, description="The flange's length from the edge, mm")
    angle: float = Field(
        default=90.0, gt=0, lt=180, description="The flange's angle, degrees"
    )
    bend_radius: float | None = Field(
        default=None,
        gt=0,
        description="Inside bend radius, mm; the sheet's when omitted",
    )
    flip: bool = Field(default=False, description="Put the flange on the other side")

    def model_post_init(self, __context: Any) -> None:
        """Require a point or an id."""
        require_one_pick(self, "edge")


class CreateSketchedBendInput(CompatInput, DocumentInput):
    """Input schema for a sketched bend.

    Attributes:
        angle (float): The bend angle, degrees.
        bend_radius (float | None): Inside bend radius, mm; the sheet's when omitted.
        sketch (str | None): The bend line's sketch; the last closed one when omitted.
        reverse (bool): Bend the other way.
    """

    angle: float = Field(
        default=90.0, gt=0, lt=180, description="The bend angle, degrees"
    )
    bend_radius: float | None = Field(
        default=None,
        gt=0,
        description="Inside bend radius, mm; the sheet's when omitted",
    )
    sketch: str | None = Field(
        default=None,
        description="The sketch holding the bend line; the last closed one when omitted",
    )
    reverse: bool = Field(default=False, description="Bend the other way")


class SetFlatPatternInput(CompatInput, DocumentInput):
    """Input schema for flattening or folding a sheet-metal part.

    Attributes:
        flat (bool): True to flatten, False to fold back.
    """

    flat: bool = Field(
        default=True, description="true flattens the part, false folds it back"
    )


class CreateRibInput(CompatInput, DocumentInput):
    """Input schema for a rib.

    Attributes:
        sketch (str): The rib sketch's name (an open line or arc).
        thickness (float): Rib thickness, mm.
        both_sides (bool): Thicken both sides of the sketch.
        flip_material (bool): Extend the rib the other way.
        normal_to_sketch (bool): Extrude normal to the sketch.
    """

    sketch: str = Field(description="The rib sketch's name, e.g. 'Sketch3'")
    thickness: float = Field(gt=0, description="Rib thickness, mm")
    both_sides: bool = Field(
        default=True, description="Thicken both sides of the sketch"
    )
    flip_material: bool = Field(
        default=False, description="Extend the rib the other way"
    )
    normal_to_sketch: bool = Field(
        default=False,
        description="Extrude normal to the sketch instead of parallel to it",
    )

    def model_post_init(self, __context: Any) -> None:
        if not self.sketch.strip():
            raise ValueError("sketch is required")


class ListHoleSizesInput(CompatInput):
    """Input schema for reading the Hole Wizard library.

    Attributes:
        standard (str): iso, ansi_inch, ansi_metric, din or jis.
        hole_type (str): simple, counterbore, countersink or tapped.
        fastener (str | None): One hole type's name, to list only its sizes.
        size (str | None): One size, to read its dimensions.
    """

    standard: HoleStandard = Field(
        default="iso", description="iso, ansi_inch, ansi_metric, din or jis"
    )
    hole_type: HoleKind = Field(
        description="simple, counterbore, countersink or tapped"
    )
    fastener: str | None = Field(
        default=None,
        description="One hole type's name (e.g. 'Screw Clearances'): only its sizes",
    )
    size: str | None = Field(
        default=None,
        description="One size (e.g. 'M6'): its dimensions, in that hole type or "
        "the usual one",
    )


class CreateHoleInput(CompatInput, DocumentInput):
    """Input schema for a Hole Wizard hole.

    Attributes:
        face_point (list[float]): Where the hole goes: [x, y, z] mm on a flat face.
        hole_type (str): simple, counterbore, countersink or tapped.
        standard (str): iso, ansi_inch, ansi_metric, din or jis.
        size (str): The size as `list_hole_sizes` lists it.
        end_condition (str): through_all or blind.
        depth (float | None): Depth for a blind hole, mm.
        positions (list[list[float]] | None): More holes on the same face, mm.
        fastener (str | None): The hole type's name from `list_hole_sizes`.
        face_id (str | None): Which face, when the point is on an edge.
    """

    face_point: list[float] = Field(
        description="[x, y, z] in mm on a flat face: the hole's centre"
    )
    face_id: str | None = Field(
        default=None,
        min_length=2,
        description="The face's id from list_faces, only when `face_point` is on an "
        "edge two faces share",
    )
    hole_type: HoleKind = Field(
        description="simple, counterbore, countersink or tapped"
    )
    standard: HoleStandard = Field(
        default="iso", description="iso, ansi_inch, ansi_metric, din or jis"
    )
    size: str = Field(
        description="Size as `list_hole_sizes` lists it: 'M6', '#10', '1/4'; "
        "'M6x1.0' finds the coarse M6 thread. On a simple hole a screw size "
        "('M6', '#10') is a clearance hole and a bare diameter ('6') a drilled one"
    )
    fastener: str | None = Field(
        default=None,
        description="Hole type by name from `list_hole_sizes`, e.g. 'Dowel "
        "Holes' or 'Hex Bolt Grade C (4016)'; the usual one when omitted",
    )
    end_condition: Literal["through_all", "blind"] = Field(
        default="through_all", description="through_all or blind"
    )
    depth: float | None = Field(
        default=None,
        gt=0,
        description=("Blind depth, mm. A tapped hole's thread goes at most 80% of it."),
    )
    positions: list[list[float]] | None = Field(
        default=None,
        description=(
            "More holes in the same feature: [x, y, z] mm points on the same "
            "face, as when Hole Wizard holes are placed on sketch points"
        ),
    )

    def model_post_init(self, __context: Any) -> None:
        _point(self.face_point, "face_point")
        for point in self.positions or []:
            _point(point, "each of positions")
        if not self.size.strip():
            raise ValueError("size is required")
        if self.end_condition == "blind" and self.depth is None:
            raise ValueError("a blind hole needs depth")


class AddCosmeticThreadInput(CompatInput, DocumentInput):
    """Input schema for a cosmetic thread.

    Attributes:
        edge_point (list[float] | None): A point in mm on the circular edge.
        edge_id (str | None): Its id instead.
        size (str): The thread size, e.g. 'M10x1.5'.
        diameter (float | None): Major diameter, mm (read from a metric size).
        end_type (str): blind, up_to_next or through.
        depth (float | None): Thread length for a blind thread, mm.
        standard (str): iso or ansi_inch.
    """

    edge_point: list[float] | None = Field(
        default=None,
        description="[x, y, z] in mm on the circular edge where the thread starts",
    )
    edge_id: str | None = id_field("edge")
    size: str = Field(description="Thread size, e.g. 'M10x1.5' or '1/4-20'")
    diameter: float | None = Field(
        default=None,
        gt=0,
        description="Major diameter, mm; read from the size when it is metric",
    )
    end_type: Literal["blind", "up_to_next", "through"] = Field(
        default="blind", description="blind, up_to_next or through"
    )
    depth: float | None = Field(default=None, gt=0, description="Blind length, mm")
    standard: Literal["iso", "ansi_inch"] = Field(
        default="iso", description="iso or ansi_inch"
    )

    def model_post_init(self, __context: Any) -> None:
        require_one_pick(self, "edge")
        if self.edge_point is not None:
            _point(self.edge_point, "edge_point")
        if self.diameter is None:
            self.diameter = metric_diameter(self.size)
        if self.diameter is None:
            raise ValueError("diameter is required for a size that isn't metric")
        if self.end_type == "blind" and self.depth is None:
            raise ValueError("a blind thread needs depth")


async def register_modeling_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: dict[str, Any]
) -> int:
    """Register modeling tools with FastMCP.

    Registers comprehensive modeling tools for SolidWorks automation including model
    creation, feature creation, and model management operations.

    Args:
        mcp (FastMCP): The mcp value.
        adapter (SolidWorksAdapter): Adapter instance used for the operation.
        config (dict[str, Any]): Configuration values for the operation.

    Returns:
        int: The computed numeric result.

    Example:
                        ```python
                        from solidworks_mcp.tools.modeling import register_modeling_tools

                        tool_count = await register_modeling_tools(mcp, adapter, config)
                        print(f"Registered {tool_count} modeling tools")
                        ```
    """
    mcp = with_tool_boundary(mcp, adapter)
    tool_count = 0

    @mcp.tool()
    async def open_model(input_data: OpenModelInput) -> dict[str, Any]:
        """Open a part, assembly or drawing from disk and make it the active document.

        Use it to start work on an existing file. To switch to a document that is
        already open, use `activate_document`. Needs: the file on disk (a vault file
        must be checked out). Changes: opens the document; nothing is written. Returns:
        `model` with `title`, `type`, `path` and `configuration`.

        Args:
            input_data: The file. `file_path` (.sldprt, .sldasm or .slddrw) is
                required.

        Returns:
            dict[str, Any]: The opened document.
        """
        input_data = normalize_input(input_data, OpenModelInput)
        result = await adapter.open_model(input_data.file_path)

        require_success(result, context="Failed to open model")
        model = result.data
        title = _result_value(model, "title", "name", default=input_data.file_path)
        model_type = _result_value(model, "type", default="Part")
        path = _result_value(model, "path", "file_path", default=input_data.file_path)
        configuration = _result_value(model, "configuration", default="Default")
        return {
            "status": "success",
            "message": f"Opened {model_type}: {title}",
            "model": {
                "title": title,
                "name": title,
                "type": model_type,
                "path": path,
                "configuration": configuration,
            },
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_part(input_data: CreatePartInput) -> dict[str, Any]:
        """Create a new, empty part document and make it active, ready for `create_sketch`.

        Uses `template` (a .prtdot) or the default part template, then sets `units` if
        given, and assigns `material` if given. The part is not saved until
        `save_file`. Needs: SolidWorks running. Changes: opens a new part document.
        Returns: `part` with `name`, `units`, `template` and `material` (the one
        assigned, or null), plus a `warning` when the material couldn't be assigned;
        the part is created either way.

        Args:
            input_data: The part. `name` is required but only a label: the reply
                gives SolidWorks' own name (Part1, ...); `template`, `units` (mm, cm, m, in, ft) and
                `material` (a name from `list_available_materials`) are optional.

        Returns:
            dict[str, Any]: The new part.
        """
        input_data = normalize_input(input_data, CreatePartInput)
        result = await adapter.create_part(
            input_data.name, input_data.units, input_data.template
        )

        require_success(result, context="Failed to create part")
        model = result.data
        part_name = _result_value(model, "name", default=input_data.name)
        units = _result_value(model, "units", default=input_data.units or "mm")
        material = None
        warning = None
        if input_data.material:
            assigned = await adapter.set_material(input_data.material)
            if assigned.is_success:
                material = input_data.material
            else:
                warning = (
                    f"The part was created without a material: "
                    f"'{input_data.material}' could not be assigned "
                    f"({assigned.error}). Use list_available_materials, then "
                    "set_material."
                )
        reply: dict[str, Any] = {
            "status": "success",
            "message": f"Created new part: {part_name}",
            "part": {
                "name": part_name,
                "units": units,
                "material": material,
                "template": input_data.template,
            },
            "execution_time": result.execution_time,
        }
        if warning:
            reply["warning"] = warning
        return reply

    @mcp.tool()
    async def create_assembly(input_data: CreateAssemblyInput) -> dict[str, Any]:
        """Create a new, empty assembly document and make it active, ready for `insert_component`.

        Uses `template` (an .asmdot) or the default assembly template. It is not saved
        until `save_file`. Needs: SolidWorks running. Changes: opens a new assembly
        document. Returns: `assembly` with `name` and `template`. Then call
        `insert_component` for each part.

        Args:
            input_data: The assembly. `name` is required but only a label: the
                reply gives SolidWorks' own name (Assem1, ...); `template` has a
                default.

        Returns:
            dict[str, Any]: The new assembly.
        """
        input_data = normalize_input(input_data, CreateAssemblyInput)
        result = await adapter.create_assembly(input_data.name, input_data.template)

        require_success(result, context="Failed to create assembly")
        model = result.data
        assembly_name = _result_value(model, "name", default=input_data.name)
        return {
            "status": "success",
            "message": f"Created new assembly: {assembly_name}",
            "assembly": {
                "name": assembly_name,
                "template": input_data.template,
            },
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_drawing(input_data: CreateDrawingInput) -> dict[str, Any]:
        """Create a new, empty drawing document and make it active.

        Uses `template` (a .drwdot) or the default drawing template. Then place views
        with `create_drawing_view`; for a whole drawing from a model in one call, use
        `generate_drawing_package` instead (both in the drawing toolset). Needs: SolidWorks running. Changes: opens a
        new drawing document. Returns: `drawing` with `name` and `template`.

        Args:
            input_data: The drawing. `name` is required but only a label: the
                reply gives SolidWorks' own name (Draw1, ...); `template` has a
                default.

        Returns:
            dict[str, Any]: The new drawing.
        """
        input_data = normalize_input(input_data, CreateDrawingInput)
        result = await adapter.create_drawing(input_data.name, input_data.template)

        require_success(result, context="Failed to create drawing")
        model = result.data
        drawing_name = _result_value(model, "name", default=input_data.name)
        return {
            "status": "success",
            "message": f"Created new drawing: {drawing_name}",
            "drawing": {
                "name": drawing_name,
                "template": input_data.template,
            },
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def close_model(input_data: CloseModelInput) -> dict[str, Any]:
        """Close the active document, saving it first only if asked.

        Use it when you are done with a document. Unsaved changes are lost unless `save`
        is on. Needs: an open, active document. Changes: closes the document, and with
        `save` writes it first. Returns: `saved`, whether a save was asked for.

        Args:
            input_data: The close. Nothing is required: `save` is off.

        Returns:
            dict[str, Any]: The close result.
        """
        input_data = normalize_input(input_data, CloseModelInput)
        result = await adapter.close_model(input_data.save)

        require_success(result, context="Failed to close model")
        return {
            "status": "success",
            "message": "Model closed successfully",
            "saved": input_data.save,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_extrusion(input_data: CreateExtrusionInput) -> dict[str, Any]:
        """Extrude the sketch you just closed into a solid boss, added to the active part.

        Use it after `exit_sketch`; to remove material, use `create_cut_extrude`. It
        extrudes the sketch `sketch_name` names, or the one `exit_sketch` closed last;
        a name that isn't in the feature tree fails before anything is built. End
        conditions: Blind (default), MidPlane, ThroughAll, UpToNext; `both_directions`
        means MidPlane. With `thin_feature` and `thin_thickness` it makes a wall from the
        sketch's outline, and an open chain works (a bent plate from its centreline).
        Needs: an open part and a closed profile (open is fine when thin). Changes:
        adds a Boss-Extrude feature. Returns: `extrusion` (`name`, `sketch` when one
        was named, `depth`, the `end_condition` SolidWorks used, `both_directions`,
        and `thin` when thin) and
        `measured_change` (volume, bounding box and solid-body count before and after;
        left out when the model can't be read).

        Args:
            input_data: The extrusion. `depth` (mm) is required; `sketch_name`,
                `end_condition`, `both_directions`, `reverse_direction`,
                `draft_angle`, `thin_feature`/`thin_thickness` and `merge_result`
                have defaults.

        Returns:
            dict[str, Any]: The created feature.
        """
        input_data = normalize_input(input_data, CreateExtrusionInput)
        # Convert input to ExtrusionParameters
        params = ExtrusionParameters(
            depth=input_data.depth,
            draft_angle=input_data.draft_angle,
            reverse_direction=input_data.reverse_direction,
            both_directions=input_data.both_directions,
            thin_feature=input_data.thin_feature,
            thin_thickness=input_data.thin_thickness,
            thin_side=input_data.thin_side,
            end_condition=input_data.end_condition,
            merge_result=input_data.merge_result,
            feature_scope=False,
            auto_select=True,
            sketch_name=input_data.sketch_name,
        )

        before = await _read_summary(adapter)
        result = await adapter.create_extrusion(params)

        require_success(result, context="Failed to create extrusion")
        after = await _read_summary(adapter) if before is not None else None
        feature = result.data
        name = _result_value(feature, "feature_name", "name", default="Extrusion")
        applied = _result_value(feature, "parameters", default=None) or {}
        extrusion: dict[str, Any] = {
            "name": name,
            "sketch": applied.get("sketch_name"),
            "depth": input_data.depth,
            "end_condition": applied.get("end_condition")
            or ("MidPlane" if input_data.both_directions else input_data.end_condition),
            "both_directions": input_data.both_directions,
        }
        if input_data.thin_feature:
            extrusion["thin"] = {
                "thickness": input_data.thin_thickness,
                "side": input_data.thin_side,
            }
        reply = {
            "status": "success",
            "message": f"Created extrusion: {name}",
            "extrusion": extrusion,
            "execution_time": result.execution_time,
        }
        return _attach_measured_change(reply, before, after)

    @mcp.tool()
    async def create_revolve(input_data: CreateRevolveInput) -> dict[str, Any]:
        """Revolve a closed sketch around an axis, adding a solid to the active part.

        Use it for turned shapes (shafts, knobs). It revolves the sketch `sketch_name`
        names, or the one `exit_sketch` closed last, about `axis_entity`: the id
        `add_centerline` returned or a reference axis from `create_axis`. Left out,
        the centreline drawn in the sketch is the axis. A sketch or axis that isn't in the model fails
        before anything is built. Needs: an open part and a closed profile with a
        centreline or a reference axis. Changes: adds a Revolve feature. Returns:
        `revolve` (`name`, `sketch` and `axis_entity` when named, `angle`) and
        `measured_change` (volume, bounding box and solid-body count before and
        after; left out when the model can't be read).

        Args:
            input_data: The revolve. `angle` (degrees, 360 for a full turn) is
                required; `sketch_name`, `axis_entity`, `both_directions`,
                `reverse_direction`, `thin_feature` and `merge_result` have defaults.

        Returns:
            dict[str, Any]: The created feature.
        """
        input_data = normalize_input(input_data, CreateRevolveInput)
        # Convert input to RevolveParameters
        params = RevolveParameters(
            angle=input_data.angle,
            reverse_direction=input_data.reverse_direction,
            both_directions=input_data.both_directions,
            thin_feature=input_data.thin_feature,
            thin_thickness=input_data.thin_thickness,
            merge_result=input_data.merge_result,
            sketch_name=input_data.sketch_name,
            axis_entity=input_data.axis_entity,
        )

        before = await _read_summary(adapter)
        result = await adapter.create_revolve(params)

        require_success(result, context="Failed to create revolve")
        after = await _read_summary(adapter) if before is not None else None
        feature = result.data
        name = _result_value(feature, "feature_name", "name", default="Revolve")
        applied = _result_value(feature, "parameters", default=None) or {}
        reply = {
            "status": "success",
            "message": f"Created revolve: {name}",
            "revolve": {
                "name": name,
                "sketch": applied.get("sketch_name"),
                "axis_entity": applied.get("axis_entity"),
                "angle": input_data.angle,
            },
            "execution_time": result.execution_time,
        }
        return _attach_measured_change(reply, before, after)

    @mcp.tool()
    async def get_dimension(input_data: GetDimensionInput) -> dict[str, Any]:
        """Read one dimension of the active model by its full name, e.g. "D1@Sketch1".

        Find names with `list_model_dimensions`. It reads the active configuration's
        value; `activate_configuration` to read another. Needs: an open part or
        assembly. Read-only. Returns: `dimension` with `name`, `value` and `units`: "mm" for a
        length, "deg" for an angle, and null for a count (such as a pattern's
        instance count).

        Args:
            input_data: The dimension. Give `name` (or `dimension_name`), e.g.
                "D1@Boss-Extrude1".

        Returns:
            dict[str, Any]: The dimension's value.
        """
        input_data = normalize_input(input_data, GetDimensionInput)
        # The input's validator fills `name` (from `dimension_name` if need be).
        result = await adapter.get_dimension(cast(str, input_data.name))

        require_success(result, context="Failed to get dimension")
        reading = result.data or {}
        dimension_value = reading.get("value")
        dimension_units = reading.get("units")
        unit_text = f" {dimension_units}" if dimension_units else ""
        return {
            "status": "success",
            "message": f"Dimension {input_data.name} = {dimension_value}{unit_text}",
            "dimension": {
                "name": input_data.name,
                "value": dimension_value,
                "units": dimension_units,
            },
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_dimension(input_data: SetDimensionInput) -> dict[str, Any]:
        """Change one length dimension of the active model, in mm, and rebuild.

        Use it to resize an existing model; find the full name with
        `list_model_dimensions` and check the result with `rebuild_model` or
        `verify_model`. The value is millimetres, or `=Width` for a global variable
        from `set_equation` to drive it from then on (`delete_equation` undoes that).
        A number changes the active configuration only, unless `configurations` is
        "all" or a list of names; an equation applies in every configuration.
        Needs: an open part or assembly. Changes: the dimension and the geometry it
        drives. Returns: `dimension_update` with `name`, `old_value`, `new_value`
        and `configurations` (the names it was set in).

        Args:
            input_data: The change. `value` (mm, or `=` and an expression) is required, with `name` (or
                `dimension_name`) such as "D1@Sketch1"; `units` is not used.

        Returns:
            dict[str, Any]: The old and new values.
        """
        input_data = normalize_input(input_data, SetDimensionInput)
        name = cast(str, input_data.name)
        if isinstance(input_data.value, str):
            # SolidWorks adds a dimension's equation to every configuration.
            given = "configurations" in input_data.model_fields_set
            where_set = input_data.configurations if given else "all"
            return await _drive_dimension(adapter, name, input_data.value, where_set)
        result = await adapter.set_dimension(
            name, input_data.value, input_data.configurations
        )

        require_success(result, context="Failed to set dimension")
        payload = result.data
        where = _configurations_named(payload)
        return {
            "status": "success",
            "message": f"Set dimension {input_data.name} = {input_data.value} mm"
            + (f" in {', '.join(where)}" if where else ""),
            "dimension_update": {
                "name": input_data.name,
                "old_value": _result_value(payload, "old_value"),
                "new_value": _result_value(
                    payload, "new_value", default=input_data.value
                ),
                "units": input_data.units or "mm",
                "configurations": where,
            },
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_units(input_data: SetUnitsInput) -> dict[str, Any]:
        """Set the active document's length units: mm, cm, m, in or ft.

        Use it on a new part before sketching if you want other than the template's
        units. Aliases such as "inch" are accepted. The setting is read back, so success
        means it applied. Tool inputs stay in mm whatever the document shows. Needs: an
        open, active document. Changes: the document's unit system. Returns: `data` with
        `unit_system`, the values applied and observed, and `verified`.

        Args:
            input_data: The units. `unit_system` (mm, cm, m, in or ft) is
                required.

        Returns:
            dict[str, Any]: The units set.
        """
        input_data = normalize_input(input_data, SetUnitsInput)
        result = await adapter.set_units(input_data.unit_system)
        require_success(result, context="Failed to set units")
        data = result.data if isinstance(result.data, dict) else {}
        applied = data.get("unit_system", input_data.unit_system)
        message = f"Set document units to {applied}"
        if data.get("verified") is None:
            message += " (could not be read back to confirm)"
        return {
            "status": "success",
            "message": message,
            "data": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_cut_extrude(input_data: CreateCutExtrudeInput) -> dict[str, Any]:
        """Cut material from the active part with a closed sketch profile: holes, slots, windows.

        Use it after `exit_sketch`. Pass `sketch_name` unless the sketch you just closed
        is the one: with no name only that sketch is used, and any doubt is an error
        naming the sketches found. A one-way cut that finds no material is retried the
        other way (`direction_flipped`). For a sketch inside the body, use
        ThroughAllBoth. Needs: an open part with a solid body. Changes: adds a
        Cut-Extrude feature. Returns: `cut_extrude` (`name`, `sketch_name`,
        `direction_flipped`) and `measured_change` (volume, bounding box and solid-body
        count before and after; left out when the model can't be read).

        Args:
            input_data: The cut. `depth` (mm) is required; `sketch_name`,
                `end_condition` (Blind, ThroughAll, ThroughAllBoth),
                `both_directions`, `reverse_direction` and `draft_angle` have
                defaults.

        Returns:
            dict[str, Any]: The created cut.
        """
        input_data = normalize_input(input_data, CreateCutExtrudeInput)
        params = ExtrusionParameters(
            depth=input_data.depth,
            draft_angle=input_data.draft_angle,
            reverse_direction=input_data.reverse_direction,
            both_directions=input_data.both_directions,
            thin_feature=False,
            thin_thickness=None,
            end_condition=input_data.end_condition,
            merge_result=False,
            feature_scope=False,
            auto_select=True,
            sketch_name=input_data.sketch_name,
        )
        before = await _read_summary(adapter)
        result = await adapter.create_cut_extrude(params)
        require_success(result, context="Failed to create cut-extrude")
        after = await _read_summary(adapter) if before is not None else None
        feature = result.data
        feature_params = _result_value(feature, "parameters", default={})
        sketch_used = (
            feature_params.get("sketch_name")
            if isinstance(feature_params, dict)
            else None
        ) or input_data.sketch_name
        flipped = bool(
            isinstance(feature_params, dict) and feature_params.get("direction_flipped")
        )
        name = _result_value(feature, "feature_name", "name", default="Cut-Extrude")
        message = f"Created cut-extrude: {name}"
        if flipped:
            message += (
                " (the requested direction found no material, so it cut the other way)"
            )
        reply = {
            "status": "success",
            "message": message,
            "cut_extrude": {
                "name": name,
                "depth": input_data.depth,
                "sketch_name": sketch_used,
                "direction_flipped": flipped,
            },
            "execution_time": result.execution_time,
        }
        return _attach_measured_change(reply, before, after)

    @mcp.tool()
    async def add_fillet(input_data: AddFilletInput) -> dict[str, Any]:
        """Round edges of the active part with a constant-radius fillet.

        Name the edges by id from `list_edges` ("E7"; a face's id does all its edges), a
        point "x,y,z" (metres), "face:x,y,z" for every edge of a face, or "Edge<1>"; or leave `edge_names` empty to use the current selection (e.g.
        from `select_face_edges`). A fillet that leaves the volume unchanged is an
        error. Needs: an open part with a solid body. Changes: adds a Fillet feature.
        Returns: `fillet` with `name`, `radius` and `edges`.

        Args:
            input_data: The fillet. `radius` (mm) is required; `edge_names`
                defaults to the current selection.

        Returns:
            dict[str, Any]: The created fillet.
        """
        input_data = normalize_input(input_data, AddFilletInput)
        result = await adapter.add_fillet(input_data.radius, input_data.edge_names)
        require_success(result, context="Failed to add fillet")
        feature = result.data
        return {
            "status": "success",
            "message": f"Created fillet: {_result_value(feature, 'feature_name', 'name', default='Fillet')}",
            "fillet": {
                "name": _result_value(
                    feature, "feature_name", "name", default="Fillet"
                ),
                "radius": input_data.radius,
                "edges": input_data.edge_names,
            },
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def add_chamfer(input_data: AddChamferInput) -> dict[str, Any]:
        """Bevel edges of the active part with a chamfer: `distance` along one face at `angle` (45 by default).

        Name the edges by id from `list_edges` ("E7"; a face's id does all its edges), a
        point "x,y,z" (metres), "face:x,y,z" for every edge of a face, or "Edge<1>"; or leave `edge_names` empty to use the current selection (e.g.
        from `select_face_edges`). At 45 degrees both legs equal `distance`; at another
        angle, `flip` swaps which face `distance` is measured on. Needs: an open part
        with a solid body. Changes: adds a Chamfer feature. Returns: `chamfer` with
        `name`, `distance`, `angle`, `flip` and `edges`.

        Args:
            input_data: The chamfer. `distance` (mm) is required; `edge_names`
                defaults to the current selection.

        Returns:
            dict[str, Any]: The created chamfer.
        """
        input_data = normalize_input(input_data, AddChamferInput)
        result = await adapter.add_chamfer(
            input_data.distance,
            input_data.edge_names,
            input_data.angle,
            input_data.flip,
        )
        require_success(result, context="Failed to add chamfer")
        feature = result.data
        return {
            "status": "success",
            "message": f"Created chamfer: {_result_value(feature, 'feature_name', 'name', default='Chamfer')}",
            "chamfer": {
                "name": _result_value(
                    feature, "feature_name", "name", default="Chamfer"
                ),
                "distance": input_data.distance,
                "angle": input_data.angle,
                "flip": input_data.flip,
                "edges": input_data.edge_names,
            },
            "execution_time": result.execution_time,
        }

    def _sweep_reply(
        verb: str, key: str, input_data: Any, result: AdapterResult[Any]
    ) -> dict[str, Any]:
        """A sweep tool's reply: the feature's name, choices and volumes.

        Args:
            verb: ``"Swept"`` or ``"Cut"``, for the message.
            key: The reply's key, ``sweep`` or ``cut_sweep``.
            input_data: The validated input.
            result: The adapter's successful result.

        Returns:
            dict[str, Any]: The tool reply.
        """
        feature = result.data
        name = _result_value(feature, "feature_name", "name", default="Sweep")
        parameters = dict(_result_value(feature, "parameters", default={}) or {})
        diameter = parameters.get("circular_profile_diameter_mm")
        shape = (
            f"a {diameter:g} mm circle"
            if diameter
            else str(parameters.get("profile") or "the profile")
        )
        return {
            "status": "success",
            "message": f"{verb} {shape} along {parameters.get('path', input_data.path)}: {name}",
            key: {
                "name": name,
                "path": input_data.path,
                "twist_along_path": input_data.twist_along_path,
                "twist_angle": input_data.twist_angle,
                **parameters,
            },
            "execution_time": result.execution_time,
        }

    def _sweep_parameters(input_data: Any, merge: bool = True) -> SweepParameters:
        """The adapter's sweep parameters from either sweep tool's input."""
        return SweepParameters(
            path=input_data.path,
            profile=input_data.profile,
            circular_profile_diameter=input_data.circular_profile_diameter,
            twist_along_path=input_data.twist_along_path,
            twist_angle=input_data.twist_angle,
            merge_result=merge,
        )

    @mcp.tool()
    async def create_sweep(input_data: CreateSweepInput) -> dict[str, Any]:
        """Sweep a closed profile along a path to add material (Insert > Boss/Base > Sweep).

        The path is a sketch or a curve such as a helix from `create_helix`. The
        profile is a circle of `circular_profile_diameter` mm (a spring's wire, no
        sketch needed), the sketch named `profile`, or else the sketch you closed last
        that isn't the path; draw a profile sketch where the path starts. The volume
        must grow, or the sweep is removed and the call fails. Needs: an open part with
        the path (and the profile sketch). Changes: adds a Sweep feature. Returns:
        `sweep` with `name`, `profile`, `path` and `volume_before`, `volume_after`,
        `volume_change` (mm³).

        Args:
            input_data: The sweep. `path` is required; `profile`,
                `circular_profile_diameter`, `twist_along_path`, `twist_angle`
                (degrees) and `merge_result` have defaults.

        Returns:
            dict[str, Any]: The created sweep.
        """
        input_data = normalize_input(input_data, CreateSweepInput)
        result = await adapter.create_sweep(
            _sweep_parameters(input_data, input_data.merge_result)
        )
        require_success(result, context="Failed to create sweep")
        return _sweep_reply("Swept", "sweep", input_data, result)

    @mcp.tool()
    async def create_cut_sweep(input_data: CreateCutSweepInput) -> dict[str, Any]:
        """Sweep a closed profile along a path to remove material (Insert > Cut > Sweep).

        Use it for a modelled thread, a helical groove or a channel along a curve: as
        `create_cut_extrude` is to `create_extrusion`. The path and profile are chosen
        as for `create_sweep` (a helix from `create_helix` and a profile sketch at its
        start point, or `circular_profile_diameter`). The volume must go down, or the
        cut is removed and the call fails. Needs: an open part with a solid the profile
        overlaps. Changes: adds a Cut-Sweep feature. Returns: `cut_sweep` with `name`,
        `profile`, `path` and `volume_before`, `volume_after`, `volume_change` (mm³,
        negative).

        Args:
            input_data: The cut. `path` is required; `profile`,
                `circular_profile_diameter`, `twist_along_path` and `twist_angle`
                (degrees) have defaults.

        Returns:
            dict[str, Any]: The created cut sweep.
        """
        input_data = normalize_input(input_data, CreateCutSweepInput)
        result = await adapter.create_cut_sweep(_sweep_parameters(input_data))
        require_success(result, context="Failed to create the cut sweep")
        return _sweep_reply("Cut", "cut_sweep", input_data, result)

    @mcp.tool()
    async def create_helix(input_data: CreateHelixInput) -> dict[str, Any]:
        """Make a helix or a flat spiral from a sketch holding one circle (Insert > Curve > Helix/Spiral).

        The path for a spring, a modelled thread or a coil: sketch one circle (its
        diameter and centre are the helix's; the axis is normal to the sketch), close
        the sketch, then give two of `height`, `pitch` and `revolutions` as
        `defined_by` names. The reply gives all three, the length and `start_point_mm`,
        where to draw a sweep profile (on a Top-plane circle, `start_angle` 90 puts the
        start on the Front plane). Then `create_sweep` or `create_cut_sweep` with the
        helix's name as `path`. Needs: an open part with the circle sketch closed.
        Changes: adds a Helix/Spiral curve (no solid). Returns: `helix` with `name`,
        `height_mm`, `pitch_mm`, `revolutions`, `diameter_mm`, `length_mm` and
        `start_point_mm`.

        Args:
            input_data: The helix. `sketch` is required, with the two values
                `defined_by` (default `height_and_pitch`) names; `clockwise`,
                `reverse`, `start_angle`, `taper_angle` and `taper_outward` have
                defaults.

        Returns:
            dict[str, Any]: The helix.
        """
        input_data = normalize_input(input_data, CreateHelixInput)
        result = await adapter.create_helix(HelixParameters(**input_data.model_dump()))
        require_success(result, context="Failed to create the helix")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Made {data.get('name', 'a helix')}: "
            f"{data.get('revolutions', 0):g} turns at {data.get('pitch_mm', 0):g} mm "
            f"pitch, {data.get('length_mm', 0):g} mm long",
            "helix": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_loft(input_data: CreateLoftInput) -> dict[str, Any]:
        """Loft a solid through two or more closed profile sketches, in order (Insert > Boss/Base > Loft).

        Use it for shapes that change section, such as a wing or a transition duct. Put
        each profile on its own plane (see `create_reference_plane`). Needs: an open
        part with the profile sketches. Changes: adds a Loft feature. Returns: `loft`
        with `name`, `profiles` and `guide_curves`.

        Args:
            input_data: The loft. `profiles` (sketch names, in order) is required;
                `guide_curves`, `start_tangent`, `end_tangent` and `merge_result`
                have defaults.

        Returns:
            dict[str, Any]: The created loft.
        """
        input_data = normalize_input(input_data, CreateLoftInput)
        params = LoftParameters(
            profiles=input_data.profiles,
            guide_curves=input_data.guide_curves,
            start_tangent=input_data.start_tangent,
            end_tangent=input_data.end_tangent,
            merge_result=input_data.merge_result,
        )
        result = await adapter.create_loft(params)
        require_success(result, context="Failed to create loft")
        feature = result.data
        return {
            "status": "success",
            "message": f"Created loft: {_result_value(feature, 'feature_name', 'name', default='Loft')}",
            "loft": {
                "name": _result_value(feature, "feature_name", "name", default="Loft"),
                "profiles": input_data.profiles,
                "guide_curves": input_data.guide_curves,
            },
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def insert_component(input_data: InsertComponentInput) -> dict[str, Any]:
        """Insert a part or sub-assembly file into the active assembly at a position in mm.

        Use it after `create_assembly`, then position components with `add_mate`. The
        file must contain solid geometry; an empty or missing file is an error. Needs:
        an open, active assembly and the file on disk. Changes: adds a component.
        Returns: `component` with its instance name (`component`, which `add_mate`
        takes), `file_path`, `position` and the counts before and after.

        Args:
            input_data: The component. `file_path` is required; `x`, `y`, `z` (mm
                from the assembly origin) default to 0.

        Returns:
            dict[str, Any]: The inserted component.
        """
        input_data = normalize_input(input_data, InsertComponentInput)
        result = await adapter.insert_component(
            input_data.file_path, input_data.x, input_data.y, input_data.z
        )
        require_success(result, context="Failed to insert component")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Inserted {data.get('component', 'component')}",
            "component": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def add_mate(input_data: AddMateInput) -> dict[str, Any]:
        """Mate two components of the active assembly: coincident, concentric, parallel, perpendicular, tangent, distance or angle.

        Each side is a named reference plane or axis (`entity_a`, e.g. "Front Plane"),
        or a face given by a point on it (`face_a`, mm, in that part's own coordinates):
        a pin's round face and a hole's face make a concentric mate. Get instance names
        from `list_components`. Needs: an open assembly with both components. Changes:
        adds a mate and may move components. Returns: `mate` with `mate_type`,
        `components`, `entities`, `geometry_moved` and `moved_components`.

        Args:
            input_data: The mate. `component_a` and `component_b` are required;
                each side takes `entity_*` or `face_*` (default "Front Plane");
                `mate_type` (coincident), `alignment`, `distance` (mm) and `angle`
                (degrees) have defaults.

        Returns:
            dict[str, Any]: The mate added.
        """
        input_data = normalize_input(input_data, AddMateInput)
        result = await adapter.add_mate(
            input_data.component_a,
            input_data.component_b,
            input_data.entity_a or "Front Plane",
            input_data.entity_b or "Front Plane",
            input_data.mate_type,
            input_data.alignment,
            input_data.distance,
            input_data.angle,
            input_data.face_a,
            input_data.face_b,
        )
        require_success(result, context="Failed to add mate")
        data = result.data if isinstance(result.data, dict) else {}
        message = (
            f"Added {input_data.mate_type} mate between "
            f"{input_data.component_a} and {input_data.component_b}"
        )
        # SolidWorks accepts a mate whose constraint is already
        # satisfied and moves nothing. That is a real success, but
        # saying so plainly beats leaving the caller to infer it.
        if data.get("geometry_moved") is False:
            message += " (no component moved - the constraint was already satisfied)"
        return {
            "status": "success",
            "message": message,
            "mate": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_component_state(input_data: SetComponentStateInput) -> dict[str, Any]:
        """Fix or float an assembly component, make a sub-assembly flexible, or hide it or make it transparent.

        Float a part so mates can position it (the first part inserted is fixed); fix
        one to hold it still. Make a sub-assembly flexible so its own mates move in
        this assembly (a crank whose knob turns). Hide a component (`visible` false)
        or make it `transparent` to see the parts inside. Only what you pass changes:
        the component's suppression, configuration and other states are kept. Needs:
        an open assembly. Changes: the states you pass. Returns: `state` with
        `component`, `before` and `after` (`fixed`, `flexible`, `visible` and the
        properties kept), and `appearance` (`visible`, `transparent`) when you
        changed it.

        Args:
            input_data: The component and what to change: `fixed`, `flexible`,
                `visible`, `transparent`, any of them.

        Returns:
            dict[str, Any]: The state before and after.
        """
        input_data = normalize_input(input_data, SetComponentStateInput)
        data: dict[str, Any] = {"component": input_data.component}
        words = []
        execution_time = 0.0
        if input_data.fixed is not None or input_data.flexible is not None:
            result = await adapter.set_component_state(
                input_data.component, input_data.fixed, input_data.flexible
            )
            require_success(result, context="Failed to set the component state")
            data = result.data if isinstance(result.data, dict) else data
            execution_time = result.execution_time or 0.0
            after = data.get("after", {})
            if input_data.fixed is not None:
                words.append("fixed" if after.get("fixed") else "floating")
            if input_data.flexible is not None:
                words.append("flexible" if after.get("flexible") else "rigid")
        if input_data.visible is not None or input_data.transparent is not None:
            require_capability(
                adapter,
                "set_component_appearance",
                "Active adapter can't hide components or make them transparent",
            )
            shown = await adapter.set_component_appearance(
                input_data.component, input_data.visible, input_data.transparent
            )
            require_success(shown, context="Failed to set the component state")
            appearance = shown.data or {}
            data = {**data, "appearance": appearance}
            execution_time += shown.execution_time or 0.0
            if input_data.visible is not None:
                words.append("shown" if appearance.get("visible") else "hidden")
            if input_data.transparent is not None:
                words.append("transparent" if input_data.transparent else "opaque")
        return {
            "status": "success",
            "message": f"{input_data.component} is now {' and '.join(words)}",
            "state": data,
            "execution_time": execution_time,
        }

    @mcp.tool()
    async def list_components() -> dict[str, Any]:
        """List the top-level components of the active assembly by instance name, e.g. "bracket-1".

        Use it before `add_mate`, which takes these names. Needs: an open, active
        assembly. Read-only. Returns: `components` (instance names).
        """
        result = await adapter.list_components()
        require_success(result, context="Failed to list components")
        components = result.data if isinstance(result.data, list) else []
        return {
            "status": "success",
            "message": f"{len(components)} component(s) in the assembly",
            "components": components,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def delete_feature(input_data: DeleteFeatureInput) -> dict[str, Any]:
        """Delete a feature or sketch from the active model, along with the features that depend on it.

        Ask the user before you call it: deleting a sketch also deletes every feature
        built from it (a cut, a boss), and deleting a feature deletes everything that
        depends on it. Use `suppress_feature` instead when you might want it back. Find
        names and dependents with `list_features`. Needs: an open part or assembly.
        Changes: removes the feature and its dependents (`undo` can restore them).
        Returns: `data` with `deleted`, `removed_features` (every feature that went,
        dependents included), `features_before` and `features_after`; the message names
        the dependents, and a `warning` says so whenever more than the named feature
        went: tell the user.

        Args:
            input_data: The feature. `name` (e.g. "Fillet1") is required.

        Returns:
            dict[str, Any]: What was deleted.
        """
        input_data = normalize_input(input_data, DeleteFeatureInput)
        result = await adapter.delete_feature(input_data.name)
        require_success(result, context="Failed to delete feature")
        data = result.data if isinstance(result.data, dict) else {}
        removed = data.get("removed_features") or [input_data.name]
        dependents = [n for n in removed if n != input_data.name.split("@", 1)[0]]
        reply: dict[str, Any] = {
            "status": "success",
            "message": (
                f"Deleted {input_data.name}"
                + (
                    f" and its dependents: {', '.join(dependents)}"
                    if dependents
                    else ""
                )
            ),
            "data": data,
            "execution_time": result.execution_time,
        }
        if dependents:
            reply["warning"] = (
                f"Deleting {input_data.name} also deleted {', '.join(dependents)}. "
                "Tell the user; `undo` restores them."
            )
        return reply

    @mcp.tool()
    async def suppress_feature(input_data: SuppressFeatureInput) -> dict[str, Any]:
        """Suppress or unsuppress a feature of the active model; suppressed features stay in the tree but are not built.

        Use it to turn off a feature that breaks the rebuild without deleting it. It
        acts in the active configuration only, unless `configurations` is "all" or a
        list of names. Needs: an open part or assembly. Changes: the feature's
        suppression state, and its children's. Returns: `data` with `feature`,
        `requested`, `suppressed` (read back in the active configuration; null when
        unreadable), `was_suppressed` and `configurations` (where it applied).

        Args:
            input_data: The feature. `name` is required; `suppress` defaults to on
                (pass false to unsuppress).

        Returns:
            dict[str, Any]: The new state.
        """
        input_data = normalize_input(input_data, SuppressFeatureInput)
        result = await adapter.suppress_feature(
            input_data.name, input_data.suppress, input_data.configurations
        )
        require_success(result, context="Failed to suppress feature")
        data = result.data if isinstance(result.data, dict) else {}
        verb = "Suppressed" if input_data.suppress else "Unsuppressed"
        message = f"{verb} {input_data.name}"
        where = _configurations_named(data)
        if where:
            message += f" in {', '.join(where)}"
        if data.get("suppressed") is None:
            message += " (state could not be read back)"
        return {
            "status": "success",
            "message": message,
            "data": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def rename_feature(input_data: RenameFeatureInput) -> dict[str, Any]:
        """Rename a feature in the active model's feature tree.

        Use it to give features meaningful names (e.g. "MountingHoles"). The new name is
        read back: a name another feature already uses is an error. Renaming to the
        current name succeeds with no change. Needs: an open part or assembly. Changes:
        the feature's name. Returns: `data` with `old_name`, `new_name`, `renamed` and,
        when unchanged, `reason`.

        Args:
            input_data: The rename. `old_name` and `new_name` are required.

        Returns:
            dict[str, Any]: The rename.
        """
        input_data = normalize_input(input_data, RenameFeatureInput)
        result = await adapter.rename_feature(input_data.old_name, input_data.new_name)
        require_success(result, context="Failed to rename feature")
        data = result.data if isinstance(result.data, dict) else {}
        if data.get("renamed") is False:
            return {
                "status": "success",
                "message": (
                    f"{input_data.old_name} unchanged: "
                    + str(data.get("reason") or "no change")
                ),
                "data": data,
                "execution_time": result.execution_time,
            }
        return {
            "status": "success",
            "message": (
                f"Renamed {data.get('old_name', input_data.old_name)} to "
                f"{data.get('new_name', input_data.new_name)}"
            ),
            "data": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def select_feature(input_data: SelectFeatureInput) -> dict[str, Any]:
        """Select a feature, sketch, plane or component by name in the active document.

        Use it to set up a selection that the next SolidWorks operation acts on.
        `append` adds to the selection instead of replacing it. A name that can't be
        selected is an error. Needs: an open document. Changes: the selection only.
        Returns: `data` with `selected_name` and `selection_count`.

        Args:
            input_data: The selection. `feature_name` is required; `append` is off.

        Returns:
            dict[str, Any]: The selection.
        """
        input_data = normalize_input(input_data, SelectFeatureInput)
        result = await adapter.select_feature(
            input_data.feature_name, input_data.append
        )
        require_success(result)
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": (
                f"Selected {data.get('selected_name', input_data.feature_name)} "
                f"({data.get('selection_count', '?')} selected)"
            ),
            "data": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def select_face_edges(input_data: SelectFaceEdgesInput) -> dict[str, Any]:
        """Select every edge of one face of the active part, ready for `add_fillet` or `add_chamfer` with no edge names.

        Pick the face with one of `point` (a point on it, mm), `side` (top, bottom,
        front, back, right, left or +X..-Z; the furthest flat face that way) or `plane`
        (the face lying on that plane). `edge_type` narrows to linear or circular edges
        (hole rims). Needs: an open part. Changes: the selection only. Returns: `data`
        with `face`, `edges`, `selected_edges` and `selection_count`.

        Args:
            input_data: The face. Give exactly one of `point`, `side` or `plane`;
                `edge_type` (all) and `append` (off) have defaults.

        Returns:
            dict[str, Any]: The edges selected.
        """
        input_data = normalize_input(input_data, SelectFaceEdgesInput)
        result = await adapter.select_face_edges(
            input_data.point,
            input_data.side,
            input_data.plane,
            input_data.edge_type,
            input_data.append,
        )
        require_success(result)
        data = result.data if isinstance(result.data, dict) else {}
        kinds = sorted({e.get("curve", "other") for e in data.get("edges", [])})
        return {
            "status": "success",
            "message": (
                f"Selected {data.get('selected_edges', 0)} edge(s) "
                f"({', '.join(kinds)}) on the face at "
                f"{data.get('face', {}).get('center_mm')} mm"
            ),
            "data": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def rebuild_model(
        input_data: RebuildModelInput | None = None,
    ) -> dict[str, Any]:
        """Rebuild the active model and report each feature that fails, with the reason and a fix.

        Use it after `set_dimension` or other edits to confirm the model is sound.
        Failing features make the call an error whose `data.errors` names each one, its
        SolidWorks error, what it depends on and a `hint`; warnings alone still succeed.
        Needs: an open part or assembly. Changes: rebuilds the model. Returns: `data`
        with `rebuilt`, `errors`, `error_count`, `warning_count` and `summary`.

        Args:
            input_data: Nothing is required: `top_level_only` is off (a full
                rebuild).

        Returns:
            dict[str, Any]: The rebuild report.
        """
        input_data = normalize_input(input_data or {}, RebuildModelInput)
        result = require_success(
            await adapter.rebuild_model(input_data.top_level_only), with_data=True
        )
        data = result.data if isinstance(result.data, dict) else None
        response: dict[str, Any] = {
            "status": "success",
            "message": (data or {}).get("summary") or "Rebuilt",
            "execution_time": result.execution_time,
        }
        if data is not None:
            response["data"] = data
        return response

    @mcp.tool()
    async def undo(input_data: UndoInput | None = None) -> dict[str, Any]:
        """Undo the last operations in the active model (Edit > Undo).

        Use it to step back after a feature went wrong. SolidWorks accepts an undo with
        nothing to undo, so the reply says whether the feature tree changed. Needs: an
        open document. Changes: reverts the last `count` operations. Returns: `data`
        with `requested_steps`, `features_before`, `features_after` and `tree_changed`.

        Args:
            input_data: Nothing is required: `count` defaults to 1.

        Returns:
            dict[str, Any]: What changed.
        """
        input_data = normalize_input(input_data or UndoInput(), UndoInput)
        result = await adapter.undo(input_data.count)
        require_success(result, context="Failed to undo")
        data = result.data if isinstance(result.data, dict) else {}
        changed = data.get("tree_changed")
        if changed is False:
            message = (
                f"Undo of {input_data.count} step(s) left the feature "
                "tree unchanged - there was nothing to undo"
            )
        else:
            message = f"Undid {input_data.count} step(s)"
        return {
            "status": "success",
            "message": message,
            "data": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_reference_plane(
        input_data: CreateReferencePlaneInput,
    ) -> dict[str, Any]:
        """Add a reference plane offset from, at an angle to, or on a plane or flat face.

        Use it to sketch somewhere other than the three default planes: pass the new
        plane's name to `create_sketch`. Offset: `reference` and a non-zero `offset`
        (mm). Angle: `reference`, `angle` (degrees) and `axis`, an axis lying in the
        reference (make one with `create_axis`). Face: `face_point`, a point on a flat
        face (sloped or not), or `face_id`, with an `offset` or 0 for a plane on the face. Needs: an
        open part. Changes: adds a plane feature. Returns: `plane` with `name` and the
        inputs used.

        Args:
            input_data: The plane. Exactly one of `reference` and `face_point`;
                then `offset`, or `angle` with `axis`; `flip` is off.

        Returns:
            dict[str, Any]: The new plane.
        """
        input_data = normalize_input(input_data, CreateReferencePlaneInput)
        result = await adapter.create_reference_plane(
            input_data.reference,
            input_data.offset,
            input_data.angle,
            input_data.flip,
            input_data.axis,
            pick(input_data, "face"),
        )
        require_success(result, context="Failed to create reference plane")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Created reference plane: {data.get('name', 'Plane')}",
            "plane": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_axis(input_data: CreateAxisInput) -> dict[str, Any]:
        """Add a reference axis along the model's x, y or z direction, through the origin.

        Use it before `pattern_circular`, which rotates features about an axis. It is
        built where two default planes meet. Needs: an open part. Changes: adds an axis
        feature. Returns: `axis` with `name` (e.g. "Axis1", for
        `create_reference_plane`'s `axis`), `reference`, `planes` and the feature counts.

        Args:
            input_data: The axis. `reference` ("x", "y" or "z") is required.

        Returns:
            dict[str, Any]: The new axis.
        """
        input_data = normalize_input(input_data, CreateAxisInput)
        result = await adapter.create_axis(input_data.reference)
        require_success(result, context="Failed to create axis")
        data = result.data if isinstance(result.data, dict) else {}
        axis_name = data.get("reference", input_data.reference)
        return {
            "status": "success",
            "message": f"Created {axis_name} axis",
            "axis": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_reference_point(
        input_data: CreateReferencePointInput,
    ) -> dict[str, Any]:
        """Add a reference point on an edge (at a distance or percentage along it) or at the centre of a face.

        Use it to mark a position for a later feature or measurement. Pick the edge or
        face with a point on it in mm. Needs: an open part with that edge or face.
        Changes: adds a point feature. Returns: `point` with `mode`, `at_mm`,
        `distance_mm` or `percent`, and the feature counts.

        Args:
            input_data: The point. `mode` (along_curve or face_center) and `x`,
                `y`, `z` (mm) are required; for along_curve give one of `distance`
                (mm) or `percent`.

        Returns:
            dict[str, Any]: The new point.
        """
        input_data = normalize_input(input_data, CreateReferencePointInput)
        result = await adapter.create_reference_point(
            input_data.mode,
            input_data.x,
            input_data.y,
            input_data.z,
            input_data.distance,
            input_data.percent,
        )
        require_success(result, context="Failed to create reference point")
        data = result.data if isinstance(result.data, dict) else {}
        where = (
            f"{data.get('percent')}% along a curve"
            if data.get("percent") is not None
            else (
                f"{data.get('distance_mm')} mm along a curve"
                if data.get("distance_mm") is not None
                else "a face centre"
            )
        )
        return {
            "status": "success",
            "message": f"Created a reference point at {where}",
            "point": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def mirror_feature(input_data: MirrorFeatureInput) -> dict[str, Any]:
        """Mirror solid bodies or features of the active part about a plane.

        Use it for symmetric parts: model one half, then mirror. Body mirroring (the
        default) is what works for lofts and sweeps; to mirror a cut, name the cut and
        set `mirror_bodies` off. It fails when the volume doesn't change, which means
        nothing was mirrored. Needs: an open part with the named bodies or features.
        Changes: adds a Mirror feature. Returns: `mirror` with `name`, `mirrored`,
        `mirror_plane`, `merge`, `mirror_bodies`, and `volume_before`,
        `volume_after` and `volume_change` (mm³, negative for a cut).

        Args:
            input_data: The mirror. `features` (at least one name) and
                `mirror_plane` (e.g. "Right Plane") are required; `merge` and
                `mirror_bodies` are on.

        Returns:
            dict[str, Any]: The mirror created.
        """
        input_data = normalize_input(input_data, MirrorFeatureInput)
        result = await adapter.mirror_feature(
            input_data.features,
            input_data.mirror_plane,
            input_data.merge,
            input_data.mirror_bodies,
        )
        require_success(result, context="Failed to mirror feature")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Mirrored {', '.join(input_data.features)} "
            f"about {input_data.mirror_plane}",
            "mirror": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def pattern_circular(input_data: PatternCircularInput) -> dict[str, Any]:
        """Repeat features of the active part around an axis, e.g. a ring of bosses or ribs.

        Create the axis first with `create_axis`. Bosses and cuts both work (a ring of
        holes is a patterned cut). It fails when the volume doesn't change, which
        means no instance landed on the part. Needs: an open part with the named
        features and axis. Changes: adds a circular pattern feature. Returns:
        `pattern` with `name`, `patterned`, `axis`, `count`, `angle`,
        `equal_spacing`, and `volume_before`, `volume_after` and `volume_change`
        (mm³, negative for cuts).

        Args:
            input_data: The pattern. `features` (at least one), `axis` and `count`
                (2 or more, the original included) are required; `angle` (360) and
                `equal_spacing` (on) have defaults.

        Returns:
            dict[str, Any]: The pattern created.
        """
        input_data = normalize_input(input_data, PatternCircularInput)
        result = await adapter.pattern_circular(
            input_data.features,
            input_data.axis,
            input_data.count,
            input_data.angle,
            input_data.equal_spacing,
        )
        require_success(result, context="Failed to pattern feature")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Patterned {', '.join(input_data.features)} "
            f"around {input_data.axis} ({input_data.count} instances)",
            "pattern": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def pattern_linear(input_data: PatternLinearInput) -> dict[str, Any]:
        """Repeat features of the active part in a row or a grid, e.g. a row of holes.

        Give the direction as a point on a straight edge (mm) or an axis name; add
        `direction2` for a grid. Bosses and cuts both work. SolidWorks picks which
        way an edge points; if instances land off the part, set `reverse` or
        `reverse2`. It fails when the volume doesn't change, which means no
        instance landed on the part. Needs: an open
        part with the named features. Changes: adds a linear pattern feature.
        Returns: `pattern` with `name`, `patterned`, `count`, `spacing_mm`, and
        `volume_before`, `volume_after` and `volume_change` (mm³).

        Args:
            input_data: The pattern. `features`, `direction`, `count` (2+) and
                `spacing` (mm) are required; `direction2`, `count2` and `spacing2`
                make a grid.

        Returns:
            dict[str, Any]: The pattern created.
        """
        input_data = normalize_input(input_data, PatternLinearInput)
        result = await adapter.pattern_linear(
            input_data.features,
            input_data.direction,
            input_data.count,
            input_data.spacing,
            input_data.direction2,
            input_data.count2,
            input_data.spacing2,
            input_data.reverse,
            input_data.reverse2,
        )
        require_success(result, context="Failed to pattern features")
        data = result.data if isinstance(result.data, dict) else {}
        grid = f" x {input_data.count2}" if input_data.direction2 is not None else ""
        return {
            "status": "success",
            "message": f"Patterned {', '.join(input_data.features)} "
            f"({input_data.count}{grid} instances)",
            "pattern": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_shell(input_data: CreateShellInput) -> dict[str, Any]:
        """Hollow the active part to a wall thickness, opening the faces picked.

        Use it for boxes, housings and cups: pick the face to open with a point on
        it (mm). It fails when the volume doesn't change. Needs: an open part with a
        solid body. Changes: adds a Shell feature. Returns: `shell` with `name`,
        `thickness_mm`, `faces_removed`, and `volume_before`, `volume_after` and
        `volume_change` (mm³).

        Args:
            input_data: The shell. `thickness` (mm) is required; `faces` lists a
                point on each face to remove; `outward` puts the wall outside.

        Returns:
            dict[str, Any]: The shell created.
        """
        input_data = normalize_input(input_data, CreateShellInput)
        result = await adapter.create_shell(
            input_data.thickness, input_data.faces, input_data.outward
        )
        require_success(result, context="Failed to shell the part")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Shelled the part to {input_data.thickness} mm walls",
            "shell": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def add_draft(input_data: AddDraftInput) -> dict[str, Any]:
        """Draft faces of the active part by an angle, e.g. for a moulded part.

        Pick each face to draft and the neutral face it pivots on (usually the
        parting or bottom face) with a point on each (mm). It fails when the volume
        doesn't change. Needs: an open part. Changes: adds a Draft feature.
        Returns: `draft` with `name`, `angle`, `faces_drafted`, and
        `volume_before`, `volume_after` and `volume_change` (mm³).

        Args:
            input_data: The draft. `angle` (degrees, under 90), `faces` (at least
                one point) and `neutral_face` (a point) are required.

        Returns:
            dict[str, Any]: The draft created.
        """
        input_data = normalize_input(input_data, AddDraftInput)
        result = await adapter.add_draft(
            input_data.angle,
            input_data.faces,
            input_data.neutral_face,
            input_data.reverse,
        )
        require_success(result, context="Failed to draft faces")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Drafted {len(input_data.faces)} face(s) by {input_data.angle} degrees",
            "draft": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_rib(input_data: CreateRibInput) -> dict[str, Any]:
        """Add a rib from a sketched line, stiffening a wall or the inside of a shell.

        Sketch an open line where the rib goes (it can stop short of the walls; the
        rib extends to meet them), close the sketch, then call this with its name.
        It fails when the volume doesn't change. Needs: an open part and the rib
        sketch. Changes: adds a Rib feature. Returns: `rib` with `name`, `sketch`,
        `thickness_mm`, and `volume_before`, `volume_after` and `volume_change` (mm³).

        Args:
            input_data: The rib. `sketch` and `thickness` (mm) are required;
                `both_sides` is on.

        Returns:
            dict[str, Any]: The rib created.
        """
        input_data = normalize_input(input_data, CreateRibInput)
        result = await adapter.create_rib(
            input_data.sketch,
            input_data.thickness,
            input_data.both_sides,
            input_data.flip_material,
            input_data.normal_to_sketch,
        )
        require_success(result, context="Failed to create rib")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Added a {input_data.thickness} mm rib from {input_data.sketch}",
            "rib": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_base_flange(input_data: CreateBaseFlangeInput) -> dict[str, Any]:
        """Start a sheet-metal part: a base flange from a sketch, with its thickness, bend radius and K-factor.

        A closed sketch (a rectangle) makes a flat plate; an open one (a line or an L)
        makes a bent profile extruded by `depth`. Use it as a sheet-metal part's
        first feature, then `add_edge_flange`, `create_sketched_bend` and
        `set_flat_pattern`; export the blank with `export_flat_pattern`. The values
        are read back from the feature. Needs: an open part with the profile sketch
        closed. Changes: adds a Base-Flange feature and makes the part sheet metal.
        Returns: `flange` with `name`, `thickness_mm`, `bend_radius_mm`, `k_factor`
        and `volume_after` (mm³).

        Args:
            input_data: The flange. `thickness` and `bend_radius` (mm) are required;
                `k_factor` is 0.5; `depth` only for an open profile.

        Returns:
            dict[str, Any]: The base flange.
        """
        input_data = normalize_input(input_data, CreateBaseFlangeInput)
        result = await adapter.create_base_flange(
            input_data.thickness,
            input_data.bend_radius,
            input_data.k_factor,
            input_data.depth,
            input_data.sketch,
            input_data.reverse,
        )
        require_success(result, context="Failed to create the base flange")
        data = result.data if isinstance(result.data, dict) else {}
        thickness = data.get("thickness_mm", input_data.thickness)
        return {
            "status": "success",
            "message": f"Made a {thickness:g} mm sheet-metal base flange from "
            f"{data.get('sketch', 'the sketch')}",
            "flange": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def add_edge_flange(input_data: AddEdgeFlangeInput) -> dict[str, Any]:
        """Add a flange to one edge of a sheet-metal part, at a length and angle.

        Pick the edge with a point on it in mm (`edge_point`), e.g. on the top
        face's long edge, or its id (`edge_id`). `length` is measured from that edge, so on a 2 mm sheet a
        20 mm flange stands 22 mm above the bottom face. It fails when the volume
        doesn't change. Needs: a sheet-metal part (`create_base_flange` first).
        Changes: adds an Edge-Flange feature. Returns: `flange` with `name`,
        `edge_length_mm` (to check the pick) and `volume_change` (mm³).

        Args:
            input_data: The flange. `edge_point` ([x, y, z] mm) and `length` (mm)
                are required; `angle` is 90 and the bend radius the sheet's.

        Returns:
            dict[str, Any]: The edge flange.
        """
        input_data = normalize_input(input_data, AddEdgeFlangeInput)
        result = await adapter.add_edge_flange(
            cast(Pick, pick(input_data, "edge")),
            input_data.length,
            input_data.angle,
            input_data.bend_radius,
            input_data.flip,
        )
        require_success(result, context="Failed to add the edge flange")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Added a {input_data.length:g} mm edge flange at "
            f"{input_data.angle:g}° on the {data.get('edge_length_mm')} mm edge",
            "flange": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_sketched_bend(
        input_data: CreateSketchedBendInput | None = None,
    ) -> dict[str, Any]:
        """Bend a sheet-metal part along a line sketched on one of its faces.

        Sketch a line across a face of the sheet (`create_sketch` with `face_point`,
        then `add_line`), close the sketch, then call this. SolidWorks chooses which
        side of the line stays put; the reply's `bounding_box_mm` shows which side
        moved, and `reverse` bends the other way. Needs: a sheet-metal part and the
        bend-line sketch. Changes: adds a Sketched Bend feature. Returns: `bend`
        with `name` and `bounding_box_mm`.

        Args:
            input_data: Nothing is required: `angle` is 90, the bend radius the
                sheet's, and the sketch the last closed one.

        Returns:
            dict[str, Any]: The bend.
        """
        input_data = normalize_input(input_data, CreateSketchedBendInput)
        result = await adapter.create_sketched_bend(
            input_data.angle,
            input_data.bend_radius,
            input_data.sketch,
            input_data.reverse,
        )
        require_success(result, context="Failed to create the sketched bend")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Bent the sheet {input_data.angle:g}° along "
            f"{data.get('sketch', 'the sketch')}",
            "bend": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_flat_pattern(
        input_data: SetFlatPatternInput | None = None,
    ) -> dict[str, Any]:
        """Flatten a sheet-metal part to its blank, or fold it back, and measure it.

        Flattened, `bounding_box_mm` is the blank to cut: check it against the
        part's size and the bend allowance before `export_flat_pattern` writes the
        DXF. Fold it back before adding more features. Needs: a sheet-metal part.
        Changes: unsuppresses (flat) or suppresses (folded) the Flat-Pattern
        feature. Returns: `flat`, `feature` and `bounding_box_mm`.

        Args:
            input_data: `flat` is true (flatten); false folds the part back.

        Returns:
            dict[str, Any]: The state and the part's size in it.
        """
        input_data = normalize_input(input_data, SetFlatPatternInput)
        result = await adapter.set_flat_pattern(input_data.flat)
        require_success(result, context="Failed to change the flat pattern")
        data = result.data if isinstance(result.data, dict) else {}
        size = (data.get("bounding_box_mm") or {}).get("size")
        state = "Flattened: the blank is" if input_data.flat else "Folded: the part is"
        return {
            "status": "success",
            "message": f"{state} {size} mm",
            **data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def list_hole_sizes(input_data: ListHoleSizesInput) -> dict[str, Any]:
        """List the Hole Wizard's hole types and sizes for a standard, or one size's dimensions.

        Read from SolidWorks' installed Hole Wizard library, so the sizes are the
        ones `create_hole` accepts; it works without SolidWorks running. Give
        `hole_type` for every hole type of that kind with its sizes, add `fastener`
        for one type only, or `size` for its dimensions (counterbore diameter and
        depth, head diameter, pitch: mm, inches for ansi_inch). Needs: SolidWorks'
        Toolbox library on this machine (or `SOLIDWORKS_MCP_HOLE_LIBRARY`). Changes:
        nothing. Returns: `library` with `standard`, `hole_type`, `units` and either
        `hole_types` (each `name` and `sizes`) or `fastener` and `dimensions`.

        Args:
            input_data: What to list. `hole_type` is required; `standard` is iso.

        Returns:
            dict[str, Any]: The hole types and sizes, or one size's dimensions.
        """
        input_data = normalize_input(input_data, ListHoleSizesInput)
        result = await adapter.list_hole_sizes(
            input_data.standard,
            input_data.hole_type,
            input_data.fastener,
            input_data.size,
        )
        require_success(result, context="Failed to read the Hole Wizard library")
        data = result.data if isinstance(result.data, dict) else {}
        if "dimensions" in data:
            message = f"{data['fastener']} {data['dimensions']['size']} dimensions"
        else:
            names = ", ".join(t["name"] for t in data.get("hole_types", []))
            message = (
                f"{input_data.hole_type} hole types ({input_data.standard}): {names}"
            )
        return {
            "status": "success",
            "message": message,
            "library": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_hole(input_data: CreateHoleInput) -> dict[str, Any]:
        """Add a standard Hole Wizard hole (simple, counterbored, countersunk or tapped) at a point on a flat face.

        Use it instead of sketching a circle and cutting: the hole is sized from the
        standard, so it fits the fastener and a drawing shows its callout. Several
        holes on one face: give the rest as `positions` (one feature, a hole at each
        point); a regular grid can also use `pattern_linear`. Sizes come from the
        Hole Wizard library (`list_hole_sizes`): an unknown size is refused, with the
        nearest ones, before anything is made. A simple hole can't be through all in
        SolidWorks, so it is made blind through the part (`end_condition_used`, with
        a warning). It fails when the volume doesn't change. A tapped hole's thread
        is not modelled; when fasteners matter, ask whether to add one with
        `create_thread` (`kind` internal, sizes from `list_thread_sizes`) at the
        hole's edge. Needs: an open part with a flat face at `face_point`. Changes: adds a hole feature. Returns: `hole`
        with `name`, `hole_count`, `hole_type`, `standard`, `fastener` (the hole type
        used), `size`, `end_condition`, `end_condition_used`, and `volume_before`,
        `volume_after` and `volume_change` (mm³).

        Args:
            input_data: The hole. `face_point`, `hole_type` and `size` are
                required; `standard` is iso and `end_condition` through_all (blind
                needs `depth`).

        Returns:
            dict[str, Any]: The hole created.
        """
        input_data = normalize_input(input_data, CreateHoleInput)
        result = await adapter.create_hole(
            input_data.face_point,
            input_data.hole_type,
            input_data.standard,
            input_data.size,
            input_data.end_condition,
            input_data.depth,
            input_data.positions,
            input_data.fastener,
            input_data.face_id,
        )
        require_success(result, context="Failed to create hole")
        data = result.data if isinstance(result.data, dict) else {}
        count = int(data.get("hole_count", 1))
        kind = f"{data.get('size', input_data.size)} {input_data.hole_type}"
        return {
            "status": "success",
            "message": (
                f"Added a {kind} hole" if count == 1 else f"Added {count} {kind} holes"
            ),
            "hole": data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def add_cosmetic_thread(input_data: AddCosmeticThreadInput) -> dict[str, Any]:
        """Add a cosmetic thread to a hole or shaft, so drawings show the thread callout.

        Pick the circular edge where the thread starts with a point on it (mm)
        or its id. The thread is drawn, not modelled, so the volume must not change; it fails if it
        does. Needs: an open part with a round edge at `edge_point`. Changes: adds a
        Cosmetic Thread feature. Returns: `thread` with `name`, `size`,
        `diameter_mm`, `end_type` and `depth_mm`.

        Args:
            input_data: The thread. `edge_point` and `size` are required;
                `diameter` comes from a metric size; blind (the default) needs
                `depth`.

        Returns:
            dict[str, Any]: The thread added.
        """
        input_data = normalize_input(input_data, AddCosmeticThreadInput)
        result = await adapter.add_cosmetic_thread(
            cast(Pick, pick(input_data, "edge")),
            input_data.size,
            cast(float, input_data.diameter),
            input_data.end_type,
            input_data.depth,
            input_data.standard,
        )
        require_success(result, context="Failed to add cosmetic thread")
        data = result.data if isinstance(result.data, dict) else {}
        return {
            "status": "success",
            "message": f"Added a {input_data.size} cosmetic thread",
            "thread": data,
            "execution_time": result.execution_time,
        }

    # Counted from the registry rather than hand-maintained. The literal that
    # used to live here had drifted: it read 15 while 16 tools were actually
    # registered, so the function misreported its own work and the test
    # enshrined the wrong number.
    tool_count = len(await mcp.list_tools())
    return tool_count
