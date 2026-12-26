## MODIFIED Requirements

### Requirement: Every operation is measured
On success, every body operation SHALL reply with the new feature's `name`,
`bodies_before` and `bodies_after` (the names), `body_count_before`,
`body_count_after`, `volume_before_mm3`, `volume_after_mm3` and
`volume_change_mm3`. When the result breaks the rule for its operation (in
the requirements below), the call SHALL fail with `feature_not_built`, the
new feature SHALL be deleted, and the message SHALL give the counts and
volumes it found. A volume that should be kept counts as kept within 0.1%.
A volume that should change counts as changed when it moves by more than
rounding: one part in ten million. A body counts as moved when its bounding
box or its centre of mass shifts.

#### Scenario: A subtract that removes nothing
- **WHEN** `combine_bodies` subtracts a tool body that doesn't touch the
  main body, and SolidWorks still makes a feature
- **THEN** the call fails with `feature_not_built`, the combine feature is
  deleted, and both bodies are back as they were

#### Scenario: A shallow cut
- **WHEN** `combine_bodies` subtracts a tool that removes 0.05% of the main
  body
- **THEN** the call succeeds and `volume_change_mm3` gives what was removed

#### Scenario: A turn that keeps the box
- **WHEN** `move_copy_body` turns a square plate with an off-centre hole by 90
  degrees about its middle, so its bounding box stays the same
- **THEN** the call succeeds, because the centre of mass moved
