## Why

`create_drawing_view` changed the sheet's scale behind the agent's back. With
SolidWorks's system option "Automatically scale new drawing views" on (the
default), the first view placed on an empty sheet rescales the sheet to fit
it: on 2026-11-28 a sheet set to 1:2 read 2:1 after a front view of a 30 mm
block was placed, so the view was four times the size asked for. A scale set
with `add_sheet` or `set_sheet_scale` should hold.

## What Changes

- `create_drawing_view` (and `add_drawing_view`) keep the active sheet's
  scale: when SolidWorks rescales the sheet while placing the view, the scale
  is set back. The reply gives `sheet_scale`, `sheet_rescale_undone` (the
  scale SolidWorks chose, or null) and `fits_sheet` (whether the view lies
  on the paper).
- A new input `fit_sheet_scale` (default false) lets SolidWorks fit the
  sheet to the first view, as before.
- The user's SolidWorks option is never changed.

## Capabilities

### New Capabilities

- `tools/drawing-view-placement`: the sheet scale around a placed view.

### Modified Capabilities

None.

## Impact

- `adapters/solidworks/io.py` (`_place_view`), the mock's `_mock_place_view`,
  `tools/drawing.py` (`CreateDrawingViewInput.fit_sheet_scale`).
- Tests beside each module; a live test.
