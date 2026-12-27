# SolidWorks MCP (community)

Lets Claude work in the SolidWorks on your own Windows PC. It builds and changes parts, assemblies and drawings, measures and checks them, and exports files such as STEP, STL and PDF. The plugin holds the server that does this and a skill that teaches Claude how to use it well.

This is an independent project, not affiliated with, endorsed or sponsored by Dassault Systèmes. SOLIDWORKS is a registered trademark of Dassault Systèmes SolidWorks Corporation.

## What you need

- Windows 10 or 11 and SolidWorks, opened at least once
- uv and Python 3.13. In PowerShell:

  ```powershell
  winget install --id=astral-sh.uv -e
  uv python install 3.13
  ```

Then quit Claude completely (from the system tray too) and open it again, so that it finds uv.

## Install

- **From the plugin directory,** once it is listed there: open **Plugins** in Claude and search for "SolidWorks".
- **Claude Code,** also in the desktop app's Code tab: type `/plugin install solidworks-mcp-python --marketplace andrewbartels1/SolidworksMCP-python#claude-plugin`

## Where it works

| Where you use Claude | Does it work? |
| --- | --- |
| Claude Code, and the Code tab of the Claude desktop app | Yes |
| Cowork | Only in sessions that run on your computer. Not tested yet |
| Normal chat in the Claude desktop app | No. Chat ignores servers that come with a plugin. Run `uvx solidworks-mcp-python setup` instead |

If Claude Code already has this server from another setup, remove that entry first (`uvx solidworks-mcp-python setup --client claude-code --remove`). Otherwise its tools load twice.

## Try it

- "What model is open in SolidWorks?"
- "Make a 60 x 40 x 10 mm plate with four 5 mm holes and 3 mm rounded corners, then check its size and volume."
- "Make a drawing of this part with dimensions and save it as a PDF."

## What it runs, sends and changes

- **Runs:** one program on your PC, `solidworks-mcp-python` 2.3.0, started by uv. The first start downloads it and the packages it needs from PyPI, at the exact versions in `uv.lock`. That can take a minute.
- **Sends:** the server has no telemetry and needs no account or API key. What its tools return, such as names and sizes from your model, goes to Claude as part of your conversation.
- **Changes:** its tools can edit and delete features, overwrite files and run macros in SolidWorks. Save your work first, and read what Claude asks permission for.
- **Saves:** logs in the `.solidworks_mcp` folder of your user folder, and the models and exports you ask for.

It connects to SolidWorks, and opens it if needed, only when a tool needs it. With several releases installed, it uses the newest.

## If it doesn't start

- **uv not found:** install uv, then quit Claude completely and open it again.
- **No Python 3.13:** run `uv python install 3.13`.
- **Timed out on the first start:** the download was still running. Reconnect the server or start a new session.

More help: [installation and troubleshooting](https://andrewbartels1.com/SolidworksMCP-python/getting-started/installation/) and [questions and bugs](https://github.com/andrewbartels1/SolidworksMCP-python/issues).
