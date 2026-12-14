## Why

`check_drawing` reports whether a drawing is complete, but not what it says. An agent reviewing a drawing can't read back a dimension's value or tolerance, a note's text, or a BOM's rows. It has to trust what it placed, or look at an exported image (#310).

## What Changes

- A new read-only tool, `get_drawing_contents` (`get_`: it reads one thing, the sheet), for the active sheet of the active drawing. For each view, including the sheet itself, it returns:
  - **`dimensions`:** the model name (`D1@Sketch1`), `kind` (`length` or `angle`), `value` in mm or degrees, and `tolerance`. The tolerance is null when there is none, else its `type` and, where the type has them, `lower` and `upper` in the same unit.
  - **`notes`:** the text of each note as displayed.
  - **`tables`:** each table's `type` (`bom`, `revision`, `hole`, `general`, `title_block`, `weld`, `bend`, `punch`, `cut_list`, `general_tolerance`, `family`), its `rows` and `columns`, and `cells`, the displayed text row by row. Cells are capped at 100 rows by 20 columns, with `truncated: true` past that.
- **Beside that:** `check_drawing`'s verdict (`passed`, `errors`, `warnings` and `findings`) from the same report, so one call reviews the content and the completeness.
- **The tool starts at beta.**

## Capabilities

### New Capabilities
- `tools/drawing-review`: the `get_drawing_contents` tool and its reply.

### Modified Capabilities
(none)

## Impact

- **Adapter layer, which carries COM risk:**
  - a new `adapters/solidworks/drawing_review.py` mixin, with one read on the connect thread inside `_handle_com_operation` (through `_pack_run`);
  - a new pure `adapters/drawing_review_rules.py` for units, tolerance and table names, and the cell cap;
  - the mock mixin `mock_drawing_review.py`, wrappers in `base.py`, `circuit_breaker.py` and `connection_pool.py`.
- **COM calls (2026 API help):**
  - `IDrawingDoc.GetFirstView` and `IView.GetNextView`;
  - `IView.GetFirstAnnotation3` and `IAnnotation.GetNext3`;
  - `IAnnotation.GetType` and `IAnnotation.GetSpecificAnnotation`;
  - `IDisplayDimension.GetDimension2`;
  - `IDimension.FullName`, `SystemValue`, `GetType` and `Tolerance`;
  - `IDimensionTolerance.Type`, `GetMinValue` and `GetMaxValue`;
  - `INote.GetText`;
  - `ITableAnnotation.Type`, `RowCount`, `ColumnCount` and `DisplayedText2(row, column, includeHidden)`. The last is an indexed property, read through `compat.invoke` as `IEquationMgr.Equation` is.
- **Tool layer:** `tools/drawing.py`, plus the hints, levels and toolsets tables, the catalogue page, the tool counts in the docs, the skill and CHANGELOG.
