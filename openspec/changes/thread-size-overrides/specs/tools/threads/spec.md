## ADDED Requirements

### Requirement: Sizes the profiles don't hold

When `create_thread` is given a size as diameter and pitch (`M1x0.25`, or
inch `0.073-64`) that SolidWorks's profile doesn't hold, it SHALL build the
thread on the profile's nearest size (by diameter, then pitch) with the
Thread feature's diameter and pitch overridden to the asked values, and the
reply SHALL carry `override` with `base_size`, `diameter_mm` and
`pitch_mm`. A size the profile holds SHALL be built without overrides. A
pitch whose ISO 68-1 minor diameter (d − 1.226869 × P) is under half the
major diameter SHALL be refused before anything is built. No profile file
SHALL be written and no SolidWorks option changed.

#### Scenario: An M1.4 thread

- **WHEN** `create_thread` is asked for `M1.4x0.3` on a Ø1.4 mm rod
- **THEN** it builds the thread on the nearest profile size with diameter 1.4 mm and pitch 0.3 mm, and `override.base_size` names that size

#### Scenario: An override matches the real size

- **WHEN** M2×0.4 is built once from the profile and once by overriding M1.6×0.35
- **THEN** both remove the same volume within 1%

#### Scenario: Too coarse a pitch

- **WHEN** `create_thread` is asked for `M1x0.5`
- **THEN** it is refused, naming the largest pitch allowed, and nothing is built
