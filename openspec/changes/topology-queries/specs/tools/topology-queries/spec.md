## ADDED Requirements

### Requirement: Listing faces
`list_faces` SHALL reply with `faces`, one entry for each face of the
active part's solid bodies. Each entry SHALL have:

- `id`;
- `body` (the body's name);
- `type`: `plane`, `cylinder`, `cone`, `sphere`, `torus` or `other`;
- `area_mm2`;
- `point_mm`: a point that lies on the face;
- `box_mm`: `[xmin, ymin, zmin, xmax, ymax, zmax]`.

A plane SHALL also have `normal` (outward, unit length). A cylinder or a
cone SHALL also have `axis`, `axis_point_mm` and `radius_mm`; a cone's
radius is the one at `axis_point_mm`.

The optional filters SHALL narrow the list:

- `body`: a body name from `list_bodies`;
- `type`: one of the types above;
- `side`: a side token as `select_face_edges` takes it, keeping the planes
  whose normal points that way.

The reply SHALL also give `count`. With no part open, or with no solid
body, the tool SHALL fail with `invalid_input` saying so. An unknown body
SHALL fail with `invalid_input` listing the bodies there are.

#### Scenario: A block
- **WHEN** it is called on a 40 × 10 × 40 mm block, extruded 10 mm up from
  a 40 mm square on the Top Plane
- **THEN** `count` is 6, every `type` is `plane`, two faces have
  `area_mm2` 1600 and four have 400
- **AND** the face with `normal` `[0, 1, 0]` has `box_mm`
  `[-20, 10, -20, 20, 10, 20]`

#### Scenario: A hole's wall
- **WHEN** the block has a Ø6 mm through hole along y at the origin and
  `list_faces` is called with `type` `cylinder`
- **THEN** one face is listed, with `radius_mm` 3 and `axis` `[0, ±1, 0]`

#### Scenario: Only the top
- **WHEN** it is called on the block with `side` `top`
- **THEN** only the face at y 10 is listed

### Requirement: Listing edges
`list_edges` SHALL reply with `edges`, one entry for each edge of the
active part's solid bodies. With `face` (a face id), it SHALL list only that
face's edges. Each entry SHALL have:

- `id`;
- `curve`: `line`, `circle` or `other`;
- `length_mm`: the edge's true length, measured along a curve;
- `faces`: the ids of the faces it joins.

An edge with ends SHALL have `start_mm` and `end_mm`. A line SHALL have a
unit `direction`. A circle or an arc SHALL have `center_mm`, `axis` and
`radius_mm`.

An optional `curve` filter SHALL keep one curve type. The reply SHALL also
give `count`.

#### Scenario: A block's twelve edges
- **WHEN** it is called on the 40 × 10 × 40 mm block
- **THEN** `count` is 12, every `curve` is `line`, eight have `length_mm`
  40 and four have 10, and each lists two `faces`

#### Scenario: The edges of one face
- **WHEN** it is called with `face` set to the id of the top face
- **THEN** four edges are listed, each 40 mm long with y 10 at both ends

#### Scenario: A hole's rim
- **WHEN** the block has the Ø6 mm hole and the tool is called with
  `curve` `circle`
- **THEN** two edges are listed, each with `radius_mm` 3 and
  `length_mm` 18.85 (to two decimals)

### Requirement: Ray hits
`list_ray_hits` SHALL take `origin` (`[x, y, z]` mm) and `direction` (a
non-zero vector). It SHALL reply with `hits`, in order of distance along
the ray from `origin`. Each hit SHALL have the face's `id`,
`point_mm` and `distance_mm`.

A ray that hits nothing SHALL reply with an empty `hits` and
`status: "success"`, not an error. A zero `direction` SHALL fail with
`invalid_input`. The tool SHALL leave the selection as it was.

#### Scenario: Straight down through the block
- **WHEN** it is called on the block with `origin` `[0, 50, 0]` and
  `direction` `[0, -1, 0]`
- **THEN** the first hit is the top face at `[0, 10, 0]`, 40 mm along
- **AND** the second hit is the bottom face at `[0, 0, 0]`

#### Scenario: Missing the part
- **WHEN** it is called with `origin` `[100, 50, 0]` and `direction`
  `[0, -1, 0]`
- **THEN** `hits` is empty

### Requirement: Selecting by id
`set_selection` SHALL take `ids` (face and edge ids) and `append` (default
false), and SHALL select those entities, replacing the selection unless
`append` is true. With `clear: true` and no `ids`, it SHALL clear the
selection.

It SHALL reply with `selected` (the ids now selected, in order) and
`count`. If any id can't be resolved, it SHALL fail with `invalid_input`
naming each one and why (see `tools/entity-ids`), and SHALL leave the
selection as it was.

#### Scenario: Fillet two chosen edges
- **WHEN** `set_selection` is called with the ids of two top edges of the
  block, then `add_fillet` with `radius` 2 and no `edge_names`
- **THEN** only those two edges are rounded

#### Scenario: An id names the face a point does
- **WHEN** `set_selection` is called with the top face's id
- **THEN** `get_selected_entities` reports one face, which is the face
  `get_section_properties` finds at `face_point` `[0, 10, 0]` (same area,
  same centroid)
