---
name: solidworks-not-connected
description: How to help when Claude has no SolidWorks tools. Use when the user wants something built, changed or checked in SolidWorks and no SolidWorks tools (get_model_info, create_part and the rest) are available.
---

# When Claude has no SolidWorks tools

This plugin holds instructions only. It doesn't connect Claude to SolidWorks
and adds no tools.

Some Claude apps load tools only when they are searched for. If you have a
tool search, look for "SolidWorks" before you say that the tools are missing.

If they are missing:

1. Say that nothing was done in SolidWorks, because this conversation has no
   SolidWorks tools.
2. Offer to plan the model instead: its sizes, the order of the features, and
   the size and volume to expect at the end. The `solidworks-mcp` skill has
   the build order. Say that it is a plan.

Never describe a part as built, measured or saved when no tool did it.

If the tools are there but a call fails, follow the `solidworks-mcp` skill:
every error names its type and gives a hint.
