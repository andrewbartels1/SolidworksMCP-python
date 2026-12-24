# tools/drawing-dimension-layout Specification

## Purpose
TBD - created by archiving change drawing-leftovers. Update Purpose after archive.
## Requirements
### Requirement: Imported dimensions that collide are spaced out

`arrange_dimensions` SHALL clear the overlaps between dimensions as
`insert_model_dimensions` left them, and SHALL report success only when the
geometry read back afterwards has none.

#### Scenario: A rail with 6 mm steps

- **WHEN** the rail's dimensions are imported, collide with each other, and
  `arrange_dimensions` runs
- **THEN** it moves dimensions and `overlaps_after` is 0

#### Scenario: Not enough room beside the view

- **WHEN** the columns a view needs don't fit between it and the sheet's edge
- **THEN** the tool returns an error naming the overlaps left and advising a
  smaller scale or a larger sheet

