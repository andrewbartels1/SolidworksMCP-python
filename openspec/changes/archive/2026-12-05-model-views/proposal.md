## Why

An agent can save a picture in a standard view, but can't choose how the model is
shown: no zoom to one face, no wireframe, no look inside, no view to come back to.

## What Changes

- New `get_model_view`: the display mode, saved views and display states.
- New `set_model_view`: a standard or saved view, a display mode, a zoom to faces or
  edges, and saving the view.
- New `set_display_state`: switch to a display state, adding it if asked.
- New `set_model_section`: cut the picture open at a plane, or close it again.
- `export_image` takes `keep_zoom`. Its dimetric and trimetric views are no longer
  swapped.

## Capabilities

### New Capabilities

- `tools/model-views`: the four tools, and `export_image` keeping the zoom.

### Modified Capabilities

None.

## Impact

Four new tools (193 in all), in `tools/model_views.py`. Nothing here changes the
model's geometry.
