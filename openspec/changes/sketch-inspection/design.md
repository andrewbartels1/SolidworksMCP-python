## Context

`adapter._sketch_entities` holds the ids the add_* tools gave out. A rectangle or
polygon is one id for several segments.

## Decisions

1. **SolidWorks objects are matched to ids by type and `GetID()`**, which
   survives a fresh dispatch. A segment with no id of its own (a rectangle's side)
   gets one, plus `part_of`. Only the open sketch has usable ids, so a closed
   sketch's entities go by SolidWorks's own names.
2. **`sketch_fully_define` measures from the origin.** The origin is selected
   with both datum marks and no datum object is passed, as the 2026 help's example
   does. Passed as an object, SolidWorks 2026 reported success but measured from a
   corner, so the sketch could still slide (demo of 2026-12-04).
3. **An equation curve is checked against its own equation.** The server works out
   where the curve must start and end in mm. If SolidWorks used another length
   unit, the curve is drawn again at that scale. If the ends still differ, the
   curve is removed and the call fails. So the document's unit never matters, and
   an expression that can't be worked out is refused before SolidWorks sees it.
4. **One form of equation curve: `x(t)` and `y(t)`.** `x = t` covers `y = f(x)`.
5. **Angles of part of an ellipse are measured at its centre from the major
   axis**, anticlockwise.

## Not yet measured

- The length unit `CreateEquationSpline2` uses.
- What type SolidWorks gives the origin point in a relation.

The live demo prints both.
