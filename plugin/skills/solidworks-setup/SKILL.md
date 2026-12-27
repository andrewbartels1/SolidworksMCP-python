---
name: solidworks-setup
description: What to do when Claude isn't connected to SolidWorks yet. Use when the user wants something built, changed or checked in SolidWorks and none of the SolidworksMCP-python server's tools (get_model_info, create_part and the rest) are available, or when they ask how to set the server up.
---

# When Claude isn't connected to SolidWorks

This plugin holds instructions only. The tools that work in SolidWorks come
from the SolidworksMCP-python server, a free program that the user installs on
the Windows PC where SolidWorks runs. Its project page is
<https://github.com/andrewbartels1/SolidworksMCP-python>. Other projects have
similar names, so give the user the addresses on this page.

Some Claude apps load tools only when they are searched for. If you have a
tool search, look for "SolidWorks" before you say that the tools are missing.

If they are missing:

1. Say that nothing was done in SolidWorks, because Claude isn't connected to
   it on this computer.
2. Say what the user needs: Windows 10 or 11, and SolidWorks with a valid
   license, opened at least once on that PC. For personal, non-commercial use
   there is SOLIDWORKS for Makers:
   <https://www.solidworks.com/solution/solidworks-makers>. Claude on the web
   or on a phone can't reach SolidWorks on a PC.
3. Give the user the installation guide, and let them follow it themselves:
   <https://andrewbartels1.com/SolidworksMCP-python/getting-started/installation/>.
4. Tell them to quit Claude completely afterwards, from the system tray too,
   and open it again. Asking "What model is open in SolidWorks?" then shows
   whether it works.

Until then you can help plan the model: its sizes, the order of the features,
and the size and volume to expect at the end. Say that it is a plan. Never
describe a part as built, measured or saved when no tool did it.

If the tools are there but a call fails, follow the `solidworks-mcp` skill:
every error names its type and gives a hint.
