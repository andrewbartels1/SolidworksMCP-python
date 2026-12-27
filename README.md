# Claude plugin for SolidworksMCP-python

This branch holds the Claude plugin for [SolidworksMCP-python](https://github.com/andrewbartels1/SolidworksMCP-python): skills that teach Claude to work in SolidWorks with the server's tools. What it does and what it needs: [plugin/README.md](plugin/README.md).

The server isn't in the plugin. Claude's plugin directory takes programs only from Verified organizations, and the plugin's text may not tell people to install one either. A version that also starts the server is in this branch's history, in commit `379ee12`.

The branch shares no files with `main`, whose demo recordings are larger than the directory accepts. The server itself is developed on `main`.

An independent project, not affiliated with, endorsed or sponsored by Dassault Systèmes. SOLIDWORKS is a registered trademark of Dassault Systèmes SolidWorks Corporation.

## After a new server release

```powershell
uv run update_skill.py 2.4.0
claude plugin validate plugin --strict --profile directory
```

The script copies the skill that ships with that release, changes the server version in the plugin's README and raises the plugin's own version. Then commit and push.

## Files

| Where | What |
| --- | --- |
| `plugin/` | The plugin: everything a user gets |
| `plugin/skills/solidworks-mcp/` | The skill from the server's release, unchanged. Change it on `main`, not here |
| `plugin/skills/solidworks-not-connected/` | The plugin's own skill, for when Claude has no SolidWorks tools |
| `.claude-plugin/marketplace.json` | Lets people install the plugin from this branch |
| `update_skill.py` | Brings the skill up to a new server release |
