## 1. Live tests

- [x] 1.1 The stepped rail in `drawing_parts.py`, its sketch fully defined
- [x] 1.2 `test_arrange_dimensions_on_a_real_overlap`
- [x] 1.3 `test_a_bom_on_the_a3_iso_format`
- [x] 1.4 The planner fault the first live run found: arrows outside a short
      dimension, a way out for longer dimensions, text on either side; unit
      tests on the geometry SolidWorks returned

## 2. Live runs

- [x] 2.1 `arrange_dimensions` on the rail: 8 overlaps before, 0 after
- [x] 2.2 The BOM on the A3 ISO format: in the border, clear of the title block;
      it covers one of the three views, which the test only reports
