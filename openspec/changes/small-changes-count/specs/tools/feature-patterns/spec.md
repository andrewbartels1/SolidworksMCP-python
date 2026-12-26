## MODIFIED Requirements

### Requirement: A pattern or mirror succeeds when the volume changes

`pattern_circular`, `pattern_linear` and `mirror_feature` SHALL succeed when the part's volume
changes, up or down, and SHALL fail when it doesn't change. A change counts when it is
larger than rounding: one part in ten million of the volume. The reply SHALL
include the volume before and after.

#### Scenario: A ring of holes
- **WHEN** an agent patterns a Ø6 mm through-hole in a 10 mm plate 6 times around an axis, with every instance on the plate
- **THEN** the call succeeds and the volume falls by 5 × π·3²·10 = 1,413.7 mm³ within 0.1 %

#### Scenario: A row of holes
- **WHEN** an agent patterns a Ø6 mm through-hole in a 10 mm plate 4 times at 15 mm along a straight edge of the plate
- **THEN** the call succeeds and the volume falls by 3 × π·3²·10 = 848.2 mm³ within 0.1 %

#### Scenario: A mirrored cut
- **WHEN** an agent mirrors a cut about a plane, and the mirrored cut lands on the body
- **THEN** the call succeeds and the volume falls by the cut's volume

#### Scenario: A small mirrored cut
- **WHEN** a mirrored cut takes a part from 54,082.8 to 54,047.7 mm³, 0.065 %
- **THEN** the call succeeds with `volume_change` -35.1

#### Scenario: Nothing patterned
- **WHEN** a pattern's instances all land off the body, so the volume is unchanged
- **THEN** the call fails and says the pattern produced no geometry
