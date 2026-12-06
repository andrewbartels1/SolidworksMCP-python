## Why

A Fix relation pins a sketch entity where it was drawn. SolidWorks then calls the
sketch fully defined (black), but no dimension or relation carries the design
intent: changing a variable moves nothing, and the part can't be resized from its
equations. Since #302, `exit_sketch` fully defines every sketch and reports
`definition: fully_defined`, so a sketch held only by a Fix looks finished when it
isn't. Queue item 61 (#305); the user's choice 2026-12-05.

## What Changes

- `list_sketch_entities`, `sketch_fully_define`, `exit_sketch` and
  `check_sketch_fully_defined` report `fixed`: the entities a Fix relation holds,
  by id.
- They also report `defined_by_design`: true only when the sketch is fully defined
  and nothing is held by a Fix. A fully defined sketch with a Fix gets a
  `definition_note` naming each fixed entity and saying to replace the Fix with a
  dimension or a relation (`delete_sketch_relation` is not needed: the note says
  how with the existing tools).
- `exit_sketch` still closes the sketch: a Fix is reported, not refused, so no
  half-built part is left open.
- `add_sketch_constraint`'s description says a `fixed` constraint stops the sketch
  following its dimensions and variables, and to prefer a dimension.
- The automatic full definition never adds a Fix (its relation mask has no Fix
  bit); a test keeps it that way.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tools/sketch-definition`: a sketch held by a Fix is not defined by design.
- `tools/sketch-inspection`: the read-back lists the fixed entities.

## Impact

- `adapters/solidworks/sketch_inspection.py` (the reader collects Fix relations),
  `adapters/mock_sketch_inspection.py` (the mock can hold a Fix),
  `adapters/solidworks/sketch.py` (`check_sketch_fully_defined`).
- `tools/sketch_sizes.py` (`define_open_sketch`), `tools/sketching.py`
  (descriptions and replies).
- Agent skill and SERVER_INSTRUCTIONS: one line on Fix. Catalogue pages, CHANGELOG.
- No new tool; no input changes. Replies gain two keys.
