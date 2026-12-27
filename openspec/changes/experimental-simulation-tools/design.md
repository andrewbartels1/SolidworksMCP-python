## Context

The licence we test with (SOLIDWORKS Professional for Makers 2027) refuses
`cosworks.dll` and `cmotionsw.dll`: SolidWorks shows an "authorization failed" box and
`LoadAddIn` doesn't return until it is answered.

## Decisions

- **Port the adapter code as it is.** The author measured each call's behaviour, and we
  can't measure it again, so changing it would only add risk. The outside helpers it used
  are answered by ours, in `simulation_support.py`; its unit tests came along and pass.
- **Our own tool layer.** Shorter descriptions by our standard, enums instead of free text,
  and one helper for all 26, because each tool only passes its inputs on.
- **Names by our verbs**: `probe_study_results` became `measure_study_points`, `mesh_study`
  `create_study_mesh`, `remove_study_item` `delete_study_item`.
- **Forces only in Motion Analysis.** Basic Motion accepts them and gets them wrong, so the
  four tools refuse a Basic Motion study.
- **The add-in is loaded before a motion study is made**, so a refused licence leaves
  nothing behind.
- **The refusal box is answered** by the dialog watch `execute_macro` uses. The watch
  covers the loading only, never a solve: a solver's progress box has a Cancel button.
- **A refused add-in is never loaded twice.** Our live run did, and SolidWorks hung once and
  crashed once. Makers is recognised by `GetCurrentLicenseType` with no load at all; on
  other licences one refusal is remembered for that SolidWorks process.
- **`create_study` is tagged `simulation`** though its frequency, buckling and thermal
  types need Simulation Professional: a tag holds the least licence, and the field says the
  rest.

## Risks

- Wrong numbers that look right. The warning is on every tool and result, the docs and the
  skill say to check by hand, and none may leave `experimental` before a live check.
- SolidWorks stops some solves in a dialog; the tools refuse the setups the author found
  that do it.
