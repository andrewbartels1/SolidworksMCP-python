## 1. Build

- [x] 1.1 `tools/call_log.py` (listeners, `notify`, `listening`), and `tool_boundary` calling `notify`, with unit tests
- [x] 1.2 `tools/live_checks.py` (release label, load, merge, save, missing for a release), with unit tests; the seeded `live_checks.json`, shipped in the wheel
- [x] 1.3 `tests/live/conftest.py` records a passing test's tools; unit tests of the recording helper
- [x] 1.4 The progress column and `checked_on`; progress files regenerated
- [x] 1.5 The selftest summary row, with tests

## 2. Check and document

- [x] 2.1 Unit tests, 100% coverage, ruff and mypy clean
- [x] 2.2 Live check: any one live demo run afterwards adds its release to the tools it called (shown by `git diff src/solidworks_mcp/tools/live_checks.json`). Given to the user with the next demo (checked live 2026-12-13 (SolidWorks 2027))
- [x] 2.3 `docs/progress.md`, `docs/compatibility.md`, CHANGELOG, queue row 66
