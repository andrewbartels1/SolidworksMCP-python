"""Each trial is one isolated Claude Code session (spec: agents/skill-evaluation)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from solidworks_mcp.evals import runner
from solidworks_mcp.evals.tasks import Task

TASK = Task("assembly-x", "Build it.", {"x.SLDASM": "x"}, ("a.sldprt",))


def _skill(tmp_path: Path) -> Path:
    skill = tmp_path / "usage"
    skill.mkdir()
    (skill / "SKILL.md").write_text("# usage", encoding="utf-8")
    return skill


def test_the_mcp_config_holds_only_this_server() -> None:
    config = runner.mcp_config("py.exe")

    assert list(config["mcpServers"]) == ["solidworks"]
    assert config["mcpServers"]["solidworks"]["args"] == ["-m", "solidworks_mcp.server"]


def test_a_skill_is_staged_where_add_dir_finds_it(tmp_path: Path) -> None:
    root = runner.stage_skill(_skill(tmp_path), tmp_path / "staged")

    assert (root / ".claude" / "skills" / "usage" / "SKILL.md").exists()


def test_a_folder_without_skill_md_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="No SKILL.md"):
        runner.stage_skill(tmp_path, tmp_path / "staged")


def test_the_command_isolates_the_session(tmp_path: Path) -> None:
    arm = runner.Arm("baseline", "opus", "medium", max_turns=40)

    args = runner.command("claude", arm, TASK, tmp_path / "mcp.json", None)

    assert args[:3] == ["claude", "-p", "Build it."]
    for flag in ("--strict-mcp-config", "--verbose"):
        assert flag in args
    assert "--bare" not in args  # it would refuse a subscription sign-in
    assert args[args.index("--setting-sources") + 1] == "project,local"
    assert args[args.index("--allowedTools") + 1] == "mcp__solidworks"
    assert args[args.index("--permission-mode") + 1] == "dontAsk"
    assert args[args.index("--max-turns") + 1] == "40"
    assert "--max-budget-usd" not in args
    assert "--add-dir" not in args


def test_a_skill_arm_adds_its_folder(tmp_path: Path) -> None:
    arm = runner.Arm("skill", "opus", "medium")

    args = runner.command("claude", arm, TASK, tmp_path / "mcp.json", tmp_path)

    assert args[-2:] == ["--add-dir", str(tmp_path)]


def test_the_trial_folder_is_task_arm_number(tmp_path: Path) -> None:
    arm = runner.Arm("baseline", "opus", "medium")

    assert (
        runner.trial_folder(tmp_path, TASK, arm, 2)
        == tmp_path / "assembly-x" / "baseline" / "2"
    )


def _sample(tmp_path: Path) -> Path:
    sample = tmp_path / "sample"
    sample.mkdir()
    (sample / "a.sldprt").write_bytes(b"part")
    return sample


def test_a_trial_runs_in_its_own_folder_and_is_recorded(tmp_path: Path) -> None:
    seen = {}

    def launch(args, **options):
        seen["args"], seen["cwd"], seen["env"] = args, options["cwd"], options["env"]
        options["stdout"].write('{"type": "result"}\n')
        return SimpleNamespace(returncode=0)

    arm = runner.Arm("skill", "opus", "medium", skill=_skill(tmp_path))
    folder = tmp_path / "run" / "1"

    record = runner.run_trial(
        "claude", arm, TASK, folder, _sample(tmp_path), {"solidworks": "35"}, 60, launch
    )

    assert seen["cwd"] == folder / runner.WORK
    assert seen["env"]["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"
    assert (folder / runner.WORK / "a.sldprt").read_bytes() == b"part"
    assert (folder / "skill" / ".claude" / "skills" / "usage" / "SKILL.md").exists()
    assert (folder / runner.TRANSCRIPT).read_text(encoding="utf-8").startswith("{")
    assert (record["exit_code"], record["timed_out"]) == (0, False)
    assert record["arm"]["skill"] == str(arm.skill)
    assert json.loads((folder / runner.RECORD).read_text(encoding="utf-8")) == record


def test_a_trial_that_runs_too_long_is_recorded_as_timed_out(tmp_path: Path) -> None:
    def launch(args, **options):
        raise subprocess.TimeoutExpired(args, options["timeout"])

    arm = runner.Arm("baseline", "opus", "medium")

    record = runner.run_trial(
        "claude", arm, TASK, tmp_path / "t", _sample(tmp_path), {}, 1, launch
    )

    assert (record["exit_code"], record["timed_out"], record["arm"]["skill"]) == (
        None,
        True,
        None,
    )


def test_a_folder_that_holds_a_trial_is_not_reused(tmp_path: Path) -> None:
    arm = runner.Arm("baseline", "opus", "medium")

    with pytest.raises(FileExistsError):
        runner.run_trial("claude", arm, TASK, tmp_path, tmp_path, {}, 1)


def test_claude_on_path_is_used_first(tmp_path: Path) -> None:
    assert (
        runner.find_claude(tmp_path, lambda name: "C:/bin/claude.exe")
        == "C:/bin/claude.exe"
    )


def test_otherwise_the_newest_vs_code_extension_is_used(tmp_path: Path) -> None:
    import os

    for n, version in enumerate(("2.1.1", "2.1.352")):
        binary = (
            tmp_path / ".vscode" / "extensions" / f"anthropic.claude-code-{version}-win32-x64"
            / "resources" / "native-binary" / "claude.exe"
        )  # fmt: skip
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"")
        os.utime(binary, (n, n))

    found = runner.find_claude(tmp_path, lambda name: None)

    assert "2.1.352" in found


def test_with_no_claude_the_bare_name_is_given(tmp_path: Path) -> None:
    assert runner.find_claude(tmp_path, lambda name: None) == "claude"
