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

