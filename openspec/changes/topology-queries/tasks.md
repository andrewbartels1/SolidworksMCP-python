## 1. Probe

- [x] 1.1 Read the 2026 API help for every member, enum and guide topic
      the design relies on (2026-12-02; listed in the research note). The research note is
      rebuilt from them, and the design is corrected:
      - `ConeParams2`;
      - the `FaceInSurfaceSense` meaning;
      - the box left out of the signature;
      - the persistent-reference states are a bitmask;
      - `swObjectEquality`;
      - `UNBLOCK` dropped;
      - `EdgeInFaceSense` for convexity;
      - `FindMinimumRadius` demoted to an optional refinement.
- [x] 1.2 A probe script, run by the user on SolidWorks 2026 with
      approval (no destructive steps). On a 40 × 10 × 40 mm block with a
      Ø6 mm hole, a Ø10 mm boss, a slot and a 2 mm fillet, record in
      design.md "Probe answers" what the help doesn't state:
      - whether the reference bytes change across a rebuild and an
        unrelated feature;
      - the resolve state for a face that was cut away, suppressed, or
        split;
      - that the ray topology lines up with the points;
      - the curvature signs on the boss, the hole and the fillet;
      - the convexity sign on the block's edges and the slot's floor
        edges;
      - what identifies a document across a Save As, and whether an
        identical second part shares the first one's references.
- [x] 1.3 Revise design.md if the probe says otherwise

## 2. Ids

- [x] 2.1 `adapters/entity_ids.py`: `EntityIdRegistry`. It issues `F<n>` /
      `E<n>`, maps bytes to id and back, keeps the issuing document, and parses an id into its kind. No COM.
- [x] 2.2 Tests: the same bytes give the same id, numbers are never
      reused, a malformed id is refused, and a wrong-kind id is refused

## 3. Adapter: the four operations

- [x] 3.1 `base.py`: parameter models and non-abstract `list_faces`,
      `list_edges`, `list_ray_hits` and `set_selection`. Wrappers in
      `circuit_breaker.py` and `connection_pool.py`.
- [x] 3.2 `adapters/topology_rules.py`, pure maths with no COM:
      - surface- and curve-type names;
      - the hit-array parser and sorting hits along the ray;
      - the side filter (reusing `face_selection.side_vector`);
      - a cylinder's role from n · r;
      - the HK shape class and the curvature summary from samples;
      - fitting a freeform face to an analytic type;
      - convexity and the dihedral angle from two normals and a tangent;
      - the listing order;
      - the cap.

      Each gets table tests (research note §2–5).
- [x] 3.3 `adapters/solidworks/topology.py`: `SolidWorksTopologyMixin`
      with the four operations, every call through `_handle_com_operation`.
      Faces and edges reuse `FaceEdgeSelector`.
- [x] 3.4 Mock: `adapters/mock_topology.py`, the mock's box bodies: six
      faces and twelve edges each, ray hits, an id that goes stale with its
      body. Mixed into `MockSolidWorksAdapter`, with its own tests.

## 4. Adapter: ids where points are taken

- [x] 4.1 `entity_by_id` and `select_by_id`, with the stale reasons and the
      split check
- [x] 4.2 The optional `face_id` / `edge_id` (`edge_ids`) on the adapter
      methods behind `create_sketch`, `create_reference_plane`,
      `set_appearance`, `get_appearance`,
      `get_section_properties`, `add_edge_flange`, `add_cosmetic_thread`,
      `create_thread` and `sketch_convert_entities` (`create_hole` is left to
      queue item 44). Ids in `edge_names`
      for `add_fillet` and `add_chamfer`.
- [x] 4.3 The same ids in the mock, as its own step: each of those mock
      methods accepts the id and resolves it through the mock registry,
      with tests
- [x] 4.4 Every existing test passes unchanged, which shows the point
      paths are untouched

## 5. Tools

- [x] 5.1 `tools/topology.py`: `list_faces`, `list_edges`, `list_ray_hits`
      and `set_selection`. Strict schemas, no try/except, failures through
      `require_success` / `InvalidInputError`.
- [x] 5.2 One shared validator, "exactly one of id and point", and the id
      fields on the nine tools' schemas, with descriptions that say an id
      comes from `list_faces` / `list_edges`
- [x] 5.3 Register the tools. Family `topology` in the core toolset.
      Support level beta. MCP hints (read-only for the three lists).
      Error-classifier rules for a stale id if the existing rules don't
      already give `invalid_input`.
- [x] 5.4 Descriptions within 1,200 characters. Regenerate the progress
      files and the tool-list size.

## 6. Tests

- [x] 6.1 Unit tests mirroring src, with 100% coverage, ruff and mypy
      clean
- [x] 6.2 Live test `tests/live/test_live_sw_topology.py`:
      - the block's six faces and twelve edges against its dimensions;
      - every edge convex at 90°;
      - the hole's wall (`role` hole) and rims (closed, 360°);
      - a boss (`role` boss);
      - a slot's floor edges (concave, 270°);
      - the ray down through the block;
      - an id surviving a later boss;
      - `set_selection` and a fillet on two chosen edges, last in the tree,
        then its faces listed as `role` fillet with their tangent chain;
      - `create_sketch` by face id;
      - deliberate refusals: a face and an edge a slot split;
      - an id surviving a Save As;
      - `[evidence]` lines throughout.
      Given to the user to run.

## 7. Docs

- [x] 7.1 The tool-catalog page, index and counts, and the tools
      overview. The skill's selection guidance: list, then use ids; points
      still work. The CHANGELOG, `llms.txt`, and the doc-links check.
- [ ] 7.2 The work-queue row. A demo section and GIF once the user has seen
      the live demo.

## 8. Found in the live demos

- [x] 8.1 `set_selection` read edges as faces and faces as edges
      (`swSelectType_e`: edge 1, face 2)
- [x] 8.2 A split edge is refused, not resolved to one piece. A probe first:
      what `IEdge` and `ICurve.GetClosestPointOn` give beyond an edge's ends
- [x] 8.3 `set_point_marks`: adapter, mock, wrappers, tool, docs, tests
- [x] 8.4 `live_demo.ps1 -ShowPoints`: the demos mark what each call picks
- [x] 8.5 Live test `test_points_shown`, run by the user
- [x] 8.6 A face keeps its `point_mm` while that point is on it, so its mark
      doesn't jump when a later feature re-meshes the face
- [x] 8.7 A freeform face's `min_radius_mm` is its tightest radius, not that of
      its flattest part; the demo checks it against a known one and adds a
      lofted vase, curved both ways
- [x] 8.8 `create_thread` refuses a rim stored as a curve, which SolidWorks
      can't thread from, and says to use the other rim
- [x] 8.9 `create_thread` finds the edge at a point whatever the view: from
      below, SolidWorks's own pick gave the hole's other rim
- [x] 8.10 The part stays drawn when a feature is built while marks show
