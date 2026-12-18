"""Run trials: one non-interactive Claude Code session each, one at a time.

Each trial runs ``claude -p`` in its own new folder, signed in the way the
user's Claude Code is (a subscription works; ``--bare`` would demand an API
key, so it isn't used). The user's own settings, plugins and skills are left
out (``--setting-sources project,local``, and the trial folder holds none),
auto-memory is off, only this server is connected (``--mcp-config`` with
``--strict-mcp-config``) and only its tools are allowed (``--permission-mode
dontAsk``: anything else is refused, not asked about). Claude Code's own
built-in skills stay, alike in every arm. A skill arm adds one folder holding
only the skill under test (``--add-dir``). The transcript is the session's
``stream-json`` output.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .metrics import SERVER
from .tasks import Task

#: Each trial's files: the transcript, the agent's stderr and the record.
TRANSCRIPT = "transcript.jsonl"
STDERR = "stderr.txt"
RECORD = "trial.json"
#: The folder a trial's agent works and saves in.
WORK = "work"
#: Set for every trial: no memory is read or written between sessions.
TRIAL_ENV = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
#: Where the VS Code extension keeps Claude Code, under the user's home.
_EXTENSION_BINARY = (
    ".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude*"
)


def find_claude(
    home: Path | None = None, which: Callable[[str], str | None] = shutil.which
) -> str:
    """The Claude Code executable: on ``PATH``, else the VS Code extension's.

    Args:
        home: The user's home folder (tests pass one).
        which: Looks a command up on ``PATH``.

    Returns:
        str: Its path, or ``claude`` when none is found (the run then fails
        to start each trial and says so in its record).
    """
    on_path = which("claude")
    if on_path:
        return on_path
    found = sorted(
        (home or Path.home()).glob(_EXTENSION_BINARY), key=lambda p: p.stat().st_mtime
    )
    return str(found[-1]) if found else "claude"


@dataclass(frozen=True)
class Arm:
    """One setup to compare.

    Attributes:
        name: Short name, e.g. ``baseline`` or ``usage-skill``.
        model: The model, as ``claude --model`` takes it.
        effort: The effort level, as ``claude --effort`` takes it.
        skill: A skill folder (holding ``SKILL.md``), or ``None``.
        max_turns: The trial's turn cap.
    """

    name: str
    model: str
    effort: str
    skill: Path | None = None
    max_turns: int = 150


def mcp_config(python: str = sys.executable) -> dict[str, Any]:
    """The trial's MCP config: only this server, started as a client would.

    Args:
        python: The interpreter with ``solidworks_mcp`` installed.

    Returns:
        dict[str, Any]: The ``--mcp-config`` JSON.
    """
    return {
        "mcpServers": {
            SERVER: {
                "command": python,
                "args": ["-m", "solidworks_mcp.server"],
                "env": {"PY_KEY_VALUE_DISABLE_BEARTYPE": "true"},
            }
        }
    }


def stage_skill(skill: Path, root: Path) -> Path:
    """Copy one skill where ``--add-dir`` finds it: ``<root>/.claude/skills/<name>``.

    Args:
        skill: The skill folder.
        root: The folder to pass to ``--add-dir``.

    Returns:
        Path: ``root``.

    Raises:
        FileNotFoundError: The folder has no ``SKILL.md``.
    """
    if not (skill / "SKILL.md").exists():
        raise FileNotFoundError(f"No SKILL.md in {skill}")
    shutil.copytree(skill, root / ".claude" / "skills" / skill.name, dirs_exist_ok=True)
    return root


def command(
    claude: str, arm: Arm, task: Task, config: Path, skill_root: Path | None
) -> list[str]:
    """The ``claude -p`` command for one trial.

    Args:
        claude: The Claude Code executable.
        arm: The arm.
        task: The task.
        config: The MCP config file.
        skill_root: The staged skill folder, for a skill arm.

    Returns:
        list[str]: The argument list.
    """
    args = [
        claude,
        "-p",
        task.prompt,
        "--output-format",
        "stream-json",
        "--verbose",
        "--setting-sources",
        "project,local",
        "--mcp-config",
        str(config),
        "--strict-mcp-config",
        "--allowedTools",
        f"mcp__{SERVER}",
        "--permission-mode",
        "dontAsk",
        "--model",
        arm.model,
        "--effort",
        arm.effort,
        "--max-turns",
        str(arm.max_turns),
    ]
    if skill_root is not None:
        args += ["--add-dir", str(skill_root)]
    return args


def trial_folder(run: Path, task: Task, arm: Arm, number: int) -> Path:
    """Where one trial's files go: ``<run>/<task>/<arm>/<n>``."""
    return run / task.id / arm.name / str(number)


def run_trial(
    claude: str,
    arm: Arm,
    task: Task,
    folder: Path,
    sample: Path,
    versions: dict[str, Any],
    timeout_s: float,
    launch: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Run one trial and write its record.

    Args:
        claude: The Claude Code executable.
        arm: The arm.
        task: The task.
        folder: The trial's new folder.
        sample: The sample folder the task's inputs come from.
        versions: Server and SolidWorks versions, recorded as they are.
        timeout_s: Seconds before the session is stopped.
        launch: Runs the command (tests pass a stub).

    Returns:
        dict[str, Any]: The trial record, also written to ``trial.json``.

    Raises:
        FileExistsError: The folder already holds a trial.
    """
    if folder.exists():
        raise FileExistsError(f"{folder} already holds a trial")
    work = folder / WORK
    work.mkdir(parents=True)
    for name in task.inputs:
        shutil.copy2(sample / name, work / name)
    config = folder / "mcp.json"
    config.write_text(json.dumps(mcp_config(), indent=2), encoding="utf-8")
    skill_root = stage_skill(arm.skill, folder / "skill") if arm.skill else None
    started = datetime.now(UTC)
    with (
        (folder / TRANSCRIPT).open("w", encoding="utf-8") as out,
        (folder / STDERR).open("w", encoding="utf-8") as err,
    ):
        try:
            done = launch(
                command(claude, arm, task, config, skill_root),
                cwd=work,
                stdout=out,
                stderr=err,
                timeout=timeout_s,
                check=False,
                env={**os.environ, **TRIAL_ENV},
            )
            exit_code: int | None = done.returncode
        except subprocess.TimeoutExpired:
            exit_code = None
    record = {
        "task": task.id,
        "arm": {**asdict(arm), "skill": str(arm.skill) if arm.skill else None},
        "outputs": task.outputs,
        "started": started.isoformat(),
        "seconds": (datetime.now(UTC) - started).total_seconds(),
        "exit_code": exit_code,
        "timed_out": exit_code is None,
        "versions": versions,
    }
    (folder / RECORD).write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record
