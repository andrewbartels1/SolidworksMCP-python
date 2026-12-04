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
id it keeps the kind, the reference bytes, a point on the entity, the
feature that made it, and the document.

Numbers count up across the server, not per document, and are never reused
while it runs. Otherwise `F1` would exist in two parts at once.

The bytes alone don't identify an entity. The probe shows they stay the
same across a rebuild and an unrelated boss, but change when the face is
cut into, and on a Save As. The old bytes still resolve in both cases. So:

1. Equal bytes: it is that id.
2. Otherwise, the references already issued for this document are resolved
   and read again, once per listing at most, and the bytes compared again.
3. Otherwise, issue a new id.

The re-reading is passed in as a callable, which keeps the registry
testable without SolidWorks.

- **Rejected after the probe: a geometric signature with
  `IsSamePersistentID`.** A face that has been cut into has another area,
  so its signature would miss exactly the case that needs it.

### 3. Ids resolve against the active document

An id is resolved only in the document it was issued in, and only while
that document is active. Otherwise the error names the document it belongs
to. The check runs before SolidWorks is asked, because a reference can
resolve in the wrong part: the 2026 help for `GetPersistReference3` says
some "are general to all models and can be instantiated from all models".

A document is known by its creation date (`SummaryInfo`) and its title.
The probe shows the date survives a Save As and the title doesn't. So a
document with a known date is the known one when the titles agree, or when
the known title is no longer open.

- **Rejected: use the id if it resolves, whatever the document.** This was
  the first plan. Two parts built the same way may share references, so it
  could pick a face in the wrong part.
- **Rejected: keying ids by path.** It breaks on Save As and on unsaved
  documents.

### 4. When an id is refused

The probe shows `GetObjectByPersistReference3` gives no object and state 1
(`Invalid`) for a suppressed face and for one cut away alike, never the
documented 2 or 4. So the state can't tell the two apart. The refusal asks
instead whether the feature that made the entity is suppressed or rolled
back.

A **split** face is worse: it resolves, with state 0, to one of its pieces.
Using that piece would be a quiet guess. The id is refused as split when:

- the point it was listed with is no longer on the piece, but is still on
  the piece's surface, or for an edge on both its faces' surfaces; and
- the body has another piece there (for a face, made by the same feature).

An edge's own curve can't be asked: the second probe showed
`ICurve.GetClosestPointOn` stops at the edge's ends, just as
`IEdge.GetClosestPointOn` does. Surfaces run on.

A face that only shrank, or moved with its feature, keeps its id. So does
the piece that still holds the listed point: that is the piece the agent
was shown. The cost:
a face next to a coplanar face of the same feature can be refused when a
cut takes its listed point. Listing again gives a working id.

- **Dropped: `candidates`**, a list of similar faces in the refusal.
  Listing again gives the same choice with current ids.

### 5. One resolver for the existing tools

`SolidWorksEntityIdsMixin.entity_by_id` and `select_by_id` resolve an id
for every tool. An adapter method takes a point or an id in the one
argument (`Pick`), so no signature grows. The tools have `face_id` /
`edge_id` beside the point, and share one validator: exactly one of the two.

`add_fillet` and `add_chamfer` recognise `F<n>` and `E<n>` in
`edge_names` before trying the existing forms.

`create_hole` takes no `face_id` in this change. A Hole Wizard hole goes
where its face was picked, so an id alone says nothing about where the
hole goes. Queue item 44 (#290) rewrites that pick.

### 6. Classifying a face

The full algorithm and its sources are in
`openspec/research/topology-queries.md` §2.

- **Type.** The type comes from `ISurface.Identity` (`swSurfaceTypes_e`
  4001 to 4010). Analytic faces report their parameters from these
  members, whose layouts are confirmed by the 2026 help:
  - `PlaneParams`, 6 doubles;
  - `CylinderParams`, 7;
  - `ConeParams2`, 11, with the half angle in radians (`ConeParams` is
    obsolete);
  - `SphereParams`, 4;
  - `TorusParams`, 8.

  A torus `TorusParams` marks as self-intersecting ("apple" or "lemon") is
  reported with `self_intersecting: true`.
- **Orientation.** `IFace2.FaceInSurfaceSense` is **true when the face
  and surface normals are opposite**; the page calls the name "somewhat
  contradictory". A plane's normal comes from `IFace2.Normal`, which
  already points out of the material. Every normal and curvature read
  from the surface (`EvaluateAtPoint`) is flipped when the sense is true.
- **Role.** A cylinder, cone, sphere or torus gets a `role`, from the sign
  of *n* · *r*, the outward normal against the radial vector from the axis:
  - `hole`: concave;
  - `boss`: convex;
  - `fillet`: made by a fillet feature, or a cylinder wall under 180°
    with at least two smooth straight edges (decision 9). The probe shows
    `IsBlending` is false on a fillet.

  A partial wall reports the angle it spans, `angle_deg`, from its
  periodic u range. `IFace2.GetUVBounds` is never wider than the period,
  and a face across the seam has an upper u past the surface's maximum,
  so the span is *u*max − *u*min. UV values are read back with
  `IFace2.ReverseEvaluate`, which the help says is corrected for periodic
  surfaces.
- **Freeform faces** (spline, blend, offset, extruded, revolved
  surfaces) report a `curvature` summary. It comes from
  `EvaluateAtPoint` samples taken at display-triangle centroids, which
  always lie on the trimmed face: 16 spread from the largest triangle to
  the smallest, then 16 more round the tightest bend found. (The 16 largest
  alone lie where the face is flattest: the live demo gave 38.8 mm for a
  wall whose tightest radius is 16.7 mm.)
  - `min_radius_mm`, from the samples;
  - `max_radius_mm`;
  - `shape`, from the signs of the Gaussian and mean curvature (Besl & Jain's
    HK classes): `convex`, `concave`, `saddle`, `ridge`, `valley`, `flat`
    or `mixed`.

  A spline whose samples all fit a plane, cylinder or sphere within 0.1 % is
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
- **Parameters** (2026 layouts):
  - `LineParams`: root point and direction;
  - `CircleParams`: centre, axis and radius;
  - `GetEllipseParams`: centre, then the major radius and axis, then the
    minor radius and axis.

  A `TRIMMED` curve's base type comes from `IsLine` / `IsCircle`.

  SolidWorks can keep a hole's rim as a curve on a surface (`Identity` 3006;
  seen in the live demo on 2026-12-02, one rim of two). An edge that runs
  round a cylindrical face at one height is reported as a circle with the
  cylinder's radius, and `fitted: true`.
  `select_face_edges` uses the same check (`solidworks/edge_circles.py`), so
  it takes such a rim too. SolidWorks's Thread feature doesn't: it made
  nothing from one by id or by point, with or without an offset, in either
  direction (measured 2026-12-03), while the hole's other rim, a true circle,
  worked. `create_thread` therefore refuses it and names the way out.
- **Closed or open.** `closed` comes from `GetCurveParams3`, which the help
  says shows "if a circular edge is a complete circle or an arc", or from
  equal start and end points. A circle reports `angle_deg`, which is
  length over radius.
- **Faces.** The two faces come from `IEdge.GetTwoAdjacentFaces2`, each
  given its id.

### 8. Rays through `RayIntersections`

`list_ray_hits` calls `IModelDocExtension.RayIntersections`
(`IModelDoc2.RayIntersections` is obsolete) with:

- the part's solid bodies;
- one base point and one vector;
- `HighPrecision` true, as the help suggests near the ray's edge;
- a hit radius of 1e-7 m;
- an offset of 1e-6 m, which only edge and vertex hits use.

It then reads:

- `GetRayIntersectionsPoints`: per hit, the body index, ray index, hit
  type, x, y, z, then nx, ny, nz, nine doubles (2026 help);
- `GetRayIntersectionsTopology`: the face, edge or vertex per hit. The
  probe confirmed it lines up with the points hit by hit.

The options are `NORMALS | TOPOLS | ENTRY_EXIT` (7), from
`swRayPtsOpts_e`. `UNBLOCK` (8) only lets SolidWorks "respond while
waiting" and isn't used. The hit type (`swRayPtsResults_e`) gives `enters` or
`exits`, and whether the hit is on a face or an edge. So "where does a
hole drilled here leave the part" is the first `exits` hit.

Hits are sorted by distance along the ray, and only hits ahead of the
origin are kept.

- **Rejected for this tool: `SelectByRay`.** It selects, and only the
  first hit; a read-only list of every hit serves "what does this go
  through". Its 2026 page says it selects the entity "regardless of the
  viewing transform", unlike a coordinate `SelectByID2`, which is "prone
  to failure if the model view is altered". So it is the fix for
  `create_hole` (#290, queue item 44), noted there.

### 9. Convex, concave or smooth edges

Each edge between two faces reports `convexity` and `dihedral_deg`, the
angle inside the material: 90 at a block's edge, 270 at an inside corner,
180 where two faces meet tangent. This is the edge attribute of the
attributed adjacency graph (Joshi & Chang 1988) used in feature
recognition, and it is what "the outside edges" and "the inside corners"
mean.

The test runs at the edge's middle parameter:

1. Get the point and the curve's tangent: `IEdge.Evaluate2` at the
   middle of `GetCurveParams3`'s range with one derivative. The status
   double at the end of the array must unpack to 1.
2. Orient the tangent: negate it if `IEdge.IsParamReversed`, and again if
   `IEdge.EdgeInFaceSense(face 1)` is false. This gives *t₁*, the edge's
   direction in face 1's loop, in one call each, without walking coedges.
3. Take each face's outward normal there: `EvaluateAtPoint`, flipped by
   `FaceInSurfaceSense`.
4. If the normals are within 0.1° of each other, the edge is **smooth**.
5. Otherwise, the sign of (*n₁* × *n₂*) · *t₁* gives **convex** or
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

### 13. Point marks are temporary bodies

The user asked for this after seeing a script paint every reported point: it
lets them confirm what the agent picked. `IModeler.CreateBodyFromBox3` makes a
cube in memory and `IBody2.Display3` shows it, with
`swTempBodySelectOptionNone` so no pick can land on it. `IBody2.Hide` removes
it. Nothing enters the feature tree.

- A mark's side is 2 % of the part's bounding-box diagonal.
- While a mark shows, SolidWorks stops drawing the part when a feature is
  built. Waiting 4 s, `GraphicsRedraw2`, `WindowRedraw` and reading a face's
  triangles didn't bring it back; hiding the marks did, and it stayed when they
  were shown again (measured 2026-12-03). So after each operation that changed
  `GetUpdateStamp`, with no sketch open, they are hidden and shown again.
- The adapter holds each body, with the document it is shown in, until it is
  hidden. `close_model` hides them first, and `disconnect` drops them before
  COM is released.
- The colour says what the point is; there is no colour input.
- It is a tool, not an option on every picking tool. The live demos turn it on
  for their own picks with `live_demo.ps1 -ShowPoints`.

### 14. Layout

| Piece | Where |
| --- | --- |
| COM work | `adapters/solidworks/topology.py`, `SolidWorksTopologyMixin` |
| Pure helpers: type names, sorting hits, parsing the hit array, the role, HK and convexity maths | `adapters/topology_rules.py` |
| The registry | `adapters/entity_ids.py` |
| Point marks | `adapters/solidworks/point_marks.py`, `adapters/point_mark_rules.py` (pure) |
| The mock: a block, a hole and a cut | `adapters/mock_topology.py` |
| Adapter methods and parameter models | `base.py`, wrapped in `circuit_breaker.py` and `connection_pool.py` |
| The tools | `tools/topology.py`, family `topology`, in the core toolset |

The pattern follows `appearance.py` and `mock_appearance.py`.

## Risks / Trade-offs

- **Persistent references may not survive every edit.** SolidWorks may
  give back one piece when a feature splits a face. That is detected and
  refused with a reason, not a wrong pick. The live test checks the
  survival the spec promises: a later boss away from the face.
- **Listing a large part is slow.** That means hundreds of faces at several
  COM calls each. The cap and the filters bound it, and the reply says
  when it was cut.
- **Adapter changes in eleven existing tools.** Each gains an optional input,
  and the point path is untouched. Every existing test must pass unchanged,
  and each tool gets one id test.
- **The tool list grows by four tools and one family.** Each description
  stays within the 1,200-character limit, and the token count is
  regenerated.

## Probe answers

**Settled by the 2026 API help** (read 2026-12-02; research note §1–4):

- the parameter layouts;
- the ray-hit layout and options;
- the persistent-reference states and `swObjectEquality`;
- the `FaceInSurfaceSense` meaning;
- that reference bytes may change between rebuilds;
- that tracking ids end at a rebuild.

**Answered by the probe** (SolidWorks 2026, run by the user on 2026-12-02):

- **Bytes.** Unchanged by a rebuild and by a boss on the face. Changed when
  the face is cut into or split, and on a Save As; the old bytes still
  resolve in all those cases. Unsuppressing a feature brings back the same
  bytes.
- **Stale states.** State 1 and no object, for a suppressed face and a
  cut-away face alike. A split face resolves to one piece with state 0. So
  does a split straight edge; a hole's rim cut open gives no object
  (second probe, 2026-12-03).
- **Ray alignment.** The topology array lines up with the points. Hit type
  17 is a face going in, 33 a face coming out.
- **Curvature signs.** Positive on a boss (+0.2 for radius 5) and a fillet
  (+0.5 for radius 2), negative on a hole's wall (−0.333 for radius 3).
- **Convexity.** All twelve edges of a block convex at 90°; a slot's floor
  edges and a boss's base circle concave at 270°; a fillet's long edges
  smooth at 180°.
- **The document key.** The creation date survives a Save As; the title
  changes. An identical second part shares none of the first one's
  references.
