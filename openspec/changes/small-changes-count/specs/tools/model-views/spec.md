## MODIFIED Requirements

### Requirement: The model cut open
`set_model_section` SHALL show the model cut at a plane, moved by `offset`, and SHALL
close it with `remove`. The geometry SHALL NOT change. It SHALL report a section only
when the view shows one, and `graphics_only` SHALL say whether SolidWorks could cut only
the picture.

#### Scenario: A block cut at its middle
- **WHEN** a block is sectioned at the Front plane
- **THEN** the inside shows, `graphics_only` is false, and the volume is the same

#### Scenario: A plane tangent to a hole
- **WHEN** the plane touches a hole's wall, where SolidWorks can't cut the solid
- **THEN** the picture is cut there and `graphics_only` is true

#### Scenario: A plane beside the model
- **WHEN** the plane, moved by `offset`, doesn't cross the model
- **THEN** it fails with `invalid_input`, and a section already shown stays
