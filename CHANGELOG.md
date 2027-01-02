# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> Version history splits in two: the `3.x` entries at the bottom are the
> original TypeScript/winax implementation. The project is now a Python +
> pywin32 MCP server and restarted its own versioning at `1.0.0`; the `1.x`
> and `2.x` entries are the current line.

## [Unreleased]

### Added

- **Dialog watch on every call**: a SolidWorks dialog that blocks a call is answered with Cancel or its only button, What's Wrong is closed, and a Yes/No box fails the call as `dialog_waiting` instead of hanging (#339). `execute_macro` keeps its own watch.

- **Motion studies**: `create_motion_study`, `add_motion_motor` and `measure_motion` move
  an assembly with gravity and motors and return where its parts go over time. They use
  Basic Motion, so they need no extra licence. Adapted in part from Anoymoboy's SolidworksMCP-python
  (MIT), with thanks. Beta. The front page and the demos page show a crank driving a piston.
- **Stress studies and Motion Analysis, experimental**: 22 tools for SolidWorks Simulation
  (static, frequency, buckling, thermal and fatigue, on parts, assemblies and frames) and
  four for SolidWorks Motion (springs, forces, torques and dampers, in a
  `create_motion_study` with `analysis` on). Their numbers are back-of-the-napkin, notional
  at best: every one says so in its description and results, because the licence we test
  with refuses both add-ins. Ported from Anoymoboy's SolidworksMCP-python (MIT), with the
  author's agreement and thanks; the code credits each function to its commit. They are in
  a toolset of their own, `simulation`, and answer `license_missing` without the licence,
  never loading a refused add-in twice: that crashed SolidWorks. `create_solid_copy` works on
  any licence and is beta.
- **`license:` tags**: every tool says the least SolidWorks licence it works with, and the docs list which motion and simulation studies come with
  which licence.

### Changed

- **`set_dimension`, `check_interference`, `create_extrusion` and `create_cut_extrude` are
  beta again** (#340): each can report success when SolidWorks didn't do what was asked.
- **All 42 tools that were beta in 2.3.0 are now stable**: they were tested again on SolidWorks 2027 SP0 with
  every input used, among them the body, helix, thread, dome, face and edge, model view,
  appearance, sheet and design-rule tools. The faults that turned up are fixed below.

### Fixed

- **Small cuts are no longer refused as "no change"** (#337): `combine_bodies` and
  `mirror_feature` needed the volume to move by 0.1% of the part, and
  `pattern_circular`, `pattern_linear`, `create_hole`, `create_shell`, `create_rib`,
  the swept, lofted and revolved cuts and the other measured features by 0.01%, so a
  ring of shallow teeth, a mirrored slot or a small hole in a large plate was reported
  as failed, and most of them deleted the feature. All of them now share one rule: any
  change beyond rounding (one part in ten million) counts, and a feature that built
  nothing still fails.
- **A body turned in its own box counts as moved** (#337): `move_copy_body` compared
  bounding boxes only, so turning a square plate by 90° about its middle was undone as
  "no change". It now compares the centre of mass too.
- **`create_bounding_box` gives the size of the box it makes**: with a hidden body in
  the part, SolidWorks left it out of the box but the reply's size counted it. The size
  now follows `include_hidden`, and a part whose bodies are all hidden says so.
- **`set_model_section` no longer reports a cut it didn't make**: at a plane tangent to a
  hole, or one beside the model, SolidWorks answered yes and showed the model whole. A
  tangent plane now cuts the picture only and says so (`graphics_only`), and a plane that
  misses the model is refused.
- **README demos that stayed blank**: GitHub's raw file server drops requests when a page
  asks for many files at once. The README's pictures now come from the docs site, and
  the large GIFs were re-encoded, from 51 MB on the page to under 20 MB.

## [2.3.0] - 2026-12-23

### Added

- **`add_thread_size`: thread sizes SolidWorks's profiles don't hold** (#288): M1,
  M1.1 or a custom pitch is added to the server's own die and tap profiles,
  `Metric Die (MCP)` and `Metric Tap (MCP)` (inch alike), beside SolidWorks's in its
  Thread Profiles folder, sized from ISO 68-1. `list_thread_sizes` lists it as
  `added` and `create_thread` cuts it. SolidWorks's own profiles and options are
  never changed. A size SolidWorks already holds, or a pitch too coarse for its
  diameter, is refused with nothing written. Beta.
- **A harness that grades agent runs against SolidWorks' U-Joint sample** (#207):
  `python -m solidworks_mcp.evals` measures the sample into an answer key, runs
  non-interactive Claude Code sessions per arm (a model, an effort, a skill or
  none), grades the parts and assemblies each one saved by volume, surface area
  and radii of gyration, and reports pass rate, pass^k and the process (calls,
  errors, repeated errors, checks, tokens) with a bootstrap interval between two
  arms. Trials run on your own Claude Code sign-in, a subscription included, with
  your settings, plugins, skills and memory kept out. Runs are written to
  `%LOCALAPPDATA%\solidworks_mcp\evals`, outside the repository.
- **`get_mass_properties` gives the principal moments of inertia** (kg·mm²), which
  don't depend on how the part is oriented.
- **The selftest works on a Z-up template**: it reads which way its block was
  extruded, reports it as `block: template_up_axis`, and checks every box, edge and
  face point on the template's own axes. Before, a Z-up template failed the part and
  assembly areas on a working setup.
- **SolidWorks' own files are found when File Locations are stale**: sheet formats,
  the BOM template, thread profiles, material libraries and document templates are
  looked for in the configured folders that exist, then in the running release's own
  folders (its version, install folder and language). An upgrade that left the
  settings pointing at the old release's deleted folders no longer breaks drawings
  or threads.
- **Act on the document you meant** (#308): every tool that changes a document, or
  writes a file from one, takes an optional `expect_document`, a saved path or a title.
  If SolidWorks' active document or the server's working document is another one,
  the call is refused with `unexpected_document` and nothing changes, so a switch
  of windows mid-run can't redirect a change. `list_open_documents` marks the
  server's working document with `is_working`.
- **Exports and saves say whether they wrote the file** (#309): every `export_*` and
  `save_*` reply carries `written_this_run` and `size_bytes`. The file is compared
  before and after the call (modification time, size and SHA-256), so a file left at
  the path by an earlier run is never reported as new: the reply says `false` and
  warns, naming the file.
- **Read a drawing back for review** (#310): `get_drawing_contents` returns, for each
  view of the active sheet, its dimensions (value in mm or degrees, and the tolerance
  with its lower and upper deviation), its notes' text and its tables' cells (BOM,
  revision, hole and the rest) as displayed, beside `check_drawing`'s findings.
- **The SolidWorks releases each tool was checked live on** (#312): each passing
  live test records its release (`2026 SP4.0`) for every tool it called successfully,
  in `src/solidworks_mcp/tools/live_checks.json`. The progress page shows them in a
  "Checked live on" column, and the `selftest` summary names the tools it called that
  haven't been checked on your release. The record starts with the selftest's tools
  on 2026 SP4.0.
- **Start SolidWorks only when a tool first needs it** (#313): `SOLIDWORKS_MCP_CONNECT=on_demand`
  (or `--connect on_demand`) leaves SolidWorks closed when the server starts and connects
  at the first tool that needs it. Lookups and code generation never start it. A failed
  connection returns `solidworks_unavailable`, and the next call tries again. `startup`
  stays the default.
- **Check a part against design rules** (#311): `check_design_rules` measures the
  active part and reports its thinnest wall, each hole's distance from the nearest
  edge, its inside radii (a sharp inside corner is 0) and the draft on its side
  walls. Three rule sets, `machined`, `sheet_metal` and `moulded`, give starting
  limits that `limits` can replace one by one. Each finding names the faces and
  edges by the ids `list_faces` and `list_edges` give. Read-only; starts at beta.
- **A sketch held by a Fix relation isn't defined by design** (#305): `exit_sketch`,
  `sketch_fully_define`, `list_sketch_entities` and `check_sketch_fully_defined`
  report `fixed` (what a Fix holds) and `defined_by_design`. A sketch that only a Fix
  defines still closes, with a note saying to replace each Fix with a dimension or a
  relation. The automatic full definition never adds a Fix.
- **Sketches are fully defined, and sized as they are drawn** (#302): `exit_sketch`
  adds the dimensions and relations a sketch still lacks (`fully_define: false` turns
  that off). `add_rectangle` takes `width` and `height`, and `add_circle` takes
  `diameter`: a number or `=Width`, added as a smart dimension.
- **Type `=Width` into a dimension** (#301): `add_sketch_dimension` and
  `set_dimension` take a global variable or an expression as well as a number, so
  changing the variable resizes the part. Variable names no longer need quotes, in
  `set_equation` either.
- **Refused inputs are always `invalid_input`**, whatever the message says, and no
  longer count towards the circuit breaker: five mistyped points can't lock a tool.
- **Feature tree edits** (queue item 49): `move_feature` changes the order, and puts
  the feature back if the part no longer rebuilds; `set_rollback_bar` goes back to
  an earlier step; `create_feature_folder` groups features. 196 tools in all. Beta for a
  release; the live demos passed.
- **Choose how the model is shown** (queue item 52): `set_model_view` turns it,
  draws it shaded or as wireframe, zooms to faces and saves the view;
  `set_display_state` switches display states; `set_model_section` cuts the
  picture open at a plane; `get_model_view` reads all of it. `export_image` takes
  `keep_zoom` for a close-up, and its dimetric and trimetric views are no longer
  swapped. 193 tools in all. Beta for a release; the live demos passed. A colour
  from `set_appearance` is the part's and shows in every display state.
- **More cuts, domes and deleted faces** (queue item 47): `create_cut_revolve`
  and `create_cut_loft` remove material; `add_dome` raises or sinks a face;
  `delete_faces` removes a hole or fillet from a part with no features, and
  closes the gap. Each is undone if the volume doesn't change the right way.
  189 tools in all. Beta for a release; the live demos passed.
- **Sketches read back** (queue item 46): `list_sketch_entities` lists a
  sketch's entities, which of them can still move, and its relations and
  dimensions. Each side of a rectangle gets its own id. `sketch_fully_define`
  adds what is missing. `add_parabola` and `add_equation_curve` draw new
  curves, `add_ellipse` can draw part of an ellipse, and
  `add_sketch_constraint` takes `<id>.center`. 185 tools in all. Beta for a
  release; the live demos passed.
- **Faces and edges by id** (queue item 45): `list_faces` and `list_edges`
  list a part's faces and edges with their type, size, position, role
  (hole, boss, fillet) and convexity, each with an id (`F3`, `E7`).
  `create_sketch`, `create_reference_plane`, `set_appearance`,
  `get_appearance`, `get_section_properties`, `add_edge_flange`,
  `add_cosmetic_thread`, `create_thread`, `sketch_convert_entities`,
  `add_fillet` and `add_chamfer` take the id in place of a point. An id
  survives later features and a Save As; one whose face was removed or
  split is refused rather than pointed at another face. `list_ray_hits`
  casts a ray through the part, and `set_selection` selects by id.
  `set_point_marks` shows coloured marks on the part, so you can check
  which face, edge or point the agent means. 181 tools in all. Beta for a release.
- **Drawing sheets** (queue item 37, first part): `list_sheets` lists a
  drawing's sheets with each one's paper size, scale and projection and
  which is active; `add_sheet` adds one with a format (`a3 - iso`), paper
  size, scale and projection, and makes it active; `activate_sheet`
  chooses the active sheet, so views and notes can go on a second sheet.
  A name in use or a missing sheet is refused with the sheets listed. 176
  tools in all. Beta until the live demo; the live test passes on
  SolidWorks 2026.
- **Modelled threads** (queue item 43): `list_thread_sizes` lists the
  sizes SolidWorks's own thread profiles hold, metric or inch (M1.2 to
  M64, #0 to 4 in), each with coarse or fine pitch, the ISO 68-1 basic depth
  and the ISO 3508 runout (normal 2.5P, short 1.25P; for inch the same rule
  on 1/TPI, labelled a reasoned default). `create_thread` cuts an external
  (die) or internal (tap) thread with SolidWorks's Thread feature at the
  circular edge picked by a point, checks the cylinder's diameter against
  the size first, and fails and undoes a thread that cuts nothing. Its
  `runout` ends the thread as a machined one: `fade` sweeps the groove out
  of the material (any thread: straight along the helix's tangent on a rod,
  so the round rod tapers it to a point; along an arc over DIN 76-1's x1
  in a hole), and `undercut_a` /
  `undercut_b` cut a DIN 76-1 Form A or B undercut (dg, g2, r from
  DIN 76-1:2025-10 Table 1, a 30° flank) at the shoulder of an external
  metric thread. Its `lead_in` chamfers the other end, the start, 45° to
  just under the minor diameter (ISO 4753's chamfered end; M6: 4.7 mm), so
  a bolt starts in a nut. Every thread starts two pitches outside the
  part, so its groove runs out through the end face. `create_hole`'s description points to it for
  fasteners. 173 tools in
  all. Beta until the live demo; the live tests pass on SolidWorks 2026
  (an M6 rod, a 1/4-20 rod, an M6 tapped hole, a faded M6 and an M6 with
  a Form A undercut at a collar).
- **Colours** (queue item 36): `set_appearance` colours the whole part, one
  feature, one body or the face at a point (`[r, g, b]` or `#rrggbb`, with
  transparency), or with `reset` removes a level's own colour;
  `get_appearance` reads the colour that shows and the level it comes from.
  A face's colour shows over its feature's, a feature's over its body's, a
  body's over the part's. Each colour is read back from SolidWorks, which
  takes it as an array of doubles: a plain list was misread.
- **Reference and analysis extras** (queue item 39):
  `create_coordinate_system` at a point, axes along the model's (its
  transform read back); `create_center_of_mass_point`;
  `create_bounding_box` with the stock size; `get_section_properties`, a
  planar face's area, centroid and second moments of area. 171 tools in
  all. Beta until the live demo; the live tests pass on SolidWorks 2026.
- **Multi-body tools** (queue item 35): `list_bodies` names a part's solid
  bodies with each one's volume and bounding box; `combine_bodies` adds,
  subtracts or keeps the common volume of bodies (a mould core: a block
  minus a part); `split_body` splits them at a plane or sketch;
  `move_copy_body` moves them by a translation or a rotation, or copies
  them up to 50 times; `delete_bodies` deletes them, or keeps only the
  named ones; `scale_body` scales them about their centroid or the origin.
  165 tools in all. Every reply gives the body names, counts and volume
  before and after; a step that does nothing (a subtract of a tool lying
  elsewhere, a split that makes no new body) fails and is undone. How each
  SolidWorks call takes its bodies was measured by probes on SolidWorks
  2026: a move with both a translation and a rotation is refused, since
  SolidWorks would apply only the rotation. Beta; checked live on a cube
  and a sphere (every boolean, and an exclusive or from copies; see Demos).
- **Helices and swept cuts** (queue item 34): the path most mechanical
  sweeps follow, and a sweep that removes material, so an agent can model a
  spring, a modelled thread or a helical groove without a macro. 159 tools
  in all. `create_helix` makes a helix or a flat spiral on a sketch holding
  one circle, from two of height, pitch and revolutions; the reply gives all
  three, the length and the start point (both read from the curve), so a
  profile can be drawn where the helix starts. `create_cut_sweep` sweeps a
  closed profile along a path and removes material. Beta until the live
  demo.

### Changed

- **Compatibility reports are filed only on purpose** (#326): the selftest says a
  report is optional and public, and prints the report form's link only after you
  type `I'm submitting an issue with my setup`. Run without a terminal, it never
  prints the link. The form itself asks for the same sentence.
- **FastMCP 4 and the MCP Python SDK 2** (#314): the server needs `fastmcp>=4.2.8,<5`
  and `mcp>=2.3.0,<3`. Clients keep working: MCP 2.3 still speaks every earlier
  protocol version. Both are now capped at the next major version, so pip installs
  only versions the tests ran on. Upgrade in a fresh environment: `pip -U` across
  FastMCP 4's package split can leave a broken install.
- **`create_sweep`** takes `profile` (name the profile sketch instead of
  relying on the sketch closed last) and `circular_profile_diameter` (sweep
  a circle, such as a spring's wire, with no profile sketch);
  `create_cut_sweep` takes both too. Both sweeps report the volume before,
  after and the change, and a sweep that adds nothing, or a cut that adds
  material, is removed again and fails. Without the new options
  `create_sweep` picks its profile as before.
- The sweep code moved from `adapters/solidworks/features.py` into
  `adapters/solidworks/swept.py`, beside the helix.

### Removed

- **pydantic-ai, the FastAPI UI backend and the prompt smoke-test harness** (#314):
  `solidworks_mcp.ui`, the `ui` extra, `dev-ui`, `agents.harness`, `agents.smoke_test`
  and `agents.schemas`. Nothing in the MCP server used them; the server's unused
  pydantic-ai agent is gone too.

### Fixed

- **`arrange_dimensions` clears chains of short dimensions** (#158): on a part
  with 6 mm steps it could leave more overlaps than it found. It now counts the
  arrows SolidWorks draws outside a short dimension, keeps text out of the way of
  longer dimensions' extension lines, and moves a short dimension's text to its
  other side when that clears it.
- **`get_mass_properties` reports the part's own mass** (#207): on SolidWorks 2027
  the real-SolidWorks path failed with "Member not found", and once past that,
  asking for the volume first made SolidWorks report the mass at density 1. The
  adapter now reads the mass before the size.
- **A feature-tree edit naming a feature that isn't there** listed SolidWorks'
  own folders and default planes (Comments, Favorites, Lights and Cameras ...)
  and pointed at the saved views. It now lists only the part's own features,
  those after the origin, and points at `list_features`.
- **A hole's rim that SolidWorks doesn't store as a circle**:
  `select_face_edges` left it out of the circular edges and now takes it.
  SolidWorks can't start a thread from one, so `create_thread` still refuses
  it, and now says to start from the other rim.
- **`create_thread` by `edge_point`** picked its edge along the view direction,
  so the same point could find no edge, or the rim at the hole's other end. It
  now takes the edge through the point, however the part is turned.
- **`create_hole`, `set_appearance`, `get_appearance` and
  `get_section_properties`** picked their face along the view direction too
  (#290). They now take the face the point is on. `create_hole` also takes a
  `face_id`, for a point on an edge, and its reply gives `face_normal`.

### Security

- **docutils 0.23 and transformers 5.25 or later** (CVE-2026-144963,
  CVE-2026-145808): pinned past both in the lock's constraints. The unused
  `doc8` docs linter is dropped from the dev extra, since it held docutils at
  0.21.2. wcmatch moves to 13.0.

## [2.2.0] - 2026-11-24

### Added

- **Assembly depth** (queue item 33): an assembly to the drawing a shop
  builds from, 157 tools in all. `create_exploded_view` explodes the
  assembly automatically or step by step (components along x, y or z) and
  `set_exploded_view` shows or collapses it; `pattern_components` repeats
  components along or around an axis; `mirror_components` mirrors them about
  a plane; `replace_component` swaps one (or every instance) for another file;
  `add_balloons` numbers a drawing view's parts. `set_component_state` hides,
  shows and makes components transparent, and `create_drawing_view` takes
  `exploded`. Tool names may now start with `replace_`. Stable, checked
  live on SolidWorks 2026. Demo: a pinned base, patterned, mirrored,
  swapped, exploded and ballooned, on the demos page.
- **A compatibility layer for COM calls that differ between SolidWorks
  releases** (`adapters/solidworks/compat.py`). Each call is made exactly as
  before, so SolidWorks 2026 is unchanged; only when SolidWorks answers
  "Member not found" is it retried as the other dispatch kind (a method on
  one release can be a property on another). The equation tools go through
  it (#265: all three failed with "Member not found" on SolidWorks 2024).
  The selftest summary names every member that needed the retry, so a
  report from a release we don't have says what differs there.
- **Relations to the sketch origin and to end points** (#269):
  `add_sketch_constraint` takes `origin` and `<id>.start` / `<id>.end` (a
  line's or arc's end point), so a corner can be tied to the origin and a
  sketch fully defined without Fix. The origin is found by identity, so any
  language works.
- **`save_as` with `as_copy`** (#276): writes a copy and keeps the original
  open, as Save As's "Save as copy and continue" does, so assemblies keep
  using the original. The reply has `current_path` and `kept_original`.
- **`create_revolve` revolves about a sketch line by its id**: `axis_entity`
  takes the id `add_centerline` (or `add_line`) returned, such as
  `Centerline_1`, as well as a reference axis from `create_axis`. The line is
  selected by its name in the closed sketch (`Line1@Sketch1`, as
  `EXTSKETCHSEGMENT`) with mark 4, the mark `FeatureRevolve2` reads its axis
  from. An id counts only for the sketch `exit_sketch` closed last, since every
  sketch numbers its ids from 1.

### Fixed

- **`create_drawing_view` keeps the sheet's scale.** SolidWorks's "Automatically
  scale new drawing views" option rescaled an empty sheet to fit its first
  view: a sheet set to 1:2 read 2:1 after a front view of a 30 mm block. The
  scale is now set back (the option itself is left alone); the reply gives
  `sheet_scale`, `sheet_rescale_undone` and `fits_sheet`, and the message
  says when a view runs off the paper. `fit_sheet_scale: true` keeps
  SolidWorks's fit. The live test passes on SolidWorks 2026.
- **A Bandit alert on the body tools.** The body operation's reply-fields
  callback was named `extra`, which Bandit's rule B610 reads as Django's
  `QuerySet.extra` (an SQL risk). There is no SQL; the callback is now
  `own_fields`.
- **Tools after `delete_feature` see the part again.** `list_features` (which
  `delete_feature` runs) and `get_selected_entities` took over SolidWorks's
  active document without flagging its methods, so the next tool read
  `GetType` as a value and took the part for no part: `list_bodies` after a
  `delete_feature` said "make a part the active document". Both now adopt the
  document the way the file tools do.
- **`create_hole` puts the hole exactly at `face_point`.** SolidWorks puts a
  Hole Wizard hole where the face was picked, and the pick landed about
  0.04 mm off: a Ø6 hole asked for at (-20, 20, -12) mm had its axis at
  (-20.043, -12.039) on SolidWorks 2026. The hole's position sketch point is
  now moved onto the exact point (`ISketchPoint.SetCoords`) and read back; a
  hole that can't be moved is removed and the call fails.
- **`arrange_dimensions` no longer fails on a dimension that has to cross its
  view.** SolidWorks can attach a section's auto-dimension to one point in
  the top half of the view and one in the bottom half; then it crosses the
  view on either side. The check called that an overlap no pass could clear
  (about 1 run in 3 of the drawing-pack live test). It is now reported only
  when another side would have avoided it, and such a dimension goes where
  its lines cross the least. A failed arrange also reports
  `conflict_geometry`: each conflicting dimension's lines, text box,
  extension-line starts and view outline, in mm.
- **Save As and Save a Copy are kept apart in the code and the tool
  descriptions.** The exports passed `SaveAs3` option 2 with a comment calling
  it Silent; 2 is `swSaveAsOptions_Copy` (Silent is 1). Copy is what an export
  should do, so the value is unchanged; the options are now named once
  (`com_utils.SAVE_AS_COPY`, `SAVE_AS_SILENT`), and the `export_*`
  descriptions say they write a copy and leave the open document on its own
  file, where they said "like File > Save As".

- **`create_axis` in an assembly names the new axis.** It read the last
  item in the tree, which in an assembly is the Mates folder, so the axis
  came back as `Mates` and `pattern_components` couldn't find it. It now
  compares the tree's names before and after, wherever the axis lands.
- **`insert_component` says where it puts a part**: `x`, `y` and `z` are
  the component's centre (the middle of its bounding box), not its origin,
  as SolidWorks places it. Only the descriptions changed.
- **Default planes, the origin and standard views work in any language**
  (#262, German SolidWorks 2025; #261, French). `Front`, `Top`, `Right`,
  `XY`, `XZ`, `YZ`, `Front Plane`... and `Origin` are found by their place in
  the document's own tree (the first three reference planes before the
  origin), in sketches, reference planes, axes, mirrors, patterns, mates,
  explode steps and `select_feature`; a renamed default plane is found too.
  Drawing views take the model's own name for a standard view
  (`*Isometrisch`), in `create_drawing_view` and `generate_drawing_package`.
  This replaces #261's process-wide hook on pywin32 and its French table, and
  the hard-coded Spanish, Chinese and Japanese plane names. A document
  without its default planes fails as `not_found`, naming its planes and the
  install's language.
- **`create_sketch` no longer sketches on the wrong plane.** A plane that
  wasn't found fell through to Top, Front or Right; it is now an error. Its
  last-resort `SelectByID2` passed a bare `None` callout, a type mismatch
  (`Typenkonflikt` on German, #262).
- **`create_sketch` with `XY`, `XZ` or `YZ` opens on the right plane**: in
  SolidWorks' default orientation `XY` is the Front plane and `XZ` the Top
  plane, as `select_face_edges` already had it. `XY` used to open on Top and
  `XZ` on Front. **If you passed `XY` or `XZ`, your sketch moves plane.**
- **`create_drawing_view` uses a `view_type` that starts with `*` as given**
  (#262): `view_type: "*Isometrisch"` used to fall back to the front view.
- **`insert_bom_table` without a position keeps the table inside the drawing
  border** (#262): a table on the sheet format's anchor can't be moved
  (`SetPosition` returns `False`, the anchor can't be cleared; seen live on
  SolidWorks 2026), so the old slide onto the sheet never moved it, and
  `moved_onto_sheet` said it had. A table that lands across the border is now
  inserted again, unanchored, 10 mm in from the sheet's edge (ISO 5457's
  frame), or just on the sheet when it is larger.
- **The SolidWorks 2024 reports #266-#275**, each reproduced live on
  SolidWorks 2026 first, so they were ours:
  - `pack_and_go_assembly` failed with `AttributeError` before reaching
    SolidWorks: the circuit breaker and connection pool didn't forward it
    (#267). A test now checks both forward every adapter method.
  - `set_dimension`'s first change with `configurations: "this"` reached
    every configuration (#266); with several configurations it now names the
    active one. `old_value` is reported.
  - `check_sketch_fully_defined` always said `unknown` (#268); it reads
    `ISketch.GetConstrainedStatus` (`under_defined`, `fully_defined`,
    `over_defined`...).
  - `create_extrusion` without `sketch_name` failed after `create_sketch`
    named the sketch (#270): the rename cleared the selection.
  - `add_mate` couldn't find a Hole Wizard hole's wall (#271): a point within
    0.1 mm of a face is now on it (was 0.01 mm).
  - `sketch_linear_pattern` failed for a negative direction (#272).
  - `create_section_view` left the view on its parent (#273); it is freed from
    the parent's alignment and moved, and `at_position` says if it got there.
  - `add_cosmetic_thread` with `M8x1.25` stored `M8x1.0` (#274): the ISO and
    DIN tables name a coarse thread without its pitch (`M8`), so that is sent;
    the stored size and callout are read back.
  - `add_note`'s position is the note's top-left corner (#275); its extent is
    read back and the note moved there, as SolidWorks 2026 already places it
    and 2024 didn't.
  - `save_as` no longer says it saves a copy (#276).
- **The selftest's assembly area seats the pin on SolidWorks 2024** (#264):
  its concentric mate now takes alignment `closest`. With `aligned`, which
  compares the hole's and the pin's axis directions (set by how each feature
  was built, not by the geometry), SolidWorks 2024 flipped the pin, and the
  flush-bottoms coincident mate was then over-defined (error status 5).
- **The U-joint replay is no longer a live test**: it is
  `tests/live/demo_ujoint_replay.py`, run only by name to record the demo.
  How each of its 294 calls ends on today's server is in
  `tests/live/data/ujoint/replay_2026-11-25.json`, and the nine that end
  differently from the recorded session are explained in
  `tests/live/data/ujoint/differences.md`: all nine come from names the agent
  made up, which the old server accepted silently.
- **`add_mate` says why SolidWorks refused a mate**: each `swAddMateError_e`
  status is named (over-defined, wrong alignment, wrong selection, wrong mate
  type), and an over-defined concentric mate suggests `closest`. The
  `alignment` description says the same.

## [2.1.0] - 2026-11-21

### Changed

- **`generate_drawing_package` fits every title-block field** (#158):
  not just DWG NO. and TITLE but every field the sheet format fills from a
  property (material, drawn by, company...), each listed in the reply's
  `title_block`.
- **`subtitle` is the TITLE's second line, not the company** (#158):
  ISO 7200 treats it as the supplementary title under the title, and the
  company field as the legal owner's name only. The TITLE is set at 60% of
  the format's height so both lines fit.

### Added

- **Sketch essentials** (queue item 32): six sketch tools agents reach
  for next, 151 tools in all. `add_sketch_fillet` and `add_sketch_chamfer`
  round or bevel corners picked by their points (a rectangle's corners have
  no ids of their own); `add_slot` draws a straight or arc slot and gives
  its area; `sketch_trim` and `sketch_extend` cut back or lengthen an entity
  at a point; `set_construction_geometry` makes entities construction
  geometry, or normal again, by id. `add_arc` takes `kind` (`center`,
  `three_point`, `tangent`) and `add_rectangle` takes `from_center`. Demo:
  a slotted bracket plate, on the demos page.
- **Equations and global variables** (queue item 29): `list_equations`,
  `set_equation` and `delete_equation`. One value (`"Width" = 60mm`) can
  drive several dimensions (`"D1@Sketch1" = "Width" / 2`); `set_equation`
  adds or changes one, in every configuration by default, solves and
  rebuilds, and gives the new value. An expression SolidWorks can't use
  fails as `equation_refused` and changes nothing. Named configurations
  are set one at a time; the reply's `values` gives each one's value. Demo:
  one variable sizes a steel combination wrench (13, 19 and 8 mm, 27
  equations) whose handle is lettered with its own size, on the demos page
  and in the README.
- **`add_sketch_text`**: writes text in the open sketch at a height, and
  with `center_at` centres it on a point (measured from the text's own
  edges, since SolidWorks' alignment doesn't centre it). The text can show
  a custom property (`$PRP:"Name"`), so an equation-driven part can carry
  its size; cut or extrude it like any sketch.
- **`set_sketch_text`**: rewrites the text in a named sketch and rebuilds,
  giving the text before and after. SolidWorks doesn't redraw sketch text
  when an equation changes the part; writing it again does. 145 tools.
- **`add_ellipse` takes an `angle`**, the degrees its major axis is turned
  from +x, and **an ellipse can be dimensioned**: `add_sketch_dimension`
  with `major_axis` or `minor_axis` on an ellipse's `id` sizes that axis,
  so an equation can drive it.
- **`add_polygon` takes an `angle`**: the degrees its first corner is
  turned from +x (0 by default), e.g. two hexagons 30° apart for a
  12-point opening.
- **A polygon can be dimensioned**: a `diameter` dimension
  (`add_sketch_dimension`) on a polygon's `id` sizes it by the circle drawn
  inside it, across flats for a hexagon, so an equation can drive it.
- **`save_body_as_part` leaves no extra assembly open** (queue item 27,
  #101): a new, unsaved assembly SolidWorks opens alongside Save Bodies is
  closed, the part is made active again, and the reply's
  `closed_documents` names it.
- **`execute_macro` runs VBA source** (queue item 26, #96), when the server
  is started with `SOLIDWORKS_MCP_ALLOW_VBA_SOURCE` set (off by default:
  VBA can do anything the user can). The source is written to a `.swb` file and
  run like a macro file, with the dialog watchdog; the reply names the file
  and repeats the source. Refused as `vba_source_off` otherwise.
- **Restricted VBA source** (queue item 28): `SOLIDWORKS_MCP_ALLOW_VBA_SOURCE`
  is `off` (default), `restricted` or `full`. `restricted` runs source only
  when every name in it is a SolidWorks API member, a safe VBA function or
  declared by the macro; `Shell`, `CreateObject`, file statements and about
  100 SolidWorks members that save, open, run or change settings are refused
  as `vba_source_refused`, naming each line. Every value, the blocked list
  and the limits are in the installation guide.
- **A macro that waits for the user no longer hangs the server** (queue
  item 25, #97): while `execute_macro` runs, a watchdog thread (Win32 only,
  no COM) looks for a dialog the SolidWorks process opened. One still open
  after `dialog_timeout` seconds (30) is answered with Cancel, or its only
  button, and the run fails as `macro_waited_for_user`, naming the dialog.
  A Yes/No prompt is left for the user. Checked live.
- **Tool catalog check** (queue item 24, #156): a test reads every catalog
  page and fails when a tool has no entry, an entry's parameter table
  doesn't match the tool's inputs, or its sample call isn't one the tool
  accepts. The 20 tools that had no entry have one, about 30 stale tables
  and samples are fixed, and `reset_circuit_breaker` has a Server Admin
  page. `src/utils/generate_tool_catalog.py`, which overwrote the
  hand-written pages, is removed.
- **`get_api_enum`** (queue item 23, #95): an enum's members and their
  integer values, by the enum's name or a member's, read from SolidWorks'
  constants type library (`swconst.tlb`), checked live (`swUnitSystem_IPS`
  is 3). The API index now holds the enums too (format 2.1; a saved index
  is rebuilt once). 140 tools.
- **mypy gates CI** (queue item 17, #157): `make typecheck` runs mypy over
  the package, and CI fails on any error. The 139 errors on `main` are
  fixed with no change in behaviour, apart from one fault it found:
  dimension layout raised `TypeError` for a leader with no lines when asked
  to place it inside its view; it now goes outside. Every `# type: ignore`
  names its error code (checked by a test).
- **What each tool needs from SolidWorks** (queue item 16, #79): every tool
  has a `needs:` tag, `nothing`, `installed` or `running`, from one table
  (`tools/requirements.py`). The tools overview lists the 20 tools that
  don't need SolidWorks running, and says any licence that runs SolidWorks
  is enough: no tool calls an add-in or a Professional- or Premium-only
  feature.
- **Sheet metal** (queue item 15, #57), checked live on SolidWorks 2026:
  `create_base_flange` (a plate or a bent profile, with thickness, bend
  radius and K-factor read back), `add_edge_flange` (a flange off an edge
  picked by a point, its length measured from that edge),
  `create_sketched_bend` and `set_flat_pattern` (flatten or fold, with the
  blank's size). With the existing `export_flat_pattern`, a part goes from
  sketch to DXF; the flanged test plate's blank measured 78.7124 mm
  against 78.712 by hand. `export_flat_pattern` now asks for a part
  never saved to be saved first (SolidWorks reads it from its file).
  139 tools.

- **Shorter tool lists** (queue item 14, #176), checked live: `SOLIDWORKS_MCP_TOOLSETS`
  lists only some groups of tools (`core`, `drawing`, `automation`, `vba`,
  `docs`; `all` by default), and `SOLIDWORKS_MCP_TOOL_MODE=search` lists
  four tools in place of the rest, `search_tools` and `call_tool` among
  them: about 900 tokens a turn instead of about 55,000. Search mode
  leaves deprecated tools out, so a search finds their replacements. The server's
  instructions and the skill follow the settings, `selftest` reports them,
  and the installation guide has the measured sizes. Nothing changes with
  neither set.

- **`save_as_template`** (queue item 21), checked live on SolidWorks 2026:
  saves the active part, assembly or drawing as a `.prtdot`, `.asmdot` or
  `.drwdot`, by path or by name into SolidWorks' template folder, so
  `create_part` (and the others) can start the next document with the same
  units, material and properties. SolidWorks then has the template open in
  place of the document, as File > Save As does, and the reply says so.
  135 tools.
- **Material properties** (queue item 20), checked live on SolidWorks 2026:
  `get_material` also returns the
  material's elastic modulus, Poisson's ratio, shear modulus, tensile, yield
  and compressive strength, density, thermal expansion, conductivity and
  specific heat, in SI units with SolidWorks' labels, read from the
  material's library entry. With `material` it reads any library material
  without assigning it, and needs no open document.

- **The drawing pack** (queue item 12, #102), stable, checked live
  on SolidWorks 2026: `create_section_view` (a line across a view), `create_detail_view`
  (a circle in a view, at a scale), `add_dimension` (edges picked by sheet
  points, the value read back), `auto_dimension_view` (baseline or chain,
  counted before and after), `update_title_block` (revision, title and the
  rest, written to the properties the format shows), `update_sheet_format`
  (a new format and paper size, the views kept) and `check_drawing`. No
  tool is planned any more.

- **Changes in chosen configurations** (queue item 13, section 3):
  `set_dimension` and `suppress_feature` take `configurations`: `this` (the
  active one, as before), `all`, or a list of names, and the reply names
  where the change applied. An unknown name is refused as `invalid_input`
  before anything changes.
- **The Hole Wizard library** (queue item 22), checked live on SolidWorks
  2026: `list_hole_sizes` lists a
  standard's hole types and sizes, or one size's dimensions, read-only from
  SolidWorks' installed Toolbox library (no SolidWorks needed). `create_hole`
  now checks the size there first and refuses one that doesn't exist, naming
  the nearest; takes `fastener` to pick a hole type (dowel holes, a bolt's
  counterbore); and adds the standards `ansi_metric`, `din` and `jis`. On a
  simple hole `M6` now means a screw clearance hole and `6` a drilled one.
  134 tools.
- **Configurations** (queue item 13), checked live on SolidWorks 2026:
  `create_configuration` (optionally derived from another),
  `activate_configuration` and `delete_configuration` (not the active one or
  the only one). `list_configurations` now also reports `active`. With
  design tables out (they don't work through COM here), this is how an agent
  makes variants of a part. 130 tools become 133.
- **Seven part-feature tools** (queue item 11, #105), checked live on
  SolidWorks 2026: `create_hole` (Hole Wizard: simple, counterbore,
  countersink or tapped, ISO or ANSI inch, at a point on a flat face, and
  with `positions` several holes in one feature, the way you place holes on
  sketch points by hand),
  `add_cosmetic_thread`, `pattern_linear` (a row or a grid), `create_shell`,
  `add_draft`, `create_rib`, and `sketch_convert_entities` (copy model edges
  or a face's outline into the open sketch). Faces and edges are picked by a
  point in mm. Each solid feature reports its volume change, and one that
  changed nothing is removed again and reported as a failure. 123 tools
  become 130. A simple hole through all, which SolidWorks won't make, is
  made blind through the part with a warning; a tapped hole's thread stops
  at 80% of a blind hole's depth. A new demo drills a plate with each hole
  type, a mirror and a ring of six.
- **Demo GIFs:** a caption can hold for a set time (used to say a failure
  is on purpose before it happens), and motion GIFs play at 2.5x instead of
  5x. Every motion GIF now opens on its finished result for 2 s: most opened
  on SolidWorks' empty start screen, so their README cells looked blank (the
  monitor stand's had lost its 2026-11-06 fix when it was re-recorded).
  `make_demo_gif.py --poster` adds that frame to a GIF already built without
  re-encoding it.
- **Our own `llms.txt`**, served at the docs site's root and built from the
  docs: each entry's title and summary are copied word for word from its
  page, and a test fails when the file and the pages disagree, when it
  links outside this project, or when it holds HTML or hidden characters.
  Nothing in it is written by hand. Ten pages got a real opening paragraph
  to serve as their summary.
- **Every link in the docs is checked.** Links within the project (pages,
  files, anchors, repository files) on every test run; every link to
  another site after each docs deploy and weekly, failing a dead link or a
  redirect to a different site, with a report of every URL
  (`python -m solidworks_mcp.doc_links check-external`). The first run
  fixed one moved link (the Anthropic console).
- **`create_sketch` takes `face_point`** (#206): a point in mm on a flat
  face of the body, in place of `plane`. The sketch opens on that face and
  moves with it when the model changes, so a pocket cut from it follows a
  height edited later. Give exactly one of `plane` and `face_point`; a point
  in the air or on a curved face fails with `invalid_input`.

- **A `deprecated` support level** (#174). A deprecated tool still works;
  its description and successful results open "Deprecated: use `<tool>`.",
  it is tagged `level:deprecated`, and it is removed at the next major
  release. The progress image leaves deprecated tools out of its count.
- **A verb list for tool names**, in the tool description standard: new
  tools start with `create_`, `add_`, `get_`, `list_`, `set_` and the rest;
  the names registered before it are listed as exceptions.
- **`get_model_info` reports the file's details**: `size_bytes`, `created`
  and `modified`, read from the file on disk (null for a document never
  saved).
- **`save_file` takes `overwrite`**, and checks a new `file_path` before
  SolidWorks is asked: the folder exists and is writable, the extension
  matches the document (.sldprt, .sldasm, .slddrw), and no file is there.

### Fixed

- **`add_fillet` works on SolidWorks 2024** (#255): below 2025 it called
  `IFeatureManager.FeatureFillet3` with 15 arguments where the method takes
  14, so every fillet failed with "Invalid number of parameters". Every
  version now makes the call checked live on 2026.
- **`create_drawing_view` applies `scale`** (#256): the view kept the sheet's
  scale and `scale_applied` was always false. A given scale is now the view's
  own and is read back; left out, the view uses the sheet's scale. With no
  `orientation`, a `view_type` such as `isometric` sets the view instead of
  giving a front view.
- **API lookups work when the server starts in a read-only folder** (#257):
  the index was saved relative to the working folder, which Claude Desktop
  started through `uvx` can't write to. It is now saved in
  `~/.solidworks_mcp/docs-index`; an index in the old folder is still read.
- **`construction` is honoured on SolidWorks**: `add_line`, `add_circle`
  and `add_rectangle` accepted `construction` but drew normal geometry, while
  the reply said `"construction": true`. The tools now set it on the new
  entity.
- **`create_cut_extrude` with `both_directions` on a Blind cut** cut one way
  only, so a slot meant to straddle its sketch plane came out beside it. It
  is now a mid-plane cut, `depth` in total, as `create_extrusion` does.
- **`add_fillet` on the current selection** (empty `edge_names`, after
  `select_face_edges`) built no fillet: reading the volume first rebuilt
  the part, which cleared the selection. It no longer reads the volume in
  that case. Found by queue item 14's live check.

Found building the monitor stand demo (#206):

- **`list_features` returns rows in tree order.** When SolidWorks stopped
  the forward walk at the system folders, the rest came newest first.
- **`verify_model` counts a plane the agent made.** It skipped the first
  three reference planes in row order, so with rows newest first it counted
  `Front Plane` and skipped `Plane1`.
- **`list_model_dimensions` lists each dimension once, under its own
  feature.** It walks the tree the way `list_features` does, and takes each
  dimension's feature from its full name: `D1@Plane1` is listed under
  `Plane1`, never also under a cut sketched on that plane.
- **`export_stl` keeps its STL options.** `SaveAs2` was called with six
  arguments of the wrong types, so it always failed with a type mismatch
  and `SaveAs3` wrote the file without merging the bodies. It now gets its
  eight arguments; if it still writes nothing, `SaveAs3` writes the file and
  the reply's `warning` says the options weren't applied.

### Changed

- `check_drawing_standards`, which never worked, is now `check_drawing`: a
  read-only completeness check whose findings name the tool that fixes each.
- **The monitor stand demo** sketches its pocket on the stand's top face,
  with no reference plane, and its camera turns to an isometric view after
  each feature (`--look` in the script).

- **`save_file` keeps a file already at `file_path`** unless `overwrite`
  is on, and refuses a path with another document type's extension. Before,
  it replaced the file. Saving in place (no `file_path`) is unchanged.

### Deprecated

Each still works until 3.0.0; use the tool named instead (#174):

- `load_part`, `load_assembly`: use `open_model`.
- `save_part`, `save_assembly`: use `save_file` (`pack_and_go_assembly` to
  copy an assembly with its referenced parts).
- `calculate_mass_properties`: use `get_mass_properties`.
- `get_file_properties`: use `get_model_info`.
- `add_drawing_view`: use `create_drawing_view`.
- `sketch_tutorial_simple_hole`: no replacement; build the hole with the
  sketching and feature tools.

### Removed

33 tools that were registered but never implemented: every call returned
`not_supported` (#174). Clients that listed them only ever got an error.
Why each one went, and what does its job now, is in `openspec/queue.md`
("Removed tools").

- Analysis: `analyze_geometry`, `get_material_properties`.
- Automation: `automation_start_macro_recording`,
  `automation_stop_macro_recording`, `batch_process_files`,
  `create_template`, `execute_workflow`, `manage_design_table`,
  `optimize_performance`. `manage_design_table` was checked live first: on
  SolidWorks 2026 the design table is inserted, but SolidWorks can't open it
  in Excel to read it and makes no configurations from it.
- Drawing: `add_annotation`.
- Drawing analysis: `analyze_drawing_annotations`,
  `analyze_drawing_comprehensive`, `analyze_drawing_dimensions`,
  `analyze_drawing_views`, `check_drawing_compliance`,
  `generate_drawing_report`, `validate_drawing_completeness`.
- Export: `batch_export`.
- File management: `batch_file_operations`, `convert_file_format`,
  `manage_file_properties`.
- Macros: `analyze_macro`, `batch_execute_macros`, `create_macro_library`,
  `optimize_macro`, `start_macro_recording`, `stop_macro_recording`.
- Sketching: `tutorial_simple_hole`.
- Templates: `apply_template`, `batch_apply_template`, `extract_template`,
  `list_template_library`, `save_to_template_library`.

The seven planned tools left are drawing tools; each names the queue item
that builds them (the drawing pack).

## [2.0.0] - 2026-11-12

### Added

- **`solidworks-mcp-python selftest`** (#179; `--selftest` works too).
  With SolidWorks running, it builds a part, an assembly, a drawing view
  and a STEP export through the MCP tools, checks each against a hand
  calculation, and prints a report with a link that opens the new
  Compatibility report form already filled in. It never touches a
  document you had open. The docs list the releases checked so far.
- **Tools the U-joint needed** (#209), each checked on SolidWorks 2026:
  - `add_mate` takes a face as a point on it (`face_a`, `face_b`) in that
    part's own coordinates, so a pin mates concentric in its hole;
  - `set_component_state` (new) fixes or floats a component and makes a
    sub-assembly rigid or flexible, keeping its other settings;
  - `create_reference_plane` makes planes at an angle about an `axis`, and
    from a face (`face_point`), sloped or not; `create_axis` now names the
    axis it made;
  - `add_chamfer` takes an `angle` and `flip`;
  - `create_extrusion` takes `thin_side` for thin walls, and an open
    outline makes a bent plate.
- **Every tool accepts a plain dict** (#209). A script calling a tool
  function with a dict gets the same validation as an MCP client; the
  export file tools no longer need `format_type`.

- **Support levels for every tool** (#79). Each tool is `stable` (checked
  live, no known fault), `beta` (a known fault or partial COM coverage),
  `experimental` (not yet checked live) or `planned` (not implemented),
  in one table, `tools/support_levels.py`. The level is in the tool's tags
  (`level:beta`); a beta or experimental tool's description opens with it,
  and its successful results carry it as `warning`. A check keeps the table
  in step with the code. Today: 81 stable, 24 beta, 10 experimental, 40
  planned. `tutorial_simple_hole` is now planned: its cut step fails on
  SolidWorks.
- **Progress bars and a progress page** (#79). The README opens with an
  image of the tools by level and the share of the core SolidWorks COM API
  the adapters reach (208 of 2,838 methods), counted from a committed
  snapshot of the type library. The docs site's new Progress page lists
  every tool with its level and reason, filterable by level and family.
  `python -m solidworks_mcp.progress.generate` regenerates both; a test
  fails when they're stale.

- **`reset_circuit_breaker`** (#208). Re-opens operations the server paused
  after repeated failures, all of them or one by name; the `circuit_open`
  hint now names it.

- **The U-joint demo** (#175, #207). SolidWorks' U-Joint sample, written up
  as a prompt and built by Claude Code (Opus 5.5, medium effort) in 294
  tool calls, is the top demo in the README and on the Demos page, beside
  the original. The same prompt with and without the agent skill made the
  same parts; the skill page records the comparison.
- **The monitor stand, printed.** The monitor-stand demo now shows the
  stand on the printer.

- **An agent skill for using the server** (#175). `solidworks-mcp skill
  install` puts the `solidworks-mcp` skill in Claude Code's skills folder
  (`--project` or `--dir` for others); it covers the build order, units
  (and the inputs that take metres), choosing faces and edges, checking
  results with `verify_model`, recovering from errors, the tools that don't
  work yet and the known faults. The server also serves it as
  `skill://solidworks-mcp/SKILL.md` and sends short usage instructions when
  a client connects. A test fails if the skill names a tool that is gone or
  recommends one that can't run.
- **The server takes `--year`**, the installed SolidWorks release it works
  with (`uvx solidworks-mcp-python --year 2026`). It is required for real
  SolidWorks and `setup` writes it into every client entry, from the newest
  installed release or `setup --year`. Started without it, the server logs a
  warning and uses the newest installed release, so existing entries keep
  working; rerun `solidworks-mcp-python setup` to add it.
- **Every tool carries MCP behaviour hints and a family tag.** Clients now
  see a title for each tool and whether it is read-only, destructive or
  idempotent, so they can ask before a call that deletes or overwrites.
  Each tool is also tagged with its family (`modeling`, `drawing`, ...).
  The hints live in one table, `tools/tool_hints.py`; a tool without an
  entry fails to register. A written standard for tool descriptions
  (`docs/agents/tool-description-standard.md`) and a test that checks it
  come with them; the descriptions themselves are rewritten in the next
  changes (#82).
- **Clearer descriptions for every tool.** Each of the 154 now says what
  the tool does, when to use it and which tool to use instead, what it
  needs, what it changes (or that it is read-only) and what it returns, and
  names its required inputs; the check now covers every module. The 39
  tools that no adapter implements yet say so up front ("Not available yet
  ... planned for a future release"), and inputs a tool ignores are named as
  unused. `add_drawing_view` and `create_technical_drawing` are no longer
  marked destructive: neither overwrites anything. The tool catalog pages
  carry the new summaries (#82).

### Fixed

- **The beta tools' faults** (item 7 in the work queue):
  - `calculate_mass_properties` reported moments of inertia in kg·m²
    under a kg·mm² label; the values are now kg·mm², matching the label.
  - `pattern_circular` and `mirror_feature` reported a pattern or mirror
    of a cut (a ring of holes) as an error; any change in volume now
    counts, and the reply gives `volume_change`.
  - `delete_feature` names every feature it removed, dependents included,
    and can delete a sketch a feature uses: the features built from it go
    with it. SolidWorks refused that delete before.
  - `create_extrusion` and `create_revolve` use the sketch `sketch_name`
    names (a missing name fails, listing the sketches), and
    `create_revolve` turns about the reference axis `axis_entity` names.
  - `create_sketch` gives the sketch the `sketch_name` you ask for. SolidWorks
    won't rename an open sketch, so `exit_sketch` names it and replies with
    the final name; `create_sketch` replies with SolidWorks' name and
    `name_on_exit`.
  - `create_part` assigns its `material`; `get_material` also reports the
    density; `check_interference` honours `include_hidden`; `save_as`
    keeps an existing file unless `overwrite` is on; `execute_macro` runs
    `repeat_count` times; `sketch_tutorial_simple_hole` points at
    `create_cut_extrude`.
  - On SolidWorks versions without `IMassProperty`, the products of
    inertia Ixz and Iyz were swapped.
  - The agent guides' examples no longer send `direction: "cut"` to
    `create_extrusion` (use `create_cut_extrude`) or a sketch line as
    `create_revolve`'s `axis_entity`, which takes a reference axis.
  - `create_part`, `create_assembly` and `create_drawing` say that `name`
    is only a label: SolidWorks names a new document itself.
  - The 23 tools these fixes cover are now `stable`, each checked by a
    live test (`tests/live/test_live_sw_beta_tools.py`).
  - `delete_feature` asks the agent to check with the user first, and its
    reply carries a `warning` naming everything else it deleted (a
    sketch takes the features built from it).

- **The experimental tools' faults** (item 8 in the work queue):
  - `pack_and_go_assembly` no longer closes every open document without
    saving when the assembly can't be opened (it packs the open copy, or
    fails and closes nothing), and no longer deletes everything already
    in `target_dir`: with `overwrite` it replaces only the files it
    writes, and `copied_files` lists only those. A preview that can't be
    written gives a `warning`. On SolidWorks 2026, SolidWorks' own Pack and
    Go listed and copied only the assembly, not its parts, and reported
    success; the tool now copies the saved files `GetDependencies2` lists,
    under their own names, and its `warning` names open files whose unsaved
    changes aren't in the copy. The reply's `save_statuses` and
    `all_files_saved` are replaced by `unsaved_changes`.
  - `get_dimension` reports an angle in degrees (`units: "deg"`) and a
    count with no unit; it used to multiply every value by 1000 and call
    it mm.
  - `open_model`, `load_part`, `load_assembly` and `list_configurations`
    read the configuration's `Name`; they called a `GetName` method
    SolidWorks doesn't have, so they always reported an assumed
    "Default". A missing file is `not_found` before SolidWorks is asked.
  - `generate_vba_code` writes a valid Sub name (returned as `sub_name`),
    checks the active document's type, and prints with `Debug.Print`
    instead of a `MsgBox` that blocked SolidWorks when the macro ran.
  - `classify_feature_tree` fails when it can't read the model, instead
    of classifying an empty one. On a part it no longer answers
    "assembly" ("Material" contains "mate") or "sheet metal" (the tree's
    folders contain "fold"); a known document type decides, and folders
    aren't counted as features.
  - `close_model` closes the document SolidWorks made active after the
    last close; a second close in a row used to fail with "No active
    model to close" while documents were still open.

- **`create_extrusion`'s reply says what was built** (#209): the end
  condition SolidWorks used (`MidPlane` for `both_directions`), and the
  thin wall. It used to echo `direction: blind`, so an agent concluded
  `both_directions` was ignored.

- **One failed call could pause a tool for good** (#208). The server's router
  fell back to the VBA adapter, which called back into the router, so one
  failed `create_extrusion` counted as many failures and opened the circuit
  breaker at once; every retry did the same. The fallback is gone (it only
  re-ran the same COM call).
- **`check_interference` repeated an old result** (#209). Its result was
  cached for 60 seconds while components moved; it is no longer cached.

- **The live chamfer and fillet tests treat the faces they name** (#199).
  They assumed the test block's height ran along Z; it runs along Y, so they
  chamfered a side face where they meant the face with the hole, and their
  loose checks didn't notice. Points now come from the measured bounding
  box, and each test checks the removed volume against the exact value
  within 0.001 mm³ (all match to 0.0001 live). The calls that must be
  refused have their own test file.
- **An `add_chamfer` or `add_fillet` entry that selects nothing is logged
  as one warning line**, not a traceback. The error returned is unchanged.
- **The API lookup tools answer from SolidWorks' own type library** (#195).
  `lookup_api_method`, `lookup_api_interface`, `find_related_api_members`
  and `search_solidworks_api_help` used to answer from a hand-typed list of
  about 100 names, many of them wrong: `IModelDoc2.SaveBMP` was "not a
  member", and the made-up `SaveBitmapWithVariableSize` was found. They now
  cover every SolidWorks interface (497 on SolidWorks 2026), and
  `lookup_api_method` returns each member's parameters, which ones are
  outputs, its return type and a description. A name in the wrong case is
  found under its real spelling, with a note.
- **API lookups no longer rebuild the index on every call.** On a machine
  without a `Public\Documents\SOLIDWORKS <year>` folder, or with one left by
  an older release, each lookup rebuilt and rewrote the 3 MB index. Lookups
  now find the index by the type library they read, and report that
  library's year.
- **`discover_solidworks_docs` honours `include_vba: false`**, which it
  ignored.

### Changed

- **BREAKING: inputs that did nothing are refused** (item 7). A call that
  sends one gets an `invalid_input` error naming what to use instead:
  - `create_extrusion.direction` (use `end_condition`) and
    `create_revolve.direction` (use `both_directions`);
  - `create_assembly.components` (use `insert_component`);
  - `create_drawing.model_path` and `.sheet_format`, and
    `create_technical_drawing`'s `template`, `sheet_size`, `sheet_format`,
    `title`, `output_path`, `scale` and `auto_populate_views` (use
    `generate_drawing_package`, `save_file` or `set_sheet_scale`);
    `create_technical_drawing` takes `projection` instead;
  - `save_file.force_save`; `options` on the five `export_*` tools;
  - `check_interference.tolerance` and `.check_all_components`;
  - all four `calculate_mass_properties` inputs;
  - `execute_macro`'s `parameters`, `execution_parameters`, `target_file`,
    `execution_mode`, `pause_on_error` and `log_execution`.
  `add_drawing_view` refuses an `operation` other than `add`. Moments of
  inertia from `calculate_mass_properties` are a million times larger
  than before, because they are now in the kg·mm² their label always said.

- **BREAKING: more inputs that did nothing are refused** (item 8):
  `compare_templates`' `comparison_type`, `comparison_depth`,
  `include_properties`, `include_dimensions`, `include_materials` and
  `generate_report` (it compares the two files only), and
  `generate_vba_code`'s `parameters` and `code_style` (its reply loses
  `style`). `pack_and_go_assembly` requires `source_path` and
  `target_dir`, and `export_preview` is off by default, as its
  description always said. `compare_drawing_versions` takes a typed
  input. `get_dimension`'s angles and counts change value (see Fixed),
  and `load_part` / `load_assembly` report `configuration: null` when
  SolidWorks doesn't say.

- **`generate_vba_code`'s macro opens with a `Sub main()`** that calls the
  named Sub (`sub_name`). SolidWorks runs a `.swb` macro only through
  `main`, so `execute_macro` runs it with no `proc_name`.
- **`comtypes` is no longer a dependency.** Pack and Go was its only user,
  and it now copies the files `GetDependencies2` lists.
- **No tool is experimental any more**: the ten from item 8 passed live
  tests on SolidWorks 2026 and are stable.

- **Building the API index needs SolidWorks installed, not running**, and
  never starts or calls SolidWorks. The lookups build the index themselves,
  and an index written by an older version is rebuilt automatically. Without
  a SolidWorks type library on the machine they answer "no match" and say
  why, instead of guessing.
- **`discover_solidworks_docs` no longer returns the whole index**, which is
  now megabytes. It returns a summary, the type library it read and the
  saved file. `auto_discover_if_missing` is no longer needed but is still
  accepted.
- **The docs tools' descriptions tell an agent how to use them**: what they
  need, that nothing has to be run first, what `index_status` means, and an
  example input.

## [1.5.0] - 2026-11-01

The first release on PyPI. Install with `uvx solidworks-mcp-python setup`;
nothing to clone.

### Added

- **On PyPI, GitHub Releases and the MCP Registry** as
  `solidworks-mcp-python` (`io.github.andrewbartels1/solidworks-mcp-python`
  in the registry). `uvx solidworks-mcp-python` starts the server and
  `uvx solidworks-mcp-python setup` connects your MCP clients. The PyPI page
  shows the README with its GIFs and links intact (#172).

- **Guided install: `install.ps1` and `solidworks-mcp setup`.** One script
  creates the `.venv`, installs the server and runs the setup command.
  Setup finds the installed SolidWorks versions and your MCP clients
  (Claude Desktop in all three of its config locations, Claude Code,
  VS Code, Cursor, LM Studio), checks that the server starts, and adds a
  `solidworks` entry that runs the installed `solidworks-mcp.exe` by full
  path, with no paths to type. It changes only that entry: other servers'
  entries are never shown or changed, the file is backed up first, written
  in one step and read back to check it. Older entries for this server
  (`run-mcp.ps1` and the like) are offered for removal. `--dry-run`,
  `--yes`, `--client`, `--remove`, `--replace-old` and `--mock` are
  supported. The README's install and client sections now lead with it,
  and the docs Installation page has a Troubleshooting section.
- **Demos page** in the docs: every demo GIF with what it checks, its
  prompt, its tool calls (all 58, with arguments, for the README demo) and
  the test that made it. The README's Demos section shows the GIFs in a
  grid, each linking to its entry.

GD&T on drawings (first step of #182):

- **`add_gtol`** adds a feature control frame (position, flatness,
  perpendicularity, parallelism, surface profile, concentricity) with a Ø
  zone, a material condition and up to three datums. It goes on a drawing
  dimension (the usual place for a hole's position tolerance), on an edge
  with a leader, or free on the sheet. The frame is read back, so one
  SolidWorks did not fill in is an error.
- **`add_datum_tag`** puts a datum feature symbol (A, B, C, ...) on a drawing
  edge.

Drawing layout:

- Each model dimension is kept in the view that shows most of the model's
  dimensions, so a plate sketched on Top is dimensioned in its plan rather
  than edge-on in the front view.
- A diameter or radius leader stays on its feature when its text is moved,
  and its text steps outward from the feature; a leader no longer runs
  through another dimension's text.
- The layout re-plans, from the real geometry, whatever is still in
  conflict after the first pass (up to three passes).
- `insert_bom_table` slides a table placed by the sheet's anchor back onto
  the sheet (`moved_onto_sheet`).
- Dimensions that do not touch share a row: the hole positions at each end
  of a plate sit in one row, its overall length in the next.
- A dimension's text width counts each SolidWorks code (`<MOD-DIAM>` for
  Ø) as one symbol, not as ten characters.
- `generate_drawing_package` lays the dimensions out again on the finished
  sheet, clear of each view's caption and note as drawn, before checking it.
- `add_gtol` on a dimension lays the view out again with the frame counted
  as part of that dimension, so the frame does not land on its neighbours.
- `generate_drawing_package` takes `include_bom` (assemblies): the BOM goes
  in the top of the isometric view's cell, with the isometric fitted below.
- `generate_drawing_package` draws the front, plan and side views with hidden
  lines visible (dashed), so through holes show in the front and side views;
  `hidden_lines_visible` reports each view as read back.
- A hole note with its GD&T frame may sit inside the part, near its hole on a
  short leader, when it is well inside the view and clear of every feature
  the dimensions start from; `add_gtol` tries there first. The overlap check
  allows the same and nothing else inside a view.
- Notes inside views (SolidWorks puts a caption into the active view) are
  kept clear of, as well as notes on the sheet.
- On an assembly, `generate_drawing_package` leaves the model's own
  Material property alone: a link to an assembly's material showed
  "<not specified>".
- View captions read FRONT VIEW, TOP VIEW, SIDE VIEW and ISOMETRIC VIEW
  (were FRONT ELEVATION, PLAN, SIDE ELEVATION, ISOMETRIC).
- `add_gtol` finds a part's dimension on an assembly drawing, where its name
  can carry the component (`D3@Sketch1@Demo Plate-1@...`).
- The README opens with a recorded demo: a prompt answered in 58 tool calls,
  from sketch to an assembly drawing with GD&T and a BOM.
  `tests/scripts/live_demo.ps1 -Record` records a live test (changed frames
  only, captions as each step starts) and builds a sped-up GIF.

Model verification (#173):

- **`verify_model`** checks the active part or assembly against what you
  expected, in one call. It covers mass and volume within a tolerance,
  overall size, feature count and solid-body count; for assemblies also
  component count, mate count and no interference. Each check reports
  expected, actual and pass/fail. A value that cannot be measured reports
  `null`, never a pass. With no expectations it reports what it measured.
- **`measured_change`** on `create_extrusion`, `create_revolve` and
  `create_cut_extrude`: volume, overall size and body count before and after
  the feature. A feature that succeeds without changing the volume gets a
  `warning`.
- New adapter read `get_model_geometry_summary`: bounding box from each
  body's exact extreme points, solid-body count, volume, component and mate
  counts. It never rebuilds the model or clears the selection.

Packaging (#172):

- **PyPI and MCP Registry release.** Pushing a `v*` tag builds the package,
  publishes it to PyPI, creates the GitHub Release from this changelog and
  publishes `server.json` to the official MCP Registry. Both registries use
  the workflow's GitHub identity; no tokens are stored.
- **`uvx solidworks-mcp-python`** runs the server without cloning the repo
  (new `solidworks-mcp-python` entry point alongside `solidworks-mcp`).
- The server now reports the package version to MCP clients instead of
  FastMCP's default.

Engineering-data tools, contributed by @SaiqKamran (#117) and signed off live
against SolidWorks 2026:

- **`list_model_dimensions`** (#131): every dimension's editable full name
  (`D1@Sketch1`), value and system value, optionally for one feature.
- **`measure_entities`** (#132): area, perimeter, length, radius, distance
  and angle of one or two faces, edges or vertices.
- **`get_material`** (#133) and **`set_material`** (#134): read and assign a
  part's library material; the assignment is read back, and an unknown name
  is `not_found`.
- **`list_available_materials`** (#135): search the configured and built-in
  `.sldmat` libraries.
- **`get_custom_properties`** (#136) and **`set_custom_property`** (#137):
  read and write title-block/BOM properties, with resolved `$PRP:` values.
- **`export_flat_pattern`** (#138): a sheet-metal part's flat pattern to DXF
  or DWG.

Drawing-dimension tools, also contributed by @SaiqKamran (#117) and signed
off live against SolidWorks 2026:

- **`insert_model_dimensions`** (#144): the model's dimensions on the active
  drawing's views, each shown once; pictorial views are skipped unless named.
- **`arrange_dimensions`** (#145): moves dimensions outside the views in rows
  and checks the real geometry for overlaps; any that remain are listed in
  the error.

Drawing-package tools, the last part of @SaiqKamran's #117:

- **`insert_bom_table`** (#148): a bill of materials for an assembly drawing
  view (top-level, parts-only or indented), snapped to the sheet's BOM anchor
  with the library `bom-standard` template by default.
- **`set_sheet_scale`** (#149): sets the active sheet's scale and reads it back
  from the sheet.
- **`generate_drawing_package`** (#150): a complete A3 drawing of a part or
  assembly in one call: ISO sheet format, third-angle views plus an isometric
  at the largest standard scale that fits, model dimensions shown once and laid
  out with `arrange_dimensions`, a filled title block, view captions and a
  NOTES block, checked for overlaps on the read-back geometry, saved as
  `<drawing number>.SLDDRW` plus a PDF.

### Changed

- **The README installs with `uvx`.** Install uv, then run
  `uvx solidworks-mcp-python setup`. Every client config in the README runs
  `uvx solidworks-mcp-python`, with no local paths. Installing from a clone
  with `install.ps1` is on the docs Installation page. Use
  `solidworks-mcp-python`, not `solidworks-mcp`: `uvx solidworks-mcp`
  installs a different project.
- **The SolidWorks badge says "tested on 2026".** Other versions may work
  but haven't been tested, and the README now says so.

### Fixed

- **`solidworks-mcp setup` run through `uvx`** writes an entry that runs
  `uvx solidworks-mcp-python`, by uvx's full path, instead of a launcher in
  uv's cache folder, which stops working when uv cleans its cache. The
  start-up check still runs the launcher that is running setup.
- **`--help`** lists one line per option, instead of a garbled docstring.
- **Docs deploys are no longer skipped.** Pull-request docs builds have their
  own concurrency group, so they can't cancel a queued `main` deploy (#194).
- **`create_cut_extrude`**: a blind cut from a sketch inside the body (for
  example a circle on the Front Plane of a mid-plane block) returned no
  feature on SolidWorks 2025 and 2026. One-way cuts are now single-ended; when
  the requested direction finds no material (a sketch on a face, or on a plane
  at the edge of the body) the cut is retried the other way and the reply says
  so with `direction_flipped`. A cut that builds nothing either way fails with
  the new `feature_not_built` error type, which names what was tried (#193,
  COM pitfall #35).

Found in the live sign-off of the drawing-package tools on SolidWorks 2026:

- **`generate_drawing_package`** builds the sheet in separate COM steps
  (sheet, views, layout, dimensions, notes, check, title block), each followed
  by the settle pause; one long burst of drawing calls is the pattern that
  crashed SolidWorks 2026 (COM pitfall #26).
- **`generate_drawing_package`**: the DWG NO. and TITLE are shrunk to fit
  their title-block boxes, so a long drawing number no longer runs into the
  size box. A field that still does not fit is reported as an overlap. The new
  `title_block_text_height_mm` option sets a smaller text height.
- **`insert_bom_table`**: the table grows up from its bottom-left corner, so
  on a sheet with no format it no longer hangs below the sheet. The result
  includes the table's box, and a table that runs off the sheet is an error.

## [1.4.0] - 2026-10-22

Minor release. New tools and a uniform error contract; every change is
additive for MCP clients. Every new tool and fix was signed off live against
SolidWorks 2026.

### Added

- **`select_feature`** (#106): select a feature, sketch or plane by name
  (bare or `Name@Part`, optional append).
- **`select_face_edges`** (#119): find a face by side, point or reference
  plane and select its edges, optionally only circular or linear ones.
  Chains into `add_chamfer(edge_names=[])`.
- **`rebuild_model`** (#106): `ForceRebuild3` plus the feature errors
  SolidWorks reports, each with severity, error code, parent features and a
  hint.
- **`list_drawing_views`** (#106): the active drawing's view names.
- **Error contract** (#123): every tool runs inside one error boundary, and
  every error payload carries `error_type` and an actionable `hint` alongside
  `status`, `message` and `execution_time`. The categories are listed in the
  tool catalog.
- **Live demo runner** (#127): `tests/scripts/live_demo.ps1` runs one live
  test and prints its `[evidence]` lines.

### Fixed

- `exit_sketch` closes a sketch left open in SolidWorks even when the server
  lost track of it (#120).
- COM calls from the wrong thread are refused with a clear
  `com_wrong_thread` error instead of a cryptic `AttributeError` (#121).
- `create_drawing` falls back to a blank A-size drawing when no template is
  configured (#122).
- A short settle pause after every COM operation; back-to-back calls crashed
  SolidWorks 2026 in its idle-time refresh.

### Changed

- `save_assembly(include_references=True)` copies the assembly and its
  dependencies directly. Its tool-layer Pack-and-Go never worked on
  SolidWorks 2026 and was removed, along with the `native_pack_and_go_error`
  response field (#125).
- Depends on `pydantic-ai-slim[openai,anthropic,mcp]` instead of the full
  `pydantic-ai`; the server only uses those providers (#126).
- Docs build with `strict: true`; `mkdocs` is pinned below 2 (#46).
- Honest 100% coverage with no `# pragma: no cover`, and a test tree that
  mirrors `src/` (#124).

### Security

- `certifi` 2026.10.19 (drops compromised emSign roots), `pillow` 13.0.0,
  `virtualenv` 21.14.13; `aiohttp` is no longer a dependency (#126).

Tool count 134 → 138.

## [1.3.0] - 2026-10-13

Minor release.

### Added

- **`add_chamfer` tool** (#110): equal-distance chamfers on named or
  currently selected edges, wired through every adapter layer.
- **`get_selected_entities` tool** (#112): read which faces, edges and
  vertices are highlighted in the live SolidWorks UI, with their geometry.

### Fixed

- `create_cut_extrude` works again: the real `FeatureCut3` signature, and an
  explicit or tree-verified sketch instead of a guessed one (#109).
- The circuit breaker is per operation, so one failing tool no longer blocks
  the others (#109).
- `auto_center_marks` counts centre marks with the correct
  `swAnnotationType_e` value on R2026x (#107).
- `export_image` captures its own document's window, not whichever one is in
  front (#112).

### Security

- Pinned transitive `httpx2`/`httpcore2` and bumped `uv.lock` past the
  October 2026 Trivy CVEs; Dependabot added (#108, #111).

Tool count 132 → 134.

## [1.2.0] - 2026-09-06

Minor release — new tools, all additive and backward compatible. All three
verified live against SolidWorks 2026.

### Added

- **`create_reference_point` tool** (#58) — reference points on the active
  part: `along_curve` (a point on the edge under a coordinate, at a distance
  or percentage of its length) or `face_center`. Completes the reference-
  geometry set alongside `create_reference_plane` / `create_axis`.
- **`save_body_as_part` tool** (#62) — extract one named solid body from a
  multibody part to a standalone `.sldprt` via `CreateSaveBodyFeature`; the
  response lists every solid body found so an unknown name reports the real
  options.
- **`auto_center_marks` tool** (#63) — run SolidWorks' automatic centre-mark
  insertion (holes / fillets / slots) on a named drawing view, reporting the
  centre-mark count before and after.
- **Tutorial: "Smart Dimensions, Reference Points, Save Bodies & Centre
  Marks"** — a prompt-driven walkthrough of the three new tools plus
  `add_sketch_dimension`, captured from a live SolidWorks 2026 MCP session
  (real `export_image` screenshots), with the exact prompt text and the
  tool-call sequence each prompt produces.

Tool count 129 → 132. Also corrects a long-stale `drawing.py` tool count
(reported 8, 12 tools were actually registered → now the true 13).

## [1.1.0] - 2026-09-06

Minor release — new tools, all additive and backward compatible.

### Added

- **`rename_feature` tool** (#59) — rename a feature on the tree via the
  settable `IFeature.Name` property, with read-back verification and a
  name-collision guard. Wired through every adapter layer with mock + tool
  tests and `tests/test_live_sw_wave2.py`; verified live against SW 2026.
- **`set_units` tool** (#60) — set the document linear unit system
  (`mm`/`cm`/`m`/`in`/`ft`, plus aliases). Sets `swUnitSystem` and reads it
  back from the document to confirm adoption; the swconst integers were
  transcribed from a live `swconst.tlb` (the published API help omits them).
  `create_part`'s previously-ignored `units` parameter now routes through
  the same helper.
- **`list_open_documents` / `activate_document` tools** (#61) —
  `list_open_documents` is a read-only `ISldWorks.GetDocuments` enumeration
  (`title`, `path`, `type`, `is_active`); `activate_document` resolves a
  target by title / path / file name, calls `ActivateDoc3`, and verifies
  against `ActiveDoc`.
- **Granular API-lookup tools** (#64) — `lookup_api_method`,
  `lookup_api_interface`, `find_related_api_members` in the docs-discovery
  layer (`get_api_enum` split to a follow-up).
- **SoC `script_line` capture** (#28) — every `ToolCallRecord` now stores the
  rendered SolidWorks-as-Code line at write time; a startup `ALTER TABLE`
  check backfills the column on existing local databases.
- **Config toggles** — `SOLIDWORKS_MCP_SOC_LOGGING_ENABLED` (off by default)
  and `SOLIDWORKS_MCP_DOCS_INDEX_AUTO_REFRESH` (on, 21-day staleness).

### Fixed

- Tools that read `adapter.currentModel` now resync from `ISldWorks.ActiveDoc`
  first (shared `_sync_current_model_from_active`, factored out of the #91
  fix), so `set_units` / `rename_feature` / `get_model_info` work for
  documents opened in the SolidWorks UI rather than through a tool.

## [3.1.0] - 2026-03-11

### Fixed
- **Critical: SelectByID2 Type Mismatch** (Issue #8) - Replace `null` with `undefined` for COM optional parameters across all `SelectByID2` and `SaveAs` calls. COM interprets `null` as VT_NULL which causes DispInvoke type mismatch errors.
- **Sketch Selection Strategy** - Prioritize feature tree traversal (`FeatureByPositionReverse` + `GetTypeName2`) over `SelectByID2` for sketch selection. This approach is more reliable and avoids COM selection issues entirely.
- **Mass Properties Null Safety** - Add null coalescing guards in analysis tools to prevent `TypeError` when calling `.toFixed()` on sketch-only documents that return null for numeric properties.

### Removed
- Dead refactored modules (`index.refactored.ts`, `modeling-refactored.ts`, `api-refactored.ts`, `tsconfig.refactored.json`) that were never integrated
- Incomplete clean architecture directories (`src/application/`, `src/commands/`, `src/infrastructure/`) that added complexity without being wired into the server
- Duplicate `.eslintrc.json` (project uses `eslint.config.js` flat config)
- Unused package.json scripts (`build:refactored`, `dev:refactored`, `start:refactored`, `migrate`)

### Added
- `CLAUDE.md` project guide for AI contributors

### Changed
- Moved 7 analysis/architecture docs from repo root to `docs/` directory
- Updated package.json description and keywords to reflect actual architecture

## [3.0.9] - 2025-09-10

### Fixed
- **Critical: Winax Module Loading** - Reverted to simple ES module import pattern that matches working version
- **COM Object Access** - Fixed GetTitle/GetType/GetPathName property access on Document objects
- **Part Creation** - Use NewPart() method instead of NewDocument() with template

### Changed  
- **Installation Method** - Documented that local installation is required due to winax native module compilation
- **README Documentation** - Added clear warnings and explanations about winax installation requirements

### Technical
- Removed complex eval-based winax loading in favor of direct import
- Cleaned up test files and debugging artifacts
- Updated documentation to reflect installation limitations

### Known Issues
- Global npm installation does not work due to winax native module requirements
- Each Windows system must compile winax locally during npm install

## [3.0.8] - 2025-09-10

### Fixed
- **COM Object Method Access** - GetTitle/GetType are properties on Document objects, not Application
- **Part Creation** - Added fallback to NewDocument when NewPart fails

## [3.0.1 to 3.0.7] - 2025-09-10

### Fixed
- Multiple attempts to fix winax module loading and COM object creation
- Winston logger file-only output to prevent MCP protocol corruption
- Zod schema to JSON schema conversion for Claude Desktop tool visibility

## [2.2.0] - 2025-08-19

### Fixed
- **Critical: Handlebars Helper Registration** - Added all necessary Handlebars helpers (eq, ne, lt, gt, lte, gte, and, or, not) to fix VBA generation tools
- **Template Name Mismatch** - Fixed batch_export template mapping and created proper batch_export.vba template
- **Rebuild Model API** - Updated to use correct SolidWorks API methods (ForceRebuild3, EditRebuild, Rebuild) with fallback strategies
- **Close Model Error Handling** - Added safe error handling for title retrieval preventing COM object access errors
- **Export File Robustness** - Enhanced export functionality with format-specific handling and retry logic
- **Mass Properties Extraction** - Improved getMassProperties with comprehensive error handling

### Added
- batch_export.vba template for batch export operations
- Debug scripts (debug-server.mjs, debug-wrapper.mjs, test-fixes.mjs) for troubleshooting
- SWChecklist.md comprehensive testing checklist
- zod-to-json-schema dependency for schema validation
- ensureCurrentModel helper method in api.ts

### Improved
- Enhanced error handling across all API methods with multiple fallback strategies
- Better COM object access patterns for Windows SolidWorks compatibility
- Template compilation with proper error recovery
- API compatibility for different SolidWorks versions

## [2.1.0] - 2025-01-11

### Added
- **Massive VBA Generation Expansion** - Added 5 new comprehensive VBA generation modules
- **Part Modeling VBA Tools** - Reference geometry, advanced features (sweep, loft, boundary), patterns, sheet metal, surface modeling
- **Assembly Automation VBA** - Complete mate types, component management, interference analysis, configuration management
- **Drawing Automation VBA** - View creation, dimensioning, annotations, tables, sheet format management
- **File Management & PDM VBA** - Batch operations, custom properties, PDM vault operations, design tables
- **Advanced Features VBA** - Configurations, equations, simulation setup, API automation, error handling

### Improved
- Fixed TypeScript compilation errors for better CI/CD stability
- Added proper type definitions for dotenv
- Corrected template string interpolation in VBA code generation
- Enhanced error handling in VBA generation

### Technical
- Added 3,300+ lines of sophisticated VBA generation code
- Modular architecture with domain-specific modules
- Full TypeScript support with Zod validation
- Comprehensive error handling and logging capabilities

## [2.0.1] - 2025-01-11

### Fixed
- Repository URLs corrected to GitHub repo
- Package-lock.json added for CI/CD
- ESLint errors resolved

## [2.0.0] - 2025-01-11

### Added
- Complete architecture rewrite with enterprise features
- Macro recording and playback system
- SQL integration for design tables
- PDM vault management
- Knowledge base with ChromaDB integration
- State management system
- Cache management
- Advanced resource registry

## [1.0.0] - 2025-01-08

### Added
- Initial release of SolidWorks MCP Server
- Full SolidWorks API integration via COM
- VBA script generation from templates
- Support for modeling operations (create, modify, dimension control)
- Drawing automation tools
- Multi-format export capabilities (STEP, IGES, STL, PDF, DXF, DWG)
- Analysis tools (mass properties, interference, geometry checks)
- Batch processing capabilities
- Automatic Claude Desktop configuration
- Comprehensive TypeScript implementation
- Windows-native COM integration via winax

### Features
- 25+ MCP tools for SolidWorks automation
- Handlebars-based VBA template system
- Support for SolidWorks 2021-2025
- One-command npm installation
- Auto-configuration of Claude Desktop
- Type-safe TypeScript architecture

### Documentation
- Comprehensive README with examples
- Installation guide
- Contributing guidelines
- VBA template examples