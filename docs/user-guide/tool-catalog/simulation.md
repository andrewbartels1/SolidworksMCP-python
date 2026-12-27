# Simulation Tools

Stress, frequency, buckling, thermal and fatigue studies with SolidWorks Simulation: hold a part, load it, solve it and read the largest stress and movement.

**Total tools in this category: 22**

!!! warning "Experimental: back-of-the-napkin numbers"
    Treat every number from these tools as notional at best, and take it with a grain of
    salt. They are ported from another project and have never run on our SolidWorks: the
    licence we test with refuses Simulation. Check a result by hand, and never sign off a real
    part on it.

    The exception is `create_solid_copy`: it needs no Simulation licence, and it passed a
    live check on SolidWorks 2027.

They are adapted from [Anoymoboy's SolidworksMCP-python](https://github.com/Anoymoboy/SolidworksMCP-python) (MIT), with the author's agreement and with thanks. The author measured them on SolidWorks 2025. The code credits each function to the commit it comes from.

**Licence: not Makers, and not Standard.** Without it, a tool answers `license_missing` and changes nothing. [Which licence has what](../tools-overview.md#motion-and-simulation-by-licence):

| Study | Least licence | Tag |
|-------|---------------|-----|
| Static | SolidWorks Premium, or any Simulation package | `license:simulation` |
| Fatigue | Simulation Standard | `license:simulation-standard` |
| Frequency, buckling, thermal | Simulation Professional | `license:simulation-professional` on the thermal tools; `create_study` itself is `license:simulation` |

To hide these tools, leave `simulation` out of [`SOLIDWORKS_MCP_TOOLSETS`](../../getting-started/installation.md#4-choose-which-tools-a-client-sees).

A static study, in order: `create_study`, `set_study_material`, `add_fixture`, `add_load`, `run_study`, `get_study_results`. Then check it: the reactions should balance the loads, and halving the mesh size shouldn't move the answer much.

A point on an assembly's component is written `{"component": "bracket-1", "point_mm": [0, 0, 5]}`, in that part's own coordinates.

---

### `create_study`

Start a SolidWorks Simulation study on the open part or assembly. Then `set_study_material`, `add_fixture`, `add_load`, `run_study` and `get_study_results`. A thermal study takes `add_thermal_load`, a fatigue study `add_fatigue_event`. Sheet metal is meshed as a shell; for a solid mesh start from `create_solid_copy`.

**Prerequisite:** An open part or assembly and a licence with Simulation

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `name` | `str` | ✓ |  | The new study's name |
| `study_type` | `str` | — | `static` | static, frequency, buckling, thermal, fatigue. Static: stress and movement. fatigue needs Simulation Standard; frequency, buckling and thermal need Simulation Professional |
| `adaptive` | `str` | — | `none` | none, h. H refines a static study's mesh as it solves |
| `modes` | `int` | — |  | frequency (default 5) and buckling (default 1): modes to find |

**Sample call:**

```json
{"name": "Bend"}
```

---

### `list_studies`

List the open document's Simulation studies and how far each is set up.

**Prerequisite:** An open part or assembly

**Licence:** `license:simulation`

**Sample call:**

```json
{}
```

---

### `list_study_setup`

List a study's fixtures, loads, contact sets, connectors and mesh controls. Use it to check a study before `run_study`, and for the names `delete_study_item` takes.

**Prerequisite:** A study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{}
```

---

### `delete_study_item`

Delete one fixture, load, contact set, connector or mesh control from a study. Results already solved stay, but no longer match: `run_study` again.

**Prerequisite:** A study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `name` | `str` | ✓ |  | Its name, from list_study_setup |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"name": "Force-1"}
```

---

### `set_study_material`

Set the material of a study and of the part it studies. A study keeps the material the part had when it was made, so `set_material` doesn't reach it.

**Prerequisite:** A study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `material_name` | `str` | ✓ |  | Exact name, from list_available_materials |
| `database` | `str` | — |  | Material library; omit to search them all |
| `component` | `str` | — |  | Assembly: only this component; omit for all |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"material_name": "6061-T6 (SS)"}
```

---

### `set_study_beams`

Treat a frame's bodies as beams, trusses or solids in a static study. Weldment members already start as beams. A beam's end can't be fixed or loaded: put a small separate block there and use its faces.

**Prerequisite:** An open part with a study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `bodies` | `str or list[str or list[float]]` | — | `all` | all. All structural members, or body names and [x, y, z] points in mm |
| `element` | `str` | — | `beam` | beam, truss, solid. Truss carries pull and push only |
| `torsional_constant_mm4` | `float` | — |  | mm^4; omit for the profile's own |
| `shear_factor_y` | `float` | — |  | In the section's y; omit for its own |
| `shear_factor_z` | `float` | — |  | In the section's z; omit for its own |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"bodies": "all", "element": "truss"}
```

---

### `add_fixture`

Hold faces still in a study. `fixed` stops every movement; the choice changes the answer, so match how the real part is held. Find the faces with `list_faces`.

**Prerequisite:** A study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `faces` | `list[str or list[float] or ComponentPoint]` | ✓ |  | Faces: ids from list_faces or [x, y, z] points on them in mm; in an assembly, component points |
| `fixture_type` | `str` | — | `fixed` | fixed, immovable, roller, hinge, symmetry. Immovable may rotate (shells); roller and symmetry need flat faces, hinge cylindrical ones |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"faces": [[0, 10, 20]]}
```

---

### `add_load`

Add a force, pressure or torque to a study, on faces or along beams. A force is shared by all the faces and a pressure acts on each; both push in. A torque turns a shaft's cylindrical faces about their axis, right-handed about the reply's `axis_direction`. For a force acting away from the part, use `add_remote_load`; for weight, `add_gravity`.

**Prerequisite:** A study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `faces` | `list[str or list[float] or ComponentPoint]` | — |  | Faces: ids from list_faces or [x, y, z] points on them in mm; in an assembly, component points. Give faces or beams |
| `load_type` | `str` | ✓ |  | force, pressure, torque. Force: the total over all the faces |
| `value` | `float` | ✓ |  | N, MPa or N.m |
| `direction` | `str` | — | `normal` | normal pushes into the faces; a force may follow a plane's normal, e.g. 'Top Plane' |
| `reverse` | `bool` | — | `False` | The other way |
| `beams` | `str or list[str or list[float]]` | — |  | all. Beams a force is spread along: all, names or points in mm; needs a plane as direction |
| `per_length` | `bool` | — | `False` | Beams: value is N/m |
| `axis` | `str` | — |  | torque: a reference axis; omit for the faces' own. Assemblies need it |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"faces": [[200, 10, 20]], "load_type": "force", "value": 1000, "direction": "Top Plane", "reverse": true}
```

---

### `add_remote_load`

Add a force that acts at a point away from the part, carried through faces. SolidWorks doesn't read it back: after `run_study`, `reaction_force_n` in `get_study_results` should balance it.

**Prerequisite:** A study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `faces` | `list[str or list[float] or ComponentPoint]` | ✓ |  | Faces: ids from list_faces or [x, y, z] points on them in mm; in an assembly, component points |
| `force_n` | `list[float]` | ✓ |  | [x, y, z] in N, model axes |
| `location_mm` | `list[float]` | ✓ |  | [x, y, z] in mm where it acts |
| `connection` | `str` | ✓ |  | rigid, distributed. Rigid keeps the faces' shape; distributed lets them bend |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"faces": [[200, 10, 20]], "force_n": [0, -100, 0], "location_mm": [300, 0, 0], "connection": "rigid"}
```

---

### `add_gravity`

Add the model's own weight to a study, or change the gravity it has. The reactions of `get_study_results` should then add up to mass times gravity.

**Prerequisite:** A study with a material

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `direction` | `str` | — | `Top Plane` | Plane whose normal it pulls against (down) |
| `reverse` | `bool` | — | `False` | Along the normal instead |
| `acceleration_m_s2` | `float` | — |  | m/s^2; default 9.81 |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{}
```

---

### `add_contact_set`

Say how two touching components meet in an assembly's study. Without one they are bonded, as if glued. Frequency and buckling studies take `bonded` only.

**Prerequisite:** An open assembly with a study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `faces_a` | `list[ComponentPoint]` | ✓ |  | Points on one component's faces |
| `faces_b` | `list[ComponentPoint]` | ✓ |  | Points on the faces they touch, of another component |
| `contact_type` | `str` | — | `no_penetration` | no_penetration, bonded, free. No_penetration may part and slide; free passes through |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"faces_a": [{"component": "bracket-1", "point_mm": [0, 0, 5]}], "faces_b": [{"component": "base-1", "point_mm": [20, 0, 10]}]}
```

---

### `add_bolt_connector`

Join two components with a bolt and nut in a study, without modelling the bolt. First add an `add_contact_set` between the two, or SolidWorks stops the solve in a dialog.

**Prerequisite:** An open assembly with a study and holes in line

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `head_edge` | `ComponentPoint` | ✓ |  | Point on the rim of the hole under the head |
| `nut_edge` | `ComponentPoint` | ✓ |  | Point on the rim under the nut, on another component |
| `shank_diameter_mm` | `float` | ✓ |  | Shank diameter, mm |
| `head_diameter_mm` | `float` | — |  | Head and nut diameter, mm; omit for SolidWorks's |
| `preload_n` | `float` | — | `1.0` | Tension in N, not a tightening torque |
| `material` | `str` | — | `Alloy Steel` | From the SolidWorks library |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"head_edge": {"component": "bracket-1", "point_mm": [5, 0, 5]}, "nut_edge": {"component": "base-1", "point_mm": [25, 0, 0]}, "shank_diameter_mm": 8, "preload_n": 5000}
```

---

### `add_pin_connector`

Join two components with a pin in a study, without modelling the pin. Touching parts stay bonded and carry the load themselves unless an `add_contact_set` says `free` or `no_penetration`.

**Prerequisite:** An open assembly with a study and holes of one size in line

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `faces_a` | `list[ComponentPoint]` | ✓ |  | Points on one component's hole wall |
| `faces_b` | `list[ComponentPoint]` | ✓ |  | Points on the hole in line with it, of another |
| `keyed` | `bool` | — | `False` | Stop the parts turning about it |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"faces_a": [{"component": "arm-1", "point_mm": [5, 0, 2]}], "faces_b": [{"component": "fork-1", "point_mm": [5, 0, 2]}]}
```

---

### `add_mesh_control`

Ask for a finer mesh at faces or edges, where stress peaks. Use it at holes, fillets and notches: the general mesh is too coarse for their peak. Then `create_study_mesh` again if the study is already meshed.

**Prerequisite:** A study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `faces` | `list[str or list[float] or ComponentPoint]` | — |  | Faces: ids from list_faces or [x, y, z] points on them in mm; in an assembly, component points. Give faces or edges |
| `edges` | `list[list[float] or ComponentPoint]` | — |  | Points on edges, mm; in an assembly, component points |
| `element_size_mm` | `float` | ✓ |  | mm, below the study's own element size |
| `ratio` | `float` | — |  | How fast elements grow (default 1.5) |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"edges": [[50, 10, 5]], "element_size_mm": 0.5}
```

---

### `create_study_mesh`

Mesh a study at a size of your choice. Optional: `run_study` meshes a study that has none. Halve the size and solve again; a stress that still moves isn't settled.

**Prerequisite:** A study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `quality` | `str` | — | `high` | high, draft. Draft is quicker and less accurate |
| `element_size_mm` | `float` | — |  | mm; omit for SolidWorks's own |
| `mesher` | `str` | — |  | standard, curvature, blended_curvature. Omit to keep the study's; adaptive h needs standard |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"element_size_mm": 3}
```

---

### `run_study`

Solve a study, meshing it first when it has no mesh or the model changed. It refuses a study without a material, fixture or load and names what is missing. Then read `get_study_results`.

**Prerequisite:** A study set up

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{}
```

---

### `get_study_results`

Read a solved study's largest values. Check them by hand before you rely on them: the reactions should balance the loads.

**Prerequisite:** A study solved with `run_study`

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `reactions` | `bool` | — | `True` | Add up the reaction force; slow on a fine mesh |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{}
```

---

### `measure_study_points`

Read the stress and movement at points of a solved static study. Values come from the nearest mesh node. Stay away from fixtures and sharp inside corners, where stress grows with the mesh.

**Prerequisite:** A solved static study

**Licence:** `license:simulation`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `points` | `list[list[float] or ComponentPoint]` | ✓ |  | Points on the model, [x, y, z] in mm; in an assembly, component points |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"points": [[100, 20, 10]]}
```

---

### `add_thermal_load`

Hold faces at a temperature, heat them or cool them in a thermal study. A steady study needs a temperature or convection somewhere, for the heat to leave.

**Prerequisite:** A study of type `thermal` (Simulation Professional)

**Licence:** `license:simulation-professional`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `faces` | `list[str or list[float] or ComponentPoint]` | ✓ |  | Faces: ids from list_faces or [x, y, z] points on them in mm; in an assembly, component points |
| `load_type` | `str` | ✓ |  | temperature, heat_power, heat_flux, convection. What happens at the faces; others are insulated |
| `value` | `float` | ✓ |  | degC, W, W/m^2, or W/m^2.K for convection's coefficient |
| `ambient_c` | `float` | — |  | convection: the surroundings, degC |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"faces": [[0, 10, 20]], "load_type": "convection", "value": 25, "ambient_c": 20}
```

---

### `set_thermal_transient`

Make a thermal study follow temperatures over time, not only where they settle. Take ten or more steps over the time the part needs to warm or cool; fewer lag.

**Prerequisite:** A study of type `thermal` (Simulation Professional)

**Licence:** `license:simulation-professional`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `total_time_s` | `float` | ✓ |  | How long, s |
| `time_step_s` | `float` | ✓ |  | Step, s; at most 1000 of them |
| `initial_temperature_c` | `float` | ✓ |  | The whole part's at the start, degC |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"total_time_s": 600, "time_step_s": 10, "initial_temperature_c": 90}
```

---

### `add_fatigue_event`

Repeat a solved static study's load many times in a fatigue study. Of SolidWorks's own materials only 7075-T6 (SN), Ductile Iron (SN) and Gray Cast Iron (SN) have the strength curve this needs: set one before the static study. Mean stress isn't corrected for.

**Prerequisite:** A study of type `fatigue` and a solved static study (Simulation Standard)

**Licence:** `license:simulation-standard`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `static_study` | `str` | ✓ |  | A solved static study |
| `cycles` | `int` | ✓ |  | How many times its load repeats |
| `loading` | `str` | — | `fully_reversed` | fully_reversed, zero_based, ratio. Load to minus load, zero to load, or loading_ratio times it to it |
| `loading_ratio` | `float` | — |  | ratio: least over greatest stress |
| `scale` | `float` | — | `1.0` | Multiplies the static study's stresses |
| `strength_reduction_factor` | `float` | — |  | Lowers the material's strength for finish and notches |
| `study` | `str` | — |  | Study name; omit for the active one |

**Sample call:**

```json
{"static_study": "Bend", "cycles": 100000}
```

---

### `create_solid_copy`

Save the open part as a plain solid without its features, and open the copy. Use it before `create_study` when sheet metal should be meshed as a solid: Simulation always meshes it as a shell. It goes out to Parasolid and back, and keeps the material. Face ids don't carry over.

**Prerequisite:** An open part

**Licence:** `license:any`

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `output_path` | `str` | — |  | Full .sldprt path; default '<part>_solid.sldprt' beside the part |

**Sample call:**

```json
{"output_path": "C:/Temp/tray_solid.sldprt"}
```
