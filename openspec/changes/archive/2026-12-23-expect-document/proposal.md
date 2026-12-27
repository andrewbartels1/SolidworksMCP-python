## Why

If someone switches SolidWorks windows during a run, an agent's next change can land in the wrong document, and nothing tells the agent. The tools act on SolidWorks' active document or on the server's working document (the one it last opened, created or activated), and the two can differ. An agent needs a way to say which document a call is meant for, and to have the call refused instead of acting on another (#308).

## What Changes

- **A new optional input:** every tool that changes a document, or writes a file from one, takes `expect_document`, a saved path or a document title.
- **The check when it's set:**
  - Before the tool runs, the server checks that SolidWorks' active document and the server's working document both match it. A document matches by title, full path or file name, case-insensitive, as `activate_document` matches.
  - If either doesn't match, nothing changes. The call fails with `error_type: unexpected_document`, and the message names both documents and lists the open ones.
- **No change when it's left out.**
- **Tools that don't take it:**
  - tools that open, create or switch documents: `create_part`, `create_assembly`, `create_drawing`, `create_technical_drawing`, `open_model`, `load_part`, `load_assembly` and `activate_document`;
  - tools that work from a path: `generate_drawing_package` and `pack_and_go_assembly`;
  - the two tools that take no input: `create_center_of_mass_point` and `sketch_tutorial_simple_hole`.
- **Tools whose input is a free dictionary:** they accept `expect_document` as a key in it.
- **`list_open_documents`:** each entry also says `is_working`, marking the server's working document.

## Capabilities

### New Capabilities
- `tools/document-target`: the `expect_document` input, which tools take it, how it matches, and the refusal.

### Modified Capabilities
- `tools/document-session-management`: `list_open_documents` reports `is_working`.

## Impact

- **Tool layer:**
  - `tools/tool_boundary.py`: the boundary runs the check before the tool, and the registrar holds the adapter;
  - a new `tools/document_target.py`: the input mixin, the matching rule and the check;
  - `tools/error_classifier.py`: a new rule;
  - input models across the tool modules gain the mixin;
  - every `register_*_tools` passes its adapter to `with_tool_boundary`.
- **Adapter layer, which carries COM risk:** `list_open_documents` gains `is_working` in the real adapter (`adapters/solidworks/io.py`) and the mock. It only reads, on the connect thread, inside `_handle_com_operation`. The base, circuit-breaker and pool signatures don't change.
- **Docs:** skill, SERVER_INSTRUCTIONS, the catalogue page for `list_open_documents`, CHANGELOG, queue row 62.
