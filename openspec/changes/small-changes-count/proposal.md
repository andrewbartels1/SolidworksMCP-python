## Why

Two tools reported failure for operations that worked, on SolidWorks 2027 with a part
of about 54,000 mm³ (#337):

- `combine_bodies` refused a correct subtract (a ring of shallow teeth) because it
  removed less than 0.1% of the main body;
- `mirror_feature` refused a mirrored cut that took the part from 54,082.8 to
  54,047.7 mm³, 0.065%.

A feature SolidWorks accepts without building anything must still fail, which is why
the volume is checked. The limits were set too high, and separately in each place:
0.1% (`combine_bodies`, `mirror_feature`), 0.01% (`pattern_circular` and every feature
measured in `part_features.py`) and 0.00001% (`add_fillet`). The 0.01% limit does the
most harm: `create_hole` and the cuts delete the feature they refuse, so a 6.6 mm hole
in a 1 m plate was cut and then removed again.

## What Changes

- One rule, `volume_changed(before, after)` in `adapters/volume_rules.py`: a change
  counts when it is larger than one part in ten million of the volume (and 1e-6 mm³).
  This is the limit `add_fillet` has used on real parts since 2.0.0.
- `combine_bodies` (subtract and common), `mirror_feature`, `pattern_circular`,
  `add_fillet` and every must-change feature in `part_features.py` use it.
- `move_copy_body` counts a body as moved when its box or its centre of mass shifts. It
  looked at the box alone, so a square plate turned 90 degrees in place was undone.
- `set_model_section`, found while testing the beta tools' options: SolidWorks answered
  yes to a cut it didn't make. A tangent plane now cuts the picture only and says so, and
  a plane beside the model is refused.
- "The volume was kept" checks (split, move, copy, delete, scale, a cosmetic thread)
  keep their own, looser tolerance: there a small drift is expected and harmless.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tools/body-operations`: what counts as a changed volume for a combine.
- `tools/feature-patterns`: the smallest change a pattern or mirror is accepted on.
- `tools/measured-feature-change`: the same limit for the solid feature tools.
- `tools/model-views`: a section is reported only when it shows.

## Impact

- COM adapter code, but no new COM calls: only the comparison after the measurement
  changes. The mock shares `body_rules`, so it follows.
- One reply change: `set_model_section` adds `graphics_only`. No input changes.
