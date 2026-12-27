# tools/document-target Specification

## Purpose
TBD - created by archiving change expect-document. Update Purpose after archive.
## Requirements
### Requirement: A change names the document it expects
Every tool that changes a document or writes a file from one SHALL accept an optional `expect_document`: a saved path, a document title or a file name. When it is given, the server SHALL check, before the tool runs, that SolidWorks' active document and the server's working document both match it. A document matches when the value equals its title, its full path or its file name, ignoring case. When either doesn't match, the tool SHALL NOT run, nothing SHALL change, and the call SHALL fail with `error_type: unexpected_document`. Its message SHALL name the active and working documents and list the open ones. When `expect_document` is left out, the tool SHALL behave as before.

#### Scenario: The expected document is active
- **WHEN** `create_sketch` is called with `expect_document` naming the active part, and the server works on the same part
- **THEN** the sketch is created as without `expect_document`

#### Scenario: Another document is active
- **WHEN** two parts are open, the second is active, and `create_sketch` is called with `expect_document` naming the first
- **THEN** no sketch is created, `error_type` is `unexpected_document`, and the message names the second part and lists both

#### Scenario: The user switched windows
- **WHEN** the server works on one part but SolidWorks' active window was switched to another outside the server
- **THEN** a call whose `expect_document` names the server's part is refused, because the active document differs

#### Scenario: Matched by path or file name
- **WHEN** `expect_document` is the saved part's full path, or its file name in another case
- **THEN** the call runs

### Requirement: Which tools take it
`expect_document` SHALL be in the input of every tool that calls the running SolidWorks and isn't read-only, except:
- the tools that open, create or switch documents: `create_part`, `create_assembly`, `create_drawing`, `create_technical_drawing`, `open_model`, `load_part`, `load_assembly`, `activate_document`;
- the tools that work from a path: `generate_drawing_package`, `pack_and_go_assembly`;
- the tools with no input: `create_center_of_mass_point`, `sketch_tutorial_simple_hole`.

A tool whose input is a free dictionary SHALL accept `expect_document` as a key in it. A test SHALL keep this list and the registered tools the same.

#### Scenario: A new changing tool
- **WHEN** a tool that changes a document is registered without `expect_document` in its input and isn't in the exceptions
- **THEN** the test fails, naming it

