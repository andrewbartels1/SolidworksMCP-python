# tools/sketch-definition Specification

## Purpose
TBD - created by archiving change defined-sketches. Update Purpose after archive.
## Requirements
### Requirement: A sketch is fully defined when it closes
`exit_sketch` SHALL add the dimensions and relations the sketch lacks, unless
`fully_define` is false, and SHALL report how the sketch was left.

#### Scenario: A loose sketch
- **WHEN** an under-defined sketch is closed
- **THEN** it is fully defined, and the reply lists the dimensions added

#### Scenario: It can't be defined
- **WHEN** SolidWorks can't fully define the sketch
- **THEN** the sketch still closes, and the reply says why it isn't defined

### Requirement: A shape is sized as it is drawn
`add_rectangle` and `add_circle` SHALL take a number or an equation for each size and
add it as a driving dimension.

#### Scenario: A variable
- **WHEN** a rectangle is drawn with `width: "=Width"`
- **THEN** its width follows `Width`

#### Scenario: An unknown variable
- **WHEN** a size names a variable the model doesn't have
- **THEN** it is refused and nothing is drawn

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

