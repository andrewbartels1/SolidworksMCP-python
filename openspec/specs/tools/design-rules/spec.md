# tools/design-rules Specification

## Purpose
TBD - created by archiving change design-rules. Update Purpose after archive.
## Requirements
### Requirement: Check a part against design rules
`check_design_rules` SHALL measure the active part's solid bodies without selecting or changing anything. It SHALL report four rules against the limits of the chosen `rule_set` (`machined`, `sheet_metal` or `moulded`):
- **`min_wall`:** wall thickness, measured inward from each flat face;
- **`hole_edge`:** the material between each hole and the nearest edge of the face it goes through;
- **`inside_radius`:** each inside rounding's radius, where a sharp inside edge counts as 0;
- **`draft`:** each side wall's angle to `direction`.

Each limit in `limits` SHALL replace the set's own. The reply SHALL carry:
- `passed`;
- `rules`, one entry per rule with its `limit`, the worst `measured` value, `checked` (how many places) and `passed`, or `skipped` with the reason;
- `findings`, worst first and capped at 50. Each finding SHALL have `rule`, `value`, `limit`, `point_mm`, and the `faces` and `edges` ids that `list_faces` and `list_edges` give.

A document that isn't a part SHALL be refused, and so SHALL a part without a solid body.

#### Scenario: A wall too thin
- **WHEN** a part has a 0.6 mm wall and the rule set is `machined` (1.0 mm)
- **THEN** `min_wall` fails, and a finding gives 0.6, the limit 1.0, and the ids of the faces on both sides

#### Scenario: A hole near an edge
- **WHEN** a 6 mm hole has 1.5 mm of material to the part's edge and the rule set is `machined` (half the hole's diameter, 3 mm)
- **THEN** `hole_edge` fails, with the hole's face ids and the id of the nearest edge

#### Scenario: A sharp inside corner along the cutter
- **WHEN** a pocket's corner edges, which run along `direction`, are sharp, and the rule set is `machined`
- **THEN** `inside_radius` fails for each with value 0. The pocket floor's edges, which run across `direction`, are not findings

#### Scenario: The default direction on a Z-up part
- **WHEN** no `direction` is given and the part's template is Z-up, so its Top Plane faces +Z
- **THEN** `direction` is `[0, 0, 1]`, and a pocket's corner edges running along Z are judged by `inside_radius`

#### Scenario: A wall found from both sides
- **WHEN** the rays from both faces of a thin wall find each other
- **THEN** the wall is one finding, not two

#### Scenario: A side wall without draft
- **WHEN** the rule set is `moulded` (1 degree) and a flat side wall is parallel to `direction`
- **THEN** `draft` fails for that face with value 0. The faces square to `direction` are not checked

#### Scenario: A limit overridden
- **WHEN** `limits` gives `min_wall_mm: 0.5` and the thinnest wall is 0.6 mm
- **THEN** `min_wall` passes, and its `limit` reads 0.5

#### Scenario: A rule the set doesn't apply
- **WHEN** the rule set is `machined`
- **THEN** `draft` is reported `skipped`, with the reason that machined parts need no draft

#### Scenario: Not a part
- **WHEN** the active document is a drawing
- **THEN** the call fails, and nothing is measured

