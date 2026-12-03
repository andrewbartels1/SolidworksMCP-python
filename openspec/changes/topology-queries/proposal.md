## Why

Agents pick faces and edges by guessing coordinates (`face_point`,
`edge_point`, `edge_names` as `x,y,z`), and nothing lets them ask the part
which faces and edges it has. A guess that misses fails, and a guess that
lands on a neighbouring face builds the wrong feature (#290 is one case).
The selection manager is also one of the least-covered parts of the COM API:
4 of its 61 members are used. This is work-queue item 45, issue #294. It
comes first among the COM-coverage packages because every later package
needs a reliable way to name geometry.

## What Changes

- **`list_faces`**: every face of the active part's solid bodies, each with
  an id, its body, its surface type (plane, cylinder, cone, sphere, torus,
  other), area, the normal of a plane or the axis and radius of a cylinder
  or cone, a point on it, and its bounding box. Optional filters: a body, a
  surface type, and a side (`+y`, `top`, ...).
- **`list_edges`**: every edge, or the edges of one face, each with an id,
  its curve type (line, circle, other), length, end points, a line's
  direction, a circle's centre, axis and radius, and the ids of the two
  faces it joins. Optional filters: a face id and a curve type.
- **`list_ray_hits`**: the faces a ray from a point along a direction
  passes through, in order along the ray, each with its id and the hit
  point in mm. Read-only; nothing is selected.
- **`set_selection`**: select faces and edges by id (replace or add to the
  selection), so `add_fillet` and `add_chamfer`, which act on the current
  selection when given no edges, act on exactly those entities. Or clear
  the selection.
- **`set_point_marks`**: show coloured marks on the part at faces, edges and
  points, so the user can confirm what the agent means, and remove them.
- **Ids that survive a rebuild.** An id is short (`F3`, `E12`). The server
  maps it to the entity's SolidWorks persistent reference, so it still
  names the same face after later features. An id whose face a later feature
  removed is refused with a plain reason ("F3 no longer exists: a later
  feature removed it; list the faces again"), never silently re-pointed.
- **Ids accepted where points are.** Every tool that takes one face or edge
  by a point also takes its id: `create_sketch`, `create_reference_plane`,
  `add_edge_flange`, `add_cosmetic_thread`, `create_thread`,
  `set_appearance`, `get_appearance`, `get_section_properties` and
  `sketch_convert_entities`; `add_fillet` and `add_chamfer` accept ids in
  `edge_names`. A point keeps working exactly as before.
- Five new tools, beta until their live demo.

## Capabilities

### New Capabilities

- `tools/topology-queries`: `list_faces`, `list_edges`, `list_ray_hits`,
  `set_selection` and `set_point_marks`.
- `tools/entity-ids`: what an id is, how long it lives, how a stale id is
  refused, and the rule that every tool taking a face or edge by point also
  takes it by id.

### Modified Capabilities

None. The tools that gain an id input keep their requirements; the rule
that adds the input lives in `tools/entity-ids`.

## Impact

- **COM and adapter code**, with the COM-threading and late-binding risk
  CLAUDE.md describes:
  - a new adapter module `adapters/solidworks/topology.py`, using
    `IBody2.GetFaces`, `IFace2` (`GetSurface`, `GetArea`, `GetBox`,
    `Normal`, `GetEdges`), `ISurface` (`Identity`, `PlaneParams`,
    `CylinderParams`), `IEdge`, `IModelDoc2.RayIntersections` with
    `GetRayIntersectionsPoints` / `GetRayIntersectionsTopology`, and
    `IModelDocExtension.GetPersistReference3` /
    `GetObjectByPersistReference3`;
  - every call goes through `_handle_com_operation` on the connect thread;
  - new non-abstract methods in `adapters/base.py`, with wrappers in
    `circuit_breaker.py` and `connection_pool.py`;
  - a mock in `adapters/mock_topology.py`;
  - the existing `FaceEdgeSelector` (`face_selection.py`) gains id
    resolution, so the tools that take points resolve ids in one place.
- A new tool module, `tools/topology.py`. The nine tools listed above gain an
  optional id field next to their point field.
- Docs: a tool-catalog page, counts, the skill's selection guidance, the
  CHANGELOG.
- Tests mirror `src`. A live test, `tests/live/test_live_sw_topology.py`.
