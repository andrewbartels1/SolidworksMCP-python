# tools/drawing-view-placement Specification

## Purpose
TBD - created by archiving change drawing-view-keeps-sheet-scale. Update Purpose after archive.
## Requirements
### Requirement: A placed view keeps the sheet's scale
`create_drawing_view` SHALL leave the active sheet's scale as it was before
the view was placed, setting it back when SolidWorks rescaled the sheet, and
SHALL reply with `sheet_scale` (e.g. `"1:2"`), `sheet_rescale_undone` (the
scale SolidWorks had chosen, or null when it chose none) and `fits_sheet`
(whether the view's outline lies on the paper, or null when unread). With
`fit_sheet_scale` true it SHALL keep the scale SolidWorks chose. It SHALL NOT
change SolidWorks's own options.

#### Scenario: A first view on a 1:2 sheet
- **WHEN** a front view of a 30 mm block is placed on an empty sheet at 1:2
  while SolidWorks's automatic view scaling is on
- **THEN** the sheet reads 1:2 afterwards, `sheet_rescale_undone` names the
  scale SolidWorks had chosen, and `fits_sheet` is true

#### Scenario: Letting SolidWorks fit the sheet
- **WHEN** the same view is placed with `fit_sheet_scale` true
- **THEN** the sheet keeps the scale SolidWorks chose and
  `sheet_rescale_undone` is null

