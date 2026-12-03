## Context

Faces and edges are found today by point, in several places:

- `FaceEdgeSelector` (`adapters/solidworks/face_selection.py`) lists every
  face of the active part's bodies as `FaceInfo`: normal, box, area and the
  `IFace2` handle. `face_at_point` takes the face whose closest point lies
  within 0.1 mm of the given point. `describe_edge` turns an `IEdge` into a
  dict, and `get_selected_entities` reuses it.
- `features._select_face_at_point` and `appearance.select_face_at` build on
  `FaceEdgeSelector`. `create_hole` instead selects with `SelectByID2` at a
  point along the view direction (#290). Threads and cosmetic threads find
  a circular edge at a point.
- `add_fillet` and `add_chamfer` take `edge_names` (a topology name, an
  `x,y,z` hint in metres, or `face:x,y,z`). Given none, they act on the
  current selection.

The live facts already recorded in `face_selection.py` apply here:

- every dispatch must be method-flagged;
- `IFace2.Normal` is `[0, 0, 0]` on a face that isn't flat;
- a full-circle edge has no vertices;
- `IEntity.Select4` needs a real `SelectData`.

All COM work runs through `_handle_com_operation` on the connect thread,
which pauses after each operation.

## Goals / Non-Goals

**Goals:**

- An agent can list a part's faces and edges with enough geometry to pick
  one without guessing coordinates, and can name it by a short id.
- An id names the same entity after later features, or is refused with a
  reason. It is never quietly moved to another entity.
- One resolver for ids, used by every tool that takes a face or edge, so
  ids work everywhere points do.
- A ray test, for "what is under this point" and "what does a hole through
  here go through".

**Non-Goals:**

- Assemblies: faces of components, and ids across components. Parts only;
  component faces come with queue item 51.
- Vertices and sketch entities. Sketch entities are queue item 46.
- Fixing `create_hole`'s view dependence (#290, queue item 44). This change
  gives `create_hole` a `face_id`, which is one fix for callers who use it.
  Item 44 fixes the `face_point` path.
- Surface bodies. Their faces come with queue item 48.

## Decisions

### 1. Short ids over persistent references

The server issues `F<n>` and `E<n>` and keeps each id's SolidWorks
persistent reference (`IModelDocExtension.GetPersistReference3`, a byte
array). It resolves the id with `GetObjectByPersistReference3` each time
the id is used.

- **Rejected: the persistent reference itself as the id.** It is a byte
  array of a hundred or more bytes, so base64 of it costs many tokens on
  every face of every list.
- **Rejected: face indexes.** `GetFaces` order changes whenever a feature
  is added.

### 2. The registry is pure Python, one per adapter

`adapters/entity_ids.py` holds `EntityIdRegistry`, with no COM in it. Per
id it keeps the kind (face or edge), the reference bytes and the document
title that issued it. It also keeps a reverse map from bytes to id, so
listing an entity again returns its id. Numbers count up per document and
are never reused while the server runs.

The PyWin32 adapter owns one registry. The mock owns its own, with fake
reference bytes.

If the probe (task 1.1) shows that the same face can return different bytes
after a rebuild, the registry falls back to `IsSamePersistentID` against the
ids of the same kind in that document before issuing a new id.

### 3. Ids resolve against the active document

An id is always resolved in the active document. If it resolves, it is
used, even if the document was renamed by Save As since. If it doesn't
resolve and the issuing title differs from the active one, the error says
the id belongs to that other document.

- **Rejected: keying ids by path.** It breaks on Save As and on unsaved
  documents.

### 4. Stale reasons come from SolidWorks's error code

`GetObjectByPersistReference3`'s `ErrorCode` maps to the reasons in
`tools/entity-ids`: removed, suppressed or rolled back, or invalid. The
enum's names and values are read with the type-library lookup that
`get_api_enum` uses, and recorded in the probe answers below.

### 5. One resolver for the ten tools

`FaceEdgeSelector` gains `face_by_id(id)` and `edge_by_id(id)`, which
return the dispatch the point path would have found.

Each of the ten tools' adapter methods takes an optional `face_id` or
`edge_id` (`edge_ids` for `sketch_convert_entities`), and resolves it
before its existing point code. Tool schemas share one validator:
exactly one of id and point.

`add_fillet` and `add_chamfer` recognise `F<n>` and `E<n>` in
`edge_names` before trying the existing forms.

### 6. Face types from `ISurface.Identity`

The type comes from `ISurface.Identity` (`swSurfaceTypes_e`, values read
from the type library in the probe).

- A plane's normal comes from `IFace2.Normal`, flipped if
  `IFace2.FaceInSurfaceSense` says the face is reversed.
- A cylinder's and a cone's axis and radius come from `CylinderParams` /
  `ConeParams`.
- `point_mm` comes from `IFace2.GetClosestPointOn` at the box centre, so
  it lies on the face even for a ring or an L-shaped face.

### 7. Edge length along the curve

`length_mm` is the true length, from `ICurve.GetLength3` between the
edge's parameters (`IEdge.GetCurveParams3`). `describe_edge`'s
straight-line length is kept for `get_selected_entities` as it is.

The two faces come from `IEdge.GetTwoAdjacentFaces2`, each given its id.

### 8. Rays through `RayIntersections`

`list_ray_hits` calls `IModelDoc2.RayIntersections` with the part's
solid bodies, one base point and one vector, then reads:

- `GetRayIntersectionsPoints`: a flat array per hit with the body index,
  ray index, hit type, point and normal; the layout is confirmed in the
  probe;
- `GetRayIntersectionsTopology`: the face per hit.

Hits are sorted by distance along the ray, and only hits ahead of the
origin are kept.

- **Rejected: `SelectByRay`.** It selects, and selects only the nearest
  hit; a read-only list of every hit serves "what does this go through"
  and leaves selection to `set_selection`.

### 9. Lists are capped

`list_faces` and `list_edges` take `limit` (default 200, at most 2000) and
reply `truncated: true` past it. Each entity costs several COM calls and
about 150 characters of reply. Filters are applied before the cap.

### 10. `set_selection`, not `select_entities`

The naming rule (`tools/tool-naming`) has no `select_` verb.
`select_feature` and `select_face_edges` are listed exceptions.
`set_selection` fits `set_` ("changes one value": the selection) without
widening the verb list.

### 11. Layout

| Piece | Where |
| --- | --- |
| COM work | `adapters/solidworks/topology.py`, `SolidWorksTopologyMixin` |
| Pure helpers: type names, sorting hits, parsing the hit array | `adapters/topology_rules.py` |
| The registry | `adapters/entity_ids.py` |
| The mock: a block, a hole and a cut | `adapters/mock_topology.py` |
| Adapter methods and parameter models | `base.py`, wrapped in `circuit_breaker.py` and `connection_pool.py` |
| The tools | `tools/topology.py`, family `topology`, in the core toolset |

The pattern follows `appearance.py` and `mock_appearance.py`.

## Risks / Trade-offs

- **Persistent references may not survive every edit.** SolidWorks may
  give a face a new identity when a feature splits it. That is the stale
  case, refused with a reason, not a wrong pick. The live test checks the
  survival the spec promises: a later boss away from the face.
- **Listing a large part is slow.** That means hundreds of faces at several
  COM calls each. The cap and the filters bound it, and the reply says
  when it was cut.
- **Adapter changes in ten existing tools.** Each gains an optional input,
  and the point path is untouched. Every existing test must pass unchanged,
  and each tool gets one id test.
- **The tool list grows by four tools and one family.** Each description
  stays within the 1,200-character limit, and the token count is
  regenerated.

## Probe answers

To be filled in from task 1.1, before the adapter is written:

- the `GetPersistReference3` bytes for one face before and after a rebuild
  and an unrelated feature: equal or not;
- `GetObjectByPersistReference3`'s error codes for a deleted and a
  suppressed face;
- the `GetRayIntersectionsPoints` layout per hit, and the options value
  that returns entry and exit hits;
- the `swSurfaceTypes_e` values from the type library.
