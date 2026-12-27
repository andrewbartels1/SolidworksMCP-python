## ADDED Requirements

### Requirement: The selftest works on a Y-up or a Z-up template

The part area SHALL find the up axis of the part template in use from the
block's box, read with `list_bodies` after the first extrude: the axis the
box spans from 0 to the block's height (or from minus the height to 0). It
SHALL report the axis as a check named `block: template_up_axis`. Every
expected bounding box, edge point and face point SHALL be written for a
Y-up part and turned onto the found axes, so that y lands on the up axis
and the axes stay right-handed. When no axis fits, that check SHALL fail,
showing the box read, and the part area SHALL stop without saving.

#### Scenario: A Z-up template passes

- **WHEN** the default part template is Z-up and SolidWorks builds the block correctly
- **THEN** `block: template_up_axis` reads `+Z`, the block's box is checked as [20, 40, 10] mm, and the part area passes

#### Scenario: A block that spans no axis from zero

- **WHEN** the block's box doesn't run from 0 to 10 mm along any axis
- **THEN** `block: template_up_axis` fails, showing the box, and the assembly, drawing and export areas are SKIP
