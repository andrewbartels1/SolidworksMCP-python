# Topology queries: research notes

For work-queue item 45, issue #294, change `topology-queries`. This note
covers:

- how to name faces and edges so the names survive edits;
- how to describe and classify faces, including curved and freeform ones;
- how to describe edges and tell convex from concave;
- how to cast rays into the part.

For each, it names the SolidWorks API members to use.

## Where the facts come from

**SolidWorks 2026 API help, read 2026-12-02.** 70 pages were read: the
programming-guide topics *Tracking IDs*, *Persistent Reference IDs*,
*Selection Criteria*, *Selection Lists*, *Tessellation and Edges*,
*Accessing Bodies in Body Folders* and *Accessing Selections that Define
Features*, plus every API member and enum named below.

The help site renders in the browser, but each page carries its topic in
its embedded page data (`__NEXT_DATA__` → `pageProps.helpContentData`), so
the text was read from there without running a browser.

- Quotes below are short excerpts.
- Each member links to its 2026 page.
- Nothing here is from an older help version.

**This machine's SolidWorks 2026 type library** (34.0, read with
`get_api_enum` and `lookup_api_method`). The member signatures and the
enum values come from here, and they match the 2026 help.

**Marked *probe*.** Behaviour the 2026 help doesn't state. The change's
probe (task 1.1) settles these before code relies on them.

Help links use the form
`https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.<Interface>~<Member>.html`,
written below as [Interface.Member].

## 1. Naming entities so the names survive edits

### The problem in the literature

Naming a face or an edge so that the name still means the same entity
after the model is edited is the **persistent naming problem**, also
called the **topological naming problem**.

- [Marcheix & Pierra (2002)](https://www.lias-lab.fr/publications/7550/2006-CAD-CAM-Marcheix.pdf)
  survey it.
- [Farjana & Han (2018)](https://researchers.mq.edu.au/en/publications/mechanisms-of-persistent-identification-of-topological-entities-i/)
  review the mechanisms.
- [Capoyleas, Chen & Hoffmann (1996)](https://www.cs.purdue.edu/cgvlab/www/resources/papers/Capoyleas-Computer_aided_design-1996-Generic_naming_in_generative.pdf)
  describe the main family, generative naming. It goes back to Kripac
  (1995): an entity is named by the feature that made it and by its
  neighbours.
- One [Springer chapter](https://link.springer.com/content/pdf/10.1007/978-0-387-35187-2_34.pdf)
  argues it isn't a well-defined problem at all. When a face splits in
  two, which half "is" the old face depends on what the user meant.
- Matching by geometry is the usual fallback when a name breaks:
  [Agbodan, Marcheix & Pierra (2003)](https://www.lias-lab.fr/publications/7076/2003-ICSMA-AGBODAN.pdf).

What this means for us: no scheme survives every edit. Use the CAD
system's own naming, refuse when it breaks, and at most *suggest* a
geometric match.

### What SolidWorks 2026 offers

The *Tracking IDs* guide page compares four mechanisms in one paragraph:

> The lifetime of a tracking ID is from the time of its creation until a
> rebuild of the model. Attributes, persistent IDs, and safe entities have
> longer lifetimes. Persistent IDs exist across SOLIDWORKS sessions, and
> safe entities continue to exist after a rebuild.

It also says tracking ids propagate through a split ("both faces inherit
the tracking ID of the original face") "while attributes, persistent IDs,
and safe entities do not".

| Mechanism | Lifetime (2026 help) | Use here |
| --- | --- | --- |
| Persistent reference ([IModelDocExtension.GetPersistReference3], [IModelDocExtension.GetObjectByPersistReference3]) | across rebuilds and sessions; not through a split | **The id's backing store** |
| [IModelDocExtension.IsSamePersistentID] | n/a | **Comparing two references** |
| Safe entity ([IEntity.GetSafeEntity], [IEntity.IsSafe]) | "continues to be valid after rebuilds" until the entity is deleted; this session only | Not needed: the reference already covers it |
| Tracking id (`SetTrackingID`) | until the next rebuild; follows splits | Not usable: gone after a rebuild |
| `IFace2.SetFaceId` / `IEdge.SetId` | stored on the entity | Not used: it writes to the user's model |
| [IFace2.GetFeature] | n/a | **A label**: "only the oldest feature from the face is returned" |

What the 2026 pages settle:

1. **The bytes are not a key.** From [IModelDocExtension.GetPersistReference3]:

   > The internal representations of the return value array may change,
   > possibly from rebuild to rebuild, or more likely, from one release of
   > SOLIDWORKS to the next, but their usage in finding the correct entity
   > will be consistent across rebuilds and SOLIDWORKS releases.

   So the registry stores the bytes and resolves through them, but never
   finds a known entity by comparing bytes alone.
2. **Comparing two references.** [IModelDocExtension.IsSamePersistentID]
   returns `swObjectEquality`: `swObjectNotSame` 0, `swObjectSame` 1,
   `swObjectUnsupported` 2 ("unable to determine"). Unsupported is
   treated as not the same, so a new id is issued. That costs a duplicate
   id, never a wrong one. Two live faces can also be compared with
   [IFace2.IsSame].
3. **The resolve states** are a **bitmask**,
   `swPersistReferencedObjectStates_e`: `Ok` 0, `Invalid` 1, `Suppressed`
   2, `Deleted` 4.
   [IModelDocExtension.GetObjectByPersistReference3] says "The
   swPersistReferencedObject_Suppressed and swPersistReferencedObject_Deleted
   enumerators only apply to references of topological entities". Faces
   and edges are topological, so both apply. The same page warns that the
   objects it returns "are often features". The resolver therefore checks
   it got back a face or an edge, and refuses as `Invalid` otherwise.
4. **A split ends the id.** A persistent reference does not follow a split
   face. A face split in two comes back `Deleted`, or as one half; the
   probe checks which. Either way the agent lists the faces again. This
   matches the literature: a split has no single right answer.

### The algorithm

**Issuing ids.** Each listing assigns ids in a fixed order, so the first
listing reads naturally (`F1` is the first face of the first feature):
body, then the order of the feature that made the face, then type, then
the representative point rounded to 0.001 mm.

**The signature** is used to pick candidates and to suggest matches:

- kind;
- surface or curve type;
- area or length, rounded to 0.1 %;
- the representative point, rounded to 0.01 mm.

The bounding box is **not** part of it. [IFace2.GetBox] says its values
"are approximate and should not be used for comparison or calculation
purposes. Furthermore, the bounding box may vary after rebuilding the
model." [IFace2.GetArea] is also "an approximate value", so area is
rounded relatively, not to a fixed number of decimals.

**Recognising a known entity.** For each entity listed:

1. Equal bytes to a known id: it is that id (the fast path).
2. Otherwise, `IsSamePersistentID` against known ids of the same kind and
   signature only. Unchanged geometry keeps its signature, so this is
   usually zero or one call.
3. Otherwise, issue a new id.

**Resolving an id.** Call `GetObjectByPersistReference3`, check the state
bits, then check the type. If the state is not `Ok`, refuse with the
reason. On `Deleted`, the reply may add `candidates`: current entities
with a matching signature, offered as suggestions only.

## 2. Describing and classifying faces

### Orientation first

- [IFace2.FaceInSurfaceSense] returns **true when the face's normal and
  the surface's normal point in opposite directions**. The page itself
  calls the name "somewhat contradictory". Faces' normals "are directed
  away from the body material"; surfaces' normals may point either way.
- [IFace2.Normal] is already the face's normal (outward) for a planar face,
  and `0,0,0` for any other face, so a plane's normal needs no flip.
- Anything read from the **surface** is flipped when `FaceInSurfaceSense`
  is true: [ISurface.EvaluateAtPoint]'s normal and both curvature signs.

### Analytic faces: read the type, then the parameters

[ISurface.Identity] returns `swSurfaceTypes_e`. The layouts below are from
the 2026 pages, with lengths in metres:

| Value | Name | Parameters | Reported |
| --- | --- | --- | --- |
| 4001 | `PLANE_TYPE` | [ISurface.PlaneParams]: normal (3), root point (3) | `normal` (from `IFace2.Normal`) |
| 4002 | `CYLINDER_TYPE` | [ISurface.CylinderParams]: origin (3), axis (3), radius | `axis`, `axis_point_mm`, `radius_mm` |
| 4003 | `CONE_TYPE` | [ISurface.ConeParams2], 11 doubles: origin (3), axis (3), radius, half angle **in radians**, reference direction (3). `ConeParams` is obsolete. | as a cylinder, plus `half_angle_deg` |
| 4004 | `SPHERE_TYPE` | [ISurface.SphereParams]: centre (3), radius | `center_mm`, `radius_mm` |
| 4005 | `TORUS_TYPE` | [ISurface.TorusParams]: centre (3), axis (3), major radius (centre to the tube's centre), minor radius (the tube's) | `center_mm`, `axis`, `major_radius_mm`, `minor_radius_mm` |
| 4006 | `BSURF_TYPE` | NURBS | sampled curvature, below |
| 4007 | `BLEND_TYPE` | a blend ([ISurface.IsBlending] true) | sampled curvature, and `role: "fillet"` |
| 4008 | `OFFSET_TYPE` | an offset of another surface | sampled curvature |
| 4009 | `EXTRU_TYPE` | a curve swept along a line | sampled curvature |
| 4010 | `SREV_TYPE` | a curve revolved about an axis | sampled curvature |

`TorusParams` also flags self-intersecting tori:

- **apple**: the major radius is positive and no more than the minor
  radius;
- **lemon**: the major radius is negative and the sum of the radii is
  positive.

These come out of tight fillets on small bosses. They are reported as
`type: "torus"` with `self_intersecting: true`, not as errors.

### A cylinder is a hole, a boss or a fillet

The same cylinder surface can be a hole's wall, a boss's outside, or a
fillet. Take a point *p* on the face, its outward normal *n*, and the
radial vector *r* from the axis to *p*:

- *n · r < 0*: material outside the cylinder, so a **hole** (concave);
- *n · r > 0*: a **boss** (convex).

The normal *n* is the surface normal from [ISurface.EvaluateAtPoint],
flipped by `FaceInSurfaceSense`.

**The span.** [IFace2.GetUVBounds] gives the face's u range. Cylinders
are periodic in u. The 2026 page states that the face's box "can never be
larger than the period", and that a face straddling the seam has an upper
u greater than the surface's maximum. So the span is just
*u*max − *u*min:

- 2π means a full wall;
- less is a partial wall, reported as `angle_deg`.

[IFace2.ReverseEvaluate] returns "corrected UV parameters for periodic
surfaces", unlike `ISurface.ReverseEvaluate`, so it is the one used.

**A fillet** is:

- a face whose surface `IsBlending`; or
- a partial cylinder or torus whose two long edges are **smooth** (§3).

This is rule-based blend recognition. [FilletRec](https://arxiv.org/html/2511.05561v1)
reviews it before its learned method, and it is enough for fillets
SolidWorks made. The same *n · r* test makes a sphere or torus `convex`
or `concave`.

### Freeform faces: sample the principal curvatures

[ISurface.EvaluateAtPoint] returns eleven doubles:

- the surface normal;
- the first and second principal directions;
- the first and second principal curvatures.

The page says:

> Principal Curvature 1 is the minimum normal curvature at the point
> (largest radius). Principal Curvature 2 is the maximum normal curvature
> at the point. … A positive curvature by convention implies a centre of
> curvature on the side pointed away from by the surface normal (convex).

The algorithm:

1. **Sample points on the face**, not on the untrimmed surface. Take the
   centroids of the face's display triangles ([IFace2.GetTessTriangles]:
   nine floats per triangle, in metres). A UV grid can land in a
   trimmed-away hole; a triangle centroid can't. Use up to 16, largest
   triangles first. The page says the triangles "are intended for graphics
   display purposes". They are used here only to choose where to sample;
   every measured value comes from `EvaluateAtPoint` at the point snapped
   onto the face with [IFace2.GetClosestPointOn]. That call returns five
   doubles, x, y, z, u and v; only one point is returned even when
   several tie.
2. **Evaluate each sample** with `EvaluateAtPoint`. Flip the normal and
   both curvatures when `FaceInSurfaceSense` is true.
3. **Summarise.** With *L* the part's bounding-box diagonal, a curvature
   counts as zero when |*k*|·*L* < 1e-6. Report:
   - `min_radius_mm`: 1 / max |*k*|;
   - `max_radius_mm`: 1 / min |*k*|, left out when some *k* is zero;
   - `shape`, Besl & Jain's (1986) **HK classes**
     ([notes](https://homepages.inf.ed.ac.uk/rbf/CVonline/LOCAL_COPIES/CANTZLER1/node1.html)),
     from the Gaussian curvature *K* = *k₁k₂* and the mean curvature
     *H* = (*k₁*+*k₂*)/2:

     | Signs | Shape |
     | --- | --- |
     | *K* > 0, *H* > 0 | `convex` |
     | *K* > 0, *H* < 0 | `concave` |
     | *K* < 0 | `saddle` |
     | *K* = 0, *H* > 0 | `ridge` |
     | *K* = 0, *H* < 0 | `valley` |
     | *K* = 0, *H* = 0 | `flat` |
     | differing across the samples | `mixed` |
4. **Promote near-analytic faces.** A spline whose samples all agree within
   0.1 % is reported as the analytic type it matches, with `fitted: true`:
   - all *k* = 0: a plane;
   - *k₁* = 0 and *k₂* constant: a cylinder;
   - *k₁* = *k₂*, constant: a sphere.

   Imported STEP parts are full of these.

[ISurface.FindMinimumRadius] would give the exact minimum radius over a
UV box. It is **not** the main route. Its radius, location and UV outputs
are in/out VARIANTs holding arrays of `IMathPoint` dispatches, which
late-bound pywin32 marshals poorly (the CLAUDE.md runbook's pass-by-ref
pitfalls). The probe tries it on a fillet face. If it works it refines
`min_radius_mm`; otherwise the samples stand.

Koenderink & van Doorn's (1992) shape index and curvedness are
scale-free alternatives
([notes](https://homepages.inf.ed.ac.uk/rbf/CVonline/LOCAL_COPIES/WORTHINGTON/node6.html)).
The shape index is undefined on flat points. HK's classes are words an
agent can act on, so they are used instead.

### A point on the face

`point_mm` must lie on the face, including on a ring or an L-shaped face,
where the bounding-box centre misses (and [IFace2.GetBox] is only
approximate anyway). Take the centroid of the face's largest display
triangle and snap it with [IFace2.GetClosestPointOn].

## 3. Describing edges

### Curve type, parameters, length

| What | Member (2026 page) | Layout |
| --- | --- | --- |
| Type | [ICurve.Identity] → `swCurveTypes_e` | `LINE` 3001, `CIRCLE` 3002, `ELLIPSE` 3003, `INTERSECTION` 3004, `BCURVE` 3005, `SPCURVE` 3006, `CONSTPARAM` 3008, `TRIMMED` 3009. For `TRIMMED`, `IsLine` / `IsCircle` / `IsBcurve` give the base type. |
| Line | [ICurve.LineParams] | root point (3), direction (3) |
| Circle | [ICurve.CircleParams] | centre (3), axis (3), radius |
| Ellipse | [ICurve.GetEllipseParams] | centre (3), major radius, major axis (3), minor radius, minor axis (3) |
| Range | [IEdge.GetCurveParams3] → [ICurveParamData](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurveParamData_members.html) | `StartPoint`, `EndPoint`, `UMinValue`, `UMaxValue`, `Sense`, `CurveType`. "You must call IEdge::GetCurve" first. |
| Length | [ICurve.GetLength3] between `UMinValue` and `UMaxValue` | "the length of the holding (e.g., trimmed) curve and not the base curve" |
| Faces | [IEdge.GetTwoAdjacentFaces2] | two faces, or "one face and NULL" on a sheet body's boundary |
| Tangent chain | [IEdge.GetTangentEdges] | the edges tangent to this one |

`GetCurveParams3` "can determine if a circular edge is a complete circle
or an arc". So `closed` comes from it, or from equal start and end points.
An arc's `angle_deg` is its length over its radius.

### Convex, concave or smooth: the dihedral angle

An edge where two faces meet is:

- **convex**: an outside corner of the material;
- **concave**: an inside corner;
- **smooth**: tangent, as at a fillet's edge.

This is the edge attribute of Joshi & Chang's attributed adjacency graph
(1988), the basis of rule-based feature recognition
([overview](https://en.wikipedia.org/wiki/Feature_recognition);
[recent use](https://arxiv.org/pdf/2604.26770)). It is what "fillet the
outside edges" and "the inside corners" mean.

The 2026 pages give everything the test needs:

1. **The point and the curve's tangent.** [IEdge.Evaluate2] at
   *u* = (UMin + UMax)/2 with one derivative returns the point, the first
   derivative, and a packed status double. The lower long is 1 for
   success.
2. **The edge's own direction.** [IEdge.IsParamReversed] is true when "as
   the parameter increases, the corresponding point on the edge moves from
   the end of the edge to the start". If so, negate the tangent.
3. **The edge's direction in face 1's loop.** [IEdge.EdgeInFaceSense] on face 1
   is true when the edge and the loop on that face run the same way. If
   false, negate again. This gives *t₁*. It is one call, simpler than
   walking coedges ([ICoEdge.GetSense] gives the same thing per coedge).
4. **The outward normals.** For both faces at the point:
   [ISurface.EvaluateAtPoint]'s normal, flipped by `FaceInSurfaceSense`.
5. **Classify.**
   - The normals within 0.1° of each other: **smooth**.
   - Otherwise, (*n₁* × *n₂*) · *t₁* > 0: **convex**, else **concave**.

   This is the standard sign test
   ([set-based approach](https://ar5iv.arxiv.org/html/2406.18543)). Its
   direction depends on the loop convention, so the probe fixes the sign
   on a block (all twelve edges convex) and a slot (its floor edges
   concave). If the block comes out all concave, the comparison flips.
6. **The dihedral angle.** `dihedral_deg` is the angle inside the
   material: 180 − ∠(*n₁*, *n₂*) for a convex edge, 180 + ∠ for a concave
   one, and 180 for a smooth one. A block's edge is 90 and an inside
   corner 270.

An edge with only one face, on a sheet body's boundary, has no convexity.
This change lists solid bodies only, so it doesn't arise yet.

## 4. Ray hits

[IModelDocExtension.RayIntersections] (bodies, base points, vectors,
options, hit radius, offset, high precision) returns the number of hits.
`IModelDoc2.RayIntersections` is obsolete; the only difference is the
`HighPrecision` argument.

**Options** (`swRayPtsOpts_e`, bitmask):

| Value | Name | Meaning (2026 enum page) |
| --- | --- | --- |
| 1 | `NORMALS` | normals in the output |
| 2 | `TOPOLS` | the entities hit |
| 4 | `ENTRY_EXIT` | whether the ray was entering or exiting |
| 8 | `UNBLOCK` | "Allow the system to respond while waiting" |

So 1 | 2 | 4 = 7. `UNBLOCK` is about responsiveness, not about getting more
hits, and isn't used.

**Points.** [IModelDoc2.GetRayIntersectionsPoints], per hit:

- `BodyIndex`;
- `RayIndex`;
- `IntersectionType`;
- x, y and z;
- nx, ny and nz, present when `NORMALS` is set.

That makes nine doubles with normals. `IntersectionType` is an OR of
`swRayPtsResults_e`: `FACE` 1, `SILHOUETTE` 2 (grazing), `EDGE` 4,
`VERTEX` 8, `ENTER` 16 and `EXIT` 32. `ENTER` and `EXIT` appear only
with `ENTRY_EXIT`.

**Topology.** [IModelDoc2.GetRayIntersectionsTopology] returns entities
"only … if the swRayPtsOptsTOPOLS option was specified", one per hit.
Whether each hit is a face, an edge or a vertex comes from
`IntersectionType`. The page says topology "can be coordinated with the
hit point using the BodyIndex". *probe*: the two arrays align hit by hit
in the same order.

**Hit radius and precision.** `HitRadius` is a cylinder radius, used
"mainly in grazing cases". `Offset` matters only for edge and vertex hits
("Entry and exit for faces can be computed and does not require an
offset"). The page notes that the ray's profile is a polygon, and that
"experimentation with HighPrecision is recommended". So: `HighPrecision`
true, a hit radius of 1e-7 m, and an offset of 1e-6 m.

**Sorting.** Distance = (*p* − origin) · *d̂*. Keep hits at distance
≥ −1e-9 m, and sort ascending.

### `SelectByRay`, and the `create_hole` fault (#290)

[IModelDocExtension.SelectByRay] "selects the first entity of the
specified type that is intersected by a ray". Its remarks matter for queue
item 44:

> The difference between this method and the now obsolete
> IModelDoc2::SelectByRay method is that if you call
> IModelDocExtension::SelectByRay … and then rerun that macro or
> application, the original entity is successfully selected regardless of
> the viewing transform.

The same page notes that a `SelectByID2` recorded on coordinates is
"prone to failure if the model view is altered", which is #290's fault
exactly. Further points:

- For faces, the ray radius is ignored, and "a cylinder of an infinitely
  small radius is used".
- `RayRadius` must be ≤ 2.9 m.
- `Append` *toggles* an entity that is already selected.

So item 44 can select the hole's face by a ray along the face's normal
through `face_point`, with no dependence on the view.

## 5. Tolerances

| Quantity | Tolerance | Why |
| --- | --- | --- |
| Same direction | \|cos\| > 0.999 | already used in `face_selection.py` |
| Point on a face | 0.1 mm | already used (`_ON_FACE_M`, #271) |
| Smooth edge | normals within 0.1° | SolidWorks's tangent edges are within 1e-6 rad; 0.1° also catches imported near-tangent edges |
| Zero curvature | \|k\|·L < 1e-6 | scale-free |
| Same radius across samples | 0.1 % | separates a true cylinder from a spline that only looks like one |
| Area in the signature | 0.1 % relative | `GetArea` is approximate |

## 6. Sources

**SolidWorks 2026 API help**, read 2026-12-02:

- Programming guide:
  - [Tracking IDs](https://help.solidworks.com/2026/english/api/sldworksapiprogguide/Overview/Tracking_IDs.htm?id=1.4.70)
  - [Persistent Reference IDs](https://help.solidworks.com/2026/english/api/sldworksapiprogguide/Overview/Persistent_Reference_IDs.htm?id=1.4.45)
  - [Tessellation and Edges](https://help.solidworks.com/2026/english/api/sldworksapiprogguide/Overview/Tessellation_and_Edges.htm?id=1.4.67)
  - [Selection Criteria](https://help.solidworks.com/2026/english/api/sldworksapiprogguide/Overview/Selection_Criteria.htm?id=1.4.52)
- Members:
  - IModelDocExtension: [GetPersistReference3](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~GetPersistReference3.html), [GetObjectByPersistReference3](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~GetObjectByPersistReference3.html), [IsSamePersistentID](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~IsSamePersistentID.html), [RayIntersections](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~RayIntersections.html), [SelectByRay](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~SelectByRay.html)
  - IModelDoc2: [GetRayIntersectionsPoints](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDoc2~GetRayIntersectionsPoints.html), [GetRayIntersectionsTopology](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDoc2~GetRayIntersectionsTopology.html)
  - ISurface: [EvaluateAtPoint](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~EvaluateAtPoint.html), [Identity](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~Identity.html), [PlaneParams](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~PlaneParams.html), [CylinderParams](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~CylinderParams.html), [ConeParams2](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~ConeParams2.html), [SphereParams](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~SphereParams.html), [TorusParams](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~TorusParams.html), [IsBlending](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~IsBlending.html), [FindMinimumRadius](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~FindMinimumRadius.html)
  - IFace2: [FaceInSurfaceSense](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~FaceInSurfaceSense.html), [Normal](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~Normal.html), [GetUVBounds](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetUVBounds.html), [ReverseEvaluate](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~ReverseEvaluate.html), [GetTessTriangles](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetTessTriangles.html), [GetClosestPointOn](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetClosestPointOn.html), [GetBox](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetBox.html), [GetArea](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetArea.html), [GetFeature](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetFeature.html), [IsSame](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~IsSame.html)
  - IEdge: [GetCurveParams3](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~GetCurveParams3.html), [Evaluate2](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~Evaluate2.html), [IsParamReversed](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~IsParamReversed.html), [EdgeInFaceSense](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~EdgeInFaceSense.html), [GetTwoAdjacentFaces2](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~GetTwoAdjacentFaces2.html), [GetTangentEdges](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~GetTangentEdges.html)
  - ICurve: [Identity](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~Identity.html), [LineParams](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~LineParams.html), [CircleParams](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~CircleParams.html), [GetEllipseParams](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~GetEllipseParams.html), [GetLength3](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~GetLength3.html)
  - Other: [ICoEdge.GetSense](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICoEdge~GetSense.html), [IEntity.GetSafeEntity](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEntity~GetSafeEntity.html), [IEntity.IsSafe](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEntity~IsSafe.html)
- Enums:
  - [swPersistReferencedObjectStates_e](https://help.solidworks.com/2026/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swPersistReferencedObjectStates_e.html)
  - [swObjectEquality](https://help.solidworks.com/2026/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swObjectEquality.html)
  - [swRayPtsOpts_e](https://help.solidworks.com/2026/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swRayPtsOpts_e.html)
  - [swRayPtsResults_e](https://help.solidworks.com/2026/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swRayPtsResults_e.html)
  - [swSurfaceTypes_e](https://help.solidworks.com/2026/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swSurfaceTypes_e.html)
  - [swCurveTypes_e](https://help.solidworks.com/2026/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swCurveTypes_e.html)

**Literature:**

- Marcheix & Pierra, "A survey of the persistent naming problem" (2002);
  [A persistent naming of shells (2006)](https://www.lias-lab.fr/publications/7550/2006-CAD-CAM-Marcheix.pdf)
- [Farjana & Han (2018)](https://researchers.mq.edu.au/en/publications/mechanisms-of-persistent-identification-of-topological-entities-i/)
- [Capoyleas, Chen & Hoffmann (1996)](https://www.cs.purdue.edu/cgvlab/www/resources/papers/Capoyleas-Computer_aided_design-1996-Generic_naming_in_generative.pdf)
- [Agbodan, Marcheix & Pierra (2003)](https://www.lias-lab.fr/publications/7076/2003-ICSMA-AGBODAN.pdf)
- [Topological naming is not well defined](https://link.springer.com/content/pdf/10.1007/978-0-387-35187-2_34.pdf)
- Besl & Jain (1986), HK classification;
  [Fisher, CVonline](https://homepages.inf.ed.ac.uk/rbf/CVonline/LOCAL_COPIES/CANTZLER1/node1.html)
- Koenderink & van Doorn (1992), shape index;
  [notes](https://homepages.inf.ed.ac.uk/rbf/CVonline/LOCAL_COPIES/WORTHINGTON/node6.html)
- Joshi & Chang (1988), attributed adjacency graph;
  [Feature recognition](https://en.wikipedia.org/wiki/Feature_recognition);
  [a set-based approach](https://ar5iv.arxiv.org/html/2406.18543);
  [FeatureFox](https://arxiv.org/pdf/2604.26770)
- [FilletRec (2025)](https://arxiv.org/html/2511.05561v1)

[IModelDocExtension.GetPersistReference3]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~GetPersistReference3.html
[IModelDocExtension.GetObjectByPersistReference3]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~GetObjectByPersistReference3.html
[IModelDocExtension.IsSamePersistentID]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~IsSamePersistentID.html
[IModelDocExtension.RayIntersections]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~RayIntersections.html
[IModelDocExtension.SelectByRay]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDocExtension~SelectByRay.html
[IModelDoc2.GetRayIntersectionsPoints]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDoc2~GetRayIntersectionsPoints.html
[IModelDoc2.GetRayIntersectionsTopology]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDoc2~GetRayIntersectionsTopology.html
[IEntity.GetSafeEntity]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEntity~GetSafeEntity.html
[IEntity.IsSafe]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEntity~IsSafe.html
[IFace2.GetFeature]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetFeature.html
[IFace2.IsSame]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~IsSame.html
[IFace2.GetBox]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetBox.html
[IFace2.GetArea]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetArea.html
[IFace2.FaceInSurfaceSense]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~FaceInSurfaceSense.html
[IFace2.Normal]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~Normal.html
[IFace2.GetUVBounds]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetUVBounds.html
[IFace2.ReverseEvaluate]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~ReverseEvaluate.html
[IFace2.GetTessTriangles]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetTessTriangles.html
[IFace2.GetClosestPointOn]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~GetClosestPointOn.html
[ISurface.Identity]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~Identity.html
[ISurface.PlaneParams]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~PlaneParams.html
[ISurface.CylinderParams]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~CylinderParams.html
[ISurface.ConeParams2]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~ConeParams2.html
[ISurface.SphereParams]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~SphereParams.html
[ISurface.TorusParams]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~TorusParams.html
[ISurface.IsBlending]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~IsBlending.html
[ISurface.EvaluateAtPoint]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~EvaluateAtPoint.html
[ISurface.FindMinimumRadius]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISurface~FindMinimumRadius.html
[ICurve.Identity]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~Identity.html
[ICurve.LineParams]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~LineParams.html
[ICurve.CircleParams]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~CircleParams.html
[ICurve.GetEllipseParams]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~GetEllipseParams.html
[ICurve.GetLength3]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~GetLength3.html
[IEdge.GetCurveParams3]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~GetCurveParams3.html
[IEdge.Evaluate2]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~Evaluate2.html
[IEdge.IsParamReversed]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~IsParamReversed.html
[IEdge.EdgeInFaceSense]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~EdgeInFaceSense.html
[IEdge.GetTwoAdjacentFaces2]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~GetTwoAdjacentFaces2.html
[IEdge.GetTangentEdges]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEdge~GetTangentEdges.html
[ICoEdge.GetSense]: https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICoEdge~GetSense.html
