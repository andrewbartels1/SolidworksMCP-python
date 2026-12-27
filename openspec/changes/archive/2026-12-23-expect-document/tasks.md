## 1. Build

- [x] 1.1 `tools/document_target.py`: `DocumentInput`, `document_matches`, `expected_document(arguments)`, `check_document(adapter, expected)`, with unit tests
- [x] 1.2 `list_open_documents` marks `is_working` (real adapter and mock), with unit tests
- [x] 1.3 `tool_boundary` and `ToolRegistrar` take the adapter and run the check; every `register_*_tools` passes it
- [x] 1.4 The `unexpected_document` classifier rule
- [x] 1.5 The changing tools' input models gain `DocumentInput`; an integration test pins the list and the exceptions

## 2. Check and document

- [x] 2.1 Unit tests, 100% coverage, ruff and mypy clean
- [x] 2.2 Live test `tests/live/test_live_sw_documents.py::test_a_change_meant_for_another_document`: two parts open; a call naming the inactive one is refused with nothing changed; a window switched outside the server is refused; after `activate_document` the call runs. Given to the user to run (passed live 2026-12-13 (SolidWorks 2027))
- [x] 2.3 Skill, SERVER_INSTRUCTIONS, catalogue page, CHANGELOG, queue row 62, progress files
