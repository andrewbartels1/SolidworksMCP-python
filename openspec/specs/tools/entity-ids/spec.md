# tools/entity-ids Specification

## Purpose
Short ids for a part's faces and edges, which keep naming the same entity
after later features and are refused once it is gone.
## Requirements
### Requirement: What an id is
A face id SHALL be `F` followed by a number, and an edge id SHALL be `E`
followed by a number. They are issued by `list_faces`, `list_edges` and
`list_ray_hits`.

Ids SHALL belong to one open document. An id is never reused for another
entity, in that document or any other, while the server runs. Listing an entity that
already has an id SHALL return the same id.

Behind each id the adapter SHALL keep the entity's SolidWorks persistent
reference, and SHALL resolve the id through it each time the id is used.
An id therefore names the same entity after a rebuild, after later
features, and after the document is saved and reopened while the server
runs.

#### Scenario: The same face, listed twice
- **WHEN** `list_faces` is called twice on an unchanged block
- **THEN** each face has the same id both times

#### Scenario: A later feature
- **WHEN** the top face of a block is listed as `F1`, then a boss is
  extruded from a sketch on the front face, and `list_faces` is called
  again
- **THEN** the top face is still `F1`, and the new faces get new ids

#### Scenario: Another document
- **WHEN** a face id from part A is used while part B is active
- **THEN** the call fails with `invalid_input` saying the id belongs to
  another document, and naming that document

### Requirement: A stale id is refused, not re-pointed
When an id's entity no longer exists, or can't be reached, the tool using
the id SHALL fail with `invalid_input` and SHALL change nothing. The
message SHALL name the id and the reason:

- a later feature removed or split the entity;
- the feature that made it is suppressed or rolled back;
- the id was never issued.

The message SHALL also say to list the faces or edges again. An id SHALL
never be resolved to a different, nearby entity.

When a later feature split the entity in two, SolidWorks resolves its
reference to one of the pieces. The id SHALL then be refused, unless that
piece still holds the point the id was listed with (`point_mm`).

Recognising an entity that already has an id SHALL NOT rely on the
reference bytes it was issued with, since SolidWorks may change them.

#### Scenario: A face cut away
- **WHEN** a block's top face is `F1`, then a cut removes the whole top
  layer, and `set_selection` is called with `F1`
- **THEN** the call fails with `invalid_input`: "F1 no longer exists: a
  later feature removed or split it; list the faces again"

#### Scenario: A face split in two
- **WHEN** a block's top face is `F1`, then a slot is cut across the whole
  top through F1's `point_mm`, and `create_sketch` is called with `face_id` `F1`
- **THEN** the call fails with `invalid_input` saying a later feature
  removed or split `F1`

#### Scenario: An id never issued
- **WHEN** `set_selection` is called with `F999`
- **THEN** the call fails with `invalid_input` naming `F999` as never
  issued

### Requirement: Ids where points are taken
Every tool that takes a single face or edge by a point SHALL also take it
by id, in a field next to the point field (`face_id` beside `face_point`,
`edge_id` beside `edge_point`). Exactly one of the two SHALL be given;
both or neither SHALL fail with `invalid_input`. A point SHALL behave
exactly as before this change.

The tools are:

- `create_sketch`, `create_reference_plane`, `set_appearance`,
  `get_appearance` and `get_section_properties`, by face;
- `add_edge_flange`, `add_cosmetic_thread` and `create_thread`, by edge;
- `sketch_convert_entities`, by face, and by edge with `edge_ids` beside
  `edge_points`.

`create_hole` takes a point only, because the point is the hole's position.

`add_fillet` and `add_chamfer` SHALL accept an id as an entry of
`edge_names`: an edge id rounds or chamfers that edge, and a face id does
every edge bounding that face, as `face:x,y,z` does.

An id of the wrong kind SHALL fail with `invalid_input` saying which kind
the field takes, for example an edge id given as `face_id`.

#### Scenario: A sketch on a face by id
- **WHEN** `create_sketch` is called with the block's top face id
- **THEN** the sketch is on the face at y 10, as with `face_point`
  `[0, 10, 0]`

#### Scenario: A point still works
- **WHEN** `create_sketch` is called with `face_point` and no `face_id`
- **THEN** it behaves exactly as before

#### Scenario: Both given
- **WHEN** `set_appearance` is called with both `face_point` and
  `face_id`
- **THEN** it fails with `invalid_input`: give one of them

