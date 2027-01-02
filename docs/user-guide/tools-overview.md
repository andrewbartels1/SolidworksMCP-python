# Tools Overview

The SolidWorks MCP Server provides 229 specialized tools for CAD automation. This page is a navigation map: each card links to the family's catalog page, which lists every tool with its inputs and a sample call.

## Read this first

- Every tool has a support level, shown on the [progress page](../progress.md).
  Seven are `planned` (registered so the name is kept, but every call returns
  `not_supported`) and eight are `deprecated` (they work, but another tool
  replaces them; see [below](#deprecated-tools)).
- A tool's name starts with a verb that says what it does: `create_` makes a
  document or feature, `add_` adds to a sketch, drawing or body, `get_` and
  `list_` read, `set_` changes a value, `check_`, `verify_`, `measure_` and
  `compare_` check, `run_` solves a study. The full list is in the
  [tool description standard](../agents/tool-description-standard.md#tool-names).
- The mock adapter stands in for SolidWorks in tests. Its results show that a
  call is wired up, not that the CAD result is right; check that on SolidWorks.

## What each tool needs from SolidWorks

Any licence that runs SolidWorks is enough for 204 of the 229 tools, Makers
included (`license:any`). The other 25 call the Simulation or Motion add-in,
which costs more: each tool's `license:` tag says the least licence it works
with, and the table below which studies that covers. Without it a tool answers
`license_missing`. No tool calls PDM, Routing or PhotoView. Every live check ran
on SOLIDWORKS Professional for Makers, 2026 or 2027; Standard itself hasn't been
run yet.

Each tool's `needs:` tag says what it needs. All but the 22 below need
SolidWorks running (`needs:running`).

### Motion and simulation, by licence

| Study | Least licence | Makers | Here |
| --- | --- | --- | --- |
| Animation | Any | Yes | - |
| **Basic Motion**: gravity and motors | Any | **Yes**, run live | [Motion tools](tool-catalog/motion.md), `license:any` |
| SimulationXpress: a first stress check of one solid part | Any | Not checked | - (its own wizard in SolidWorks) |
| Motion Analysis: forces, springs, dampers, exact motion | SolidWorks Premium, or any Simulation package | **No**: "authorization failed" | [Motion Analysis tools](tool-catalog/motion-analysis.md), `license:motion`, experimental |
| Linear static stress | SolidWorks Premium, or any Simulation package | **No**: "authorization failed" | [Simulation tools](tool-catalog/simulation.md), `license:simulation`, experimental |
| Fatigue | Simulation Standard | **No**, same add-in | `add_fatigue_event`, `license:simulation-standard`, experimental |
| Frequency, buckling, thermal | Simulation Professional | **No**, same add-in | `create_study` with that `study_type`; `add_thermal_load` and `set_thermal_transient`, `license:simulation-professional`, experimental |
| Flow Simulation | Sold by itself | Not installed | - |

The experimental tools' numbers are back-of-the-napkin, notional at best: take them
with a grain of salt, because we have no licence to run them on.

The Makers column is what SOLIDWORKS Professional for Makers 2027 did when each add-in
was loaded. The licences come from SolidWorks's
[motion study help](https://help.solidworks.com/2026/English/SolidWorks/motionstudies/c_Introduction_to_Motion_Studies.htm)
and from resellers' comparisons
([CAD packages](https://www.goengineer.com/en-us/blog/comparing-solidworks-packages),
[Simulation packages](https://www.goengineer.com/en-us/blog/comparing-all-solidworks-simulation-packages-basic-to-advanced)),
read in December 2026. Packages change, so ask your reseller before you buy.

### Needs nothing

These work with no SolidWorks on the machine (`needs:nothing`):
`generate_vba_code`, `generate_vba_extrusion`, `generate_vba_revolve`,
`generate_vba_assembly_insert`, `generate_vba_drawing_views`,
`generate_vba_batch_export`, `generate_vba_part_modeling`,
`generate_vba_assembly_mates`, `generate_vba_drawing_dimensions`,
`generate_vba_file_operations`, `generate_vba_macro_recorder`,
`compare_templates`, `compare_drawing_versions`, `reset_circuit_breaker`,
`run_batch`.

### Needs SolidWorks installed, not running

These read SolidWorks' installed files and never start it
(`needs:installed`): `discover_solidworks_docs`,
`search_solidworks_api_help`, `lookup_api_method`, `lookup_api_interface`,
`get_api_enum`, `find_related_api_members`, `list_hole_sizes`.

## Tool Categories

<div class="grid cards" markdown>

- :material-cube-outline:{ .lg .middle } **Modeling Tools**

    ---

    Parts, assemblies and drawings: extrusions, revolves, helices, sweeps and swept cuts, lofts, cuts, Hole Wizard holes, cosmetic threads, shells, drafts, ribs, fillets, chamfers, linear and circular patterns, reference geometry, mates, dimensions and the feature tree.

    [**44 tools available** :octicons-arrow-right-24:](tool-catalog/modeling.md)

- :material-function-variant:{ .lg .middle } **Equation Tools**

    ---

    Equations and global variables: one value drives several dimensions, so the part stays consistent when it changes.

    [**3 tools available** :octicons-arrow-right-24:](tool-catalog/equations.md)

- :material-cube-scan:{ .lg .middle } **Body Tools**

    ---

    A part's solid bodies by name: combine, split, move, copy, delete and scale them, each step measured.

    [**6 tools available** :octicons-arrow-right-24:](tool-catalog/bodies.md)

- :material-screw-machine-flat-top:{ .lg .middle } **Thread Tools**

    ---

    Modelled threads at standard sizes: external or internal, coarse or fine, with depth and runout.

    [**2 tools available** :octicons-arrow-right-24:](tool-catalog/threads.md)

- :material-palette:{ .lg .middle } **Appearance Tools**

    ---

    Colour the part, a feature, a body or one face, and read back the colour that shows.

    [**2 tools available** :octicons-arrow-right-24:](tool-catalog/appearance.md)

- :material-axis-arrow:{ .lg .middle } **Reference and Analysis Extras**

    ---

    A coordinate system at a point, the centre-of-mass point, the bounding box and a face's section properties.

    [**4 tools available** :octicons-arrow-right-24:](tool-catalog/reference-extras.md)

- :material-vector-square:{ .lg .middle } **Face and Edge Tools**

    ---

    Faces and edges by what they are, each with an id other tools take instead of a point.

    [**5 tools available** :octicons-arrow-right-24:](tool-catalog/topology.md)

- :material-cogs:{ .lg .middle } **Assembly Tools**

    ---

    Exploded views, component patterns and mirrors, and replacing a component with another file.

    [**5 tools available** :octicons-arrow-right-24:](tool-catalog/assembly.md)

- :material-rotate-3d:{ .lg .middle } **Motion Tools**

    ---

    Motion studies: gravity and motors on an assembly, and where each part goes.

    [**3 tools available** :octicons-arrow-right-24:](tool-catalog/motion.md)

- :material-car-brake-low-pressure:{ .lg .middle } **Motion Analysis Tools**

    ---

    Springs, forces, torques and dampers on a mechanism. Experimental, and needs SolidWorks Motion.

    [**4 tools available** :octicons-arrow-right-24:](tool-catalog/motion-analysis.md)

- :material-chart-bell-curve:{ .lg .middle } **Simulation Tools**

    ---

    Stress, frequency, buckling, thermal and fatigue studies. Experimental, and needs SolidWorks Simulation.

    [**22 tools available** :octicons-arrow-right-24:](tool-catalog/simulation.md)

- :material-pencil:{ .lg .middle } **Sketching Tools**

    ---

    Sketches on a plane or a flat face: lines, arcs, circles, rectangles, slots, polygons, splines, fillets, chamfers, trim and extend, construction geometry, relations, dimensions, offsets, mirrors, patterns and edges converted from the model.

    [**27 tools available** :octicons-arrow-right-24:](tool-catalog/sketching.md)

- :material-technical-draw:{ .lg .middle } **Drawing Tools**

    ---

    Drawings from a model: standard, section, detail and exploded views, dimensions, notes, balloons, centre marks, the sheet format and title block, a drawing check, and a read-back of what a sheet says.

    [**15 tools available** :octicons-arrow-right-24:](tool-catalog/drawing.md)

- :material-file-multiple:{ .lg .middle } **Drawing Sheet Tools**

    ---

    A drawing's sheets: list them, add one with a format and scale, and choose the active one.

    [**3 tools available** :octicons-arrow-right-24:](tool-catalog/drawing-sheets.md)

- :material-file-cog:{ .lg .middle } **Drawing Automation**

    ---

    Model dimensions laid out without overlaps, datum tags, tolerances, BOM tables, sheet scale and complete drawing packages.

    [**7 tools available** :octicons-arrow-right-24:](tool-catalog/drawing-automation.md)

- :material-magnify:{ .lg .middle } **Drawing Analysis**

    ---

    Compare two versions of a drawing file.

    [**1 tool available** :octicons-arrow-right-24:](tool-catalog/drawing-analysis.md)

- :material-database:{ .lg .middle } **Engineering Data**

    ---

    Model dimensions by name, measurements, materials, custom properties and sheet-metal flat patterns.

    [**8 tools available** :octicons-arrow-right-24:](tool-catalog/engineering-data.md)

- :material-chart-line:{ .lg .middle } **Analysis Tools**

    ---

    Check a build against expected values, mass properties, interference and design rules.

    [**5 tools available** :octicons-arrow-right-24:](tool-catalog/analysis.md)

- :material-export:{ .lg .middle } **Export Tools**

    ---

    STEP, IGES, STL, PDF, DWG and images.

    [**6 tools available** :octicons-arrow-right-24:](tool-catalog/export.md)

- :material-folder-open:{ .lg .middle } **File Management**

    ---

    Open, save, switch and inspect documents; the feature tree, configurations and the current selection; Pack and Go.

    [**21 tools available** :octicons-arrow-right-24:](tool-catalog/file-management.md)

- :material-code-braces:{ .lg .middle } **VBA Generation**

    ---

    VBA macro text for steps the tools don't cover, written but not run.

    [**10 tools available** :octicons-arrow-right-24:](tool-catalog/vba-generation.md)

- :material-cog-play:{ .lg .middle } **Automation**

    ---

    A VBA macro skeleton for a described task.

    [**1 tool available** :octicons-arrow-right-24:](tool-catalog/automation.md)

- :material-record:{ .lg .middle } **Macro Recording**

    ---

    Run a binary SolidWorks macro (`.swp`).

    [**1 tool available** :octicons-arrow-right-24:](tool-catalog/macro-recording.md)

- :material-file-document:{ .lg .middle } **Template Management**

    ---

    Compare two template files.

    [**1 tool available** :octicons-arrow-right-24:](tool-catalog/template-management.md)

- :material-restart:{ .lg .middle } **Server Admin**

    ---

    Reset the circuit breaker the server uses to pause a failing operation.

    [**1 tool available** :octicons-arrow-right-24:](tool-catalog/server-admin.md)

- :material-book-search:{ .lg .middle } **Docs Discovery**

    ---

    Look up SolidWorks API interfaces and members in the installed type library.

    [**6 tools available** :octicons-arrow-right-24:](tool-catalog/docs-discovery.md)

- :material-server:{ .lg .middle } **Server Admin**

    ---

    Reset the circuit breaker after a fault is fixed.

    [**1 tool available** :octicons-arrow-right-24:](../progress.md)

- :material-server:{ .lg .middle } **Batch**

    ---

    Run several tool calls in one server session, keeping the active document.

    [**1 tool available** :octicons-arrow-right-24:](tool-catalog/batch.md)

</div>

**Total: 229 Tools**

## Deprecated tools

These still work, and their results carry a `warning` naming the
replacement. They are removed in 3.0.0.

| Deprecated | Use instead |
| --- | --- |
| `load_part`, `load_assembly` | `open_model` |
| `save_part`, `save_assembly` | `save_file` (`pack_and_go_assembly` to copy an assembly with its parts) |
| `calculate_mass_properties` | `get_mass_properties` |
| `get_file_properties` | `get_model_info` |
| `add_drawing_view` | `create_drawing_view` |
| `sketch_tutorial_simple_hole` | the sketching and feature tools |
