"""MCP behaviour hints for every registered tool, in one reviewable table.

An MCP client reads a tool's ``title`` and its ``readOnlyHint``,
``destructiveHint`` and ``idempotentHint`` annotations to decide, for
example, whether to ask the user before calling it. ``ToolRegistrar``
applies the entry for each tool at registration, and refuses a tool that has
no entry, so this table always matches the registered tools.

The hints describe what a tool is for, read from its adapter calls:

- **read-only**: changes neither the model, SolidWorks' state nor any file;
- **destructive**: may delete, overwrite or discard something the user
  can't get back from the feature tree (a file on disk, a deleted feature,
  unsaved work, a run macro);
- **idempotent**: calling it again with the same input changes nothing
  more.

A tool SolidWorks can't yet carry out (it reports ``unsupported``) still
gets the hints of what it is meant to do.
"""

from __future__ import annotations

from dataclasses import dataclass

from mcp.types import ToolAnnotations


@dataclass(frozen=True)
class ToolHints:
    """One tool's title and behaviour hints.

    Attributes:
        title: A short human-readable name for the tool.
        read_only: The tool changes nothing.
        destructive: The tool may delete, overwrite or discard work.
        idempotent: Repeating a call with the same input has no further effect.
    """

    title: str
    read_only: bool
    destructive: bool
    idempotent: bool

    def __post_init__(self) -> None:
        """Reject combinations that contradict each other.

        Raises:
            ValueError: If a read-only tool is marked destructive or not
                idempotent.
        """
        if self.read_only and (self.destructive or not self.idempotent):
            raise ValueError(
                f"{self.title!r}: a read-only tool is never destructive "
                "and always idempotent"
            )

    def annotations(self) -> ToolAnnotations:
        """The hints as MCP tool annotations.

        Returns:
            ToolAnnotations: ``title`` plus the three hints.
        """
        return ToolAnnotations(
            title=self.title,
            read_only_hint=self.read_only,
            destructive_hint=self.destructive,
            idempotent_hint=self.idempotent,
        )


def _reads(title: str) -> ToolHints:
    """A tool that only reads."""
    return ToolHints(title, read_only=True, destructive=False, idempotent=True)


def _adds(title: str) -> ToolHints:
    """A tool that adds something; each call adds another."""
    return ToolHints(title, read_only=False, destructive=False, idempotent=False)


def _sets(title: str) -> ToolHints:
    """A tool that sets a state; repeating the call changes nothing more."""
    return ToolHints(title, read_only=False, destructive=False, idempotent=True)


def _overwrites(title: str) -> ToolHints:
    """A tool that writes or replaces a file or value, the same each time."""
    return ToolHints(title, read_only=False, destructive=True, idempotent=True)


def _discards(title: str) -> ToolHints:
    """A tool that deletes, discards or runs something; each call acts again."""
    return ToolHints(title, read_only=False, destructive=True, idempotent=False)


#: Every registered tool's hints, grouped by the module that defines it.
TOOL_HINTS: dict[str, ToolHints] = {
    # analysis
    "calculate_mass_properties": _reads("Calculate Mass Properties"),
    "get_mass_properties": _reads("Get Mass Properties"),
    "check_interference": _reads("Check Assembly Interference"),
    "verify_model": _reads("Verify Model Against Expectations"),
    "check_design_rules": _reads("Check Design Rules"),
    # automation
    "generate_vba_code": _reads("Generate VBA Code"),
    # docs_discovery
    "discover_solidworks_docs": _sets("Rebuild SolidWorks API Index"),
    "search_solidworks_api_help": _reads("Search SolidWorks API"),
    # batch
    "run_batch": _discards("Run Batch"),
    # server_admin
    "reset_circuit_breaker": _sets("Reset Circuit Breaker"),
    "lookup_api_method": _reads("Look Up API Method"),
    "lookup_api_interface": _reads("Look Up API Interface"),
    "get_api_enum": _reads("Get API Enum"),
    "find_related_api_members": _reads("Find Related API Members"),
    # drawing
    "create_drawing_view": _adds("Create Drawing View"),
    "add_dimension": _adds("Add Drawing Dimension"),
    "add_note": _adds("Add Drawing Note"),
    "create_section_view": _adds("Create Section View"),
    "create_detail_view": _adds("Create Detail View"),
    "update_sheet_format": _sets("Update Sheet Format"),
    "auto_dimension_view": _adds("Auto-Dimension Drawing View"),
    "check_drawing": _reads("Check Drawing Completeness"),
    "get_drawing_contents": _reads("Get Drawing Contents"),
    "create_technical_drawing": _adds("Create Technical Drawing"),
    "add_drawing_view": _adds("Add Drawing View"),
    "update_title_block": _sets("Update Title Block"),
    "list_drawing_views": _reads("List Drawing Views"),
    "auto_center_marks": _adds("Add Centre Marks"),
    # drawing_analysis
    "compare_drawing_versions": _reads("Compare Drawing Files"),
    # drawing_automation
    "insert_model_dimensions": _adds("Insert Model Dimensions"),
    "arrange_dimensions": _sets("Arrange Drawing Dimensions"),
    "insert_bom_table": _adds("Insert BOM Table"),
    "add_gtol": _adds("Add GD&T Frame"),
    "add_datum_tag": _adds("Add Datum Tag"),
    "set_sheet_scale": _sets("Set Sheet Scale"),
    "generate_drawing_package": _overwrites("Generate Drawing Package"),
    # engineering_data
    "list_model_dimensions": _reads("List Model Dimensions"),
    "measure_entities": _reads("Measure Entities"),
    "get_material": _reads("Get Material"),
    "set_material": _sets("Set Material"),
    "list_available_materials": _reads("List Available Materials"),
    "get_custom_properties": _reads("Get Custom Properties"),
    "set_custom_property": _overwrites("Set Custom Property"),
    "export_flat_pattern": _overwrites("Export Flat Pattern"),
    # export
    "export_step": _overwrites("Export STEP"),
    "export_iges": _overwrites("Export IGES"),
    "export_stl": _overwrites("Export STL"),
    "export_pdf": _overwrites("Export PDF"),
    "export_dwg": _overwrites("Export DWG"),
    "export_image": _overwrites("Export Image"),
    # file_management
    "save_file": _overwrites("Save File"),
    "save_as_template": _overwrites("Save As Template"),
    "save_as": _overwrites("Save As"),
    "get_file_properties": _reads("Get File Properties"),
    "get_model_info": _reads("Get Model Info"),
    "list_features": _reads("List Features"),
    "get_selected_entities": _reads("Get Selected Entities"),
    "classify_feature_tree": _reads("Classify Feature Tree"),
    "list_configurations": _reads("List Configurations"),
    "create_configuration": _adds("Add Configuration"),
    "activate_configuration": _sets("Activate Configuration"),
    "delete_configuration": _discards("Delete Configuration"),
    # assembly
    "create_exploded_view": _adds("Create Exploded View"),
    "set_exploded_view": _sets("Set Exploded View"),
    "pattern_components": _adds("Pattern Components"),
    "mirror_components": _adds("Mirror Components"),
    "replace_component": _overwrites("Replace Component"),
    "add_balloons": _adds("Add Balloons"),
    "list_equations": _reads("List Equations"),
    "set_equation": _sets("Set Equation"),
    "delete_equation": _discards("Delete Equation"),
    "load_part": _sets("Load Part"),
    "load_assembly": _sets("Load Assembly"),
    "save_part": _overwrites("Save Part"),
    "save_assembly": _overwrites("Save Assembly"),
    "pack_and_go_assembly": _overwrites("Pack and Go Assembly"),
    "list_open_documents": _reads("List Open Documents"),
    "activate_document": _sets("Activate Document"),
    "save_body_as_part": _overwrites("Save Body as Part"),
    # macro_recording
    "execute_macro": _discards("Run Macro"),
    # modeling
    "open_model": _sets("Open Model"),
    "create_part": _adds("Create Part"),
    "create_assembly": _adds("Create Assembly"),
    "create_drawing": _adds("Create Drawing"),
    "close_model": _discards("Close Model"),
    "create_extrusion": _adds("Create Extrusion"),
    "create_revolve": _adds("Create Revolve"),
    "get_dimension": _reads("Get Dimension"),
    "set_dimension": _sets("Set Dimension"),
    "set_units": _sets("Set Units"),
    "create_cut_extrude": _adds("Create Extruded Cut"),
    "add_fillet": _adds("Add Fillet"),
    "add_chamfer": _adds("Add Chamfer"),
    "create_sweep": _adds("Create Sweep"),
    "create_cut_sweep": _adds("Create Cut Sweep"),
    "create_cut_revolve": _adds("Create Revolved Cut"),
    "create_cut_loft": _adds("Create Lofted Cut"),
    "add_dome": _adds("Add Dome"),
    "delete_faces": _discards("Delete Faces"),
    "move_feature": _sets("Move Feature"),
    "set_rollback_bar": _sets("Set Rollback Bar"),
    "create_feature_folder": _adds("Create Feature Folder"),
    "get_model_view": _reads("Get Model View"),
    "set_model_view": _sets("Set Model View"),
    "set_display_state": _sets("Set Display State"),
    "set_model_section": _sets("Set Model Section"),
    "create_motion_study": _adds("Create Motion Study"),
    "add_motion_motor": _adds("Add Motion Motor"),
    "measure_motion": _sets("Measure Motion"),
    # simulation, motion_analysis
    "create_study": _adds("Create Study"),
    "list_studies": _reads("List Studies"),
    "list_study_setup": _reads("List Study Setup"),
    "delete_study_item": _discards("Delete Study Item"),
    "set_study_material": _sets("Set Study Material"),
    "set_study_beams": _sets("Set Study Beams"),
    "add_fixture": _adds("Add Fixture"),
    "add_load": _adds("Add Load"),
    "add_remote_load": _adds("Add Remote Load"),
    "add_gravity": _sets("Add Gravity"),
    "add_contact_set": _adds("Add Contact Set"),
    "add_bolt_connector": _adds("Add Bolt Connector"),
    "add_pin_connector": _adds("Add Pin Connector"),
    "add_mesh_control": _adds("Add Mesh Control"),
    "create_study_mesh": _sets("Create Study Mesh"),
    "run_study": _sets("Run Study"),
    "get_study_results": _reads("Get Study Results"),
    "measure_study_points": _reads("Measure Study Points"),
    "add_thermal_load": _adds("Add Thermal Load"),
    "set_thermal_transient": _sets("Set Thermal Transient"),
    "add_fatigue_event": _adds("Add Fatigue Event"),
    "create_solid_copy": _overwrites("Create Solid Copy"),
    "add_motion_spring": _adds("Add Motion Spring"),
    "add_motion_force": _adds("Add Motion Force"),
    "add_motion_torque": _adds("Add Motion Torque"),
    "add_motion_damper": _adds("Add Motion Damper"),
    "create_helix": _adds("Create Helix"),
    "list_bodies": _reads("List Bodies"),
    "combine_bodies": _adds("Combine Bodies"),
    "split_body": _adds("Split Body"),
    "move_copy_body": _adds("Move/Copy Body"),
    "delete_bodies": _discards("Delete/Keep Bodies"),
    "scale_body": _adds("Scale Body"),
    "list_sheets": _reads("List Sheets"),
    "add_sheet": _adds("Add Sheet"),
    "activate_sheet": _sets("Activate Sheet"),
    "list_thread_sizes": _reads("List Thread Sizes"),
    "create_thread": _adds("Create Thread"),
    "add_thread_size": _sets("Add Thread Size"),
    "list_faces": _reads("List Faces"),
    "list_edges": _reads("List Edges"),
    "list_ray_hits": _reads("List Ray Hits"),
    "set_selection": _sets("Set Selection"),
    "set_point_marks": _sets("Set Point Marks"),
    "set_appearance": _sets("Set Appearance"),
    "get_appearance": _reads("Get Appearance"),
    "create_coordinate_system": _adds("Create Coordinate System"),
    "create_center_of_mass_point": _adds("Create Center of Mass Point"),
    "create_bounding_box": _adds("Create Bounding Box"),
    "get_section_properties": _reads("Get Section Properties"),
    "create_loft": _adds("Create Loft"),
    "insert_component": _adds("Insert Component"),
    "add_mate": _adds("Add Mate"),
    "set_component_state": _sets("Set Component State"),
    "list_components": _reads("List Components"),
    "delete_feature": _discards("Delete Feature"),
    "suppress_feature": _sets("Suppress or Unsuppress Feature"),
    "rename_feature": _sets("Rename Feature"),
    "select_feature": _sets("Select Feature"),
    "select_face_edges": _sets("Select Face Edges"),
    "rebuild_model": _sets("Rebuild Model"),
    "undo": _discards("Undo"),
    "create_reference_plane": _adds("Create Reference Plane"),
    "create_axis": _adds("Create Reference Axis"),
    "create_reference_point": _adds("Create Reference Point"),
    "mirror_feature": _adds("Mirror Feature"),
    "pattern_circular": _adds("Circular Pattern"),
    "pattern_linear": _adds("Linear Pattern"),
    "create_shell": _adds("Shell"),
    "add_draft": _adds("Draft Faces"),
    "create_rib": _adds("Rib"),
    "create_base_flange": _adds("Base Flange"),
    "add_edge_flange": _adds("Edge Flange"),
    "create_sketched_bend": _adds("Sketched Bend"),
    "set_flat_pattern": _sets("Flat Pattern"),
    "create_hole": _adds("Hole Wizard Hole"),
    "list_hole_sizes": _reads("List Hole Wizard Sizes"),
    "add_cosmetic_thread": _adds("Cosmetic Thread"),
    # sketching
    "create_sketch": _adds("Create Sketch"),
    "add_line": _adds("Add Sketch Line"),
    "add_circle": _adds("Add Sketch Circle"),
    "add_rectangle": _adds("Add Sketch Rectangle"),
    "exit_sketch": _sets("Exit Sketch"),
    "check_sketch_fully_defined": _reads("Check Sketch Fully Defined"),
    "add_arc": _adds("Add Sketch Arc"),
    "add_spline": _adds("Add Sketch Spline"),
    "add_centerline": _adds("Add Sketch Centerline"),
    "add_polygon": _adds("Add Sketch Polygon"),
    "list_sketch_entities": _reads("List Sketch Entities"),
    "sketch_fully_define": _adds("Fully Define Sketch"),
    "add_parabola": _adds("Add Sketch Parabola"),
    "add_equation_curve": _adds("Add Sketch Equation Curve"),
    "add_ellipse": _adds("Add Sketch Ellipse"),
    "add_sketch_text": _adds("Add Sketch Text"),
    "set_sketch_text": _sets("Set Sketch Text"),
    "add_sketch_fillet": _adds("Add Sketch Fillet"),
    "add_sketch_chamfer": _adds("Add Sketch Chamfer"),
    "add_slot": _adds("Add Slot"),
    "sketch_trim": _discards("Trim Sketch Entity"),
    "sketch_extend": _adds("Extend Sketch Entity"),
    "set_construction_geometry": _sets("Set Construction Geometry"),
    "add_sketch_constraint": _adds("Add Sketch Relation"),
    "add_sketch_dimension": _adds("Add Sketch Dimension"),
    "sketch_linear_pattern": _adds("Sketch Linear Pattern"),
    "sketch_circular_pattern": _adds("Sketch Circular Pattern"),
    "sketch_mirror": _adds("Mirror Sketch Entities"),
    "sketch_offset": _adds("Offset Sketch Entities"),
    "sketch_convert_entities": _adds("Convert Entities"),
    "sketch_tutorial_simple_hole": _adds("Tutorial: Hole Sketch"),
    # template_management
    "compare_templates": _reads("Compare Templates"),
    # vba_generation
    "generate_vba_extrusion": _reads("Generate VBA: Extrusion"),
    "generate_vba_revolve": _reads("Generate VBA: Revolve"),
    "generate_vba_assembly_insert": _reads("Generate VBA: Insert Component"),
    "generate_vba_drawing_views": _reads("Generate VBA: Drawing Views"),
    "generate_vba_batch_export": _reads("Generate VBA: Batch Export"),
    "generate_vba_part_modeling": _reads("Generate VBA: Part Modeling"),
    "generate_vba_assembly_mates": _reads("Generate VBA: Assembly Mates"),
    "generate_vba_drawing_dimensions": _reads("Generate VBA: Drawing Dimensions"),
    "generate_vba_file_operations": _reads("Generate VBA: File Operations"),
    "generate_vba_macro_recorder": _reads("Generate VBA: Macro Recorder"),
}
