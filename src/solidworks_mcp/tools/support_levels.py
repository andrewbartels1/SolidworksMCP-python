"""How far to trust each registered tool, in one reviewable table.

Every tool has exactly one support level:

- **stable**: checked by a live test on real SolidWorks, every input used,
  no known fault (or it never calls SolidWorks and is unit-tested);
- **beta**: works on SolidWorks, but has a known fault or covers only part
  of its COM call;
- **experimental**: implemented, never checked on real SolidWorks;
- **planned**: registered, but no adapter implements it yet (its
  description says "Not available yet"); its reason names the queue item
  that builds it;
- **deprecated**: works, but another tool replaces it; it keeps working
  until the next major release after ``since``, when it is removed.

``ToolRegistrar`` adds the level to each tool's tags and, for a beta,
experimental or deprecated tool, a ``warning`` to its successful results and
the same sentence at the start of its description. Fixing a fault
in the queue's small-faults list moves its tool up a level here.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Set
from dataclasses import dataclass
from enum import StrEnum


class SupportLevel(StrEnum):
    """The five support levels: four by trust, then the replaced tools."""

    STABLE = "stable"
    BETA = "beta"
    EXPERIMENTAL = "experimental"
    PLANNED = "planned"
    DEPRECATED = "deprecated"


@dataclass(frozen=True)
class Support:
    """One tool's support level and why it isn't higher.

    Attributes:
        level: The tool's support level.
        reason: One line on the gap; empty only for a stable tool. A
            deprecated tool's reason is ``"use `<tool>`."`` or
            ``"no replacement."``.
        since: The version a deprecated tool was deprecated in; empty for
            every other level.
    """

    level: SupportLevel
    reason: str = ""
    since: str = ""

    def __post_init__(self) -> None:
        """Require a reason below stable, and a version for a deprecated tool.

        Raises:
            ValueError: If a level below stable has no reason, a stable tool
                has one, or ``since`` is given for any level but deprecated
                (or missing for a deprecated tool).
        """
        if (self.level is SupportLevel.STABLE) == bool(self.reason):
            raise ValueError(
                "a reason is required below stable, and only there: "
                f"{self.level.value!r} with reason {self.reason!r}"
            )
        if (self.level is SupportLevel.DEPRECATED) != bool(self.since):
            raise ValueError(
                "a deprecated tool needs `since`, and only it: "
                f"{self.level.value!r} with since {self.since!r}"
            )

    def warning(self) -> str | None:
        """The sentence a successful beta, experimental or deprecated result carries.

        Returns:
            str | None: ``"Beta: <reason>"``, ``"Experimental: <reason>"`` or
            ``"Deprecated: <reason>"``; None for stable and planned tools (a
            planned tool never succeeds).
        """
        if self.level in (
            SupportLevel.BETA,
            SupportLevel.EXPERIMENTAL,
            SupportLevel.DEPRECATED,
        ):
            return f"{self.level.value.capitalize()}: {self.reason}"
        return None

    def replacement(self) -> str | None:
        """The tool a deprecated tool's reason names.

        Returns:
            str | None: The name in backticks in ``"use `<tool>`."``; None for
            ``"no replacement."`` and for every other level.
        """
        if self.level is not SupportLevel.DEPRECATED:
            return None
        match = re.fullmatch(r"use `(\w+)`\.", self.reason)
        return match.group(1) if match else None


def _major(version: str) -> int:
    """The major number of a ``X.Y.Z`` version."""
    return int(version.split(".", 1)[0])


def deprecation_problems(
    levels: Mapping[str, Support], registered: Set[str], version: str
) -> list[str]:
    """What is wrong with the table's deprecated entries.

    A deprecated tool names a registered replacement (or says there is
    none), and is gone once the package's major version passes the one it
    was deprecated in.

    Args:
        levels: The support table.
        registered: The names of the registered tools.
        version: The package version, ``X.Y.Z``.

    Returns:
        list[str]: One line per problem; empty when there is none.
    """
    problems = []
    for name, support in sorted(levels.items()):
        if support.level is not SupportLevel.DEPRECATED:
            continue
        replacement = support.replacement()
        if replacement is None and support.reason != "no replacement.":
            problems.append(
                f"{name}: the reason must be 'use `<tool>`.' or 'no replacement.'"
            )
        elif replacement is not None and replacement not in registered:
            problems.append(f"{name}: its replacement {replacement!r} is not a tool")
        if name in registered and _major(version) > _major(support.since):
            problems.append(
                f"{name}: deprecated in {support.since}, so remove it before {version}"
            )
    return problems


def planned_problems(levels: Mapping[str, Support]) -> list[str]:
    """Planned tools whose reason does not name the queue item that builds them.

    Args:
        levels: The support table.

    Returns:
        list[str]: One line per problem; empty when there is none.
    """
    return [
        f"{name}: a planned tool's reason names its queue item"
        for name, support in sorted(levels.items())
        if support.level is SupportLevel.PLANNED
        and not re.search(r"\bqueue item \d+\b", support.reason)
    ]


#: Tool families that never call SolidWorks; their tools are stable on unit
#: tests alone.
OFFLINE_FAMILIES = frozenset({"docs_discovery", "server_admin", "vba_generation"})

#: The release the eight duplicates of issue #174 were deprecated in.
_DEPRECATED_IN = "2.1.0"

_STABLE = Support(SupportLevel.STABLE)


def _deprecated(replacement: str | None) -> Support:
    """A tool deprecated in 2.1.0 in favour of ``replacement`` (or none).

    Args:
        replacement: The registered tool that replaces it, or None.

    Returns:
        Support: The deprecated entry.
    """
    reason = f"use `{replacement}`." if replacement else "no replacement."
    return Support(SupportLevel.DEPRECATED, reason, since=_DEPRECATED_IN)


def _notional(licence: str) -> Support:
    """A stress or Motion Analysis tool: ported, and never run by us.

    Args:
        licence: The add-in our test licence refuses.

    Returns:
        Support: The experimental entry, with the warning about its numbers.
    """
    return Support(
        SupportLevel.EXPERIMENTAL,
        "back-of-the-napkin numbers, notional at best: take them with a grain of salt "
        f"and check by hand. Never run by us (no {licence} licence).",
    )


_SIMULATION = _notional("Simulation")
_MOTION = _notional("Motion")

SUPPORT_LEVELS: dict[str, Support] = {
    # analysis
    "calculate_mass_properties": _deprecated("get_mass_properties"),
    "check_interference": Support(
        SupportLevel.BETA,
        "is clear for a component name that doesn't exist (#340); check names with `list_components`.",
    ),
    "get_mass_properties": _STABLE,
    "verify_model": _STABLE,
    "check_design_rules": _STABLE,
    # automation
    "generate_vba_code": _STABLE,
    # docs_discovery
    "discover_solidworks_docs": _STABLE,
    "find_related_api_members": _STABLE,
    "lookup_api_interface": _STABLE,
    "get_api_enum": _STABLE,
    "lookup_api_method": _STABLE,
    "search_solidworks_api_help": _STABLE,
    # drawing
    "add_dimension": _STABLE,
    "add_drawing_view": _deprecated("create_drawing_view"),
    "add_note": _STABLE,
    "auto_center_marks": _STABLE,
    "auto_dimension_view": _STABLE,
    "check_drawing": _STABLE,
    "create_detail_view": _STABLE,
    "create_drawing_view": _STABLE,
    "create_section_view": _STABLE,
    "create_technical_drawing": _STABLE,
    "list_drawing_views": _STABLE,
    "update_sheet_format": _STABLE,
    "update_title_block": _STABLE,
    # drawing_analysis
    "compare_drawing_versions": _STABLE,
    # drawing_automation
    "add_datum_tag": _STABLE,
    "add_gtol": _STABLE,
    "arrange_dimensions": _STABLE,
    "generate_drawing_package": _STABLE,
    "insert_bom_table": _STABLE,
    "insert_model_dimensions": _STABLE,
    "set_sheet_scale": _STABLE,
    # engineering_data
    "export_flat_pattern": _STABLE,
    "get_custom_properties": _STABLE,
    "get_material": _STABLE,
    "list_available_materials": _STABLE,
    "list_model_dimensions": _STABLE,
    "measure_entities": _STABLE,
    "set_custom_property": _STABLE,
    "set_material": _STABLE,
    # export
    "export_dwg": _STABLE,
    "export_iges": _STABLE,
    "export_image": _STABLE,
    "export_pdf": _STABLE,
    "export_step": _STABLE,
    "export_stl": _STABLE,
    # file_management
    "activate_document": _STABLE,
    "classify_feature_tree": _STABLE,
    "get_file_properties": _deprecated("get_model_info"),
    "get_model_info": _STABLE,
    "get_selected_entities": _STABLE,
    "list_configurations": _STABLE,
    "create_configuration": _STABLE,
    "activate_configuration": _STABLE,
    "delete_configuration": _STABLE,
    # assembly
    "create_exploded_view": _STABLE,
    "set_exploded_view": _STABLE,
    "pattern_components": _STABLE,
    "mirror_components": _STABLE,
    "replace_component": _STABLE,
    "add_balloons": _STABLE,
    # equations
    "list_equations": _STABLE,
    "set_equation": _STABLE,
    "delete_equation": _STABLE,
    "list_features": _STABLE,
    "list_open_documents": _STABLE,
    "load_assembly": _deprecated("open_model"),
    "load_part": _deprecated("open_model"),
    "pack_and_go_assembly": _STABLE,
    "save_as": _STABLE,
    "save_assembly": _deprecated("save_file"),
    "save_body_as_part": _STABLE,
    "save_file": _STABLE,
    "save_as_template": _STABLE,
    "save_part": _deprecated("save_file"),
    # macro_recording
    "execute_macro": _STABLE,
    # modeling
    "add_chamfer": _STABLE,
    "add_fillet": _STABLE,
    "add_mate": _STABLE,
    "close_model": _STABLE,
    "create_assembly": _STABLE,
    "create_axis": _STABLE,
    "create_cut_extrude": Support(
        SupportLevel.BETA,
        "ignores `draft_angle` (#340).",
    ),
    "create_drawing": _STABLE,
    "create_extrusion": Support(
        SupportLevel.BETA,
        "ignores `draft_angle` (#340).",
    ),
    "create_loft": _STABLE,
    "create_part": _STABLE,
    "create_reference_plane": _STABLE,
    "create_reference_point": _STABLE,
    "create_revolve": _STABLE,
    "create_sweep": _STABLE,
    "create_cut_sweep": _STABLE,
    "create_helix": _STABLE,
    "combine_bodies": _STABLE,
    "delete_bodies": _STABLE,
    "list_bodies": _STABLE,
    "move_copy_body": _STABLE,
    "scale_body": _STABLE,
    "split_body": _STABLE,
    "create_bounding_box": _STABLE,
    "create_center_of_mass_point": _STABLE,
    "create_coordinate_system": _STABLE,
    "get_appearance": _STABLE,
    "get_section_properties": _STABLE,
    "set_appearance": _STABLE,
    "add_dome": _STABLE,
    "add_equation_curve": _STABLE,
    "add_parabola": _STABLE,
    "create_cut_loft": _STABLE,
    "create_cut_revolve": _STABLE,
    "create_feature_folder": _STABLE,
    "delete_faces": _STABLE,
    "get_model_view": _STABLE,
    "list_sketch_entities": _STABLE,
    "move_feature": _STABLE,
    "get_drawing_contents": _STABLE,
    "set_display_state": _STABLE,
    "set_model_section": _STABLE,
    "set_model_view": _STABLE,
    "set_rollback_bar": _STABLE,
    "sketch_fully_define": _STABLE,
    "list_edges": _STABLE,
    "list_faces": _STABLE,
    "list_ray_hits": _STABLE,
    "set_point_marks": _STABLE,
    "set_selection": _STABLE,
    "create_thread": _STABLE,
    "list_thread_sizes": _STABLE,
    "add_thread_size": _STABLE,
    "activate_sheet": _STABLE,
    "add_sheet": _STABLE,
    "list_sheets": _STABLE,
    "add_motion_motor": Support(
        SupportLevel.BETA, "new: checked on SolidWorks 2027 only."
    ),
    "create_motion_study": Support(
        SupportLevel.BETA,
        "new: checked on SolidWorks 2027 only; `analysis` never run by us.",
    ),
    "measure_motion": Support(
        SupportLevel.BETA,
        "new: checked on SolidWorks 2027 only; a Motion Analysis study's numbers are "
        "notional at best.",
    ),
    # simulation, motion_analysis
    "create_study": _SIMULATION,
    "list_studies": _SIMULATION,
    "list_study_setup": _SIMULATION,
    "delete_study_item": _SIMULATION,
    "set_study_material": _SIMULATION,
    "set_study_beams": _SIMULATION,
    "add_fixture": _SIMULATION,
    "add_load": _SIMULATION,
    "add_remote_load": _SIMULATION,
    "add_gravity": _SIMULATION,
    "add_contact_set": _SIMULATION,
    "add_bolt_connector": _SIMULATION,
    "add_pin_connector": _SIMULATION,
    "add_mesh_control": _SIMULATION,
    "create_study_mesh": _SIMULATION,
    "run_study": _SIMULATION,
    "get_study_results": _SIMULATION,
    "measure_study_points": _SIMULATION,
    "add_thermal_load": _SIMULATION,
    "set_thermal_transient": _SIMULATION,
    "add_fatigue_event": _SIMULATION,
    "create_solid_copy": Support(
        SupportLevel.BETA, "new: checked on SolidWorks 2027 only."
    ),
    "add_motion_spring": _MOTION,
    "add_motion_force": _MOTION,
    "add_motion_torque": _MOTION,
    "add_motion_damper": _MOTION,
    "delete_feature": _STABLE,
    "get_dimension": _STABLE,
    "insert_component": _STABLE,
    "list_components": _STABLE,
    "mirror_feature": _STABLE,
    "open_model": _STABLE,
    "pattern_circular": _STABLE,
    "pattern_linear": _STABLE,
    "create_shell": _STABLE,
    "add_draft": _STABLE,
    "create_rib": _STABLE,
    "create_base_flange": _STABLE,
    "add_edge_flange": _STABLE,
    "create_sketched_bend": _STABLE,
    "set_flat_pattern": _STABLE,
    "create_hole": _STABLE,
    "list_hole_sizes": _STABLE,
    "add_cosmetic_thread": _STABLE,
    "rebuild_model": _STABLE,
    "rename_feature": _STABLE,
    "select_face_edges": _STABLE,
    "select_feature": _STABLE,
    "set_component_state": _STABLE,
    "set_dimension": Support(
        SupportLevel.BETA,
        "can report a value SolidWorks rejected (#340); read it back with `get_dimension`.",
    ),
    "set_units": _STABLE,
    "suppress_feature": _STABLE,
    "undo": _STABLE,
    # batch
    "run_batch": Support(
        SupportLevel.EXPERIMENTAL,
        "runs other tools in one session; not yet checked on real SolidWorks.",
    ),
    # server_admin
    "reset_circuit_breaker": _STABLE,
    # sketching
    "add_arc": _STABLE,
    "add_centerline": _STABLE,
    "add_circle": _STABLE,
    "add_ellipse": _STABLE,
    "add_sketch_text": _STABLE,
    "set_sketch_text": _STABLE,
    "add_sketch_fillet": _STABLE,
    "add_sketch_chamfer": _STABLE,
    "add_slot": _STABLE,
    "sketch_trim": _STABLE,
    "sketch_extend": _STABLE,
    "set_construction_geometry": _STABLE,
    "add_line": _STABLE,
    "add_polygon": _STABLE,
    "add_rectangle": _STABLE,
    "add_sketch_constraint": _STABLE,
    "add_sketch_dimension": _STABLE,
    "add_spline": _STABLE,
    "check_sketch_fully_defined": _STABLE,
    "create_sketch": _STABLE,
    "exit_sketch": _STABLE,
    "sketch_circular_pattern": _STABLE,
    "sketch_linear_pattern": _STABLE,
    "sketch_mirror": _STABLE,
    "sketch_offset": _STABLE,
    "sketch_convert_entities": _STABLE,
    "sketch_tutorial_simple_hole": _deprecated(None),
    # template_management
    "compare_templates": _STABLE,
    # vba_generation
    "generate_vba_assembly_insert": _STABLE,
    "generate_vba_assembly_mates": _STABLE,
    "generate_vba_batch_export": _STABLE,
    "generate_vba_drawing_dimensions": _STABLE,
    "generate_vba_drawing_views": _STABLE,
    "generate_vba_extrusion": _STABLE,
    "generate_vba_file_operations": _STABLE,
    "generate_vba_macro_recorder": _STABLE,
    "generate_vba_part_modeling": _STABLE,
    "generate_vba_revolve": _STABLE,
}
