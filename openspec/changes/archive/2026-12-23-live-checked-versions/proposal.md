## Why

When someone reports a tool failing on their SolidWorks release, the first question is whether that tool was ever checked live on that release. Nothing records it today. A tool's support level says a live test passed, but not on which year or service pack (#312).

## What Changes

- **A committed record**, `src/solidworks_mcp/tools/live_checks.json`, maps each tool to the releases it was checked live on (`2026 SP4.0`).
- **Live runs keep it up to date.** When a live test passes, the tools it called that answered `status: success` get the release it ran on, which comes from `RevisionNumber`. The tool boundary tells any listener which tool answered and how; the live tests' `conftest.py` listens and writes the record. Nothing listens in the server.
- **The progress page** (the support-levels table) gains a "Checked live on" column, and `progress.json` gains `checked_on` per tool.
- **The `selftest` summary**, which is the compatibility report, gains a row: the tools it called that haven't been checked live on the user's release.
- **The record starts from what is documented:** the tools the selftest calls, checked on 2026 SP4.0 (`docs/compatibility.md`, 2026-11-08). Every other tool fills in at its next live run.

## Capabilities

### New Capabilities
- `tools/live-checked-versions`: the record, how live runs update it, and where it is shown.

### Modified Capabilities
(none)

## Impact

- **New `tools/call_log.py`:** listeners that hear each tool's name and reply. `tool_boundary.py` gains one call to them.
- **New `tools/live_checks.py`:** the release label from a revision, plus loading, merging and saving the record, and the tools a release lacks.
- **New `tools/live_checks.json`:** package data, shipped in the wheel.
- **`tests/live/conftest.py`:** an autouse fixture records a passing test's tools.
- **`progress/generate.py`:** the column and the JSON field; the progress files are regenerated.
- **`selftest/report.py`:** the new summary row.
- **Docs:** `docs/progress.md` and `docs/compatibility.md` say what the column and the row mean. Also the CHANGELOG.
- **No COM risk:** no adapter code changes. `RevisionNumber` is already read by `get_application_info`.
