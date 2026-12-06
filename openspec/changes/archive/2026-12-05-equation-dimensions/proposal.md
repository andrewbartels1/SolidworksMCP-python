## Why

In SolidWorks you type `=Width` into a dimension. Our dimension tools take only
numbers, so it needs a second call to `set_equation` with the dimension's full
name, which `add_sketch_dimension` doesn't return (#301).

## What Changes

- `add_sketch_dimension` and `set_dimension` take `=Width` or `=Width / 2` as well
  as a number.
- Global variables' names don't need quotes, in `set_equation` too.
- An equation set while a sketch is open no longer rebuilds the model, which could
  close the sketch.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tools/equations`: an expression can be given where a dimension is.

## Impact

No new tools. Numbers work as before.
