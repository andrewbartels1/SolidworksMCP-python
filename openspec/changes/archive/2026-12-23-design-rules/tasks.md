## 1. Build

- [x] 1.1 `adapters/design_geometry.py` (draft angle, distance to an axis, grouping round faces into holes and roundings), with unit tests
- [x] 1.2 `TopologyReader.cast` and `normal_at`; `list_ray_hits` uses `cast`; existing tests still pass
- [x] 1.3 `adapters/solidworks/design_measure.py`: `measure_design(direction)`, with fake-COM unit tests
- [x] 1.4 Mock mixin; `base.py`, `circuit_breaker.py`, `connection_pool.py` wrappers, with tests
- [x] 1.5 `tools/design_rules.py`: the rule sets and `check`, with unit tests
- [x] 1.6 Tool `check_design_rules` in `tools/analysis.py` with hints, level (beta), toolset; tool tests

## 2. Check and document

- [x] 2.1 Unit tests, 100% coverage, ruff and mypy clean
- [x] 2.2 Live test `tests/live/test_live_sw_design_rules.py::test_a_part_checked_against_design_rules`. A block with a thin wall, a hole near an edge and a sharp-cornered pocket fails each rule with the ids named; a drawing is refused. Given to the user to run (passed live 2026-12-13 (SolidWorks 2027))
- [x] 2.3 Catalogue page, tool counts, skill, CHANGELOG, queue row 65, progress files
