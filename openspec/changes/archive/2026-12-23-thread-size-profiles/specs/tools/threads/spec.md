## ADDED Requirements

### Requirement: A thread size the profiles don't hold can be added

`add_thread_size` SHALL take `standard` (`metric` or `inch`) and `size` as
diameter and pitch (`M1x0.25`, `0.073-64`). It SHALL add that size to the
server's own die and tap profiles, `<profile> (MCP).SLDLFP`, in the folder
that holds SolidWorks's profile. The size SHALL be a configuration whose
`ThreadProfile` sketch is sized from ISO 68-1: pitch P, height
0.541266 × P, land P/4 for the die and P/8 for the tap, and angle 60°.

SolidWorks's own profile files SHALL never be written. The tool SHALL refuse,
writing nothing, a size SolidWorks's profiles already hold, a pitch whose
minor diameter (d − 1.226869 × P) is under half the major, or a folder it
can't write. `list_thread_sizes` SHALL list added sizes with `added: true`,
and `create_thread` SHALL build an added size from the `(MCP)` profile.

#### Scenario: M1 added and cut

- **WHEN** `add_thread_size` adds `M1x0.25` and `create_thread` cuts it on a Ø1 mm rod
- **THEN** the thread is built from `Metric Die (MCP)`, and the volume it removes, relative to a native M2x0.4, is within 3% of ISO 68-1's ratio

#### Scenario: A size SolidWorks holds

- **WHEN** `add_thread_size` is asked for `M6x1.0`
- **THEN** it is refused, saying SolidWorks already holds it, and no file is written
