## Why

`create_thread` makes only the sizes SolidWorks's own thread profiles hold.
Those start at M1.2, so M1 and M1.4 (ISO 261) and any custom pitch are
refused (#288). Adding a size to a profile would mean writing a file
SolidWorks ships, or adding a folder to File Locations, a SolidWorks option
we never change through the API.

## What Changes

- `IThreadFeatureData` has `DiameterOverride` with `Diameter`, and
  `PitchOverride` with `Pitch`. A size given as diameter and pitch
  (`M1x0.25`, `M1.4x0.3`, `M8x0.9`, or inch `0.073-64`) that the profile
  doesn't hold is built on the profile's nearest size, with its diameter and
  pitch overridden. No file is written and no option changed.
- The reply's `override` names the base size and the diameter and pitch set.
  A size the profile holds is built exactly as before, without overrides.
- A pitch too coarse for its diameter is refused: the ISO 68-1 minor
  diameter, d − 1.226869 × P, must be at least half the major diameter.
- `list_thread_sizes` says that other sizes can be given as diameter and
  pitch.
- If the live check shows SolidWorks doesn't redraw the profile for the new
  pitch, the fallback (the user's earlier choice) is a profile copy; it is
  not built in this change.

## Capabilities

### Modified Capabilities

- `tools/threads`: a size the profiles don't hold is built by overriding
  the nearest size's diameter and pitch.

## Impact

`adapters/thread_rules.py`, `adapters/solidworks/threads.py`,
`adapters/mock_threads.py`, `tools/threads.py`, their tests, and
`tests/live/test_live_sw_threads.py`.
