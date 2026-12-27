## 1. Build

- [x] 1.1 `tools/file_writes.py`: `FileWatch` and `writes_file`, with unit tests on temporary files (new, overwritten, unchanged, same bytes rewritten, unknown path, path moved, error reply passed through)
- [x] 1.2 Apply `writes_file` to the 13 tools; saves in place read the active path from `list_open_documents`
- [x] 1.3 Tool tests: each tool's reply carries the keys; update replies compared whole

## 2. Check and document

- [x] 2.1 Unit tests, 100% coverage, ruff and mypy clean
- [x] 2.2 Live test `tests/live/test_live_sw_file_writes.py::test_an_export_says_it_wrote_the_file`: a STEP export to a new path is written; a second export over it is written; a save in place is written. Given to the user to run (passed live 2026-12-13 (SolidWorks 2027))
- [x] 2.3 Catalogue pages, skill, CHANGELOG, queue row 63, progress files
