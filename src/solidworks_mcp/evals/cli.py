"""``python -m solidworks_mcp.evals``: answer-key, run, grade and report.

Run from the repository: the U-joint prompt and answer key live in
``tests/live/data/ujoint`` and runs are written under the git-ignored
``.solidworks_mcp/evals``.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any

import typer

from ..config import SolidWorksMCPConfig, load_config
from ..selftest.cli import _start_server, precheck
from ..selftest.results import ToolCaller
from ..setup.solidworks import installed_versions
from .answer_key import build_key, load_key, sample_folder
from .grade import grade_trial
from .measure import close_all, open_documents
from .report import compare, load_grades, markdown, summarise
from .runner import RECORD, Arm, run_trial, trial_folder
from .tasks import Task, build_tasks

#: The U-joint prompt and answer key, relative to the repository.
DATA = Path("tests/live/data/ujoint")
#: Where runs are written; git ignores ``.solidworks_mcp/``.
RUNS = Path(".solidworks_mcp/evals")

app = typer.Typer(add_completion=False, no_args_is_help=True)


@app.callback()
def main() -> None:
    """Grade agent runs against SolidWorks' U-Joint sample (#207)."""


async def with_solidworks(
    work: Callable[[ToolCaller, Any], Awaitable[Any]],
    start_server: Callable[[SolidWorksMCPConfig], Any] = _start_server,
) -> Any:
    """Connect the server as the selftest does and run ``work`` with a tool caller.

    Args:
        work: Called with the caller and the connected server.
        start_server: Builds and connects the server (tests pass a stub).

    Returns:
        Any: What ``work`` returns.
    """
    from fastmcp import Client

    config = load_config(None)
    config.mock_solidworks = False
    config.log_level = "WARNING"
    config.solidworks_year = installed_versions()[0]
    server = await start_server(config)
    try:
        async with Client(server.mcp) as client:
            return await work(ToolCaller(client), server)
    finally:
        await server.adapter.disconnect()


def _require_solidworks() -> None:
    """Stop with the selftest's advice when SolidWorks can't be driven here.

    Raises:
        typer.Exit: With code 2 when it can't.
    """
    problem = precheck()
    if problem:
        typer.echo(problem)
        raise typer.Exit(2)


@app.command("answer-key")
def answer_key(
    year: int | None = typer.Option(
        None, "--year", help="The release whose sample to measure; default the newest."
    ),
    out: Path = typer.Option(
        DATA / "answer_key.json", "--out", help="Where to write it."
    ),
) -> None:
    """Measure SolidWorks' U-Joint sample and write the answer key.

    \f
    Args:
        year: The SolidWorks release.
        out: The JSON file to write.
    """
    _require_solidworks()
    folder = sample_folder(year or installed_versions()[0])

    async def _work(call: ToolCaller, server: Any) -> dict[str, Any]:
        info = await server.adapter.get_application_info()
        revision = (info.data or {}).get("revision") if info.is_success else None
        return await build_key(call, folder, revision)

    key = asyncio.run(with_solidworks(_work))
    out.write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    typer.echo(f"Measured {len(key['entries'])} sample files into {out}")


def parse_arm(spec: str, budget_usd: float, max_turns: int) -> Arm:
    """An arm from ``NAME:MODEL:EFFORT[:SKILL_FOLDER]``.

    Args:
        spec: The arm, e.g. ``baseline:opus:medium``.
        budget_usd: Each trial's spending cap.
        max_turns: Each trial's turn cap.

    Returns:
        Arm: The arm.

    Raises:
        typer.BadParameter: The spec has too few parts.
    """
    name, _, rest = spec.partition(":")
    model, _, rest = rest.partition(":")
    effort, _, skill = rest.partition(":")
    if not (name and model and effort):
        raise typer.BadParameter(
            f"{spec!r}: give NAME:MODEL:EFFORT, and :SKILL_FOLDER for a skill arm"
        )
    return Arm(
        name, model, effort, Path(skill) if skill else None, budget_usd, max_turns
    )


def pick_tasks(tasks: list[Task], ids: list[str]) -> list[Task]:
    """The tasks named, or every part task when none is.

    Args:
        tasks: Every task.
        ids: Task ids asked for.

    Returns:
        list[Task]: The tasks, in the order given.

    Raises:
        typer.BadParameter: An id names no task.
    """
    if not ids:
        return [t for t in tasks if t.id.startswith("part-")]
    by_id = {t.id: t for t in tasks}
    unknown = [i for i in ids if i not in by_id]
    if unknown:
        raise typer.BadParameter(
            f"No task {', '.join(unknown)}. Tasks: {', '.join(by_id)}"
        )
    return [by_id[i] for i in ids]


async def run_all(
    call: ToolCaller,
    server: Any,
    claude: str,
    arms: list[Arm],
    tasks: list[Task],
    trials: int,
    run: Path,
    timeout_s: float,
    launch: Callable[..., Any] | None = None,
) -> list[dict[str, Any]]:
    """Run and grade every trial, one at a time, arms interleaved.

    Refuses to start while any document is open, so the user's work is
    never closed. Between trials every document is closed unsaved.

    Args:
        call: The tool caller.
        server: The connected server, for the SolidWorks revision.
        claude: The Claude Code executable.
        arms: The arms.
        tasks: The tasks.
        trials: Trials per arm and task.
        run: The run folder.
        timeout_s: Seconds before a trial is stopped.
        launch: Runs a trial's command (tests pass a stub).

    Returns:
        list[dict[str, Any]]: Every grade.

    Raises:
        typer.Exit: Documents are open.
    """
    if await open_documents(call):
        typer.echo(
            "Close every document in SolidWorks first; a run closes all of them."
        )
        raise typer.Exit(2)
    info = await server.adapter.get_application_info()
    versions = {
        "solidworks": (info.data or {}).get("revision") if info.is_success else None,
        "solidworks_mcp": package_version("solidworks-mcp-python"),
    }
    key = load_key(DATA / "answer_key.json")
    sample = sample_folder(installed_versions()[0])
    grades = []
    for number in range(1, trials + 1):
        for task in tasks:
            for arm in arms:
                folder = trial_folder(run, task, arm, number)
                typer.echo(f"{task.id} / {arm.name} / trial {number}")
                extra = {} if launch is None else {"launch": launch}
                run_trial(
                    claude, arm, task, folder, sample, versions, timeout_s, **extra
                )
                await close_all(call)
                grades.append(await grade_trial(call, folder, key))
                await close_all(call)
    return grades


@app.command()
def run(
    arm: list[str] = typer.Option(
        ..., "--arm", help="NAME:MODEL:EFFORT[:SKILL_FOLDER]; give two to compare."
    ),
    task: list[str] = typer.Option(
        [], "--task", help="A task id; default every part task."
    ),
    trials: int = typer.Option(5, "--trials", min=1, help="Trials per arm and task."),
    claude: str = typer.Option(
        "claude", "--claude", help="The Claude Code executable."
    ),
    budget: float = typer.Option(
        5.0, "--budget-usd", help="Each trial's spending cap."
    ),
    max_turns: int = typer.Option(150, "--max-turns", help="Each trial's turn cap."),
    timeout: float = typer.Option(3600.0, "--timeout-s", help="Each trial's time cap."),
    name: str = typer.Option(
        "", "--run", help="The run's folder name; default the start time."
    ),
) -> None:
    """Run trials (this spends model tokens), grade each, and print the report.

    \f
    Args:
        arm: The arms.
        task: The task ids.
        trials: Trials per arm and task.
        claude: The Claude Code executable.
        budget: Each trial's spending cap in US dollars.
        max_turns: Each trial's turn cap.
        timeout: Each trial's time cap in seconds.
        name: The run's folder name.
    """
    _require_solidworks()
    arms = [parse_arm(a, budget, max_turns) for a in arm]
    tasks = pick_tasks(
        build_tasks((DATA / "prompt.md").read_text(encoding="utf-8")), task
    )
    folder = RUNS / (name or datetime.now(UTC).strftime("%Y%m%d-%H%M%S"))

    async def _work(call: ToolCaller, server: Any) -> list[dict[str, Any]]:
        return await run_all(call, server, claude, arms, tasks, trials, folder, timeout)

    asyncio.run(with_solidworks(_work))
    typer.echo(f"Run written to {folder}")
    report(
        folder,
        k=min(trials, 3),
        a=arms[0].name,
        b=arms[-1].name if len(arms) > 1 else "",
    )


@app.command()
def grade(
    folder: Path = typer.Argument(
        ..., help="A run folder; every trial in it is regraded."
    ),
) -> None:
    """Regrade every trial of a run (after the answer key changed, say).

    \f
    Args:
        folder: The run folder.
    """
    _require_solidworks()
    key = load_key(DATA / "answer_key.json")
    trials = sorted(p.parent for p in folder.rglob(RECORD))

    async def _work(call: ToolCaller, server: Any) -> None:
        for trial in trials:
            await close_all(call)
            await grade_trial(call, trial, key)
        await close_all(call)

    asyncio.run(with_solidworks(_work))
    typer.echo(f"Regraded {len(trials)} trials in {folder}")


@app.command()
def report(
    folder: Path = typer.Argument(..., help="A run folder."),
    k: int = typer.Option(3, "--k", min=1, help="The k of pass^k."),
    a: str = typer.Option("", "--a", help="The arm under test."),
    b: str = typer.Option("", "--b", help="The arm it is compared with."),
) -> None:
    """Print a run's report, and write it to ``report.md`` in the run folder.

    \f
    Args:
        folder: The run folder.
        k: The k of pass^k.
        a: The arm under test.
        b: The arm it is compared with.
    """
    rows = summarise(load_grades(folder), k)
    comparison = compare(rows, a, b) if a and b and a != b else None
    text = markdown(rows, k, comparison)
    (folder / "report.md").write_text(text, encoding="utf-8")
    typer.echo(text)
