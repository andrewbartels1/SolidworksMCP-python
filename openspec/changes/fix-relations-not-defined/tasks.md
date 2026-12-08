## 1. Build

- [x] 1.1 `sketch_rules.fixed_entities` and `sketch_rules.defined_by_design`, with unit tests
- [x] 1.2 `sketch_fully_define` (real and mock) returns `fixed`; `list_sketch_entities` tool reply adds `fixed` and `defined_by_design`
- [x] 1.3 `define_open_sketch` adds `fixed`, `defined_by_design` and the Fix note; with `fully_define: false`, read them from `list_sketch_entities`
- [x] 1.4 `check_sketch_fully_defined` adds the two keys when the adapter can list the sketch
- [x] 1.5 A test pins the `FullyDefineSketch` relation mask: no Fix bit
- [x] 1.6 `add_sketch_constraint`'s description: a `fixed` constraint stops the sketch following its dimensions; prefer a dimension

## 2. Check and document

- [x] 2.1 Unit tests, 100% coverage, ruff and mypy clean
- [x] 2.2 Live test `test_a_fixed_circle_is_named` in `tests/live/test_live_sw_equations.py`: a circle held by a Fix closes with `defined_by_design: false`, then replaced by dimensions closes with true. Passed its live demo 2026-12-07
- [x] 2.3 Skill, SERVER_INSTRUCTIONS, catalogue pages, CHANGELOG, queue row 61, progress files
