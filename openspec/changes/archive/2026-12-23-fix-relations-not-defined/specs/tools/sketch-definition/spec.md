## ADDED Requirements

### Requirement: A Fix relation is not design intent
Wherever a sketch's definition is reported (`exit_sketch`, `sketch_fully_define`,
`list_sketch_entities`, `check_sketch_fully_defined`), the reply SHALL list the
entities a Fix relation holds as `fixed` and SHALL report `defined_by_design`, true
only when the sketch is fully defined and nothing is fixed. A sketch is never
refused or left open because of a Fix.

#### Scenario: Defined by dimensions
- **WHEN** a rectangle sized `=Width` by `=Height` and placed by a dimension from the origin is closed
- **THEN** `definition` is `fully_defined`, `fixed` is empty and `defined_by_design` is true

#### Scenario: Held by a Fix
- **WHEN** a sketch whose circle is held only by a Fix relation is closed
- **THEN** the sketch closes, `definition` is `fully_defined`, `fixed` names the circle, `defined_by_design` is false, and `definition_note` says to replace the Fix with a dimension or a relation

#### Scenario: The automatic definition adds no Fix
- **WHEN** `exit_sketch` fully defines a loose sketch
- **THEN** no Fix relation is added, and `fixed` is empty
