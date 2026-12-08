## Why

`create_hole` finds its face with a SolidWorks pick that looks along the
current view (#290). The same point then fails when the face is edge-on, or
lands on another face and the hole is removed again. `set_appearance`,
`get_appearance` and `get_section_properties` pick a face the same way.

## What Changes

- All four take the face the point lies on, measured from the point to each
  face, whatever the view.
- `create_hole` takes an optional `face_id`, which says which face when the
  point is on an edge two faces share. The point must lie on that face.
- `create_hole` refuses a face that isn't flat before making anything, and its
  reply gives the face's `face_normal`, so it is clear which one was used.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tools/hole-wizard`: the face comes from the point, and `face_id`.
- `tools/appearance`: the face comes from the point.
- `tools/reference-extras`: the face comes from the point.

## Impact

- `adapters/solidworks`: one shared face finder, used by `part_features.py`,
  `appearance.py` and `reference_extras.py`.
- `create_hole`'s schema and its wrappers gain `face_id`.
- A point more than 0.5 mm off every face is now refused. The view pick could
  accept one by projecting it onto whatever was behind it.
