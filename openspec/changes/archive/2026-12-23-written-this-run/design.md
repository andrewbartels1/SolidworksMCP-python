## Context

- **What exists today:** the adapters check `os.path.exists` after a write (`adapters/solidworks/io.py`, `pywin32_adapter.py`). That can't tell a stale file from a new one.
- **The in-place save's fallback:** when `Save3` fails, the adapter returns success if the document's path exists.
- **What can snapshot a file:** `tools/file_facts.file_fact_snapshot(path)` already reads a file's size, modification time and SHA-256 for the file-comparison tools.
- **What runs before a tool:** the tool boundary normalizes the input model before the tool runs.

## Goals / Non-Goals

**Goals:** every export and save reply says whether its file was written during the call, so an old file is never reported as new.

**Non-Goals:**
- Failing the call. SolidWorks reported success, and an unchanged in-place save can be legitimate.
- Changing the adapters.
- Covering multi-file writes. `generate_drawing_package` and `pack_and_go_assembly` already list their files; they can be a follow-up.

## Decisions

1. **A `FileWatch` value object** (`tools/file_writes.py`).
   - `FileWatch.start(path)` records the snapshot before the call, or None for no file, and the start time.
   - `watch.report(final_path)` returns `written_this_run` and `size_bytes`.
   - It is pure apart from the file-system reads, and unit-tested against real temporary files.
2. **The rule.**
   - **The path was known before:** the file must exist after, and either be new or differ in `modified_time`, `size_bytes` or `sha256`. Modification time catches a rewrite with the same bytes. The hash catches a rewrite inside a coarse-timestamp window, such as the 2 s resolution on FAT drives.
   - **The path wasn't known before, or the final path differs from the watched one:** the file must exist and have `modified_time >= started - 1 s`. The second allows for file-system timestamp rounding.
3. **A `writes_file(target)` decorator**, placed under `@mcp.tool()`.
   - `target` is an async function of the tool's input that returns the path the tool will write, or None. The boundary has already validated the input.
   - After the tool returns, the decorator finds the final path in the reply: `file_path`, else `data.file_path`, else `export.file_path`, else the target. It adds the report to the reply, and on false it appends a `warning` after any warning already there.
   - `functools.wraps` keeps the signature and annotations. `typing.get_type_hints` follows `__wrapped__`, so FastMCP and the boundary still see the input model.
   - An error reply is passed through untouched.
4. **Saves in place.** When `save_file`, `save_part` or `save_assembly` gets no `file_path`, the target is the active document's path, from `list_open_documents`. If that read fails or the document was never saved, the target is None and the time rule applies.
5. **Large files.** Hashing reads the file twice, before and after. That takes about 0.3 s per 100 MB, which is acceptable next to a SolidWorks export.

## Risks / Trade-offs

- **Remote shares:** a clock-skewed share could misreport under the time rule. The time rule is only used when the path couldn't be known up front, which only `save_as_template` and path-adjusting saves hit.
- **The mock:** it writes no files, so its replies say false and carry the warning. Tests that compare whole replies are updated.
