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
- [ ] 1.2 A probe script, run by the user on SolidWorks 2026 with
      approval (no destructive steps). On a 40 × 10 × 40 mm block with a
      Ø6 mm hole, a Ø10 mm boss, a slot and a 2 mm fillet, record in
      design.md "Probe answers" what the help doesn't state:
      - whether the reference bytes change across a rebuild and an
        unrelated feature;
      - the resolve state for a face that was cut away, suppressed, or
        split;
      - that the ray topology lines up with the points;
      - the curvature signs on the boss, the hole and the fillet, and
        whether `FindMinimumRadius` can be called;
      - the convexity sign on the block's edges and the slot's floor
        edges;
      - what identifies a document across a Save As, and whether an
        identical second part shares the first one's references.
- [ ] 1.3 Revise design.md if the probe says otherwise

## 2. Ids

- [x] 2.1 `adapters/entity_ids.py`: `EntityIdRegistry`. It issues `F<n>` /
      `E<n>`, maps bytes to id and back, keeps the issuing document, and parses an id into its kind. No COM.
- [x] 2.2 Tests: the same bytes give the same id, numbers are never
      reused, a malformed id is refused, and a wrong-kind id is refused

## 3. Adapter: the four operations

- [ ] 3.1 `base.py`: parameter models and non-abstract `list_faces`,
      `list_edges`, `list_ray_hits` and `set_selection`. Wrappers in
      `circuit_breaker.py` and `connection_pool.py`.
- [ ] 3.2 `adapters/topology_rules.py`, pure maths with no COM:
      - surface- and curve-type names;
      - the hit-array parser and sorting hits along the ray;
      - the side filter (reusing `face_selection.side_vector`);
      - a cylinder's role from n · r;
      - the HK shape class and the curvature summary from samples;
      - fitting a freeform face to an analytic type;
      - convexity and the dihedral angle from two normals and a tangent;
      - the listing order and the signature;
      - the cap.

      Each gets table tests (research note §2–5).
- [ ] 3.3 `adapters/solidworks/topology.py`: `SolidWorksTopologyMixin`
      with the four operations, every call through `_handle_com_operation`.
      Faces and edges reuse `FaceEdgeSelector`.
- [ ] 3.4 Mock: `adapters/mock_topology.py`, a block with a hole: six
      plus one faces, twelve plus two edges, ray hits, a cut that makes an
      id stale. Mixed into `MockSolidWorksAdapter`, with its own tests.

## 4. Adapter: ids where points are taken

- [ ] 4.1 `FaceEdgeSelector.face_by_id` / `edge_by_id`, with the stale
      reasons from the error code
- [ ] 4.2 The optional `face_id` / `edge_id` (`edge_ids`) on the adapter
      methods behind `create_sketch`, `create_reference_plane`,
      `create_hole`, `set_appearance`, `get_appearance`,
      `get_section_properties`, `add_edge_flange`, `add_cosmetic_thread`,
      `create_thread` and `sketch_convert_entities`. Ids in `edge_names`
      for `add_fillet` and `add_chamfer`.
- [ ] 4.3 The same ids in the mock, as its own step: each of those mock
      methods accepts the id and resolves it through the mock registry,
      with tests
- [ ] 4.4 Every existing test passes unchanged, which shows the point
      paths are untouched

## 5. Tools

- [ ] 5.1 `tools/topology.py`: `list_faces`, `list_edges`, `list_ray_hits`
      and `set_selection`. Strict schemas, no try/except, failures through
      `require_success` / `InvalidInputError`.
- [ ] 5.2 One shared validator, "exactly one of id and point", and the id
      fields on the ten tools' schemas, with descriptions that say an id
      comes from `list_faces` / `list_edges`
- [ ] 5.3 Register the tools. Family `topology` in the core toolset.
      Support level beta. MCP hints (read-only for the three lists).
      Error-classifier rules for a stale id if the existing rules don't
      already give `invalid_input`.
- [ ] 5.4 Descriptions within 1,200 characters. Regenerate the progress
      files and the tool-list size.

## 6. Tests

- [ ] 6.1 Unit tests mirroring src, with 100% coverage, ruff and mypy
      clean
- [ ] 6.2 Live test `tests/live/test_live_sw_topology.py`:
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
      - one deliberate refusal: a stale id after a cut;
      - `[evidence]` lines throughout.
      Given to the user to run.

## 7. Docs

- [ ] 7.1 The tool-catalog page, index and counts, and the tools
      overview. The skill's selection guidance: list, then use ids; points
      still work. The CHANGELOG, `llms.txt`, and the doc-links check.
- [ ] 7.2 The work-queue row. A demo section and GIF once the user has seen
      the live demo.
