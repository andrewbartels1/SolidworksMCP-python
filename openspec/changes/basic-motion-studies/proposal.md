## Why

The server can build and mate a mechanism but can't move it: an agent has no way to see a
wheel turn, a slide travel or a part fall. SolidWorks has motion studies for this. The
full solver (Motion Analysis) needs a licence above the one this server asks for; Basic
Motion comes with every SolidWorks.

## What Changes

- `create_motion_study`: a Basic Motion study on the open assembly, with a length and
  gravity.
- `add_motion_motor`: a rotary or linear motor on a component's face, at constant speed,
  over a set distance, or swinging back and forth.
- `measure_motion`: solves it and returns where the named components went: positions,
  distance travelled and rotation, over time.
- Three short samples, each checked against a hand calculation.
- Four tools with known faults go back to beta until they are fixed (#340).

Not included, because Basic Motion gives wrong answers for them (measured on SolidWorks
2027 SP0, see design.md): springs, forces, torques and dampers. They and stress studies
are a change of their own, `experimental-simulation-tools`.

## Capabilities

### New Capabilities

- `tools/motion-studies`: a mechanism's movement over time.

### Modified Capabilities

None.

## Impact

- New family `motion` (three tools, `core` toolset), its rules, adapter, mock, catalog
  page and skill line. No new dependency.
- The measuring code and the motor options are adapted from Anoymoboy's
  SolidworksMCP-python (MIT), with the author's agreement, and credited in the code.
