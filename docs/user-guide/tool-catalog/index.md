# Tool Catalog — All 229 Tools

This reference documents all **229 MCP tools** registered by the SolidWorks MCP server.
Each section covers one functional category with parameter tables and copy-paste sample calls.

![Tool categories overview — 109 tools across 12 functional areas](../../assets/images/tool-categories-overview.svg)

## Quick Navigation

| Category | Count | Description |
|----------|-------|-------------|
| [Modeling Tools](modeling.md) | 44 | Parts, assemblies and drawings: extrusions, revolves, helices, sweeps and swept cuts, lofts, cuts, Hole Wizard holes, cosmetic threads, shells, drafts, ribs, sheet metal (flanges, bends, the flat pattern), fillets, chamfers, patterns, reference geometry, mates, dimensions, feature renaming and the document unit system. |
| [Equation Tools](equations.md) | 3 | Equations and global variables: one value driving several dimensions, in all configurations or chosen ones. |
| [Body Tools](bodies.md) | 6 | A part's solid bodies by name: add, subtract or intersect them, split them at a plane, move, copy, delete or scale them, each step measured. |
| [Thread Tools](threads.md) | 2 | Modelled threads at standard sizes, external or internal, with coarse or fine pitch, the ISO 68-1 depth and the ISO 3508 runout. |
| [Appearance Tools](appearance.md) | 2 | Colour the part, a feature, a body or one face, and read back the colour that shows and where it comes from. |
| [Reference and Analysis Extras](reference-extras.md) | 4 | A coordinate system at a point, the centre-of-mass point, the bounding box with the stock size, and a planar face's section properties. |
| [Cut, Dome and Face Tools](solid-edits.md) | 4 | Cuts by revolving and lofting, domed faces, and faces deleted to remove a hole or fillet from an imported part. |
| [Model View Tools](model-views.md) | 4 | How the model is shown: standard and saved views, wireframe or shaded, zoomed to a face, display states, and cut open at a plane. |
| [Motion Tools](motion.md) | 3 | A mechanism moved by gravity and motors, and where its parts go over time. |
| [Motion Analysis Tools](motion-analysis.md) | 4 | Experimental, needs SolidWorks Motion: springs, forces, torques and dampers on a mechanism. |
| [Simulation Tools](simulation.md) | 22 | Experimental, needs SolidWorks Simulation: stress, frequency, buckling, thermal and fatigue studies, on parts, assemblies and frames. |
| [Feature Tree Tools](tree-edits.md) | 3 | Features moved earlier or later, the rollback bar, and folders. |
| [Face and Edge Tools](topology.md) | 5 | The part's faces and edges by type, size, side and convexity, each with an id other tools take instead of a point; a ray through the part; selecting by id; marks that show you a pick. |
| [Assembly Tools](assembly.md) | 5 | Exploded views, component patterns and mirrors, and replacing a component with another file. |
| [Sketching Tools](sketching.md) | 27 | Sketches on a plane or a flat face: lines, circles, arcs, slots, splines, polygons, text, fillets, chamfers, trim and extend, construction geometry, relations, dimensions, offsets, mirrors and patterns. |
| [Sketch Reading and Curve Tools](sketch-extras.md) | 4 | A sketch's entities and relations read back, SolidWorks's own full definition, parabolas and curves from an equation. |
| [Drawing Tools](drawing.md) | 15 | Drawings from a model: standard, section, detail and exploded views, dimensions, notes, balloons, centre marks, the sheet format and title block, a drawing check, and a read-back of what a sheet says. |
| [Drawing Sheet Tools](drawing-sheets.md) | 3 | A drawing's sheets: list them with paper, scale and projection, add one, and choose the active one. |
| [Drawing Analysis Tools](drawing-analysis.md) | 1 | Compare two versions of a drawing file. |
| [Drawing Automation Tools](drawing-automation.md) | 7 | Model dimensions laid out without overlaps, datum tags, tolerances, BOM tables, sheet scale and complete A3 drawings. |
| [Engineering Data Tools](engineering-data.md) | 8 | Read and edit the data drawings and BOMs are built from: model dimensions by name, measurements, materials, custom properties and sheet-metal flat patterns. |
| [Analysis Tools](analysis.md) | 5 | Check a finished part or assembly against expected values; mass, volume, centre of mass, inertia and interference; check a part against design rules for making it. |
| [Export Tools](export.md) | 6 | STEP, IGES, STL, DWG, PDF and images. |
| [File Management Tools](file-management.md) | 20 | Open, save, switch and inspect documents; the feature tree, the live selection; create, activate and delete configurations; Pack and Go. |
| [Automation Tools](automation.md) | 1 | A VBA macro skeleton for a described task. |
| [VBA Generation Tools](vba-generation.md) | 10 | VBA macro text for steps the tools don't cover. |
| [Template Management Tools](template-management.md) | 1 | Compare two template files. |
| [Macro Recording Tools](macro-recording.md) | 1 | Run a SolidWorks macro file, or VBA source when the server allows it. |
| [Docs Discovery Tools](docs-discovery.md) | 6 | Look up SolidWorks API interfaces, member signatures and enum values, read from the installed SolidWorks type libraries. |
| [Server Admin Tools](server-admin.md) | 1 | Reset the circuit breaker the server uses to pause a failing operation. |
| [Batch Tools](batch.md) | 1 | Run several tool calls in one server session, keeping the active document. |

Every tool's support level is on the [progress page](../../progress.md).
Eight tools are deprecated: each one's
section opens with "Deprecated" and names its replacement.

## Standard Response Envelope

A successful call returns at least:

```json
{
  "status": "success",
  "message": "Human-readable description",
  "data": { ... },
  "execution_time": 0.123
}
```

Every tool runs inside one error boundary, so a failed call always has the
same shape, whatever went wrong:

```json
{
  "status": "error",
  "message": "What failed and why",
  "error_type": "no_active_document",
  "hint": "Open or create a document first (open_model / create_part), or activate one with activate_document, then retry.",
  "execution_time": 0.012
}
```

`data` appears on an error only when the adapter returned diagnostics worth
keeping (for example `rebuild_model` lists the failing features). `error_type`
says what kind of failure it was; `hint` is the next step to take:

| `error_type` | Meaning |
|---|---|
| `invalid_input` | The arguments failed validation; nothing was sent to SolidWorks |
| `not_supported` | The active adapter cannot do this (e.g. the mock adapter, or a missing capability) |
| `no_active_document` | The tool needs an open document and there is none |
| `no_active_sketch` | The tool needs an open sketch and there is none |
| `wrong_document_type` | The active document is the wrong kind (e.g. a part where a drawing is needed) |
| `unexpected_document` | The call named an `expect_document` that isn't the active document; nothing changed |
| `not_found` | A named feature, document, view, file, face or edge does not exist |
| `solidworks_unavailable` | SolidWorks was closed or crashed (RPC disconnect) |
| `circuit_open` | Calls are paused after repeated failures; retry after the breaker timeout |
| `com_wrong_thread` | A SolidWorks call ran off the thread that connected (a server bug; restart the server) |
| `com_member_not_found` | SolidWorks could not resolve an API member: usually a method the server forgot to flag (a server bug; report the tool), or a stale `gen_py` cache after a SolidWorks upgrade |
| `com_type_mismatch` | SolidWorks rejected an argument's COM type (a server bug; report it) |
| `feature_not_built` | SolidWorks accepted the call but the geometry gave it nothing to build (e.g. a cut whose profile misses the body in both directions); change the inputs, don't retry as is |
| `operation_failed` | SolidWorks refused or failed the operation; read `message` |
| `internal` | An unexpected server error (a bug; report the tool and arguments) |

## Naming the document a change is for

Every tool that changes a document, or writes a file from one, also takes
`expect_document`. The parameter tables below leave it out, because it's the
same on every tool:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `expect_document` | `str` | | `""` | The document this call is for: a saved path (best), title or file name |

When it is given, the server checks, before the tool runs, that SolidWorks'
active document and the server's working document both match it (by title,
full path or file name, ignoring case). If either doesn't, nothing changes,
and the call fails with `error_type: unexpected_document`, naming both
documents and listing the open ones. Make the right one active with
`activate_document` and repeat the call. A tool whose input is a free
dictionary takes it as a key in that dictionary. `list_open_documents` marks
the server's working document with `is_working`.

The tools that open, create or switch documents don't take it
(`create_part`, `create_assembly`, `create_drawing`,
`create_technical_drawing`, `open_model`, `load_part`, `load_assembly`,
`activate_document`). Neither do the tools that work from a path
(`generate_drawing_package`, `pack_and_go_assembly`) or the tools that take
no input (`create_center_of_mass_point`, `sketch_tutorial_simple_hole`).

## Request → Response Flow

```mermaid
sequenceDiagram
    participant LLM
    participant MCP as MCP Server
    participant COM as SolidWorks COM
    participant SW as SolidWorks

    LLM->>MCP: tool call + JSON payload
    MCP->>MCP: Pydantic input validation
    MCP->>COM: COM API call (pywin32)
    COM->>SW: Windows COM dispatch
    SW-->>COM: return value / results
    COM-->>MCP: Python object
    MCP-->>LLM: success response payload
```

## Calling Tools from an LLM

Pass parameters as a JSON object.  Only **required** fields (marked ✅) must be included.
All others default to sensible values.

```text
Goal: calculate mass of the open model

Tool: calculate_mass_properties
Payload: {}
```

```text
Goal: export active part to STEP

Tool: export_step
Payload:
{  "file_path": "C:\\Temp\\part.step" }
```
