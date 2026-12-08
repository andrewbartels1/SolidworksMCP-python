# tools/solid-edits Specification

## Purpose
TBD - created by archiving change solid-edits. Update Purpose after archive.
## Requirements
### Requirement: Cuts by revolving and lofting
`create_cut_revolve` SHALL turn a closed sketch about an axis and `create_cut_loft`
SHALL loft through closed sketches, removing material. A cut that removes nothing
SHALL be undone and fail.

#### Scenario: An O-ring groove
- **WHEN** a 2 x 3 mm rectangle at radius 8 to 10 is turned about a 20 mm rod's axis
- **THEN** the volume goes down by `pi * (100 - 64) * 3` mm³

#### Scenario: A sketch that misses the part
- **WHEN** the sketch doesn't overlap the part
- **THEN** the call fails and the tree is as it was

### Requirement: Domes
`add_dome` SHALL raise a face, picked by a point or an id, by `height`, or sink it
with `concave`.

#### Scenario: A rod's end
- **WHEN** the end face of a rod is domed by 4 mm
- **THEN** the part is 4 mm longer

### Requirement: Faces deleted
`delete_faces` SHALL remove the faces named and close the gap.

#### Scenario: A hole removed
- **WHEN** the wall of a through hole is deleted
- **THEN** the volume is what it was before the hole

#### Scenario: An id that names nothing
- **WHEN** an id was never issued
- **THEN** it fails with `invalid_input` and the part is unchanged

