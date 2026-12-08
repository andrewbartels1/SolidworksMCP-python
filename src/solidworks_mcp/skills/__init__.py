"""The agent skill shipped with the server, and the instructions sent at connection.

The skill folder (``solidworks-mcp/``) is plain files inside the package, so
every install has it: the server serves it as ``skill://`` resources, and
``solidworks-mcp skill install`` copies it into an agent's skills folder.
"""

from __future__ import annotations

from pathlib import Path

#: The skill's name, as in its ``SKILL.md`` frontmatter and its folder name.
SKILL_NAME = "solidworks-mcp"

#: The packaged skill folder.
SKILL_DIR = Path(__file__).parent / SKILL_NAME

#: Sent in the MCP initialize response: only what every session needs.
SERVER_INSTRUCTIONS = """\
SolidWorks MCP server: drive SolidWorks parts, assemblies and drawings.

- Start with `get_model_info` (or `list_open_documents`) to see what is open. With several open, give each change `expect_document` (path or title).
- Build in this order: `create_part`, `create_sketch`, draw (`add_rectangle`, \
`add_circle`, ...), `exit_sketch`, then the feature (`create_extrusion`, \
`create_cut_extrude`, `create_revolve`). Features use the sketch `sketch_name` \
names, or the one you closed last.
- Put sizes in the sketch from the start, not afterwards: `set_equation` for each \
variable, then dimension what you draw (`width: "=Width"` in `add_rectangle`, or \
`add_sketch_dimension`). `exit_sketch` fully defines the rest; check its \
`defined_by_design`: a Fix relation pins geometry instead of sizing it.
- Fillets and chamfers on a solid go last: `add_fillet` and `add_chamfer` after every boss and cut, at the end of the feature tree.
- Inputs are millimetres and degrees unless a field says metres.
- A tool's success does not prove the geometry is right: finish a build with \
`verify_model`, giving the size, volume or counts you expect.
- A tool whose description starts "Not available yet" returns `not_supported`; \
use the tool it names instead.
- On an error, read `error_type` and `hint`; `rebuild_model` names failing \
features and `undo` steps back.

Full guidance (workflows, selection, units, known limits): read the resource \
skill://solidworks-mcp/SKILL.md.
"""

#: Added in search mode (``SOLIDWORKS_MCP_TOOL_MODE=search``).
_SEARCH_MODE = """
Search mode is on: most tools aren't listed. Call `search_tools` with what you \
want to do in plain words ("fillet edges", "save as STEP"); it returns the \
best matches with their inputs. Run one with `call_tool`, giving its `name` \
and `arguments`. Search again for each new kind of step.
"""


def server_instructions(
    toolsets: tuple[str, ...] = ("all",), mode: str = "list"
) -> str:
    """The instructions for the chosen toolsets and tool mode.

    Args:
        toolsets: The toolsets shown, or ``("all",)``.
        mode: ``list`` or ``search``.

    Returns:
        str: :data:`SERVER_INSTRUCTIONS`, plus a line naming the toolsets
        when some are hidden and a paragraph on searching in search mode.
    """
    text = SERVER_INSTRUCTIONS
    if "all" not in toolsets:
        text += (
            f"\nOnly these toolsets are on: {', '.join(toolsets)}. Tools from the "
            "others are hidden; the user turns them on with SOLIDWORKS_MCP_TOOLSETS.\n"
        )
    if mode == "search":
        text += _SEARCH_MODE
    return text
