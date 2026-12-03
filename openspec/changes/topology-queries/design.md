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
id it keeps:

- the kind (face or edge);
- the reference bytes;
- a geometric **signature**: type, area or length, and the representative
  point, rounded;
- the issuing document's title.

Numbers count up per document and are never reused while the server runs.

The bytes are **not** a reliable key. SolidWorks's help says their internal
form "may change, possibly from rebuild to rebuild" (research note §1).
So recognising an entity already listed has three steps:

1. Equal bytes: it is that id. This is the fast path.
2. Otherwise, call `IsSamePersistentID`, but only against known ids of the
   same kind and signature. Unchanged geometry keeps its signature, so this
   is usually zero or one COM call per entity, not one per known id.
3. Otherwise, issue a new id.

The registry decides which candidates to compare. The COM comparison is
passed in as a callable, which keeps the registry testable without
SolidWorks.

The PyWin32 adapter owns one registry. The mock owns its own, with fake
reference bytes.

### 3. Ids resolve against the active document

An id is always resolved in the active document. If it resolves, it is
used, even if the document was renamed by Save As since. If it doesn't
resolve and the issuing title differs from the active one, the error says
the id belongs to that other document.

- **Rejected: keying ids by path.** It breaks on Save As and on unsaved
  documents.

### 4. Stale reasons come from SolidWorks's error code

`GetObjectByPersistReference3`'s `ErrorCode` is
`swPersistReferencedObjectStates_e`, read from the type library:

| Code | Name | Reason given |
| --- | --- | --- |
| 0 | `Ok` | resolved |
| 1 | `Invalid` | never valid here; perhaps another document's |
| 2 | `Suppressed` | suppressed or rolled back |
| 4 | `Deleted` | a later feature removed it |

On `Deleted`, the refusal adds `candidates`: current entities with the
same signature, best first. This is a geometric match in the manner of
Agbodan, Marcheix & Pierra (2003). It is offered as a suggestion only and
never used on its own.

### 5. One resolver for the ten tools

`FaceEdgeSelector` gains `face_by_id(id)` and `edge_by_id(id)`, which
return the dispatch the point path would have found.

Each of the ten tools' adapter methods takes an optional `face_id` or
`edge_id` (`edge_ids` for `sketch_convert_entities`), and resolves it
before its existing point code. Tool schemas share one validator:
exactly one of id and point.

`add_fillet` and `add_chamfer` recognise `F<n>` and `E<n>` in
`edge_names` before trying the existing forms.

### 6. Classifying a face

The full algorithm and its sources are in
`openspec/research/topology-queries.md` §2.

- **Type.** The type comes from `ISurface.Identity` (`swSurfaceTypes_e`
  4001 to 4010). Analytic faces (plane, cylinder, cone, sphere, torus)
  report their parameters from `PlaneParams` ... `TorusParams`. Every
  normal and curvature sign is corrected by `FaceInSurfaceSense`.
- **Role.** A cylinder, cone, sphere or torus gets a `role`, from the sign
  of *n* · *r*, the outward normal against the radial vector from the axis:
  - `hole`: concave;
  - `boss`: convex;
  - `fillet`: the surface `IsBlending`, or a partial cylinder or torus
    whose long edges are smooth (decision 9).

  A partial wall reports the angle it spans, `angle_deg`, from its
  periodic u range (`GetUVBounds`).
- **Freeform faces** (spline, blend, offset, extruded, revolved
  surfaces) report a `curvature` summary. It comes from up to 16
  `EvaluateAtPoint` samples taken at display-triangle centroids, which
  always lie on the trimmed face:
  - `min_radius_mm`, using `ISurface.FindMinimumRadius` where the probe
    shows it works;
  - `max_radius_mm`;
  - `shape`, from the signs of the Gaussian and mean curvature (Besl & Jain's
    HK classes): `convex`, `concave`, `saddle`, `ridge`, `valley`, `flat`
    or `mixed`.

  A spline whose samples all fit one analytic type within 0.1 % is
  reported as that type, with `fitted: true`. Imported STEP parts are full
  of these.
- **`point_mm`** is the centroid of the face's largest display triangle,
  snapped onto the face with `GetClosestPointOn`. Unlike the bounding-box
  centre, it lies on a ring or an L-shaped face.
- **`feature`** names the feature that made the face (`IFace2.GetFeature`).
  It is the face's generative name ("the top of Boss-Extrude1") and the
  explanation when its id goes stale.

- **Rejected: the shape index as the output.** Koenderink & van Doorn's
  shape index is one number, undefined on flat points. HK's classes are
  words an agent can act on.

### 7. Describing an edge

- **Curve.** The type comes from `ICurve.Identity` (`swCurveTypes_e`;
  3001 line, 3002 circle, 3003 ellipse, the rest reported as `other`).
- **Length.** `length_mm` is the true length, from `ICurve.GetLength3`
  between `IEdge.GetCurveParams3`'s `UMinValue` and `UMaxValue`.
  `describe_edge`'s straight-line length stays for
  `get_selected_entities` as it is.
- **Closed or open.** `closed` means no vertices, or the same start and
  end. A circle reports `angle_deg`, which is length over radius.
- **Faces.** The two faces come from `IEdge.GetTwoAdjacentFaces2`, each
  given its id.

### 8. Rays through `RayIntersections`

`list_ray_hits` calls `IModelDoc2.RayIntersections` with the part's
solid bodies, one base point and one vector, then reads:

- `GetRayIntersectionsPoints`: per hit, the body index, ray index, hit
  type, point and normal, nine doubles; the layout is confirmed in the
  probe;
- `GetRayIntersectionsTopology`: the face, edge or vertex per hit.

The options are `NORMALS | TOPOLS | ENTRY_EXIT` (7), from
`swRayPtsOpts_e`. The hit type (`swRayPtsResults_e`) gives `enters` or
`exits`, and whether the hit is on a face or an edge. So "where does a
hole drilled here leave the part" is the first `exits` hit.

Hits are sorted by distance along the ray, and only hits ahead of the
origin are kept.

- **Rejected: `SelectByRay`.** It selects, and selects only the nearest
  hit; a read-only list of every hit serves "what does this go through"
  and leaves selection to `set_selection`.

### 9. Convex, concave or smooth edges

Each edge between two faces reports `convexity` and `dihedral_deg`, the
angle inside the material: 90 at a block's edge, 270 at an inside corner,
180 where two faces meet tangent. This is the edge attribute of the
attributed adjacency graph (Joshi & Chang 1988) used in feature
recognition, and it is what "the outside edges" and "the inside corners"
mean.

The test runs at the edge's middle parameter:

1. Take the edge's tangent, oriented by face 1's coedge sense.
2. Take each face's outward normal there.
3. If the normals are within 0.1° of each other, the edge is **smooth**.
4. Otherwise, the sign of (*n₁* × *n₂*) · *t₁* gives **convex** or
   **concave**.

The loop-direction convention that fixes the sign is checked in the probe
on a block (all convex) and a slot (its floor edges concave). `list_edges`
filters on `convexity`. A smooth edge also lists its tangent chain
(`IEdge.GetTangentEdges`) as `tangent_chain`, a list of ids, so "fillet
this whole rounded loop" is one call.

### 10. A fixed listing order

Faces and edges are listed, and first given ids, in this order:

1. body;
2. the order of the feature that made them;
3. type;
4. the representative point.

So `F1` reads as the first face of the first feature, and two listings of
the same model print in the same order.

### 11. Lists are capped

`list_faces` and `list_edges` take `limit` (default 200, at most 2000) and
reply `truncated: true` past it. Each entity costs several COM calls and
about 150 characters of reply. Filters are applied before the cap.

### 12. `set_selection`, not `select_entities`

The naming rule (`tools/tool-naming`) has no `select_` verb.
`select_feature` and `select_face_edges` are listed exceptions.
`set_selection` fits `set_` ("changes one value": the selection) without
widening the verb list.

### 13. Layout

| Piece | Where |
| --- | --- |
| COM work | `adapters/solidworks/topology.py`, `SolidWorksTopologyMixin` |
| Pure helpers: type names, sorting hits, parsing the hit array, the role, HK and convexity maths | `adapters/topology_rules.py` |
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

The enum values are already read from the type library (research note,
§2–4). To be filled in from task 1.1, before the adapter is written:

- the `GetPersistReference3` bytes for one face before and after a rebuild
  and an unrelated feature: equal or not;
- `GetObjectByPersistReference3`'s error codes for a deleted and a
  suppressed face;
- the `GetRayIntersectionsPoints` layout per hit, and the options value
  that returns entry and exit hits;
- the `CylinderParams`, `ConeParams` and `SphereParams` layouts;
- `EvaluateAtPoint`'s curvature signs on a boss and on a hole's wall;
  whether `FindMinimumRadius` works on a fillet face;
- the convexity sign: a block's twelve edges and a slot's floor edges;
- whether `UNBLOCK` is needed for hits beyond the first.
