## Context

- **What item 45 built:** `adapters/solidworks/topology.py` has a `TopologyReader` that lists a part's faces and edges with stable ids. For each face it gives the type, a point, the outward normal of a flat face, and the axis, radius and role (`hole`, `boss` or `fillet`) of a round one. For each edge it gives the curve, the direction of a line and its convexity (`convex`, `concave` or `smooth`). `list_ray_hits` casts a ray with `IModelDocExtension.RayIntersections` and names the faces it meets.
- **How `check_drawing` is split:** the adapter returns plain measurements (`drawing_report`), and the rules are pure functions in `tools/drawing_check.py`. The design rules follow the same split.
- **SolidWorks splits a cylinder:** a hole cut from a sketched circle comes out as two half-cylinder faces, so a hole is found by grouping round faces on the same axis with the same radius.

## Goals / Non-Goals

**Goals:** one read-only call that reports, against limits a call can change, the four things that most often make a part hard or impossible to make: thin walls, holes near edges, sharp or tight inside corners, and missing draft.

**Non-Goals:**
- A full thickness analysis (SolidWorks' Thickness Analysis add-in has no API in the 2026 help). The wall is measured at one point per flat face, so a wall that thins between points can be missed. The design says so in the tool's description.
- Undercuts, rib ratios and boss ratios.
- Sheet-metal flat-pattern rules (bend relief, K-factor).
- Assemblies.
- Changing the part.

## Decisions

1. **The adapter measures and the tool judges.**
   - `measure_design(direction)` returns plain lists, `walls`, `holes`, `inside_radii` and `drafts`, each entry with its value, its face and edge ids and a point, plus `not_checked` counts.
   - `tools/design_rules.py` holds the rule sets and `check(measurements, rule_set, limits, direction)`, which gives the reply's `rules` and `findings`.
   - The mock returns fixed measurements, so the rules get the same tests whichever adapter runs.
2. **Walls.** From each flat face, a ray goes inward (against its outward normal) from the face's inner point. The first face it meets past 1 µm gives the thickness and the far face's id. Round faces are left to `hole_edge`: a ray from a hole's wall would measure the hole's ligament, not the sheet.
3. **Holes.**
   - Round faces whose role is `hole` are grouped by axis (within 1 µm and 0.01 degree) and radius (within 1 µm). A group whose angles add up to a full turn is a hole; a part-turn group is an inside rounding (decision 4).
   - The hole's edges lead, through `GetTwoAdjacentFaces2`, to the flat faces it goes through.
   - Every other edge of those faces is sampled at 17 points (`edge_at`). The smallest distance from the hole's axis, less the radius, is the ligament, and the nearest edge's id goes in the finding.
   - Other holes' edges count, so a hole too close to another hole is also found.
4. **Inside radii.**
   - **A concave edge** (item 45's `convexity: concave`) is a sharp inside corner: radius 0. A line edge carries its direction.
   - **A concave round face** (a fillet whose material lies outside it, or a part-turn hole group) gives its radius and axis.
   - **`machined`** judges only those that run along `direction`, the cutter's axis (|cos| ≥ 0.999). A floor's edge needs no radius from a flat end mill.
   - **`sheet_metal` and `moulded`** judge all of them.
5. **Draft.**
   - **A flat face's draft** is `asin(n · d)` in degrees, where n is its normal and d is `direction`. Faces within 0.1 degree of square to `direction` (|draft| ≥ 89.9) are tops and bottoms and are not walls.
   - **A cylinder on the `direction` axis** has draft 0; **a cone** there has its half angle.
   - **Other round and freeform faces** are counted in `not_checked.draft`.
   - Both halves of a two-part mould pull along ±`direction`, so the absolute value is judged.
6. **Rule sets, as starting limits.** D is a hole's diameter and T is the thinnest wall measured.

   | rule | `machined` | `sheet_metal` | `moulded` |
   |---|---|---|---|
   | `min_wall` | 1.0 mm | skipped: the sheet is the wall | 0.8 mm |
   | `hole_edge` | 0.5 × D | 2 × T | 1 × D |
   | `inside_radius` | 0.5 mm, along `direction` | 1 × T | 0.5 × T |
   | `draft` | skipped: machined parts need none | skipped: bent, not pulled | 1.0° |

   - `limits` takes `min_wall_mm`, `hole_edge_mm`, `inside_radius_mm` and `draft_deg`. Each is absolute and replaces the set's rule, which is how a skipped rule is turned on.
   - The reply's `rules[].limit` is the number used, and, for a relative rule, the formula (`"0.5 x D"`).
7. **`direction`** defaults to the part's own Top Plane normal, read from the tree by the plane's place (as `default_entities` does). That is `[0, 1, 0]` on a Y-up template and `[0, 0, 1]` on a Z-up one, such as the template SolidWorks 2027 created on first launch. It is the pull direction for a moulding and the cutter's axis for machining. (Changed 2026-12-13: a fixed `[0, 1, 0]` missed every inside corner on a Z-up part.)
8. **Caps.** At most 500 faces are measured, with `truncated: true` past that. `findings` shows the worst 50 and reports `findings_total`.
9. **The tool is `check_design_rules`** in `tools/analysis.py` (the verb `check` is on the naming list), beside `verify_model`.

## Risks / Trade-offs

- **One sample per face:** a thin spot away from a face's inner point is missed. The description says so, and `list_ray_hits` can probe further.
- **Time:** about one ray per flat face plus about 17 edge samples per hole edge. A 500-face part should take a few seconds; the live demo times it.
- **Starting limits are rules of thumb.** They are listed in the reply and the description, and every one can be overridden.
