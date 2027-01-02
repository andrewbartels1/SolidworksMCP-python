"""What each registered tool needs from SolidWorks, in one reviewable table.

Every tool has exactly one requirement:

- **nothing**: works with no SolidWorks on the machine (it writes code,
  compares files on disk, or resets the server's own state);
- **installed**: reads SolidWorks' installed files (its type library or the
  Hole Wizard data); SolidWorks doesn't have to be running;
- **running**: calls the running SolidWorks. This is the default, so only
  the other two are listed.

It also has exactly one licence, ``any`` unless ``LICENSES`` lists it: the
least SolidWorks licence it works with. ``ToolRegistrar`` adds
``needs:<requirement>`` and ``license:<licence>`` to each tool's tags, and
``docs/user-guide/tools-overview.md`` lists the tools these tables name (a
test keeps them the same).
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum


class Requirement(StrEnum):
    """What a tool needs from SolidWorks, least first."""

    NOTHING = "nothing"
    INSTALLED = "installed"
    RUNNING = "running"


class License(StrEnum):
    """The least SolidWorks licence a tool works with."""

    #: Whatever runs SolidWorks: Standard and Makers included.
    ANY = "any"
    #: SolidWorks Motion: comes with SolidWorks Premium and with Simulation.
    MOTION = "motion"
    #: Linear static studies: SolidWorks Premium, or any Simulation package.
    SIMULATION = "simulation"
    #: Fatigue: Simulation Standard or above.
    SIMULATION_STANDARD = "simulation-standard"
    #: Frequency, buckling and thermal: Simulation Professional or above.
    SIMULATION_PROFESSIONAL = "simulation-professional"


_STRESS = (
    "create_study",
    "list_studies",
    "list_study_setup",
    "delete_study_item",
    "set_study_material",
    "set_study_beams",
    "add_fixture",
    "add_load",
    "add_remote_load",
    "add_gravity",
    "add_contact_set",
    "add_bolt_connector",
    "add_pin_connector",
    "add_mesh_control",
    "create_study_mesh",
    "run_study",
    "get_study_results",
    "measure_study_points",
)
_FORCES_IN_MOTION = (
    "add_motion_spring",
    "add_motion_force",
    "add_motion_torque",
    "add_motion_damper",
)

#: The tools that need more than the licence that runs SolidWorks.
LICENSES: Mapping[str, License] = {
    **dict.fromkeys(_STRESS, License.SIMULATION),
    **dict.fromkeys(_FORCES_IN_MOTION, License.MOTION),
    "add_fatigue_event": License.SIMULATION_STANDARD,
    "add_thermal_load": License.SIMULATION_PROFESSIONAL,
    "set_thermal_transient": License.SIMULATION_PROFESSIONAL,
}

_VBA_WRITERS = (
    "generate_vba_code",
    "generate_vba_extrusion",
    "generate_vba_revolve",
    "generate_vba_assembly_insert",
    "generate_vba_drawing_views",
    "generate_vba_batch_export",
    "generate_vba_part_modeling",
    "generate_vba_assembly_mates",
    "generate_vba_drawing_dimensions",
    "generate_vba_file_operations",
    "generate_vba_macro_recorder",
)

#: The tools that don't need SolidWorks running; every other tool does.
REQUIREMENTS: Mapping[str, Requirement] = {
    **dict.fromkeys(_VBA_WRITERS, Requirement.NOTHING),
    "compare_templates": Requirement.NOTHING,
    "compare_drawing_versions": Requirement.NOTHING,
    "reset_circuit_breaker": Requirement.NOTHING,
    "run_batch": Requirement.NOTHING,
    "discover_solidworks_docs": Requirement.INSTALLED,
    "search_solidworks_api_help": Requirement.INSTALLED,
    "lookup_api_method": Requirement.INSTALLED,
    "lookup_api_interface": Requirement.INSTALLED,
    "get_api_enum": Requirement.INSTALLED,
    "find_related_api_members": Requirement.INSTALLED,
    "list_hole_sizes": Requirement.INSTALLED,
}


def requirement_of(
    name: str, table: Mapping[str, Requirement] = REQUIREMENTS
) -> Requirement:
    """The requirement of the tool called ``name``.

    Args:
        name: The tool's registered name.
        table: The requirements table; the module's own by default.

    Returns:
        Requirement: The listed requirement, or ``running`` when the tool
        isn't listed.
    """
    return table.get(name, Requirement.RUNNING)


def license_of(name: str, table: Mapping[str, License] = LICENSES) -> License:
    """The licence of the tool called ``name``.

    Args:
        name: The tool's registered name.
        table: The licence table; the module's own by default.

    Returns:
        License: The listed licence, or ``any`` when the tool isn't listed.
    """
    return table.get(name, License.ANY)
