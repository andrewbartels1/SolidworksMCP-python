## Context

Probe, SolidWorks 2026 SP4, 2026-11-28: `GetUserPreferenceToggle(86)`
(`swAutomaticScaling3ViewDrawings`) was true. A new drawing's sheet set to
1:2 with `ISheet.SetScale(1, 2, True, False)` read 2:1 after
`CreateDrawViewFromModelView3` placed the first view of a 30 mm block.
`SetScale(1, 2, ...)` then `EditRebuild3` put it back and the view shrank
with it; a second view did not rescale the sheet.

## Goals / Non-Goals

**Goals:** a scale set on a sheet holds when views are placed.

**Non-Goals:** changing the user's SolidWorks option; choosing a scale for
the agent (`generate_drawing_package` already does).

## Decisions

1. **Set back, not switch off.** The scale read before the view is set back
   after it, rather than turning option 86 off and on: that is a system
   setting the user owns, and a failure between the two calls would leave it
   changed.
2. **Tell, don't refuse.** A view that no longer fits the paper at the kept
   scale is still placed; `fits_sheet` false says so, and the message points
   to `set_sheet_scale` or `fit_sheet_scale`.
3. **Default keep.** Keeping is the default because the agent can see and set
   the sheet's scale; a silent change it can't see is the bug.
