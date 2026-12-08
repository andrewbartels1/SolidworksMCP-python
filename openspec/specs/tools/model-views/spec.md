# tools/model-views Specification

## Purpose
TBD - created by archiving change model-views. Update Purpose after archive.
## Requirements
### Requirement: The view read and set
`get_model_view` SHALL give the display mode, the saved views and the display states.
`set_model_view` SHALL turn to a standard or saved view, set the display mode, zoom to
the faces or edges named, and save the view.

#### Scenario: A view saved and shown again
- **WHEN** a view zoomed to one face is saved as "Hole" and shown after another view
- **THEN** the model is shown as it was saved

#### Scenario: A view that doesn't exist
- **WHEN** the orientation is neither a standard nor a saved view
- **THEN** it fails with `invalid_input`, naming the saved views, and nothing moves

### Requirement: Display states
`set_display_state` SHALL switch to a display state, adding it when `create` is set.

#### Scenario: A state that doesn't exist
- **WHEN** the name is unknown and `create` is off
- **THEN** it fails with `invalid_input`, naming the states there are

### Requirement: The model cut open
`set_model_section` SHALL show the model cut at a plane, moved by `offset`, and SHALL
close it with `remove`. The geometry SHALL NOT change.

#### Scenario: A block cut at its middle
- **WHEN** a block is sectioned at the Front plane
- **THEN** the inside shows, and the volume is the same

### Requirement: Pictures keep the zoom
`export_image` with `keep_zoom` SHALL save the picture without zooming to fit first.

#### Scenario: A close-up
- **WHEN** the view is zoomed to a hole and exported with `current` and `keep_zoom`
- **THEN** the picture shows the hole as zoomed

