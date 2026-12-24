# tools/file-writes Specification

## Purpose
TBD - created by archiving change written-this-run. Update Purpose after archive.
## Requirements
### Requirement: An export or save says whether it wrote the file
Every `export_*` and `save_*` tool reply SHALL carry `written_this_run` and `size_bytes`.
- **When the path is known before the call:** `written_this_run` SHALL be true only when the file exists afterwards, and it either didn't exist before or its modification time, size or SHA-256 changed.
- **When the path isn't known before the call:** it SHALL be true only when the file exists and its modification time is no earlier than the start of the call.
- **When it is false:** the reply SHALL still succeed. It SHALL carry a `warning` that names the file and says it wasn't written during this call.

#### Scenario: A new export
- **WHEN** `export_step` writes to a path where no file was
- **THEN** `written_this_run` is true, and `size_bytes` is the file's size

#### Scenario: An export over an old file
- **WHEN** `export_step` overwrites a STEP file from an earlier run
- **THEN** `written_this_run` is true

#### Scenario: A stale file
- **WHEN** a save or export reports success, but the file at its path is byte for byte and time for time the one from before
- **THEN** `written_this_run` is false, and the `warning` names the file

#### Scenario: A save in place
- **WHEN** `save_file` saves the active document over its own path
- **THEN** its path is read from `list_open_documents` before the save, and `written_this_run` compares the file before and after

