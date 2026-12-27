# SolidWorks MCP (community)

Teaches Claude to build, change and check parts, assemblies and drawings in SolidWorks, using the tools of the SolidWorks MCP server.

**You install the server separately.** It is a free, open-source program that runs on your own Windows PC. This plugin holds only instructions for Claude and runs nothing itself.

This is an independent project, not affiliated with, endorsed or sponsored by Dassault Systèmes. SOLIDWORKS is a registered trademark of Dassault Systèmes SolidWorks Corporation.

## Set it up

You need Windows 10 or 11 and SolidWorks, opened at least once.

1. Install the server with its [installation guide](https://andrewbartels1.com/SolidworksMCP-python/getting-started/installation/). Its setup finds your SolidWorks and connects the Claude apps you pick.
2. Install this plugin.
3. Quit Claude completely, from the system tray too, and open it again.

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
