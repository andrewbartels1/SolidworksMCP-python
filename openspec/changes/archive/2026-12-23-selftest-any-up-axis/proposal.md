## Why

Since 2025, SolidWorks asks at first launch whether new parts are Y-up or
Z-up. On a Z-up template the Top Plane faces +Z, so the selftest's block
comes out turned: its box reads [20, 40, 10] mm, not [40, 10, 20], and its
fillet edge and mate face points land on nothing. A user who picked Z-up
gets a failing selftest on a working setup (seen 2026-12-13 on SolidWorks
2027).

## What Changes

- After the block is extruded, the selftest reads its box with `list_bodies`
  and takes the template's up axis from it: the axis the box spans from 0
  to the block's height.
- The part area reports it as a check, `block: template_up_axis` (`+Y`,
  `+Z`...). If no axis fits, that check fails with the box read, and the
  part area stops there.
- Every expected box, the fillet's edge point and the mates' face points
  are written for a Y-up part and turned onto the template's axes, in a
  cycle so the axes stay right-handed: on Z-up, (x, y, z) becomes (z, x, y).

## Capabilities

### Modified Capabilities

- `setup/selftest`: the part area finds the template's up axis and checks
  against it.

## Impact

`src/solidworks_mcp/selftest/expected.py` and `areas.py`, their tests, and
`docs/compatibility.md`. The live tests still require a Y-up template; that
stop is unchanged.
