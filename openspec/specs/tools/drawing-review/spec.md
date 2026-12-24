# tools/drawing-review Specification

## Purpose
TBD - created by archiving change read-drawing. Update Purpose after archive.
## Requirements
### Requirement: Read a drawing back
`get_drawing_contents` SHALL read the active sheet of the active drawing without changing it. For each view, in sheet order with the sheet itself first, it SHALL return the view's `name`, its `type`, and three lists:
- **`dimensions`:** each with `name`, `kind` (`length` or `angle`), `value` in mm or degrees, and `tolerance`. The tolerance SHALL be null for none, else carry its `type` and, for a type with deviations, `lower` and `upper` in the dimension's unit.
- **`notes`:** each note's displayed text.
- **`tables`:** each with `type`, `rows`, `columns` and `cells` (displayed text). The cells SHALL be capped at 100 rows by 20 columns, with `truncated: true` when cut.

The reply SHALL also carry `check_drawing`'s `passed`, `errors`, `warnings` and `findings`. A document that isn't a drawing SHALL be refused as `wrong_document_type`.

#### Scenario: A dimensioned view with a tolerance
- **WHEN** a view shows a 40 mm length with a bilateral tolerance of +0.1/-0.05 mm
- **THEN** the view's `dimensions` has `kind: length`, `value: 40`, and `tolerance` `{type: bilateral, lower: -0.05, upper: 0.1}`

#### Scenario: Notes and a BOM
- **WHEN** the sheet has a note "BREAK ALL EDGES" and a BOM of two parts
- **THEN** the sheet's `notes` has that text, and its `tables` has a `bom` whose cells are the header and the two rows as displayed

#### Scenario: Not a drawing
- **WHEN** the active document is a part
- **THEN** the call fails with `wrong_document_type`, and nothing is read

