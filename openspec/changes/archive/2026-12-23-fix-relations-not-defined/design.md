## Context

`SketchReader.relations()` (`adapters/solidworks/sketch_inspection.py`) already reads
every relation with its type name (`sketch_rules.relation_name`, where 17 is `fix`)
and labels its entities by id. `sketch_fully_define` returns the state before and
after and the relations it added; `define_open_sketch` (`tools/sketch_sizes.py`)
turns that into `exit_sketch`'s `definition`, `dimensions_added` and
`definition_note`. `FullyDefineSketch` is called with the relation mask 1023, the
ten `swSketchFullyDefineRelationType_e` bits from vertical to concentric; Fix is not
among them, so the automatic definition never adds one (SolidWorks 2026 API help,
`ISketchManager::FullyDefineSketch`).

## Goals / Non-Goals

**Goals:** a sketch held by a Fix is reported as not defined by design, with the
fixed entities named, wherever the definition is reported.

**Non-Goals:** removing Fix relations automatically (the agent decides what
dimension replaces it); refusing to close a sketch; Fix relations on sketches in
drawings.

## Decisions

1. **One pure rule.** `sketch_rules.fixed_entities(relations)` returns the entity
   labels of every `fix` relation, in order, without duplicates.
   `sketch_rules.defined_by_design(state, fixed)` is true only for
   `fully_defined` with nothing fixed. Both are pure and unit-tested; the adapters
   and tools call them, so the real and mock paths can't disagree.
2. **SolidWorks' state stays as SolidWorks reports it.** `definition` is still
   `fully_defined` when a Fix makes it so; the new `defined_by_design` and `fixed`
   say why that isn't enough. Rewriting the state would make it disagree with
   what the user sees in SolidWorks (a black sketch).
3. **Where it is reported.**
   - `list_sketch_entities`: `fixed` and `defined_by_design`, from its relations.
   - `sketch_fully_define`: the adapter adds `fixed` from the relations after.
   - `exit_sketch` (through `define_open_sketch`): `fixed`, `defined_by_design`,
     and a `definition_note` when a Fix holds anything: "Fully defined only by a
     Fix on line2, point3: replace each with a dimension (`add_sketch_dimension`)
     or a relation to other geometry, so the sketch follows its variables."
     With `fully_define: false` the keys are read from `list_sketch_entities`.
   - `check_sketch_fully_defined`: when the adapter can list the sketch's
     entities, it adds the same two keys; otherwise they are left out (the old
     probe path has no relations).
4. **Not refused.** Closing is never blocked; the reply carries the warning. A
   refusal would leave an open sketch and a half-built part, which is worse than a
   named Fix the agent can replace.
5. **The relation mask is pinned.** A unit test asserts the mask passed to
   `FullyDefineSketch` has no Fix bit, so a later change can't start adding Fix
   relations silently.

## Risks / Trade-offs

- An entity fixed on purpose (a reference sketch traced over an image) is flagged
  too. The note is a warning, not an error, so that use still works.
- `fixed` uses the reader's ids; a Fix on geometry outside the sketch (an external
  reference) is labelled "outside the sketch", as relations are today.
