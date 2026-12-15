## ADDED Requirements

### Requirement: Imported dimensions that collide are spaced out

`arrange_dimensions` SHALL clear the overlaps between dimensions as
`insert_model_dimensions` left them, and SHALL report success only when the
geometry read back afterwards has none.

#### Scenario: A rail with 6 mm steps

- **WHEN** the rail's dimensions are imported, collide with each other, and
  `arrange_dimensions` runs
- **THEN** it moves dimensions and `overlaps_after` is 0
