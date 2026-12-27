# Work queue

The order the open issues are taken in. Each item becomes an OpenSpec
change under `openspec/changes/` ("spec, then execute"): its plan is
reviewed, then implemented, signed off live where it touches SolidWorks,
and archived after its PR merges. Update this file when an item is done
or the order changes.

Last updated 2026-12-26.

| # | Item | Issue | OpenSpec change | State |
| --- | --- | --- | --- | --- |
| 0 | Hotfix: the monitor-stand GIF looked empty in the README and Demos grids (its first 8 frames were SolidWorks' blank start screen, and GitHub shows only the first frame to readers with reduced motion) | none | none (asset fix) | Fixed 2026-11-06 on `fix/monitor-stand-gif-poster`: the GIF opens on the finished stand for 2 s, then plays the build. Done (#215) |
| 1 | Tool descriptions agents can act on: one description standard, MCP hints and family tags, and a check that keeps them | #82 (docstring half) | `tool-descriptions-for-agents` (archived) | Done 2026-11-05 (#202, #203, #204). Left: after the next release, ask Glama for a rescan and record the score in the internal assessment |
| 2 | Guidance through MCP and an installable skill: the server's `instructions`, the skill served as `skill://` resources with FastMCP 3.4.9's `SkillProvider`, and the same skill installable into an agent | #175 | `agent-skill-and-instructions` (archived) | Done 2026-11-06 (#205, #211; #147 closed as superseded) |
| 3 | The circuit breaker locks a tool out after a success and never reopens; a reset tool | #208 | `circuit-breaker-recovery` (archived) | Done 2026-11-06 (#213) |
| 4 | Support levels for every tool, and COM coverage progress bars at the top of the README with an interactive docs page | #79 (coverage half) | `tool-support-levels-and-progress` (archived) | Done 2026-11-06 (#214). #79's licence-tier half is item 13 |
| 5 | Tool gaps found building the U-joint: face mates, fixed parts and flexible sub-assemblies, angled planes, angled chamfers, `both_directions`, a stale interference result, thin extrudes | #209 | `ujoint-tool-gaps` (archived) | Done 2026-11-07 (#216), signed off live |
| 6 | `--selftest` command and a compatibility-report issue template | #179 | `selftest-and-compatibility-report` (archived) | Done 2026-11-09 (#217), signed off live |
| 7 | Beta tools to stable: fix each beta tool's known fault (the small faults listed below), prove it live, and move it up a level | not filed yet | `beta-tool-faults` (archived) | Done 2026-11-09 (#219, 2.0.0): 23 tools promoted, signed off live |
| 8 | Experimental tools to stable: a live test for each of the 10, then promote it or record its fault | not filed yet | `experimental-tools-to-stable` (archived) | Done 2026-11-12 (2.0.0, tagged `v2.0.0`): all 10 promoted, signed off live. Pack and Go now copies the files `GetDependencies2` lists (SolidWorks 2026's own Pack and Go copied only the assembly); `comtypes` dropped |
| 9 | Monitor stand demo follow-ups: feature order, `verify_model`'s planes, dimension listing, STL export, `create_sketch` on a face, the demo's camera | #206 | `monitor-stand-follow-ups` (archived) | Done 2026-11-14: all five live tests pass, GIF re-recorded; PR open |
| 10 | An honest tool list: remove the 33 planned tools no item will build (the design table among them, after its live check), deprecate the stable duplicates for one release, settle a verb list. Replaces the old items "the 40 planned tools" and "duplicate tools" | #174 | `honest-tool-list` (archived) | Done 2026-11-14 (#229): 33 removed (the design table after its live check failed), 8 deprecated until 3.0.0, the verb list. Items 11-14 can start |
| 19 | Our own `llms.txt`, and every link checked. A script builds `llms.txt` from the mkdocs nav: each entry's title and summary are copied word for word from the page they link to, and nothing is written by hand. A check follows EVERY link in `llms.txt`, the README and the docs (internal pages, anchors and external URLs), and fails on a dead link, a redirect off this repo, or an `llms.txt` line that doesn't match its page. Security review of the result: only this repo's own pages, no third-party links, no hidden text or instructions. PR #225's file is not used as a starting point; the user is closing that PR | #225 (closed, not merged) | `own-llms-txt` | Done 2026-11-16 (#232) |
| 11 | Part features the peers lead with: Hole Wizard holes, cosmetic threads, a linear feature pattern, shell, draft, rib, and sketch convert-entities | #105 | `part-feature-depth` (archived) | Done 2026-11-16: 7 tools, all stable after the live bundle passed; `create_hole` takes `positions`; the holes demo is in the docs. PR with item 13's first part |
| 22 | The Hole Wizard library: a read-only `list_hole_sizes` tool (standards, hole types, sizes and dimensions, read from the installed Toolbox library), and `create_hole` refusing sizes that don't exist, with `M6` on a simple hole meaning a screw clearance hole. Adding sizes or standards from a config file is a later change | none | `hole-wizard-library` (archived) | Done 2026-11-16: `list_hole_sizes` and the size check, checked live. Adding sizes from a config is a later change |
| 12 | The drawing pack, where no peer goes: section and detail views, the title block and sheet format, drawing dimensions, and one drawing check | #102, #158 | `drawing-pack` (archived) | Done 2026-11-16 (#235): the 7 tools stable after the live demo (a section through the hole, a 3:1 detail of the bore, revision B on A2, the 60 mm and Ø6 dimensions, auto-dimension, the check). The BOM on the A3 format (#158) is still open |
| 13 | Configurations: create, activate and delete one, and suppress a feature or set a dimension in one configuration only | none | `configuration-tools` (archived) | Done 2026-11-16: create, activate, delete (#233); changes in chosen configurations, all checked live |
| 20 | Elastic material properties: `get_material` (or a sibling) also reads the assigned material's elastic modulus, Poisson's ratio, yield and tensile strength, with units, so an agent can size a part without leaving the server. Found by item 10's ledger: `get_material_properties` was removed and only name and density are read today | none | `material-elastic-properties` (archived) | Done 2026-11-16: `get_material` returns the modulus, strengths and thermal properties in SI units from the material's library entry, and reads any library material by name; checked live |
| 21 | Save the active document as a template (.prtdot, .asmdot, .drwdot), so a part set up once (units, material, properties) can start the next one through `create_part`'s `template`. Found by item 10's ledger: `create_template` and `save_to_template_library` were removed and nothing saves a template today | none | `save-as-template` (archived) | Done 2026-11-16: `save_as_template`, checked live. SolidWorks has the template open in place of the document afterwards (the copy option doesn't change it); the reply says so |
| 14 | Optional toolsets and a discovery mode, to cut the tool list's size | #176 | `tool-discovery-mode` (archived) | Done 2026-11-16: `SOLIDWORKS_MCP_TOOLSETS` and `SOLIDWORKS_MCP_TOOL_MODE=search` (4 tools, about 900 tokens a turn instead of about 55,000), checked live; the size table is in the installation guide |
| 15 | Sheet metal: base flange, edge flange, sketched bend, flat pattern | #57 | `sheet-metal` (archived) | Done 2026-11-16: `create_base_flange`, `add_edge_flange`, `create_sketched_bend`, `set_flat_pattern`, checked live (the blank 78.7124 mm against 78.712 by hand). A sketched bend's fixed side can't be chosen through the API (#239) |
| 16 | README: licence-tier tags | #79 (other half) | `tool-requirements` (archived) | Done 2026-11-16: no tool needs more than the licence that runs SolidWorks, so each tool is tagged with what it needs instead: `needs:nothing` (14), `needs:installed` (6) or `needs:running` |
| 17 | Remove the stale `validate_coverage.py`; decide whether mypy gates CI | #157 | `mypy-gates-ci` (archived) | Done 2026-11-16: mypy gates CI with zero errors (139 fixed); `validate_coverage.py` had already been deleted |
| 18 | Skills that improve the agent's results, measured on the U-joint prompt | #207 | not yet written | Tabled 2026-11-09: needs research first (what "better" means, a harness to run and score sessions). See `openspec/research/agent-skill-evaluation.md` |
| 23 | Enum values: an enum's members and their integers, read from SolidWorks' constants type library, so an agent never guesses one (`swUnitSystem_IPS` is 3, not 4). Named `get_api_enum` under the tool-naming rule | #95 | `api-enum-lookup` (archived) | Done 2026-11-16: `get_api_enum`, checked live against this machine's swconst.tlb (983 enums) |
| 24 | The tool catalog pages drift from the registered tools with no check: some tools are missing and some sample payloads are null. A check that every registered tool has a catalog entry with its inputs, and the gaps filled | #156 | `tool-catalog-check` (archived) | Done 2026-11-16: a check reads every catalog page against the registered tools; 20 missing entries written, about 30 stale tables and samples fixed; the generator removed |
| 25 | `execute_macro` hangs with no timeout on a macro that waits for the user: a time limit, and a clear error when it's hit | #97 | `macro-dialog-watchdog` (archived) | Done 2026-11-17: a dialog left waiting is answered (Cancel, or its only button) and the run fails as `macro_waited_for_user`; checked live (#244) |
| 26 | `execute_macro` runs VBA source text (a `generate_vba_*` result, or the agent's own), saved as a `.swb` and run with the dialog watchdog. Opt-in (`SOLIDWORKS_MCP_ALLOW_VBA_SOURCE`), the user's choice 2026-11-17 | #96 | `macro-from-vba-source` (archived) | Done 2026-11-17 (#246), checked live |
| 27 | `save_body_as_part` leaves an extra unsaved assembly open (the Save Bodies feature's create-assembly option) | #101 | `save-body-no-stray-assembly` (archived) | Done 2026-11-17 (#247), checked live: the stray `Assem<N>` is closed |
| 28 | Restricted VBA source: `SOLIDWORKS_MCP_ALLOW_VBA_SOURCE` = off / restricted / full; `restricted` checks the source against the SolidWorks type library and a blocklist before it runs, with every default and option disclosed in the docs (the user's choice 2026-11-17) | none | `vba-source-restricted` (archived) | Done 2026-11-17 (#248), checked live: restricted source runs, a `Shell` line is refused, `off` refuses |
| 29 | Equations and global variables: `list_equations`, `set_equation` (add or change, in all configurations by default) and `delete_equation`, so one value drives several dimensions. The base for macro-driven parametric features | none | `equations-and-global-variables` (archived) | Done 2026-11-18 (#250): all three live tests passed; the wrench demo recorded. The two small demos signed off and archived 2026-12-01 |
| 30 | Build a part from an engineering drawing (image or PDF): research first, then an OpenSpec change for a first version | #249 | not yet written | Research to do (the user's request 2026-11-17) |
| 31 | `generate_drawing_package` fits every title-block field the sheet format fills from a property, not just DWG NO. and TITLE | #158 (part) | `title-block-fit-every-field` (archived) | Done 2026-11-19 (#251), checked live; the user's rerun passed and archived 2026-12-01 |
| 32 | Sketch essentials: sketch fillet and chamfer, slots, trim and extend, tangent and 3-point arcs, centre rectangle, construction geometry on and off (ISketchManager; the user's choice 2026-11-19, first of the COM-coverage packages) | none | `sketch-essentials` (archived) | Done 2026-11-19 (#253): six tools, live demo passed |
| 33 | Assembly depth and a ballooned drawing: exploded view, component patterns, mirror and replace components, hide/show/transparency, `AutoBalloon` on the drawing | #23 (part) | `assembly-depth` | Done (#260, archived 2026-11-22) |
| 34 | Helix and swept cuts: helix/spiral, a swept cut (`create_sweep` only adds material), thicken; springs and modelled threads | none | `helix-and-swept-cuts` | Built 2026-11-25: `create_helix`, `create_cut_sweep`, named and circular sweep profiles, both sweeps measured. Live demos passed 2026-11-26; beta for now (the user's choice) |
| 35 | Multi-body tools: combine (add, subtract, common), split, move/copy, delete/keep a body, scale | none | `multi-body-tools` | Done 2026-11-27: six tools, beta; the user ran the three demos (boolean logic on a cube and a sphere, split and keep, copies and scale) |
| 36 | Appearance and colour: set a part's, body's or face's colour and read it back | none | `appearance-and-reference-tools` (archived) | Done 2026-11-30 (#284) with item 39: `set_appearance`, `get_appearance`; demo signed off; archived 2026-12-01 |
| 37 | Drawing sheets and callouts: new and active sheet, auxiliary, break and broken-out views, hole callouts, ordinate dimensions, surface finish, revision table | #158 (part) | `drawing-sheets` (sheets only, archived) | Sheets done 2026-12-01 (#286): `list_sheets`, `add_sheet`, `activate_sheet`; demo signed off; a first view keeps the sheet's scale (#287, `drawing-view-keeps-sheet-scale`, archived). Callouts, auxiliary, break and broken-out views, ordinate dimensions, surface finish and the revision table are left |
| 38 | Weldments: structural members, trim/extend, end caps, gussets, cut list | none | not yet written | Planned (needs live probes: the profile library location varies) |
| 39 | Reference and analysis extras: coordinate system, bounding box, centre-of-mass point, section properties; wrap (text on a curved face) | none | `appearance-and-reference-tools` (archived) | Done 2026-11-30 (#284) except wrap: `create_coordinate_system` (model axes only; SolidWorks ignores the flips with no axis selected), `create_center_of_mass_point`, `create_bounding_box`, `get_section_properties`; demo signed off. Wrap and turned axes are left |
| 40 | Structure review (the user's request 2026-11-19), not a rewrite: the adapter wrappers (`base`, `circuit_breaker`, `connection_pool`, each about 2,500 lines of near-identical per-tool methods) repeat every adapter method, and the largest modules (`mock_adapter` 4,900, `io` 4,000, `features` 3,800, `modeling` 3,200, `sketch` 2,900 lines) should split by topic, as `adapters/solidworks/` already does. Measure the repetition, propose a SOLID structure (one generic forwarding path; one module per topic), and move to it in steps that keep every test passing. Widened 2026-11-25 (the user's request): also audit every function for full type hints, Google-style docstrings with every section (Args, Returns, Raises, and an Example where the use isn't obvious), and inline comments that explain the logic, so each function's job is obvious; and the code sprawl: files and helpers that have grown in miscellaneous places, and a layout that scales to more tools and features (where a new tool's adapter method, wrapper, mock, schema and tests go). Its own PR, separate from feature work | none | not yet written | Planned (last) |
| 41 | Test in other SolidWorks languages: find how to switch SolidWorks' language on this machine (System Options > General > "Use English language", language packs from the Installation Manager, the registry), what that changes (UI, default template names, feature and sketch point names such as `Point1`, standard view names, `GetModelViewNames` order) and run the default-entity and selftest live tests in German and French. Prompted by #262: 2.2.0's language handling was only tested on English SolidWorks with renamed planes | #262 (follow-up) | not yet written | Planned |
| 42 | U-joint replay differences: decide, call by call, whether each of the nine calls that end differently on today's server is variance in a long agent run or something to fix on our end (a clearer error, a better description, or accepting `axis_entity: "centerline"` when the sketch has one centreline); rerun the prompt on today's server and compare | #278 | not yet written | Planned |
| 43 | Modelled threads (the user's request 2026-11-26): external (male) and internal (female) threads through SolidWorks' Thread feature (`IThreadFeatureData`, the installed die and tap profiles), at standard sizes with coarse and fine pitches read from the installed Hole Wizard tables (`<P>_DATA_HW_TappedHole`), the thread depth reported from the ISO 68-1 profile, and a thread runout (DIN 76 / ISO 4755). Research notes: `openspec/research/modelled-threads.md` | none | `modelled-threads` (archived) | Done 2026-11-30 (#285): `list_thread_sizes`, `create_thread` (die and tap profiles, coarse or fine, ISO 68-1 depth, a bolt-like start, `lead_in`, and a `fade` or DIN 76-1 `undercut_a` runout); demos signed off; archived 2026-12-01. M1/M1.4 is an open question |
| 44 | `create_hole` picks its face along the view direction, so the same point can fail or land on another face. Pick the face from the point itself (the face whose surface holds it, or a ray along the face's normal from item 45), independent of the view, and say which face was used. Also give it a `face_id` with a position, which item 45 left out | #290 | `face-picks-from-the-point` (archived) | Built 2026-12-03 (`set_appearance` and `get_section_properties` had the same fault); Done 2026-12-05 (#303), live demos passed; archived |
| 45 | Topology and selection queries (COM coverage): `list_faces` and `list_edges` (per body: type, area or length, normal or direction, centroid, bounding box, a stable id), a ray test (`IModelDocExtension.RayIntersections`, `SelectByRay`), and selecting by the id a list returned, so an agent picks geometry from data instead of guessing coordinates. `ISelectionMgr` is 4 of 61 members today | #294 | `topology-queries` (archived) | Done 2026-12-03 (#295) |
| 46 | Sketch inspection and full definition (COM coverage): list a sketch's entities and points (`ISketch` is 7 of 102 today) and its relations (`ISketchRelationManager`), `FullyDefineSketch`, split an entity (`SplitOpenSegment`, `SplitClosedSegment`), and the curves `add_*` lacks: elliptical arc, conic, parabola, equation-driven curve (`CreateEquationSpline2`) | #296 | `sketch-inspection` (archived) | Built 2026-12-03; Done 2026-12-05 (#303), live demos passed; archived. Splitting an entity and conics left for later |
| 47 | More part features (COM coverage): revolved cut, lofted cut, boundary boss and cut, dome, delete face (`InsertDeleteFace`), intersect (`PreIntersect2` / `PostIntersect`), and wrap (item 39's rest). Each measured like the sweeps: volume and body count before and after | #297 | `solid-edits` (archived) | Built 2026-12-03 (revolved and lofted cuts, dome, delete face); Done 2026-12-05 (#303), live demos passed; archived. Boundary, intersect and wrap left for later |
| 48 | Surfaces (COM coverage): extruded, revolved, swept, lofted and planar surfaces, offset, knit, fill, trim (`PreTrimSurface` / `PostTrimSurface`), and thicken into a solid (`FeatureBossThicken`, `FeatureCutThicken`). Measured by surface area and body count; a knit that closes the body makes a solid | none | not yet written | Planned |
| 49 | Feature patterns and tree editing (COM coverage): curve-driven, sketch-driven, table-driven, fill and chain patterns; the rollback bar (`EditRollback`), reorder a feature (`ReorderFeature2`), folders (`InsertFeatureTreeFolder2`, `MoveToFolder`) and freeze (`EditFreeze2`). Tree edits checked with `list_features` and a clean rebuild | #299 | `tree-edits` (archived) | Built 2026-12-03 (moving features, the rollback bar, folders); Done 2026-12-05 (#303), live demos passed; archived. Patterns and the freeze bar left for later |
| 50 | Sheet metal depth (COM coverage, after item 15): miter flange, hem, jog, closed corner, corner relief (`AddCornerReliefCorner`), normal cut (`AddSMNormalCut`), convert a solid to sheet metal, and forming tools (`CreateFormTool2`, then place one). Each checked against the flat pattern's size | #57 (follow-up) | not yet written | Planned |
| 51 | Assembly mates and motion (COM coverage, after item 33): list, edit, suppress and delete mates; advanced mates (width, symmetric, path, limit distance and angle) and mechanical mates (gear, rack and pinion, cam, hinge, slot) through `CreateMateData` / `CreateMate`; move or rotate an unmated component; form a sub-assembly from components (`MakeAssemblyFromSelectedComponents`), dissolve one, make a component independent | #23 (part) | not yet written | Planned |
| 52 | Model display and views (COM coverage): view orientation and zoom, save a named view, display mode (shaded, wireframe, hidden lines), display states (list, add, activate), and a section view of the model. Makes `export_image` and the demos show what the agent means | #298 | `model-views` (archived) | Built 2026-12-03; Done 2026-12-05 (#303), live demos passed; archived |
| 53 | Import, derived parts and references (COM coverage): import STEP, IGES or Parasolid as a part (`LoadFile4`), insert a part into a part (`InsertPart3`), mirror a part (`MirrorPart2`), a DXF or DWG into a sketch (`InsertDwgOrDxfFile`), and external references: list, update and break them (`ListExternalFileReferences2`, `UpdateExternalFileReferences`, `BreakAllExternalFileReferences2`) | none | not yet written | Planned |
| 54 | Document properties (COM coverage): read and set document-level options by their `swUserPreference*` enum name (`IModelDocExtension.Get/SetUserPreference*`, names checked against the type library like `get_api_enum`), each set read back; list, load and save drafting standards. Document level only: system options change the user's whole SolidWorks and stay out | none | not yet written | Planned |
| 55 | Drawing views, part two (item 37's rest): auxiliary, break, broken-out section, crop and relative views, a flat-pattern view, the standard three views in first or third angle, and a view's display mode (hidden lines, shaded) | #158 (part) | not yet written | Planned |
| 56 | Drawing annotations and tables (item 37's rest): hole callouts, ordinate and chamfer dimensions, surface finish, centre lines, the revision table, hole and general tables, layers; and the BOM checked on the A3 format's anchor (#158) | #158 (part) | not yet written | Planned |
| 57 | Thread sizes SolidWorks's profiles don't hold (M1, M1.1, custom pitches): `add_thread_size` adds the size, sized from ISO 68-1, to the server's own `<profile> (MCP)` die and tap profiles beside SolidWorks's in its Thread Profiles folder; SolidWorks's files and options are never changed | #288 | `thread-size-profiles` (archived) | Built; live test passed 2026-12-14 on 2027 SP0, 1% from ISO 68-1 (the user's choice 2026-12-14: a new profile file there); Done (#332), released in 2.3.0; archived |
| 58 | `lookup_api_method` also returns a member's remarks (array layouts, units, obsolete members), not just the type library's signature and one-line description. Decide the source first: the API help site refuses automated clients (403), so the server must not fetch from it unless Dassault permits it; an API help file the user has installed or downloaded is the other route. Don't bundle their text in the package | none | not yet written | Planned |
| 59 | Type `=Width` into a dimension: `add_sketch_dimension` and `set_dimension` take a global variable or an expression | #301 | `equation-dimensions` (archived) | Built 2026-12-04; Done 2026-12-05 (#303), live demos passed; archived |
| 60 | Every sketch fully defined as it closes, with its sizes and variables set while drawing | #302 | `defined-sketches` (archived) | Built 2026-12-04; Done 2026-12-05 (#303), live demos passed; archived |
| 61 | A sketch held by a Fix relation isn't defined by design: `exit_sketch` and `get_sketch` report the Fix relations, and `fully_define` refuses to call a sketch defined while one holds a size or position a dimension should set | #305 | `fix-relations-not-defined` (archived) | Planned 2026-12-05; built 2026-12-07; live demo passed 2026-12-07; Done (#325), released in 2.3.0; archived |
| 62 | Act on the document you meant: an optional `expect_document` (a saved path or title) on the tools that change a model, refused when another document is active, so a write never lands in the window the user switched to mid-run | #308 | `expect-document` (archived) | Built 2026-12-07; live demo passed 2026-12-13 (SolidWorks 2027); Done (#325), released in 2.3.0; archived |
| 63 | Exports say whether they wrote the file this run: each `export_*` and `save_*` reply carries `written_this_run`, from the file's hash and size before and after, so an unchanged or stale file is never reported as new | #309 | `written-this-run` (archived) | Built 2026-12-07; live demo passed 2026-12-13 (SolidWorks 2027); Done (#325), released in 2.3.0; archived |
| 64 | Read a drawing back to review it: each view's dimensions with their values and tolerances, the notes' text, and the tables' cells (BOM, revision, hole), beside `check_drawing`'s completeness findings | #310, #158 (part) | `read-drawing` (archived) | Built 2026-12-07; live demo passed 2026-12-13 (SolidWorks 2027); Done (#325), released in 2.3.0; archived |
| 65 | Design-rule checks as a read tool: thinnest wall, hole distance from an edge, smallest inside radius and draft, reported against limits by face and edge id (item 45), with rule sets for machined, sheet metal and moulded parts | #311 | `design-rules` (archived) | Built 2026-12-07; live demo passed 2026-12-13 (SolidWorks 2027); Done (#325), released in 2.3.0; archived |
| 66 | Each tool records the SolidWorks versions it was checked live on (year and service pack), shown on the support-levels page and in the compatibility report, so a report from another version can be sorted quickly | #312 | `live-checked-versions` (archived) | Built 2026-12-07; checked live 2026-12-13 (SolidWorks 2027); Done (#325), released in 2.3.0; archived |
| 67 | Start SolidWorks only when a tool first needs it: a `connect` setting, `startup` (the default) or `on_demand` | #313 | `connect-on-demand` (archived) | Approved 2026-12-10; checked live 2026-12-13 (SolidWorks 2027); Done (#325), released in 2.3.0; archived |
| 68 | Move to FastMCP 4 and the MCP Python SDK 2 (study first: what breaks, what it takes) | #314 | `mcp-sdk-2` | Merged in #315 2026-12-12 (FastMCP 4, MCP 2.3; pydantic-ai and the UI backend removed); released in 2.3.0; live client check (task 3.1) still to run |
| 69 | Compatibility reports filed only on purpose: the selftest prints the form's link only after the user types "I'm submitting an issue with my setup", the form requires it too, and the reports so far are on the compatibility page | #326 | `deliberate-compatibility-reports` (archived) | Built 2026-12-14; Done (#332), released in 2.3.0; archived |
| 70 | #158's leftovers: an `arrange_dimensions` demo on a part whose imported dimensions really overlap, and `insert_bom_table` checked live on the A3 ISO format's BOM anchor | #158 | `drawing-leftovers` (archived) | Done 2026-12-15: both live tests passed on SolidWorks 2027 SP0; the first exposed a fault in `arrange_dimensions`, now fixed; merged (#332), released in 2.3.0; archived |
| 71 | Research and a harness spec for measuring skills: define "better", score sessions against the U-joint answer key, short prompts and mock replay first; no skills written yet | #207 | `skill-evaluation-harness` | Harness built 2026-12-18; a one-trial smoke run of the pin passed on the user's Claude Code sign-in |
| 72 | A GD&T and drawing best-practice skill, guidance only, ISO 1101 by default with ASME Y14.5 differences noted, checked with `get_drawing_contents` | #182 | not yet written | Planned (the user's choice 2026-12-14) |
| 73 | Small cuts refused as "no change": one volume rule, at rounding level, for `combine_bodies`, `mirror_feature`, the patterns, `create_hole` and the other measured features | #337 | `small-changes-count` | Done 2026-12-26: live tests passed on SolidWorks 2027 SP0; merged (#338) |
| 74 | README demos blank at random: pictures served from the docs site, large GIFs re-encoded, a test on both | none | `readme-pictures-from-the-docs-site` | Done 2026-12-26: merged (#338); every picture seen on the GitHub page |
| 75 | Move a mechanism: Basic Motion studies with gravity and motors, positions over time, three samples; springs, forces and dampers left out because Basic Motion gets them wrong | none | `basic-motion-studies` | In progress 2026-12-26 |
| 76 | Stress studies (SolidWorks Simulation) and forces in Motion Analysis, ported from Anoymoboy's SolidworksMCP-python with credit; experimental, because our licence refuses both add-ins and their numbers can't be checked here | none | `experimental-simulation-tools` | In progress 2026-12-26 |

## Removed tools (item 10, release 2.1.0)

33 tools were registered but never implemented: every call returned
`not_supported`. Item 10 removed them (#174). Each row says why, and whether
the job is done elsewhere or is a real gap that should come back as a queue
item. Re-adding a name needs a working implementation and a live test, not a
placeholder.

Why, in short:

- **duplicate**: another working tool already does it;
- **loop**: the agent runs it by calling a working tool once per file;
- **no API**: SolidWorks' type library has no member for it, or the job
  isn't defined well enough to build;
- **replaced**: a queue item builds a better-defined tool for it.

| Tool | Why | Done today by, or comes back as |
| --- | --- | --- |
| `analyze_geometry` | no API (curvature, draft and thickness in one call) | `measure_entities`, `verify_model`; a draft check could come with item 11's `add_draft` |
| `get_material_properties` | duplicate, in part | `get_material` (name, database, density). **Gap:** elastic properties; queue item 20 |
| `automation_start_macro_recording` | no API (no recorder start member) | SolidWorks' own Tools > Macro > Record; `generate_vba_code` |
| `automation_stop_macro_recording` | no API | as above |
| `start_macro_recording` | no API | as above |
| `stop_macro_recording` | no API | as above |
| `batch_process_files` | loop | `open_model`, then the operation, per file |
| `batch_export` | loop | `export_*` per file |
| `batch_file_operations` | loop | `open_model`, `save_as` per file |
| `batch_execute_macros` | loop | `execute_macro` per macro |
| `batch_apply_template` | loop | per file (see templates) |
| `execute_workflow` | loop | the agent's own sequence of calls |
| `manage_design_table` | no API that works here: checked live 2026-11-14 on SolidWorks 2026, `InsertFamilyTableOpen` adds the table but SolidWorks can't open it in Excel (`Attach` false, counts -2) and makes no configurations | configurations, queue item 13 |
| `optimize_performance` | no API (not defined) | none needed |
| `create_template` | no API, as specified | `create_part` / `create_assembly` take `template`. **Gap:** saving a document as a template; queue item 21 |
| `extract_template` | no API, as specified | as above |
| `apply_template` | duplicate | `set_custom_property`, `set_material`, `set_units` |
| `list_template_library` | no API (a folder listing, not SolidWorks) | none needed |
| `save_to_template_library` | no API | as `create_template` |
| `add_annotation` | duplicate | `add_note`, `add_gtol`, `add_datum_tag` |
| `analyze_drawing_annotations` | replaced | item 12's `check_drawing` |
| `analyze_drawing_comprehensive` | replaced | item 12's `check_drawing` |
| `analyze_drawing_dimensions` | replaced | item 12's `check_drawing` |
| `analyze_drawing_views` | replaced | `list_drawing_views`; item 12's `check_drawing` |
| `check_drawing_compliance` | replaced | item 12's `check_drawing` |
| `generate_drawing_report` | replaced | item 12's `check_drawing` |
| `validate_drawing_completeness` | replaced | item 12's `check_drawing` |
| `convert_file_format` | duplicate | `save_as`, `export_*` |
| `manage_file_properties` | duplicate | `get_custom_properties`, `set_custom_property` |
| `analyze_macro` | no API (VBA text review, not SolidWorks) | none needed |
| `optimize_macro` | no API (as above) | none needed |
| `create_macro_library` | no API (a folder of files) | none needed |
| `tutorial_simple_hole` | never worked | the sketching and feature tools; item 11's `create_hole` (Hole Wizard) |

The two gaps marked above are queued: elastic material properties as item
20, saving a template as item 21.

Still planned (7): the drawing tools item 12 builds (`add_dimension`,
`auto_dimension_view`, `create_section_view`, `create_detail_view`,
`update_title_block`, `update_sheet_format`, `check_drawing_standards`
renamed `check_drawing`).

Deprecated (8, removed in 3.0.0): `load_part`, `load_assembly` (use
`open_model`); `save_part`, `save_assembly` (use `save_file`);
`calculate_mass_properties` (use `get_mass_properties`);
`get_file_properties` (use `get_model_info`); `add_drawing_view` (use
`create_drawing_view`); `sketch_tutorial_simple_hole` (no replacement).

How the list is kept honest: the support-level table
(`tools/support_levels.py`) gives every tool one level, and its checks fail
when a planned tool names no queue item, a deprecated tool outlives its
major version, or a stable tool has no live test. The counts are on the
[progress page](../docs/progress.md), regenerated from the code.

## Small faults (item 7)

When one is fixed, remove it from the agent skill's
`src/solidworks_mcp/skills/solidworks-mcp/references/errors-and-limits.md`
in the same change, and move its tool up a level in
`src/solidworks_mcp/tools/support_levels.py` (beta tools list the fault as
their reason), then run `python -m solidworks_mcp.progress.generate`.

- `create_drawing_view` and `add_drawing_view` place a view wherever
  `position` says, even off the sheet, and report success (seen in the beta
  live tests, 2026-11-09). They could read the sheet size (`_sheet_bounds`
  in `adapters/solidworks/documentation.py`) and refuse or warn.

## Notes

- Items 45-56 are the COM-coverage packages (2026-12-01), ordered by what they unblock: 45 gives every later item a reliable way to pick faces and edges, and 44 may use it. Core coverage is 318 of 2,838 members of the 12 core interfaces (the progress page); the largest gaps are `IModelDoc2`, `IModelDocExtension`, `IDrawingDoc` and `IFeatureManager`. Weldments stay item 38. Parked on the roadmap (#196): the Simulation API (#78, a paid add-in), motion studies, mold tools, DimXpert and 3D PMI.
- Items 11 and 12 come from the internal assessment: match the closest
  peer on part depth, and lead on drawings, which it leaves out.
- Until #174 lands, item 1's descriptions say which of two overlapping
  tools to use ("For ..., use `other_tool`."), so agents can pick
  correctly before any tool is removed.
- Item 1's family tags are what item 14's toolsets filter on.
- Parked: the intermittent SolidWorks error sound during
  `create_cut_extrude` in the chamfer live tests (#199, #201). Revisit if it
  causes failures; run `live_demo.ps1 -Trace` and read the "The hole cut"
  line.
