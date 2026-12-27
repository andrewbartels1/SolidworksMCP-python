## 1. Build

- [x] 1.1 `adapters/drawing_review_rules.py` (units, tolerance, table names, cell window), with unit tests
- [x] 1.2 `adapters/solidworks/drawing_review.py`: the adapter's `read_drawing` walk, with fake-COM unit tests
- [x] 1.3 Mock mixin; `base.py`, `circuit_breaker.py`, `connection_pool.py` wrappers, with tests
- [x] 1.4 Tool `get_drawing_contents` in `tools/drawing.py` with hints, level (beta), toolset; tool tests

## 2. Check and document

- [x] 2.1 Unit tests, 100% coverage, ruff and mypy clean
- [x] 2.2 Live test `tests/live/test_live_sw_drawing_review.py::test_a_drawing_read_back (through `get_drawing_contents`)`: a drawing of a part with a toleranced dimension and a note is read back with the value, tolerance and text; a part is refused. Given to the user to run (passed live 2026-12-13 (SolidWorks 2027))
- [x] 2.3 Catalogue page, tool counts, skill, CHANGELOG, queue row 64, progress files
