# Topology queries: research notes

For work-queue item 45, issue #294, change `topology-queries`. This note
covers:

- how to describe each kind of face and edge so an agent can pick one;
- how to classify curved and freeform faces;
- how to tell a convex edge from a concave one;
- how to name entities so the names survive edits.

It also says which SolidWorks API members to use for each.

Enum values are from this machine's type library (SolidWorks 2026, type
library 34.0, read with `get_api_enum`). Array layouts marked *probe* are
from the API help or common use and are confirmed by the change's probe
(task 1.1) before code relies on them.

**Which SolidWorks version.** Every link below points at the 2026 API
help. Three kinds of fact come from three places:

- **Enum values and member signatures** were read from this machine's
  SolidWorks 2026 type library, so they are 2026's.
- **Behaviour.** The 2026 help pages render only with JavaScript, and
  this machine has no offline copy, so they couldn't be read here. Three
  statements were read from older copies of the same pages, through
  search results (2017 to 2023):
  - the persistent-reference bytes "may change from rebuild to rebuild";
  - tracking ids last "until a rebuild";
  - the ray-hit layout.

  They must be checked against the 2026 pages and the probe before the
  code relies on them. Each is marked *older help*.
- **Array layouts** marked *probe* come from the API help or common use,
  and are confirmed by the change's probe (task 1.1).

## 1. Naming entities so the names survive edits

### The problem in the literature

Naming a face or an edge so that the name still means the same entity
after the model is edited is the **persistent naming problem**, also
called the **topological naming problem**.

- [Marcheix & Pierra (2002)](https://www.lias-lab.fr/publications/7550/2006-CAD-CAM-Marcheix.pdf)
  survey it.
- [Farjana & Han (2018)](https://researchers.mq.edu.au/en/publications/mechanisms-of-persistent-identification-of-topological-entities-i/)
  review the mechanisms.
- [Capoyleas et al. (1996)](https://www.cs.purdue.edu/cgvlab/www/resources/papers/Capoyleas-Computer_aided_design-1996-Generic_naming_in_generative.pdf)
  describe the main family, generative naming. It goes back to Kripac
  (1995): an entity is named by the feature that made it and by its
  neighbours.
- One of the [Springer chapters](https://link.springer.com/content/pdf/10.1007/978-0-387-35187-2_34.pdf)
  argues it isn't a well-defined mathematical problem at all. When a face
  is split in two, which half "is" the old face depends on what the user
  meant.
- Matching by geometry is the usual fallback when a name breaks:
  [Agbodan, Marcheix & Pierra (2003)](https://www.lias-lab.fr/publications/7076/2003-ICSMA-AGBODAN.pdf)
  match entities by type, geometry and neighbourhood.

What this means for us: no scheme survives every edit. The honest design
uses the CAD system's own naming, refuses when it breaks, and at most
*suggests* a geometric match. It never re-points an id without telling
the agent.

### What SolidWorks offers

| Mechanism | Lifetime | Use here |
| --- | --- | --- |
| `IModelDocExtension.GetPersistReference3` / `GetObjectByPersistReference3` | Rebuilds, saves, reopening ([help](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~GetPersistReference3.html), [example](https://help.solidworks.com/2026/English/api/sldworksapi/Get_Object_s_Persistent_Reference_ID_Example_VB.htm)) | **The id's backing store** |
| `IModelDocExtension.IsSamePersistentID` | n/a | **Comparing two references** |
| Tracking ids (`SetTrackingID`) | Until the next rebuild (*older help*; [2026 page](https://help.solidworks.com/2026/english/api/sldworksapiprogguide/Overview/Tracking_IDs.htm?id=1.4.70)); they follow a split face | Not usable: they don't survive a rebuild |
| `IFace2.SetFaceId` / `IEdge.SetId` | Stored on the entity | Not used: it writes to the user's model |
| `IFace2.GetFeature` | n/a | **A label**: which feature made the face |

Two facts change the first design:

1. **The bytes are not stable.** The help says the array's internal form
   "may change, possibly from rebuild to rebuild" (*older help*). So the registry must not
   find a known entity by comparing bytes alone. Equal bytes are a fast
   path; otherwise it asks `IsSamePersistentID`.
2. **The resolve states** (`swPersistReferencedObjectStates_e`) are
   `Ok` 0, `Invalid` 1, `Suppressed` 2 and `Deleted` 4. These are the stale
   reasons the spec gives.

### The algorithm

**Issuing ids.** Each listing assigns ids in a fixed order, so the first
listing reads naturally (`F1` is the first face of the first feature):
body, then the order of the feature that made the face, then type, then
the representative point rounded to 0.001 mm.

**Recognising a known entity.** For each entity listed:

1. Compute a cheap **signature**: kind, surface or curve type, area or
   length rounded to 1e-3, and the representative point rounded to
   0.01 mm.
2. If a known id has the same reference bytes, it is that id.
3. Otherwise, call `IsSamePersistentID` only against known ids of the
   same kind whose signature matches. Geometry that didn't change keeps
   its signature, so this is usually zero or one call.
4. Otherwise, issue a new id.

Without step 1, recognising n entities against m known ids costs n·m COM
calls. With it, the cost is about n.

**Resolving an id.** Call `GetObjectByPersistReference3`. If the state is
not `Ok`, refuse with the reason. On `Deleted`, the error may add
`candidates`: current entities with the same signature, best match first,
as suggestions only.

**Label.** Each entity also carries `feature`, the name of the feature
that made it (`IFace2.GetFeature`; an edge takes its first face's
feature). That is the generative name. It tells the agent "the top of
Boss-Extrude1", and it explains a stale id ("a later Cut-Extrude2 removed
it").

## 2. Classifying faces

### Analytic faces: read the type, then the parameters

`ISurface.Identity` returns `swSurfaceTypes_e`:

| Value | Name | Parameters | Reported |
| --- | --- | --- | --- |
| 4001 | `PLANE_TYPE` | `PlaneParams`: normal (3), root point (3) ([help](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~PlaneParams.html)) | `normal` |
| 4002 | `CYLINDER_TYPE` | `CylinderParams`: origin (3), axis (3), radius. *probe* | `axis`, `axis_point_mm`, `radius_mm` |
| 4003 | `CONE_TYPE` | `ConeParams`: origin (3), axis (3), radius, half-angle. *probe* | as a cylinder, plus `half_angle_deg` |
| 4004 | `SPHERE_TYPE` | `SphereParams`: centre (3), radius. *probe* | `center_mm`, `radius_mm` |
| 4005 | `TORUS_TYPE` | `TorusParams`: centre (3), axis (3), major and minor radius ([help](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~TorusParams.html)) | `center_mm`, `axis`, `major_radius_mm`, `minor_radius_mm` |
| 4006 | `BSURF_TYPE` | NURBS | sampled curvature, below |
| 4007 | `BLEND_TYPE` | a fillet surface (`ISurface.IsBlending`) | sampled curvature, and `role: "fillet"` |
| 4008 | `OFFSET_TYPE` | an offset of another surface | sampled curvature |
| 4009 | `EXTRU_TYPE` | a curve swept along a line | sampled curvature |
| 4010 | `SREV_TYPE` | a curve revolved about an axis | sampled curvature |

All parameter lengths are in metres. `FaceInSurfaceSense` says whether the
face's outward normal is the surface's normal or its reverse. The plane's
normal is flipped accordingly, and so is every curvature sign below.

### A cylinder is a hole, a boss or a fillet

The same cylinder surface can be the wall of a hole, the outside of a
boss, or a fillet. Agents need to tell these apart ("chamfer the hole's
rim", "fillet the outer edges"). Take a point *p* on the face, its outward
normal *n*, and the radial vector *r* from the axis to *p*:

- *n · r < 0*: the material is outside the cylinder, so it is a **hole**
  (concave);
- *n · r > 0*: a **boss** or shaft (convex).

The angle the face spans tells a full wall from a partial one. Cylinders
are periodic in u ([Parameterization](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~Parameterization.html)),
so `IFace2.GetUVBounds` gives the span directly:

- a span of 2π is a full cylinder;
- less is a partial one, reported as `angle_deg`.

A partial cylinder or a torus whose long edges are **smooth** (§3) is a
fillet. So is any face whose surface `IsBlending`. That is the rule-based
blend recognition the CAD literature uses
([FilletRec](https://arxiv.org/html/2511.05561v1) reviews it before its
learned version). It is enough for fillets SolidWorks made itself.

The same test gives a sphere or a torus `convex` or `concave`.

### Freeform faces: sample the principal curvatures

A non-analytic face (4006–4010) has no single radius. Its shape is read
from its principal curvatures *k₁* and *k₂*.

`ISurface.EvaluateAtPoint(x, y, z)` returns eleven doubles: the normal,
the two principal directions, then *k₁* and *k₂*
([help](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~EvaluateAtPoint.html)).

- *k₁* is the minimum normal curvature (largest radius) and *k₂* the
  maximum.
- A positive curvature means convex, with the centre of curvature on the
  side away from the normal.

The sampling algorithm:

1. **Sample points on the face**, not on the untrimmed surface. Take the
   centroids of the face's display triangles (`IFace2.GetTessTriangles`:
   nine floats per triangle, in metres,
   [help](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetTessTriangles.html)).
   A UV grid can fall in a trimmed-away hole; a triangle centroid can't.
   Use up to 16 centroids, spread by picking the largest triangles first.
   The triangles are for display only, and that is all they are used for
   here: choosing where to sample.
2. **Evaluate each sample** with `EvaluateAtPoint`. Flip the signs if the
   face is reversed in its surface.
3. **Summarise.** With *L* the part's bounding-box diagonal, a curvature
   counts as zero when |*k*|·*L* < 1e-6. Report:
   - `min_radius_mm`: 1 / max |*k*| over the samples. This is the
     smallest tool or fillet radius that fits.
     `ISurface.FindMinimumRadius` gives the exact minimum over UV bounds;
     use it where the probe shows it works, and keep the samples as the
     fallback.
   - `max_radius_mm`: 1 / min |*k*| (none if some *k* is zero).
   - `shape`, from the signs of the Gaussian curvature *K* = *k₁k₂* and the
     mean curvature *H* = (*k₁* + *k₂*)/2, the **HK classification** of
     Besl & Jain (1986), described in
     [Fisher's notes](https://homepages.inf.ed.ac.uk/rbf/CVonline/LOCAL_COPIES/CANTZLER1/node1.html):
     - *K* > 0 and *H* > 0: `convex`, a dome;
     - *K* > 0 and *H* < 0: `concave`, a dish;
     - *K* < 0: `saddle`;
     - *K* = 0 and *H* ≠ 0: `ridge` or `valley` (developable, cylinder-like);
     - both 0: `flat`;
     - differing signs across the samples: `mixed`.
4. **Promote near-analytic faces.** A spline face whose samples all agree
   within 0.1 % is reported with the analytic type it matches, flagged
   `fitted: true`. All *k* = 0 is a plane; *k₁* = 0 with *k₂* constant is a
   cylinder; *k₁* = *k₂* constant is a sphere. Imported STEP parts are
   full of these.

Koenderink & van Doorn's **shape index** *S* = (2/π)·atan((*k₂*+*k₁*)/(*k₂*−*k₁*))
and **curvedness** *C* = √((*k₁²*+*k₂²*)/2) are scale-free alternatives
([source](https://homepages.inf.ed.ac.uk/rbf/CVonline/LOCAL_COPIES/WORTHINGTON/node6.html)).
*S* is undefined on flat points. HK is used instead because its classes
read as words an agent can act on. *S* and *C* can be added to the reply
later if an agent needs a single number.

The cost is one `EvaluateAtPoint` per sample, and it applies only to
freeform faces. A block or a machined part has none, and an imported
freeform part is capped by the list's `limit`.

### A point on the face

`point_mm` must lie on the face, including on a ring (a face with a hole)
or an L-shaped face, where the bounding-box centre misses. Take the
centroid of the face's largest display triangle, then snap it to the face
with `IFace2.GetClosestPointOn`. The current `FaceInfo.center` (the box
centre) stays for the code that already uses it.

## 3. Classifying edges

### Curve type, length, closed or open

- **Type.** `ICurve.Identity` returns `swCurveTypes_e`: `LINE` 3001,
  `CIRCLE` 3002, `ELLIPSE` 3003, `INTERSECTION` 3004, `BCURVE` 3005,
  `SPCURVE` 3006, `CONSTPARAM` 3008, `TRIMMED` 3009.
- **Parameters.** A line's direction and a circle's centre, axis and
  radius come from `LineParams` / `CircleParams`, as `describe_edge`
  already does. An ellipse's come from `GetEllipseParams`.
- **True length.** Call `IEdge.GetCurveParams3` (after `GetCurve`) for
  the edge's parameter range `UMinValue`..`UMaxValue`, then
  `ICurve.GetLength3(UMin, UMax)`
  ([GetCurveParams3](https://help.solidworks.com/2026/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IEdge~GetCurveParams3.html),
  [GetLength3](https://help.solidworks.com/2026/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.ICurve~GetLength3.html)).
  GetLength3 measures the trimmed curve, not the base one. *probe*: the
  call order and the arguments.
- **Closed or open.** An edge with no vertices, or with equal start and
  end, is `closed`. A circular edge's arc angle is its length over its
  radius, reported as `angle_deg` (360 when closed).

### Convex, concave or smooth: the dihedral angle

An edge where two faces meet is **convex** (an outside corner of the
material), **concave** (an inside corner), or **smooth** (tangent, as at
the edge of a fillet). This is the edge attribute of Joshi & Chang's
**attributed adjacency graph** (1988), the basis of rule-based feature
recognition ([overview](https://en.wikipedia.org/wiki/Feature_recognition);
[recent use](https://arxiv.org/pdf/2604.26770)).

It is what an agent needs for:

- "fillet the outside edges": the convex ones;
- "the inside corners": the concave ones;
- "this tangent chain": the smooth ones, plus `IEdge.GetTangentEdges`.

The algorithm, at the edge's middle parameter:

1. Get the point *p* and the curve's unit tangent *t* (`IEdge.Evaluate2`
   at *u* = (UMin + UMax)/2).
2. Get the two faces and their coedges: `IEdge.GetTwoAdjacentFaces2`, and
   for each face the coedge on this edge (`IEdge.GetCoEdges`,
   `ICoEdge.GetLoop().GetFace()`). Make *t₁* = *t* if face 1's coedge
   runs with the edge (`ICoEdge.GetSense`), else −*t*.
3. Get each face's outward normal at *p*: `ISurface.EvaluateAtPoint`,
   flipped by `FaceInSurfaceSense`.
4. Classify:
   - if the angle between *n₁* and *n₂* is under 0.1°, the edge is
     **smooth**;
   - else it is **convex** when (*n₁* × *n₂*) · *t₁* > 0, otherwise
     **concave**.

   This sign test is the standard one, quoted in
   [this review](https://ar5iv.arxiv.org/html/2406.18543). Which way it
   points depends on the loop direction convention. SolidWorks runs a
   face's outer loop anticlockwise seen from outside. The probe checks
   the convention on a block (all twelve edges convex) and on a slot
   (its floor edges concave) before the code trusts it.
5. Report `convexity` and `dihedral_deg`, the angle inside the material:
   - a block's edge is 90 (convex);
   - an inside corner is 270 (concave);
   - a smooth edge is 180.

Edge filters then become one field: `list_edges` with `convexity:
"convex"`.

## 4. Ray hits

`IModelDocExtension.RayIntersections(bodies, base points, vectors,
options, hit radius, offset, high precision)` returns the hit count. The
results come from `IModelDoc2.GetRayIntersectionsPoints` and
`GetRayIntersectionsTopology`
([help](https://help.solidworks.com/2026/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IModelDoc2~GetRayIntersectionsPoints.html)).

- **Options** (`swRayPtsOpts_e`): `NORMALS` 1, `TOPOLS` 2, `ENTRY_EXIT` 4,
  `UNBLOCK` 8. Use 1 | 2 | 4 = 7. *probe*: whether `UNBLOCK` is needed to
  get the hits beyond the first.
- **Points**: per hit, the body index, ray index, hit type, x, y and z,
  then nx, ny and nz when `NORMALS` is set; nine doubles per hit. *older help*, *probe*.
- **Hit type** (`swRayPtsResults_e`, bit flags): `FACE` 1, `SILHOUETTE` 2,
  `EDGE` 4, `VERTEX` 8, `ENTER` 16, `EXIT` 32. Reported as `on` (face,
  edge or vertex) and `enters` / `exits`. "Where does a hole drilled here
  leave the part" is then the first `exits` hit.
- **Topology**: one entity per hit, in the same order. A hit on an edge
  gives an edge id.
- **Sorting.** Distance = (*p* − origin) · *d̂*. Keep hits at distance ≥
  −1e-9 m, and sort ascending. The hit radius is 1e-7 m. The offset is 0.

## 5. Tolerances

| Quantity | Tolerance | Why |
| --- | --- | --- |
| Same direction | \|cos\| > 0.999 | already used in `face_selection.py` |
| Point on a face | 0.1 mm | already used (`_ON_FACE_M`, #271) |
| Smooth edge | normals within 0.1° | SolidWorks's tangent edges are within 1e-6 rad; 0.1° also catches imported near-tangent edges |
| Zero curvature | \|k\|·L < 1e-6 | scale-free |
| Same radius across samples | 0.1 % | separates a true cylinder from a spline that only looks like one |

## 6. Sources

- Marcheix & Pierra, "A survey of the persistent naming problem", Solid
  Modeling 2002. Also [A persistent naming of shells (2006)](https://www.lias-lab.fr/publications/7550/2006-CAD-CAM-Marcheix.pdf).
- [Farjana & Han (2018), persistent identification review](https://researchers.mq.edu.au/en/publications/mechanisms-of-persistent-identification-of-topological-entities-i/)
- [Capoyleas, Chen & Hoffmann (1996), generic naming](https://www.cs.purdue.edu/cgvlab/www/resources/papers/Capoyleas-Computer_aided_design-1996-Generic_naming_in_generative.pdf)
- [Agbodan, Marcheix & Pierra (2003), topological entity matching](https://www.lias-lab.fr/publications/7076/2003-ICSMA-AGBODAN.pdf)
- [Topological naming is not well defined](https://link.springer.com/content/pdf/10.1007/978-0-387-35187-2_34.pdf)
- Besl & Jain (1986), HK classification; [Fisher, CVonline notes](https://homepages.inf.ed.ac.uk/rbf/CVonline/LOCAL_COPIES/CANTZLER1/node1.html)
- Koenderink & van Doorn (1992), shape index and curvedness; [notes](https://homepages.inf.ed.ac.uk/rbf/CVonline/LOCAL_COPIES/WORTHINGTON/node6.html)
- Joshi & Chang (1988), the attributed adjacency graph;
  [Feature recognition](https://en.wikipedia.org/wiki/Feature_recognition);
  [a set-based approach](https://ar5iv.arxiv.org/html/2406.18543);
  [FeatureFox](https://arxiv.org/pdf/2604.26770)
- [FilletRec (2025)](https://arxiv.org/html/2511.05561v1), on fillet
  recognition
- SolidWorks API help:
  - [EvaluateAtPoint](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~EvaluateAtPoint.html)
  - [TorusParams](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~TorusParams.html)
  - [PlaneParams](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~PlaneParams.html)
  - [Parameterization](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~Parameterization.html)
  - [GetTessTriangles](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetTessTriangles.html)
  - [GetCurveParams3](https://help.solidworks.com/2026/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IEdge~GetCurveParams3.html)
  - [GetLength3](https://help.solidworks.com/2026/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.ICurve~GetLength3.html)
  - [GetRayIntersectionsPoints](https://help.solidworks.com/2026/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IModelDoc2~GetRayIntersectionsPoints.html)
  - [GetPersistReference3](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~GetPersistReference3.html)
  - [Tracking IDs](https://help.solidworks.com/2026/english/api/sldworksapiprogguide/Overview/Tracking_IDs.htm?id=1.4.70)
