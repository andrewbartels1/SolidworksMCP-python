# SolidWorks MCP plugin for Claude

This branch packages [SolidworksMCP-python](https://github.com/andrewbartels1/SolidworksMCP-python), a server that lets Claude work in the SolidWorks on your own Windows PC, as a Claude plugin. What it does, what it needs and how to install it: [plugin/README.md](plugin/README.md).

It shares no files with `main`, whose demo recordings are larger than Claude's plugin directory accepts. The server itself is developed on `main`.

An independent project, not affiliated with, endorsed or sponsored by Dassault Systèmes. SOLIDWORKS is a registered trademark of Dassault Systèmes SolidWorks Corporation.

## Move to a new server release

The plugin runs one fixed server version, so each server release needs a small update here:

```powershell
uv run update_server.py 2.4.0
claude plugin validate plugin --strict --profile directory
```

The script changes the pinned version, renews `uv.lock`, copies the skill that ships with that release and raises the plugin's own version. Then commit and push.

## Files

| Where | What |
| --- | --- |
| `plugin/` | The plugin: everything a user gets |
| `.claude-plugin/marketplace.json` | Lets people install the plugin from this branch |
| `update_server.py` | Moves the plugin to a new server release |
