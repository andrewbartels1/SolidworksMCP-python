# tools/sketch-inspection Specification

## Purpose
TBD - created by archiving change sketch-inspection. Update Purpose after archive.
## Requirements
### Requirement: A sketch can be read back
`list_sketch_entities` SHALL list the open sketch, or the one `sketch_name`
names: each entity's type, points in sketch mm, length, `definition` and whether
it is construction, and each relation with the entities it ties together and any
dimension's value. In the open sketch every entity SHALL have an id the other
sketch tools take.

#### Scenario: A rectangle's sides
- **WHEN** a rectangle was drawn with `add_rectangle` and the sketch is listed
- **THEN** it gives four lines, each with its own id and the rectangle's id as
  `part_of`

#### Scenario: An unknown sketch
- **WHEN** `sketch_name` names no sketch
- **THEN** it fails and names it

### Requirement: A sketch can be fully defined
`sketch_fully_define` SHALL add relations, dimensions or both until the open
sketch is fully defined, and reply with the state before and after and the
dimensions added. A refusal SHALL say why in words.

#### Scenario: A loose rectangle
- **WHEN** a rectangle has no dimensions and the tool runs
- **THEN** the reply's `after` is `fully_defined` and lists the new dimensions

#### Scenario: Nothing to add with
- **WHEN** `relations` and `dimensions` are both off
- **THEN** it fails with `invalid_input`

### Requirement: The read-back names what a Fix holds
`list_sketch_entities` SHALL report `fixed`, the ids of the entities held by a Fix
relation, and `defined_by_design`.

#### Scenario: A fixed line
- **WHEN** a sketch has a line held by a Fix relation and the sketch is read back
- **THEN** `fixed` lists that line's id, and its `fix` relation is in `relations` as before

