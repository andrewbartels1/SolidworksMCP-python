## ADDED Requirements

### Requirement: An equation in a dimension
`add_sketch_dimension` and `set_dimension` SHALL take, as `value`, a number or an
expression that starts with `=`. An expression SHALL become the dimension's
equation, so changing a variable it names resizes the dimension. Text that is
neither SHALL be refused.

#### Scenario: A new dimension driven by a variable
- **WHEN** `Width` is 60 mm and `add_sketch_dimension` is called with `=Width`
- **THEN** the dimension reads 60 mm, the sketch stays open, and setting `Width` to
  `80mm` makes it read 80 mm

#### Scenario: An existing dimension
- **WHEN** `set_dimension` is called with `D1@Sketch1` and `=Width / 2`
- **THEN** the dimension reads half of `Width`

#### Scenario: A variable that doesn't exist
- **WHEN** `add_sketch_dimension` is called with `=Widht`
- **THEN** it fails with `invalid_input`, naming the variables there are, and no
  dimension is added

### Requirement: Variable names without quotes
An expression SHALL accept a global variable's name with or without double quotes,
whatever its case.

#### Scenario: A bare name
- **WHEN** an expression is `Width / 2` and `Width` is a global variable
- **THEN** SolidWorks is given `"Width" / 2`
