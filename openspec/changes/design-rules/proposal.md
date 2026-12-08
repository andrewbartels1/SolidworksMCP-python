## Why

An agent can build a part and check its size and volume with `verify_model`, but it can't tell whether the part can be made. It can't see a wall too thin to machine or mould, a hole too close to an edge, a sharp inside corner a cutter can't reach, or a side wall with no draft (#311).

## What Changes

- A new read-only tool, `check_design_rules`. It measures the active part and reports each measurement against the limits of a rule set:
  - **`min_wall`:** the thinnest wall, measured inward from a point on each flat face to the next face the ray meets;
  - **`hole_edge`:** for each hole, the material between its wall and the nearest edge of the face it goes through;
  - **`inside_radius`:** each inside rounding's radius, where a sharp inside edge counts as 0;
  - **`draft`:** each side wall's angle to the pull direction (flat faces, and cylinders and cones on the pull axis).
- **Rule sets:** `machined`, `sheet_metal` and `moulded`. Each has starting limits that a call can override one by one in `limits`. A rule a set doesn't apply is reported as skipped, with the reason.
- **Findings** name faces and edges by the ids `list_faces` and `list_edges` give, so `set_selection` can pick them. Each finding carries the value, the limit and a point.
- **Read-only:** the tool selects nothing and changes nothing. It starts at beta.

## Capabilities

### New Capabilities
- `tools/design-rules`: the `check_design_rules` tool, its rule sets and its reply.

### Modified Capabilities
(none)

## Impact

- **Adapter layer, which carries COM risk:**
  - a new `adapters/solidworks/design_measure.py` mixin, `measure_design(direction)`. It runs one read inside `_handle_com_operation`, on the connect thread, through the existing `TopologyReader`;
  - `TopologyReader` gains a public `cast` (the ray read `list_ray_hits` does today, which `list_ray_hits` then reuses) and `normal_at`;
  - a new pure `adapters/design_geometry.py` (draft angle, distance to an axis, grouping a hole's faces);
  - a mock mixin `mock_design_measure.py`, and wrappers in `base.py`, `circuit_breaker.py` and `connection_pool.py`.
- **COM calls (2026 API help), all already used by `list_faces`, `list_edges` and `list_ray_hits`:**
  - `IBody2.GetFaces` and `GetEdges`;
  - `IFace2.GetEdges` and `GetSurface`, plus `ISurface.EvaluateAtPoint`;
  - `IEdge.GetTwoAdjacentFaces2`, `GetCurveParams3` and `Evaluate2` (`edge_at`);
  - `IModelDocExtension.RayIntersections`, `IModelDoc2.GetRayIntersectionsPoints` and `GetRayIntersectionsTopology`.
- **Tool layer:**
  - the rules in a new `tools/design_rules.py`, plain functions on the measurements, as `tools/drawing_check.py` does for drawings;
  - the tool in `tools/analysis.py`, plus the hints, levels and toolsets tables;
  - the catalogue page, the tool counts, the skill and the CHANGELOG.
