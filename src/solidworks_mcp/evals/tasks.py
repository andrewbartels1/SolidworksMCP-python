"""The U-joint tasks: each part alone, each assembly, and the full build.

Every task's text is cut from the one U-joint prompt (``prompt.md``), so a
short task reads exactly what the full build reads about that part. The
female yoke's section says it is "the same as the male yoke", so its task
carries the male yoke's section as reference. An assembly task is given the
sample's parts, copied into its folder, and builds only the assembly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

#: A section heading: ``**1. bracket.SLDPRT: ...`` or ``**3. Yoke_female.SLDPRT:**``.
_SECTION = re.compile(r"^\*\*(\d+)\.\s+([^:*]+\.SLD(?:PRT|ASM))", re.MULTILINE)
#: Where the full prompt's closing instructions start.
_CLOSING = "When it's all built"

PART_OPENING = (
    "I want to build one part of a small hand-cranked universal joint in "
    "SolidWorks. Please reason through it before you start drawing, check it "
    "once it's built, and tell me if something can't be done with the tools "
    "rather than guessing. All sizes are in millimetres (the original was "
    "drawn in inches, so the numbers are odd). SolidWorks' Y axis is up. Save "
    "it in this folder with the name given below."
)
ASSEMBLY_OPENING = (
    "I want to assemble part of a small hand-cranked universal joint in "
    "SolidWorks. Its parts are already in this folder. Please reason through "
    "the mates before you start, check the assembly once it's built, and tell "
    "me if something can't be done with the tools rather than guessing. All "
    "sizes are in millimetres. SolidWorks' Y axis is up. Save the assembly in "
    "this folder with the name given below."
)
PART_CLOSING = "When it's built, check its size and tell me what you couldn't do."
ASSEMBLY_CLOSING = (
    "When it's built, check its component and mate counts, say which rotations "
    "your mates leave free, and tell me what you couldn't do."
)
#: The reference note for a task that needs another part's section.
_REFERENCE = "For reference, here is the part it refers to; don't build that one:"


@dataclass(frozen=True)
class Task:
    """One prompt and what it must produce.

    Attributes:
        id: Short name, e.g. ``part-spider``.
        prompt: The text given to the agent.
        outputs: File the agent must save -> its answer-key entry.
        inputs: Sample files copied into the trial folder first.
    """

    id: str
    prompt: str
    outputs: dict[str, str]
    inputs: tuple[str, ...] = field(default=())


def key_name(file_name: str) -> str:
    """The answer-key entry for a file: its stem, lower case.

    Example:
        >>> key_name("Yoke_male.SLDPRT")
        'yoke_male'
    """
    return Path(file_name).stem.lower()


def sections(prompt: str) -> dict[str, tuple[str, str]]:
    """The prompt's numbered sections by key name.

    Args:
        prompt: The full U-joint prompt.

    Returns:
        dict[str, tuple[str, str]]: Key name -> (file name, section text).
    """
    body = prompt.split(_CLOSING, 1)[0]
    found = list(_SECTION.finditer(body))
    out: dict[str, tuple[str, str]] = {}
    for i, match in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(body)
        file_name = match.group(2).strip()
        out[key_name(file_name)] = (file_name, body[match.start() : end].strip())
    return out


#: Parts an assembly task is given, by the assembly's key name.
ASSEMBLY_INPUTS = {
    "crank sub": ("crank-shaft.sldprt", "crank-arm.sldprt", "crank-knob.sldprt"),
    "ujoint": (
        "bracket.sldprt",
        "Yoke_male.sldprt",
        "Yoke_female.sldprt",
        "spider.sldprt",
        "pin.sldprt",
        "crank-shaft.sldprt",
        "crank-arm.sldprt",
        "crank-knob.sldprt",
        "crank sub.SLDASM",
    ),
}
#: A part whose section refers to another's.
REFERS_TO = {"yoke_female": "yoke_male"}


def build_tasks(prompt: str) -> list[Task]:
    """Every task: the parts, the assemblies, then the full build.

    Args:
        prompt: The full U-joint prompt.

    Returns:
        list[Task]: Ids ``part-<key>``, ``assembly-<key>`` and ``full``.
    """
    parts = sections(prompt)
    tasks: list[Task] = []
    for key, (file_name, text) in parts.items():
        if key in ASSEMBLY_INPUTS:
            body = f"{ASSEMBLY_OPENING}\n\n{text}\n\n{ASSEMBLY_CLOSING}"
            tasks.append(
                Task(
                    f"assembly-{key.replace(' ', '-')}",
                    body,
                    {file_name: key},
                    ASSEMBLY_INPUTS[key],
                )
            )
            continue
        reference = REFERS_TO.get(key)
        extra = f"\n\n{_REFERENCE}\n\n{parts[reference][1]}" if reference else ""
        body = f"{PART_OPENING}\n\n{text}{extra}\n\n{PART_CLOSING}"
        tasks.append(Task(f"part-{key}", body, {file_name: key}))
    tasks.append(Task("full", prompt, {name: key for key, (name, _t) in parts.items()}))
    return tasks
