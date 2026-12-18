"""The tasks are cut from the one U-joint prompt (spec: agents/skill-evaluation)."""

from __future__ import annotations

from pathlib import Path

import pytest

from solidworks_mcp.evals import tasks

PROMPT = (
    Path(__file__).parents[2] / "live" / "data" / "ujoint" / "prompt.md"
).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def built() -> dict[str, tasks.Task]:
    return {task.id: task for task in tasks.build_tasks(PROMPT)}


def test_every_part_and_assembly_and_the_full_build(built) -> None:
    assert list(built) == [
        "part-bracket",
        "part-yoke_male",
        "part-yoke_female",
        "part-spider",
        "part-pin",
        "part-crank-shaft",
        "part-crank-arm",
        "part-crank-knob",
        "assembly-crank-sub",
        "assembly-ujoint",
        "full",
    ]


def test_a_part_task_reads_its_own_section(built) -> None:
    task = built["part-pin"]

    assert task.prompt.startswith(tasks.PART_OPENING)
    assert "**5. pin.SLDPRT:**" in task.prompt
    assert "spider" not in task.prompt
    assert task.prompt.endswith(tasks.PART_CLOSING)
    assert (task.outputs, task.inputs) == ({"pin.SLDPRT": "pin"}, ())


def test_the_female_yoke_carries_the_male_yoke_as_reference(built) -> None:
    prompt = built["part-yoke_female"].prompt

    assert "don't build that one" in prompt
    assert "**2. Yoke_male.SLDPRT" in prompt


def test_an_assembly_task_is_given_its_parts(built) -> None:
    task = built["assembly-crank-sub"]

    assert task.prompt.startswith(tasks.ASSEMBLY_OPENING)
    assert task.outputs == {"crank sub.SLDASM": "crank sub"}
    assert task.inputs == tasks.ASSEMBLY_INPUTS["crank sub"]


def test_the_full_build_is_the_whole_prompt(built) -> None:
    task = built["full"]

    assert task.prompt == PROMPT
    assert len(task.outputs) == 10
    assert task.outputs["UJoint.SLDASM"] == "ujoint"


def test_the_closing_instructions_are_not_in_the_last_section() -> None:
    _name, text = tasks.sections(PROMPT)["ujoint"]

    assert tasks._CLOSING not in text
