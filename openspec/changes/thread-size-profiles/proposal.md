## Why

`create_thread` makes only the sizes SolidWorks's thread profiles hold. On
SolidWorks 2027 the metric profiles start at M1.2x0.25 (M1.4x0.3 is there),
so M1 and M1.1 (ISO 261) and any custom pitch are refused (#288).

Two other routes were measured live on 2026-12-14 and rejected:

- **The Thread feature's `PitchOverride`/`Pitch`** only change the helix. A
  coarser pitch keeps the base size's groove (the removed volume fell with
  1/P, not rose with P), and a finer one builds nothing.
- **Adding a folder to File Locations › Thread Profiles** is a SolidWorks
  option, which the server never changes.

## What Changes

- A new tool, `add_thread_size` (beta), adds a size to a profile of the
  server's own, `<profile> (MCP).SLDLFP` (for example `Metric Die (MCP)`),
  beside SolidWorks's profile in the configured Thread Profiles folder.
  SolidWorks's file is only ever opened read-only.
- The size is a configuration of the profile's `ThreadProfile` sketch, sized
  from ISO 68-1: `Pitch` P, `Profile_Height` 0.541266 × P, `Profile_Land` P/4
  (die) or P/8 (tap), and `Profile_Angle` 60°.
- The size goes into both the die and the tap profile, so it can be cut
  outside and inside.
- `list_thread_sizes` lists the added sizes with `added: true`.
- `create_thread` builds an added size from the `(MCP)` profile.
- Refused, writing nothing:
  - a size SolidWorks already holds;
  - a pitch too coarse for its diameter (ISO 68-1: the minor diameter,
    d − 1.226869 × P, must stay over half the major);
  - a folder the user can't write to.

## Capabilities

### Modified Capabilities

- `tools/threads`: sizes the profiles don't hold can be added, then listed
  and cut.

## Impact

- New: `adapters/solidworks/thread_profiles.py`.
- Changed: `adapters/thread_rules.py`, `adapters/solidworks/threads.py` and
  `adapters/mock_threads.py`, plus the wrappers in `base`, `circuit_breaker`
  and `connection_pool`.
- `tools/threads.py`, the tests, and a live test.
- Writes one file per profile in the user's SolidWorks data folder.
