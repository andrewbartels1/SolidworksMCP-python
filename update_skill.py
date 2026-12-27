"""Bring the plugin's skill up to a release of the SolidWorks MCP server.

    uv run update_skill.py 2.4.0

Copies the skill that ships with that release, changes the server version in
the plugin's README and raises the plugin's own minor version.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PACKAGE = "solidworks-mcp-python"
PLUGIN = Path(__file__).resolve().parent / "plugin"
SKILL = "solidworks-mcp"
# Runs inside the release's temporary environment, which uv deletes afterwards.
COPY_SKILL = """
import shutil, sys
from importlib.util import find_spec
from pathlib import Path

package = Path(find_spec("solidworks_mcp").submodule_search_locations[0])
source = package / "skills" / sys.argv[1]
if not (source / "SKILL.md").is_file():
    sys.exit("This release doesn't ship the skill the plugin needs.")
shutil.copytree(source, sys.argv[2])
"""


def replace(file: Path, pattern: str, text: str) -> None:
    """Replace the one place in a file that matches, or stop."""
    old = file.read_text(encoding="utf-8")
    new, count = re.subn(pattern, text, old)
    if count != 1:
        sys.exit(f"{file.name}: expected one match for {pattern}, found {count}")
    file.write_text(new, encoding="utf-8", newline="\n")


def main(server: str) -> None:
    """Copy the release's skill, then change both version numbers."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / SKILL
        command = ["uv", "run", "--no-project", "--isolated", "--python", "3.13"]
        command += ["--with", f"{PACKAGE}=={server}"]
        command += ["python", "-c", COPY_SKILL, SKILL, str(copy)]
        if subprocess.run(command, check=False).returncode:
            sys.exit("Stopped. Nothing was changed.")
        shutil.rmtree(PLUGIN / "skills" / SKILL)
        shutil.copytree(copy, PLUGIN / "skills" / SKILL)

    manifest = PLUGIN / ".claude-plugin" / "plugin.json"
    current = json.loads(manifest.read_text(encoding="utf-8"))["version"]
    major, minor, _ = current.split(".")
    version = f"{major}.{int(minor) + 1}.0"
    replace(manifest, r'"version": "[^"]+"', f'"version": "{version}"')
    replace(PLUGIN / "README.md", r"server version \d[\w.]*", f"server version {server}")
    print(f"Plugin {version} now has the skill from {PACKAGE} {server}.")
    print("Check it, then commit and push.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit(__doc__)
    main(sys.argv[1])
