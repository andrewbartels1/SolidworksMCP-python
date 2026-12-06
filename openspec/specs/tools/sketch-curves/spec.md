# tools/sketch-curves Specification

## Purpose
TBD - created by archiving change sketch-inspection. Update Purpose after archive.
## Requirements
### Requirement: Parabolas
`add_parabola` SHALL draw a parabola from its focus, its vertex and two ends, and
reply with the ends SolidWorks drew.

#### Scenario: Focus on the vertex
- **WHEN** `focus` and `vertex` are the same point
- **THEN** it fails with `invalid_input`

### Requirement: Equation curves
`add_equation_curve` SHALL draw `x(t)`, `y(t)` in mm between `t_start` and
`t_end`, whatever the document's length unit.

#### Scenario: A wave
- **WHEN** `x` is `t`, `y` is `5*sin(t/5)` and `t` runs from 0 to 40
- **THEN** the curve runs from `[0, 0]` to `[40, 4.947]` mm

#### Scenario: An expression that can't be worked out
- **WHEN** `y` is `5*foo(t)`
- **THEN** it fails with `invalid_input` naming `foo`, and nothing is drawn

### Requirement: Part of an ellipse
`add_ellipse` SHALL draw only from `start_angle` to `end_angle`, anticlockwise
from the major axis, when both are given.

#### Scenario: Half an ellipse
- **WHEN** the angles are 0 and 180
- **THEN** the curve joins the two ends of the major axis

