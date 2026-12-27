# SolidworksMCP-python

> **Before you install this, you need:**
>
> - **Windows 10 or 11.** It doesn't work on a Mac or on Linux.
> - **SolidWorks with a valid, up-to-date license,** installed on that PC. No license comes with this plugin or its server. For personal, non-commercial use there is [SOLIDWORKS for Makers](https://www.solidworks.com/solution/solidworks-makers), the edition the server is tested on.
> - **The free server from [github.com/andrewbartels1/SolidworksMCP-python](https://github.com/andrewbartels1/SolidworksMCP-python),** installed separately. Other projects have similar names, so check the address.

Teaches Claude to build, change and check parts, assemblies and drawings in SolidWorks, using the server's tools. This plugin holds only instructions for Claude and runs nothing itself.

This is an independent project, not affiliated with, endorsed or sponsored by Dassault Systèmes. SOLIDWORKS is a registered trademark of Dassault Systèmes SolidWorks Corporation.

## Set it up

1. Open SolidWorks at least once, so that you know it is licensed and starts.
2. Install the server with its [installation guide](https://andrewbartels1.com/SolidworksMCP-python/getting-started/installation/). Its setup finds your SolidWorks and connects the Claude apps you pick.
3. Install this plugin.
4. Quit Claude completely, from the system tray too, and open it again.

To check it, open SolidWorks and ask "What model is open in SolidWorks?"

## Where it works

| Where you use Claude | Does it work? |
| --- | --- |
| Chat in the Claude desktop app, and Claude Code | Yes, on the PC where you installed the server |
| Cowork | Not tested |
| Claude on the web or on a phone | No. It can't reach SolidWorks on your PC |

## Try it

- "What model is open in SolidWorks?"
- "Make a 60 x 40 x 10 mm plate with four 5 mm holes and 3 mm rounded corners, then check its size and volume."
- "Make a drawing of this part with dimensions and save it as a PDF."

## What's in it

| Skill | What it teaches Claude |
| --- | --- |
| `solidworks-mcp` | The order to build in, units, picking faces and edges, checking the result and recovering from errors. Written for server version 2.3.0 |
| `solidworks-setup` | What to tell you when Claude isn't connected to SolidWorks yet |

## What it runs, sends and changes

- **This plugin** runs no program, sends nothing and saves nothing.
- **The server,** once you have installed it, works in SolidWorks when Claude calls its tools. They can edit and delete features, overwrite files and run macros. Save your work first, and read what Claude asks permission for.
- **Your data:** the server has no telemetry and needs no account or API key. What its tools return, such as names and sizes from your model, goes to Claude as part of your conversation. Its logs stay on your PC.

## If something goes wrong

- **Claude says it has no SolidWorks tools:** finish the server's setup, then quit Claude from the system tray and open it again.
- **Anything else:** see [troubleshooting](https://andrewbartels1.com/SolidworksMCP-python/getting-started/installation/#troubleshooting), or [ask a question or report a bug](https://github.com/andrewbartels1/SolidworksMCP-python/issues).
