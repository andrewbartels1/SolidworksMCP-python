## Context

- **`check_drawing` today:** it runs rules (`tools/drawing_check.py`) on the adapter's `drawing_report` (`adapters/solidworks/drawing_pack.py`), which counts each view's dimensions and finds BOMs and dangling annotations by walking `IView.GetFirstAnnotation3`.
- **What other code already reads:** `documentation.py` reads display dimensions through `GetSpecificAnnotation` → `IDisplayDimension.GetDimension2(0)`, and `drawing_standard.py` reads notes with `GetFirstNote`/`INote` and tables' `RowCount` and `ColumnCount`.
- **Indexed properties:** they are read through `compat.invoke`, which retries with either dispatch kind on "Member not found". `IEquationMgr.Equation(i)` is read that way, live on 2026.

## Goals / Non-Goals

**Goals:** one read-only call, `get_drawing_contents`, returns what the active sheet says (dimensions with values and tolerances, notes, table cells) and what it lacks (`check_drawing`'s findings).

**Non-Goals:**
- Other sheets: `activate_sheet` first, as for `check_drawing`.
- GD&T frames, surface-finish symbols and datum tags. They could follow in the same walk.
- Judging tolerances against a standard.
- Editing anything.

## Decisions

1. **One walk.**
   - `drawing.GetFirstView()` is the sheet; `GetNextView()` gives the rest, in sheet order.
   - For each view, the walk follows `GetFirstAnnotation3()`/`GetNext3()` and sorts each annotation by `GetType()`: 4 is a dimension, 6 a note, 14 a table (`swAnnotationType_e`).
   - It reads each annotation's specific object (`GetSpecificAnnotation`) once.
   - The walk is capped at 5,000 annotations per view, as `drawing_report`'s is.
2. **Pure rules in `adapters/drawing_review_rules.py`:**
   - `dimension_row(name, param_type, system_value, tol_type, low, high)` converts metres to mm and radians to degrees (`swDimensionParamType_e` 1 is angular), and names the tolerance type (`swTolType_e`).
   - `tolerance(...)` gives null for `swTolNONE`; for `basic`, `general` and `block` only the type; for the others the type with `lower` and `upper`.
   - `table_name(kind)` maps `swTableAnnotationType_e`.
   - `cell_window(rows, columns)` gives the capped ranges and whether the table was cut.
   - All are unit-tested without COM.
3. **COM reads, each through `_attempt` with a default,** so one unreadable annotation leaves a gap instead of failing the review:
   - `IDimension.SystemValue`, `GetType()`, `FullName`, and `Tolerance` → `IDimensionTolerance.Type`, `GetMinValue()` and `GetMaxValue()`. Neither of the last two takes an argument; the `...2` forms take an out argument and aren't needed.
   - `INote.GetText()`.
   - `ITableAnnotation.Type`, `RowCount` and `ColumnCount`, and each cell through `compat.invoke(table, "DisplayedText2", row, column, False, interface="ITableAnnotation")`.
3a. **Tolerance values.** The type library describes `GetMinValue` and `GetMaxValue` only as "the tolerance min/max value". They are taken as the lower and upper deviation in system units, converted with the dimension's own unit, and the live demo confirms it (task 2.2). If they turn out to be limits rather than deviations, the rule changes in one place.
4. **The tool composes two reads.** `get_drawing_contents` calls `adapter.read_drawing()` for the content and `adapter.drawing_report()` for the check, and returns both. The check logic isn't duplicated.
5. **The mock** returns a fixed sheet: one view with a toleranced length and an angle, a note, and a two-row BOM on the sheet. Tool tests run on it.
6. **The tool starts at beta.** It is `read_only` and idempotent in the hints, in the `drawing` toolset.

## Risks / Trade-offs

- **`DisplayedText2` hasn't been called live yet.** The live demo checks it. If it answers only through the retry, `compat.fallbacks` records it.
- **Big tables:** the 100 × 20 cap keeps the reply bounded, and `truncated` says when it bites.
- **Where tolerance deviations are signed** (as here, or as magnitudes) is checked live. The reply keeps SolidWorks' signs.
