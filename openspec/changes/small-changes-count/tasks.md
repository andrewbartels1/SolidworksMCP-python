## 1. Build

- [x] 1.1 `adapters/volume_rules.py`: `volume_changed`, with unit tests for small, rounding-level and zero changes
- [x] 1.2 `body_rules.combine_ok` uses it for subtract and common (the mock shares it); tests for a shallow cut and a no-op
- [x] 1.3 `mirror_feature`, `pattern_circular` and `add_fillet` use it; a test with the reported 54,082.8 -> 54,047.7 mm³
- [x] 1.4 `part_features._measured` uses it for features that must change; a cosmetic thread keeps its own tolerance; a test that a small hole in a big plate is kept
- [x] 1.5 `move_ok` compares the centre of mass too; a test with a plate turned in its own box

## 2. Check and document

- [x] 2.1 Unit tests, 100% coverage, ruff and mypy clean
- [x] 2.2 Live test on SolidWorks: a subtract and a mirrored cut under 0.1% succeed; a subtract that misses and a mirror that adds nothing fail; a plate turned in its own box is kept
- [x] 2.3 CHANGELOG
- [x] 2.4 `set_model_section`: redraw on, graphics-only cut, a plane beside the model refused; unit tests
- [x] 2.5 Live: `test_a_block_cut_open` and `test_view_options` compare the pictures
