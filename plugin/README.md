# SolidworksMCP-python (Unofficial)

By Andrew Bartels. Project page: [github.com/andrewbartels1/SolidworksMCP-python](https://github.com/andrewbartels1/SolidworksMCP-python)

> **Before you install this, you need:**
>
> - **Windows 10 or 11.** It doesn't work on a Mac or on Linux.
> - **SolidWorks with a valid, up-to-date license,** installed on that PC. No license comes with this plugin. For personal, non-commercial use there is [SOLIDWORKS for Makers](https://www.solidworks.com/solution/solidworks-makers).
> - **The SolidworksMCP-python tools, already working in your Claude.** This plugin doesn't include or add them. Without them, Claude can only plan a model, not build it.

Teaches Claude to build, change and check parts, assemblies and drawings in SolidWorks with the SolidworksMCP-python tools. This plugin holds only instructions for Claude and runs nothing itself.

This is an unofficial, independent project, not affiliated with, endorsed or sponsored by Dassault Systèmes. SOLIDWORKS is a registered trademark of Dassault Systèmes SolidWorks Corporation.

## Where it works

| Where you use Claude | Does it work? |
| --- | --- |
| Chat in the Claude desktop app, and Claude Code | Yes, on a PC where Claude already has the tools |
| Cowork | Not tested |
| Claude on the web or on a phone | Only for planning a model. It can't reach SolidWorks on your PC |

## Try it

- "What model is open in SolidWorks?"
- "Make a 60 x 40 x 10 mm plate with four 5 mm holes and 3 mm rounded corners, then check its size and volume."
- "Make a drawing of this part with dimensions and save it as a PDF."

## What's in it

| Skill | What it teaches Claude |
| --- | --- |
| `solidworks-mcp` | The order to build in, units, picking faces and edges, checking the result and recovering from errors. Written for server version 2.3.0 |
| `solidworks-not-connected` | To say so when it has no SolidWorks tools, and to help plan the model instead |

## What it runs, sends and changes

- **This plugin** runs no program, sends nothing and saves nothing.
- **The tools it describes** work in SolidWorks when Claude calls them. They create and edit parts, assemblies and drawings, and can delete features, overwrite files and run macros. Save your work first, and read what Claude asks permission for.
- **Your data:** what those tools return, such as names and sizes from your model, goes to Claude as part of your conversation.
