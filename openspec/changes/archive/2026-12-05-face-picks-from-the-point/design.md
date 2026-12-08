## Context

Queue item 45 gave every face a distance-based finder
(`_BodyEntityPicker.nearest`). `create_thread` moved to it after a pick from
below gave a hole's other rim (measured on SolidWorks 2026). These four tools
are the last part tools that pick a face along the view.

## Decisions

1. **One finder, `face_picks.py`.** `find_face(adapter, pick)` takes a point or
   an id and returns the face; `select_face(adapter, pick)` also selects it
   with `IEntity.Select4`. Both refuse a point more than 0.5 mm from every
   face, the tolerance the other point picks use.
2. **The Hole Wizard puts the hole where the face was picked.** `Select4` has
   no pick point of its own, so the `ISelectData` carries it (`X`, `Y`, `Z`),
   and `ISelectionMgr.SetSelectionPoint2` sets it again after selecting.
3. **The hole's position no longer has to start at the point.** The position
   sketch was found by a point already at `face_point`. If SolidWorks starts
   the hole elsewhere on the face, that search fails. So the fallback is the
   sketch on the face's plane with a single point; `create_hole` then moves
   that point onto `face_point`, as it already does for the 0.04 mm error.

## Not yet measured

Whether `HoleWizard5` uses the `ISelectData` point. Decision 3 makes the hole
end up right either way. The live demo prints where the hole ended up.
