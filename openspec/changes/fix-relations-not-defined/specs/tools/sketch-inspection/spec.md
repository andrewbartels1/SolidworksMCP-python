## ADDED Requirements

### Requirement: The read-back names what a Fix holds
`list_sketch_entities` SHALL report `fixed`, the ids of the entities held by a Fix
relation, and `defined_by_design`.

#### Scenario: A fixed line
- **WHEN** a sketch has a line held by a Fix relation and the sketch is read back
- **THEN** `fixed` lists that line's id, and its `fix` relation is in `relations` as before
