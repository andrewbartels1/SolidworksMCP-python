"""The evals command: answer-key, run, grade and report (spec: agents/skill-evaluation)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import typer
from typer.testing import CliRunner

from solidworks_mcp.config import SolidWorksMCPConfig
from solidworks_mcp.evals import cli
from solidworks_mcp.evals.tasks import Task
from solidworks_mcp.selftest import cli as selftest_cli
from tests.solidworks_mcp.evals.fakes import BLOCK_KEY, mass_properties
from tests.solidworks_mcp.selftest.caller_stub import CallerStub

DATA = Path(__file__).parents[2] / "live" / "data" / "ujoint"


class _Server:
    """A connected server whose adapter reports a revision."""

    def __init__(self, ok: bool = True) -> None:
        info = SimpleNamespace(is_success=ok, data={"revision": "35.0.0"})

        async def get_application_info():
            return info

        self.adapter = SimpleNamespace(get_application_info=get_application_info)


@pytest.fixture
def ready(monkeypatch):
    """SolidWorks can be driven; the work runs against a stub caller."""
    monkeypatch.setattr(cli, "precheck", lambda: None)
    monkeypatch.setattr(cli, "installed_versions", lambda: [2027])
    seen = {}

    async def with_solidworks(work):
        seen["result"] = await work(seen.get("call", CallerStub()), _Server())
        return seen["result"]

    monkeypatch.setattr(cli, "with_solidworks", with_solidworks)
    return seen


def test_with_no_command_the_help_is_shown() -> None:
    result = CliRunner().invoke(cli.app, [])

    assert "answer-key" in result.output


@pytest.mark.parametrize(
    "command", [["answer-key"], ["run", "--arm", "a:b:c"], ["grade", "x"]]
)
def test_a_command_that_needs_solidworks_stops_without_it(monkeypatch, command) -> None:
    monkeypatch.setattr(cli, "precheck", lambda: "SolidWorks is not running.")

    result = CliRunner().invoke(cli.app, command)

    assert result.exit_code == 2
    assert "SolidWorks is not running." in result.output


@pytest.mark.asyncio
async def test_with_solidworks_connects_and_always_disconnects(monkeypatch) -> None:
    monkeypatch.setattr(cli, "installed_versions", lambda: [2027])
    servers = []

    async def start(config: SolidWorksMCPConfig):
        assert (config.mock_solidworks, config.solidworks_year) == (False, 2027)
        config.mock_solidworks = True
        servers.append(await selftest_cli._start_server(config))
        return servers[-1]

    async def work(call, server):
        reply = await call("list_open_documents", record=False)
        return reply["status"], server is servers[0]

    assert await cli.with_solidworks(work, start) == ("success", True)
    assert not servers[0].adapter.is_connected()


def test_the_answer_key_is_written(ready, monkeypatch, tmp_path: Path) -> None:
    seen = {}

    async def build_key(call, folder, revision):
        seen["folder"], seen["revision"] = folder, revision
        return {"measured_on": revision, "entries": {"pin": BLOCK_KEY}}

    monkeypatch.setattr(cli, "build_key", build_key)
    out = tmp_path / "key.json"

    result = CliRunner().invoke(cli.app, ["answer-key", "--out", str(out)])

    assert result.exit_code == 0, result.output
    assert "Measured 1 sample files" in result.output
    assert seen["revision"] == "35.0.0"
    assert "SOLIDWORKS 2027" in str(seen["folder"])
    assert json.loads(out.read_text(encoding="utf-8"))["entries"] == {"pin": BLOCK_KEY}


def test_the_answer_key_without_a_revision(ready, monkeypatch, tmp_path: Path) -> None:
    async def build_key(call, folder, revision):
        return {"measured_on": revision, "entries": {}, "folder": str(folder)}

    monkeypatch.setattr(cli, "build_key", build_key)

    async def with_solidworks(work):
        return await work(CallerStub(), _Server(ok=False))

    monkeypatch.setattr(cli, "with_solidworks", with_solidworks)
    out = tmp_path / "key.json"

    CliRunner().invoke(cli.app, ["answer-key", "--year", "2026", "--out", str(out)])

    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["measured_on"] is None and "SOLIDWORKS 2026" in written["folder"]


def test_an_arm_is_parsed() -> None:
    assert cli.parse_arm("skill:opus:high:skills/usage", 50) == cli.Arm(
        "skill", "opus", "high", Path("skills/usage"), 50
    )
    assert cli.parse_arm("base:opus:high", 150).skill is None


def test_an_incomplete_arm_is_refused() -> None:
    with pytest.raises(typer.BadParameter, match="NAME:MODEL:EFFORT"):
        cli.parse_arm("base:opus", 150)


TASKS = [Task("part-a", "", {}), Task("assembly-b", "", {}), Task("full", "", {})]


def test_the_part_tasks_are_the_default() -> None:
    assert [t.id for t in cli.pick_tasks(TASKS, [])] == ["part-a"]
    assert [t.id for t in cli.pick_tasks(TASKS, ["full", "part-a"])] == [
        "full",
        "part-a",
    ]


def test_an_unknown_task_is_refused_with_the_list() -> None:
    with pytest.raises(typer.BadParameter, match="No task nope. Tasks: part-a"):
        cli.pick_tasks(TASKS, ["nope"])


def _sample(tmp_path: Path) -> Path:
    sample = tmp_path / "sample"
    sample.mkdir()
    return sample


def _launch(args, **options):
    (options["cwd"] / "pin.SLDPRT").write_bytes(b"")
    return SimpleNamespace(returncode=0)


@pytest.mark.asyncio
async def test_every_trial_is_run_graded_and_cleaned_up(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cli, "DATA", DATA)
    monkeypatch.setattr(cli, "sample_folder", lambda year: _sample(tmp_path))
    monkeypatch.setattr(cli, "installed_versions", lambda: [2027])
    monkeypatch.setattr(cli, "load_key", lambda path: {"pin": BLOCK_KEY})
    call = CallerStub(
        {
            "verify_model": {
                "measured": {"document_type": "part", "solid_body_count": 1}
            },
            "get_mass_properties": {"mass_properties": mass_properties()},
        }
    )
    arms = [cli.Arm("base", "opus", "high"), cli.Arm("other", "opus", "high")]
    task = Task("part-pin", "Build it.", {"pin.SLDPRT": "pin"})

    grades = await cli.run_all(
        call, _Server(), "claude", arms, [task], 2, tmp_path / "run", 60, _launch
    )

    assert [(g["arm"], g["trial"], g["passed"]) for g in grades] == [
        ("base", "1", True),
        ("other", "1", True),
        ("base", "2", True),
        ("other", "2", True),
    ]
    record = json.loads(
        (tmp_path / "run" / "part-pin" / "base" / "1" / "trial.json").read_text(
            encoding="utf-8"
        )
    )
    assert record["versions"]["solidworks"] == "35.0.0"
    assert [entry[0] for entry in call.log].count("list_open_documents") == 1 + 4 * 2


@pytest.mark.asyncio
async def test_a_run_leaves_the_launcher_to_the_runner(
    monkeypatch, tmp_path: Path
) -> None:
    seen = []
    monkeypatch.setattr(cli, "sample_folder", lambda year: _sample(tmp_path))
    monkeypatch.setattr(cli, "installed_versions", lambda: [2027])
    monkeypatch.setattr(cli, "load_key", lambda path: {"pin": BLOCK_KEY})

    def run_trial(claude, arm, task, folder, sample, versions, timeout_s, **extra):
        seen.append((versions["solidworks"], extra))
        folder.mkdir(parents=True)
        record = {"task": task.id, "arm": {"name": arm.name, "model": "o", "effort": "h"},
                  "outputs": task.outputs, "timed_out": False}  # fmt: skip
        (folder / "trial.json").write_text(json.dumps(record), encoding="utf-8")

    monkeypatch.setattr(cli, "run_trial", run_trial)
    task = Task("part-pin", "Build it.", {"pin.SLDPRT": "pin"})
    arms = [cli.Arm("b", "o", "h")]

    grades = await cli.run_all(
        CallerStub(), _Server(ok=False), "claude", arms, [task], 1, tmp_path / "run", 60
    )

    assert seen == [(None, {})]
    assert grades[0]["passed"] is False


@pytest.mark.asyncio
async def test_a_run_refuses_while_documents_are_open(tmp_path: Path) -> None:
    call = CallerStub(
        {"list_open_documents": {"documents": [{"title": "mine.SLDPRT"}]}}
    )

    with pytest.raises(typer.Exit):
        await cli.run_all(call, _Server(), "claude", [], [], 1, tmp_path, 60)
    assert [entry[0] for entry in call.log] == ["list_open_documents"]


def test_the_run_command_runs_then_reports(ready, monkeypatch, tmp_path: Path) -> None:
    seen = {}

    async def run_all(call, server, claude, arms, tasks, trials, run, timeout_s):
        seen.update(
            arms=arms,
            tasks=[t.id for t in tasks],
            trials=trials,
            run=run,
            claude=claude,
        )
        trial = run / "part-pin" / "base" / "1"
        trial.mkdir(parents=True)
        grade = {
            "arm": "base",
            "task": "part-pin",
            "passed": True,
            "part_score": 1.0,
            "process": {},
        }
        (trial / "grade.json").write_text(json.dumps(grade), encoding="utf-8")
        return [grade]

    monkeypatch.setattr(cli, "run_all", run_all)
    monkeypatch.setattr(cli, "find_claude", lambda: "found/claude.exe")
    monkeypatch.setattr(cli, "DATA", DATA)
    monkeypatch.setattr(cli, "RUNS", tmp_path)
    args = [
        "run",
        "--arm",
        "base:opus:high",
        "--arm",
        "skill:opus:high:s",
        "--task",
        "part-pin",
        "--trials",
        "2",
        "--run",
        "r1",
    ]

    result = CliRunner().invoke(cli.app, args)

    assert result.exit_code == 0, result.output
    assert [a.name for a in seen["arms"]] == ["base", "skill"]
    assert seen["claude"] == "found/claude.exe"
    assert (seen["tasks"], seen["trials"], seen["run"]) == (
        ["part-pin"],
        2,
        tmp_path / "r1",
    )
    assert f"Run written to {tmp_path / 'r1'}" in result.output
    assert (tmp_path / "r1" / "report.md").exists()


def test_a_one_arm_run_names_its_folder_by_the_time(
    ready, monkeypatch, tmp_path: Path
) -> None:
    async def run_all(call, server, claude, arms, tasks, trials, run, timeout_s):
        run.mkdir(parents=True)
        return []

    monkeypatch.setattr(cli, "run_all", run_all)
    monkeypatch.setattr(cli, "DATA", DATA)
    monkeypatch.setattr(cli, "RUNS", tmp_path)

    result = CliRunner().invoke(cli.app, ["run", "--arm", "base:opus:high"])

    assert result.exit_code == 0, result.output
    assert len(list(tmp_path.iterdir())) == 1


def test_a_run_is_regraded(ready, monkeypatch, tmp_path: Path) -> None:
    for n in ("1", "2"):
        trial = tmp_path / "part-pin" / "base" / n
        trial.mkdir(parents=True)
        (trial / "trial.json").write_text("{}", encoding="utf-8")
    graded = []

    async def grade_trial(call, folder, key):
        graded.append(folder.name)

    monkeypatch.setattr(cli, "grade_trial", grade_trial)
    monkeypatch.setattr(cli, "DATA", DATA)

    result = CliRunner().invoke(cli.app, ["grade", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert graded == ["1", "2"]
    assert "Regraded 2 trials" in result.output


def test_the_report_command_writes_report_md(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        cli.app, ["report", str(tmp_path), "--a", "x", "--b", "x"]
    )

    assert result.exit_code == 0, result.output
    assert (tmp_path / "report.md").read_text(encoding="utf-8").startswith("| arm |")


def test_runs_are_written_outside_the_repository() -> None:
    """A trial inside the repository would read its CLAUDE.md."""
    repo = Path(__file__).resolve().parents[3]

    assert not cli.RUNS.resolve().is_relative_to(repo)
    assert cli.RUNS.parts[-2:] == ("solidworks_mcp", "evals")
