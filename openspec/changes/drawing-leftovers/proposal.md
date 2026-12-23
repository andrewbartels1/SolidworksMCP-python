## Why

Two checks from the drawing tools' sign-off were never done (#158):

- The `arrange_dimensions` demo drags every dimension onto its view first,
  because the plain block's dimensions import cleanly. It shows that the tool
  clears a staged mess, not one SolidWorks made.
- `insert_bom_table` was first checked on a sheet with no format. A later
  test (#262) checks the border, but not that the sheet carries the A3 ISO
  format, nor that the table clears the title block.

## What Changes

- A live demo of `arrange_dimensions` on a stepped rail with 6 mm steps and
  two Hole Wizard holes. Nothing is dragged: the test requires that the
  dimensions collide with each other as SolidWorks imported them.
- A live test of `insert_bom_table` with no position on a sheet given the
  `a3 - iso` format: inside the border, clear of the title block, both parts
  listed.
- `arrange_dimensions` handles short dimensions. The first live run left seven
  overlaps where there had been six: the planner ignored the arrows SolidWorks
  draws outside a 6 mm dimension, and put a step's text where the overall
  length's extension line had to pass.

## Capabilities

### New Capabilities

- `tools/drawing-dimension-layout`: `arrange_dimensions` clears overlaps that
  SolidWorks's own import made.

### Modified Capabilities

- `tools/default-entities`: a BOM on the A3 ISO format's anchor also clears
  the title block.

## Impact

`adapters/solidworks/dimension_layout.py` and its unit tests;
`tests/live/drawing_parts.py`, `test_live_sw_documentation_tools.py` and
`test_live_sw_drawing_package_tools.py`. The staged demo stays: it is the
worst case.
