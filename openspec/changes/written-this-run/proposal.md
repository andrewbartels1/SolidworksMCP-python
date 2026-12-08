## Why

An export or a save currently counts as done if a file exists at the target path afterwards. A file left there by an earlier run passes that check, so an agent can be told an old file is new. One example: an in-place save treats a failed `Save3` as success whenever the document's file already exists (#309).

## What Changes

- **Two new reply keys:** every `export_*` and `save_*` tool reply carries:
  - `written_this_run`, true only when the file was written during this call;
  - `size_bytes`, the file's size after the call, or null when there's no file.
- **When nothing new was written:** `written_this_run` is false and the reply carries a `warning` naming the file. The call still succeeds, because SolidWorks reported success. The flag and the warning say the file is the one from before.
- **How "written" is decided:**
  - The server snapshots the target before the call: its modification time, size and SHA-256.
  - It snapshots the file again after the call. The file was written if it's new, or if any of the three values changed.
  - If the path couldn't be known before the call, the server uses the time instead. For example, `save_as_template` builds its path from a template folder. In that case the file counts as written if its modification time is no earlier than the start of the call.
- **The tools covered:**
  - `export_step`, `export_iges`, `export_stl`, `export_pdf`, `export_dwg`, `export_image` and `export_flat_pattern`;
  - `save_file`, `save_as`, `save_part`, `save_assembly`, `save_as_template` and `save_body_as_part`.

## Capabilities

### New Capabilities
- `tools/file-writes`: the `written_this_run` and `size_bytes` reply keys, how they are decided, and the warning.

### Modified Capabilities
(none)

## Impact

- **Tool layer:** a new `tools/file_writes.py` holds a `FileWatch` and a `writes_file` decorator. It's applied to the 13 tools, in `tools/export.py`, `tools/engineering_data.py` and `tools/file_management.py`.
- **No adapter or COM change.** The check reads the file system in the tool layer. An in-place save finds its path with the existing `list_open_documents` before it saves.
- **The mock writes no files,** so the mock's replies say `written_this_run: false`, which is true of it.
- **Docs:** the catalogue pages, the skill, CHANGELOG, queue row 63.
