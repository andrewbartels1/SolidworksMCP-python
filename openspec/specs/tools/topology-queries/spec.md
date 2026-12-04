# tools/topology-queries Specification

## Purpose
List a part's faces and edges, test rays through it, and select or mark what
a tool means, so agents pick geometry from data.
## Requirements
### Requirement: Listing faces
`list_faces` SHALL reply with `faces`, one entry for each face of the
active part's solid bodies. Each entry SHALL have:

- `id`;
- `body` (the body's name);
- `feature`: the feature that made the face;
- `type`: `plane`, `cylinder`, `cone`, `sphere`, `torus` or `freeform`;
- `area_mm2`;
- `point_mm`: a point that lies on the face, the same one each time while it
  stays on the face;
- `box_mm`: `[xmin, ymin, zmin, xmax, ymax, zmax]`.

The type-specific fields SHALL be:

- **plane**: `normal` (outward, unit length);
- **cylinder or cone**: `axis`, `axis_point_mm` and `radius_mm`, with a
  cone's radius taken at `axis_point_mm`; a cone also has
  `half_angle_deg`;
- **sphere**: `center_mm` and `radius_mm`;
- **torus**: `center_mm`, `axis`, `major_radius_mm` and
  `minor_radius_mm`.

A cylinder, cone, sphere or torus SHALL also have `role`:

- `hole` where the material is outside it;
- `boss` where the material is inside it;
- `fillet` where a fillet feature made it, or where it is a partial
  cylinder whose long edges are smooth.

A partial cylinder or cone SHALL have `angle_deg`, the angle it spans.

A freeform face SHALL have `curvature`, sampled at points on the face:

- `min_radius_mm`;
- `max_radius_mm`, left out where some curvature is zero;
- `shape`: `convex`, `concave`, `saddle`, `ridge`, `valley`, `flat` or
  `mixed`, from the signs of the Gaussian and mean curvature, with
  convex meaning curving away from the outward normal.

A freeform face whose samples all fit a plane, cylinder or sphere within
0.1 % SHALL be reported as that type, with its parameters and `fitted: true`.

Faces SHALL be listed in a fixed order: body, then the order of the
feature that made them, then type, then `point_mm`.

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
- **THEN** one face is listed, with `radius_mm` 3, `axis` `[0, ±1, 0]`,
  `role` `hole` and no `angle_deg` (it is a full wall)

#### Scenario: A boss and a fillet
- **WHEN** a Ø10 mm round boss stands on the block, and the block's four
  vertical edges are filleted 2 mm last in the tree
- **THEN** the boss's wall has `role` `boss`
- **AND** each fillet face has `role` `fillet`, `radius_mm` 2 and
  `angle_deg` 90

#### Scenario: A freeform face
- **WHEN** a part has a lofted face between two different curves
- **THEN** its `type` is `freeform` and `curvature` gives
  `min_radius_mm` and a `shape`

#### Scenario: Only the top
- **WHEN** it is called on the block with `side` `top`
- **THEN** only the face at y 10 is listed

### Requirement: Listing edges
`list_edges` SHALL reply with `edges`, one entry for each edge of the
active part's solid bodies. With `face` (a face id), it SHALL list only that
face's edges. Each entry SHALL have:

- `id`;
- `curve`: `line`, `circle`, `ellipse` or `other`;
- `length_mm`: the edge's true length, measured along a curve;
- `closed`: true for an edge with no ends, such as a full circle;
- `faces`: the ids of the faces it joins;
- `convexity`: `convex`, `concave` or `smooth`;
- `dihedral_deg`: the angle inside the material between its two faces,
  90 at a block's edge, 270 at an inside corner and 180 where the faces
  meet tangent.

An edge with ends SHALL have `start_mm` and `end_mm`. A line SHALL have a
unit `direction`. A circle or an arc SHALL have `center_mm`, `axis`,
`radius_mm` and `angle_deg`. A smooth edge SHALL have `tangent_chain`:
the ids of the edges tangent to it, end to end.

An edge that runs round a cylindrical face at one height SHALL be listed as
a circle even when SolidWorks stores it as another curve, with `fitted` true.
`create_thread` SHALL refuse to start from such an edge, with `error_type`
`invalid_input` and a message saying to start from the cylinder's other rim.

Optional filters SHALL keep one `curve` type and one `convexity`. The
reply SHALL also give `count`. Edges SHALL be listed in the same fixed
order as faces.

#### Scenario: A block's twelve edges
- **WHEN** it is called on the 40 × 10 × 40 mm block
- **THEN** `count` is 12, every `curve` is `line`, eight have `length_mm`
  40 and four have 10, and each lists two `faces`

#### Scenario: Inside corners
- **WHEN** a 10 mm wide slot 5 mm deep is cut across the block's top and
  `list_edges` is called with `convexity` `concave`
- **THEN** the two edges along the slot's floor are listed, each with
  `dihedral_deg` 270

#### Scenario: Every edge of a block is convex
- **WHEN** it is called on the plain block
- **THEN** all twelve edges have `convexity` `convex` and `dihedral_deg`
  90

#### Scenario: The edges of one face
- **WHEN** it is called with `face` set to the id of the top face
- **THEN** four edges are listed, each 40 mm long with y 10 at both ends

#### Scenario: A hole's rim
- **WHEN** the block has the Ø6 mm hole and the tool is called with
  `curve` `circle`
- **THEN** two edges are listed, each with `radius_mm` 3, `length_mm`
  18.85 (to two decimals), `closed` true and `angle_deg` 360

### Requirement: Ray hits
`list_ray_hits` SHALL take `origin` (`[x, y, z]` mm) and `direction` (a
non-zero vector). It SHALL reply with `hits`, in order of distance along
the ray from `origin`. Each hit SHALL have:

- `id`: the face's, or the edge's where the ray meets an edge;
- `point_mm`;
- `distance_mm`;
- `enters` or `exits`: whether the ray goes into the material there or
  out of it.

A ray that hits nothing SHALL reply with an empty `hits` and
`status: "success"`, not an error. A zero `direction` SHALL fail with
`invalid_input`. The tool SHALL leave the selection as it was.

#### Scenario: Straight down through the block
- **WHEN** it is called on the block with `origin` `[0, 50, 0]` and
  `direction` `[0, -1, 0]`
- **THEN** the first hit is the top face at `[0, 10, 0]`, 40 mm along,
  and it `enters`
- **AND** the second hit is the bottom face at `[0, 0, 0]`, and it
  `exits`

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

### Requirement: Showing points on the part
`set_point_marks` SHALL draw a small coloured cube on the active part for
each face and edge in `ids` and each `[x, y, z]` mm in `points`:

- a face: one blue mark at a point on it;
- an edge: a yellow mark at each end, and a green one at a circle's or an
  arc's centre. An edge with neither gets one yellow mark on it;
- a given point: one red mark.

The marks SHALL replace those shown before unless `append` is true. With
`clear: true`, and no ids or points, it SHALL remove them all.

It SHALL reply with `marks` (each with `shows`, `color`, `point_mm` and, for a
face or edge, its `id`) and `count`.

The marks SHALL NOT change the part: no feature, no body, nothing saved, and
nothing a later pick can select. Closing the document with `close_model` SHALL
remove them. If any id can't be resolved, the tool SHALL fail with
`invalid_input` and leave the marks as they were.

The part SHALL stay drawn while marks show, whatever is built on it.

#### Scenario: Confirm a face with the user
- **WHEN** it is called with the top face's id
- **THEN** one blue mark stands on the top face, `count` is 1, and
  `list_features` and `list_bodies` reply as before

#### Scenario: A hole's rim and a guess
- **WHEN** it is called with a full rim's id and `points` `[[0, 10, 0]]`
- **THEN** a green mark is at the rim's centre and a red one at the point

#### Scenario: Off again
- **WHEN** it is called with `clear: true`
- **THEN** no mark is left on the part

