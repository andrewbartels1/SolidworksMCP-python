## Why

People ask for stress checks and for springs and forces on a mechanism, and the server has
neither. Anoymoboy's SolidworksMCP-python has both, measured on SolidWorks 2025, and the
author agreed to their use with credit. Our test licence refuses both add-ins, so we can
port the tools but can't check their numbers. The owner chose to port them as experimental
with a plain warning (2026-12-26).

## What Changes

- 22 tools for SolidWorks Simulation: static, frequency, buckling, thermal and fatigue
  studies on parts, assemblies and frames, plus `create_solid_copy`.
- Four tools for Motion Analysis (springs, forces, torques, dampers), and an `analysis`
  switch on `create_motion_study`.
- `create_solid_copy` works on any licence and is `beta`: it passed live. Every other one
  is `experimental`, and says in its description and results that its numbers
  are back-of-the-napkin, notional at best.
- Each carries the `license:` tag of the least licence it needs, and answers
  `license_missing` without it. A refused add-in is never loaded twice, which crashed
  SolidWorks in our live run.
- A `simulation` toolset, so a user without the licences can leave them out.
- Credit: a header in each ported file, and a comment above each function naming the
  author's file, function and commit and the SolidWorks calls it makes.

Not included: the author's Flow Simulation tools, a separate product.

## Capabilities

### New Capabilities

- `tools/simulation-studies`: stress, thermal and fatigue studies.

### Modified Capabilities

- `setup/toolsets`: the `simulation` toolset.

## Impact

- New families `simulation` and `motion_analysis`; ten ported adapter modules, their unit
  tests, a mock and two catalog pages. About 13,000 tokens more in the full tool list.
- No new dependency.
