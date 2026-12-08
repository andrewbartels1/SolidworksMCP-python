# Progress

How far to trust each tool, and how much of SolidWorks' COM API the project
reaches. Everything on this page is generated from the code by
`python -m solidworks_mcp.progress.generate`, and a test fails when it's out
of date, so it moves with every tool added or fixed.

![Tools by support level, and core COM API coverage](assets/progress/progress.svg)

## Support levels

Every tool has one level. It's in the tool's tags (`level:beta`). A beta,
experimental or deprecated tool's description opens with it, and its successful results
carry it as `warning`.

| Level | Meaning |
| --- | --- |
| <span class="level level-stable">stable</span> | Checked by a live test on real SolidWorks; every input used; no known fault. |
| <span class="level level-beta">beta</span> | Works on SolidWorks, but has a known fault or covers only part of its COM call. The reason is shown with it. |
| <span class="level level-experimental">experimental</span> | Implemented, but not yet checked on real SolidWorks. |
| <span class="level level-planned">planned</span> | Registered, but nothing implements it yet; every call returns `not_supported`. The reason names the queue item that builds it. |
| <span class="level level-deprecated">deprecated</span> | Works, but another tool replaces it. Its description and successful results say which; it is removed at the next major release. Not counted in the bar. |

A fixed fault, or a new live test, moves a tool up a level: the table is
`src/solidworks_mcp/tools/support_levels.py`.

**Checked live on** lists the SolidWorks releases a live test has passed with the
tool, such as `2026 SP4.0`. Each passing test in `tests/live/` adds its release to
every tool it called that answered `status: success`; the record is
`src/solidworks_mcp/tools/live_checks.json`. A dash means no live test has
recorded the tool yet. Set `SOLIDWORKS_MCP_RECORD_LIVE_CHECKS=0` to run live tests
without recording.

## Every tool

<div class="progress-filters" hidden></div>

--8<-- "docs/assets/progress/tables.html"

## How COM coverage is counted

The core bar counts the methods of twelve interfaces most work goes through
(the application, documents, parts, assemblies, drawings, the feature and
sketch managers, selection, components, features and sketches). The table
under the tools lists them. A method counts as reached when the adapter source names it,
as an attribute (`model.ForceRebuild3`) or a string. The method names come
from a committed snapshot of the SolidWorks type library
(`docs/assets/progress/com_snapshot.json`, refreshed with
`python -m solidworks_mcp.progress.snapshot` after a SolidWorks upgrade).

A text scan can't tell `IFeature.Name` from `IComponent2.Name`, so the
figures are approximate. The whole-API figure is small because most of the
API's 5,985 method names serve features this project doesn't cover yet
(simulation, routing, PDM and so on).
