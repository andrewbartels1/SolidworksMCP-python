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
- a geometric **signature**: type, area or length (rounded to 0.1 %,
  because `IFace2.GetArea` is "an approximate value"), and the
  representative point rounded to 0.01 mm. The bounding box is left out:
  `IFace2.GetBox`'s values "should not be used for comparison" and "may
  vary after rebuilding";
- the issuing document: a key that identifies it while it is open, and its
  title for messages.

Numbers count up across the server, not per document, and are never reused
while it runs. Otherwise `F1` would exist in two parts at once.

The bytes are **not** a reliable key. The 2026 help for
`GetPersistReference3` says their internal form "may change, possibly from
rebuild to rebuild … but their usage in finding the correct entity will be
consistent across rebuilds and SOLIDWORKS releases" (research note §1).
So recognising an entity already listed has three steps:

1. Equal bytes: it is that id. This is the fast path.
2. Otherwise, call `IsSamePersistentID`, but only against known ids of the
   same kind and signature. Unchanged geometry keeps its signature, so this
   is usually zero or one COM call per entity, not one per known id. It
   returns `swObjectEquality`: `NotSame` 0, `Same` 1, `Unsupported` 2.
   `Unsupported` counts as not the same, which costs a duplicate id, never
   a wrong one.
3. Otherwise, issue a new id.

The registry decides which candidates to compare. The COM comparison is
passed in as a callable, which keeps the registry testable without
SolidWorks.

The PyWin32 adapter owns one registry. The mock owns its own, with fake
reference bytes.

### 3. Ids resolve against the active document

An id is resolved only in the document it was issued in, and only while
that document is active. Otherwise the error names the document it belongs
to. The check runs before SolidWorks is asked, because a reference can
resolve in the wrong part: the 2026 help for `GetPersistReference3` says
some "are general to all models and can be instantiated from all models".

The document's key has to survive a Save As. The probe shows which value
does: the creation date (`SummaryInfo`), or `ISldWorks.IsSame` on the
document itself.

- **Rejected: use the id if it resolves, whatever the document.** This was
  the first plan. Two parts built the same way may share references, so it
  could pick a face in the wrong part.
- **Rejected: keying ids by path.** It breaks on Save As and on unsaved
  documents.

### 4. Stale reasons come from SolidWorks's error code

`GetObjectByPersistReference3`'s `ErrorCode` is
`swPersistReferencedObjectStates_e`, a **bitmask** (2026 help and type
library). Its page says the Suppressed and Deleted values "only apply to
references of topological entities", which faces and edges are. It also
warns that the objects it returns "are often features", so the resolver
checks it got back a face or an edge, and refuses as `Invalid` otherwise.

| Code | Name | Reason given |
| --- | --- | --- |
| 0 | `Ok` | resolved |
| 1 | `Invalid` | never valid here; perhaps another document's |
| 2 | `Suppressed` | suppressed or rolled back |
| 4 | `Deleted` | a later feature removed it |

The 2026 *Tracking IDs* page says persistent ids, unlike tracking ids, do
not follow a face that a later feature **splits**. The probe shows whether
a split face comes back `Deleted` or as one half. Either way the agent is
told to list the faces again.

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
  - `fillet`: the surface `IsBlending`, or a partial cylinder or torus
    whose long edges are smooth (decision 9).

  A partial wall reports the angle it spans, `angle_deg`, from its
  periodic u range. `IFace2.GetUVBounds` is never wider than the period,
  and a face across the seam has an upper u past the surface's maximum,
  so the span is *u*max − *u*min. UV values are read back with
  `IFace2.ReverseEvaluate`, which the help says is corrected for periodic
  surfaces.
- **Freeform faces** (spline, blend, offset, extruded, revolved
  surfaces) report a `curvature` summary. It comes from up to 16
  `EvaluateAtPoint` samples taken at display-triangle centroids, which
  always lie on the trimmed face:
  - `min_radius_mm`, from the samples. `ISurface.FindMinimumRadius` is
    exact, but returns arrays of `IMathPoint` through in/out VARIANTs,
    which late-bound pywin32 marshals poorly. The probe tries it; it only
    refines the sampled value;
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
  probe confirms it lines up with the points hit by hit.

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

**Settled by the 2026 API help** (read 2026-12-02; research note §1–4):

- the parameter layouts;
- the ray-hit layout and options;
- the persistent-reference states and `swObjectEquality`;
- the `FaceInSurfaceSense` meaning;
- that reference bytes may change between rebuilds;
- that tracking ids end at a rebuild.

To be filled in from task 1.2, for what the help doesn't state:

- **Bytes.** Whether a face's reference bytes actually change across a
  rebuild and an unrelated feature on 2026, which sets how often the
  `IsSamePersistentID` path runs.
- **Stale states.** The state for a face a cut removed, one whose feature
  is suppressed, and one a later feature split.
- **Ray alignment.** That the ray topology array lines up with the points
  hit by hit.
- **Curvature signs.** `EvaluateAtPoint`'s signs, after the sense flip, on
  a boss, a hole's wall and a fillet. Whether `FindMinimumRadius` can be
  called from late-bound pywin32.
- **The document key.** What stays the same across a Save As, and whether
  a second, identical part shares the first one's references.
- **The convexity sign.** A block's twelve edges and a slot's floor
  edges.
