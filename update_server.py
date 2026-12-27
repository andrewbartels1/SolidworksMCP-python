"""Move the plugin to another release of the SolidWorks MCP server.

    uv run update_server.py 2.4.0

Changes the pinned version, renews uv.lock, copies the skill that ships with
that release and raises the plugin's own minor version.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

PACKAGE = "solidworks-mcp-python"
PLUGIN = Path(__file__).resolve().parent / "plugin"
SKILL = "solidworks-mcp"
# Runs inside the new release's temporary environment, which uv deletes afterwards.
COPY_SKILL = """
import shutil, sys
from importlib.util import find_spec
from pathlib import Path

package = Path(find_spec("solidworks_mcp").submodule_search_locations[0])
source, target = package / "skills" / sys.argv[1], Path(sys.argv[2])
if not (source / "SKILL.md").is_file():
    sys.exit("This release doesn't ship the skill the plugin needs.")
shutil.rmtree(target)
shutil.copytree(source, target)
"""


def replace(file: Path, pattern: str, text: str) -> None:
    """Replace the one place in a file that matches, or stop."""
    old = file.read_text(encoding="utf-8")
    new, count = re.subn(pattern, text, old)
    if count != 1:
        sys.exit(f"{file.name}: expected one match for {pattern}, found {count}")
    file.write_text(new, encoding="utf-8", newline="\n")


def uv(*args: str) -> None:
    """Run uv in the plugin folder, and stop if it fails."""
    if subprocess.run(["uv", *args], cwd=PLUGIN, check=False).returncode:
        sys.exit("Stopped. Undo the half-made change with: git checkout -- plugin")


def main(server: str) -> None:
    """Update every place that names the server version."""
    manifest = PLUGIN / ".claude-plugin" / "plugin.json"
    current = json.loads(manifest.read_text(encoding="utf-8"))["version"]
    major, minor, _ = current.split(".")
    version = f"{major}.{int(minor) + 1}.0"

    project = PLUGIN / "pyproject.toml"
    replace(project, rf'{PACKAGE}==[^"]+', f"{PACKAGE}=={server}")
    replace(project, r'(?m)^version = "[^"]+"', f'version = "{version}"')
    replace(manifest, r'"version": "[^"]+"', f'"version": "{version}"')
    replace(PLUGIN / "README.md", rf"`{PACKAGE}` \d[\w.]*", f"`{PACKAGE}` {server}")
    uv("lock", "--upgrade")

    target = PLUGIN / "skills" / SKILL
    uv("run", "--frozen", "--isolated", "python", "-c", COPY_SKILL, SKILL, str(target))
    print(f"Plugin {version} now runs {PACKAGE} {server}.")
    print("Check it, then commit and push.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit(__doc__)
    main(sys.argv[1])
