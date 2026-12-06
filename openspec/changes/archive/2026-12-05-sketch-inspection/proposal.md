## Why

An agent can draw a sketch but can't read one back. `check_sketch_fully_defined`
says a sketch is under-defined, but not which line is loose or which relations
it has, and nothing finishes the job. Some curves are missing too.

## What Changes

- New `list_sketch_entities`: the open sketch, or one by name. Every line, arc,
  curve and loose point with its size, place and whether it is defined, and
  every relation and dimension with the entities it ties together.
- New `sketch_fully_define`: SolidWorks's own command, from the origin.
- New `add_parabola` and `add_equation_curve`.
- `add_ellipse` takes `start_angle` and `end_angle` for part of an ellipse.
- `add_sketch_constraint` also takes `<id>.center`.

Splitting an entity and drawing conics stay in the queue: what their arguments
mean has to be measured first.

## Capabilities

### New Capabilities

- `tools/sketch-inspection`: reading a sketch back, and fully defining it.
- `tools/sketch-curves`: parabolas, equation curves and parts of ellipses.

### Modified Capabilities

None.

## Impact

Four new tools (185 in all), in `tools/sketch_extras.py`. `add_ellipse` keeps its
existing arguments.
