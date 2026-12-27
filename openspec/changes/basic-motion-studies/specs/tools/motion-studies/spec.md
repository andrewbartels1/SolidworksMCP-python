## ADDED Requirements

### Requirement: A motion study made
`create_motion_study` SHALL add a Basic Motion study to the open assembly, with a duration
and gravity along an assembly axis or none. Unless `analysis` is on, it SHALL need no
add-in.

#### Scenario: A name already used
- **WHEN** the assembly has a study of that name
- **THEN** it fails with `invalid_input` and nothing changes

### Requirement: A motor added
`add_motion_motor` SHALL drive a component by a point on its face: a cylindrical face
turns, a flat one slides along its outward normal. The motion SHALL be a constant speed, a
distance over a time and then held, or an oscillation.

#### Scenario: A fixed component
- **WHEN** the component is fixed
- **THEN** it fails with `invalid_input`, saying how to free it

#### Scenario: Too fast to follow
- **WHEN** a rotary speed is above 400 rpm or an oscillation above 2 Hz
- **THEN** it fails with `invalid_input`, giving the limit

### Requirement: A motion study solved and read
`measure_motion` SHALL wait until SolidWorks has solved the study, and SHALL return for
each component its displacement, path length, rotation with its axis, and positions over
time in assembly millimetres.

#### Scenario: A wheel and a falling disc
- **WHEN** a hinged disc has a 60 rpm motor and a free one falls for 1 s
- **THEN** the first turns 360 degrees in place, and the second falls 4,903 mm within 0.5%

#### Scenario: Not a study it can solve
- **WHEN** the study named is an animation
- **THEN** it fails with `invalid_input` and isn't run
