"""Classify tool failures into actionable error categories.

The MCP tool error boundary (``tool_boundary``) asks this module what kind of
failure it is looking at, so the payload can carry an ``error_type`` and a
``hint`` telling the caller what to do next instead of an opaque message.

Adapter errors usually arrive as *strings* - ``_handle_com_operation`` flattens
COM exceptions to ``"COM error in <op>: (<hresult>, '<text>', ...)"`` - so every
rule can match on the message text, and COM rules also on the HRESULT taken
from either a ``com_error`` exception or that text.

Rules are evaluated in order; the first match wins. Add a category by
appending a rule - callers never change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# HRESULTs (signed 32-bit, as pywin32 reports them).
RPC_E_DISCONNECTED = -2147417848  # 0x80010108
RPC_S_SERVER_UNAVAILABLE = -2147023174  # 0x800706BA
RPC_S_CALL_FAILED = -2147023170  # 0x800706BE
DISP_E_MEMBERNOTFOUND = -2147352573  # 0x80020003
DISP_E_TYPEMISMATCH = -2147352571  # 0x80020005

_HRESULT_IN_TEXT = re.compile(r"\((-\d{9,10}),")

OPERATION_FAILED = "operation_failed"
INTERNAL = "internal"
INVALID_INPUT = "invalid_input"
NOT_SUPPORTED = "not_supported"
NOT_SUPPORTED_HINT = (
    "The active adapter cannot perform this operation. Use the real SolidWorks "
    "adapter, another tool, or do this step in SolidWorks directly."
)


@dataclass(frozen=True)
class Classification:
    """The category of a failure and the next step to suggest."""

    error_type: str
    hint: str


@dataclass(frozen=True)
class ErrorRule:
    """Matches a failure by HRESULT and/or a case-insensitive message pattern."""

    error_type: str
    hint: str
    hresults: frozenset[int] = field(default_factory=frozenset)
    patterns: tuple[str, ...] = ()

    def matches(self, message: str, hresult: int | None) -> bool:
        """Return True when the HRESULT or any pattern matches."""
        if hresult is not None and hresult in self.hresults:
            return True
        return any(re.search(p, message, re.IGNORECASE) for p in self.patterns)


DEFAULT_RULES: tuple[ErrorRule, ...] = (
    ErrorRule(
        error_type="solidworks_unavailable",
        hint=(
            "SolidWorks is not reachable - it was closed or crashed. Restart "
            "SolidWorks (and the MCP server if it still fails), then retry."
        ),
        hresults=frozenset(
            {RPC_E_DISCONNECTED, RPC_S_SERVER_UNAVAILABLE, RPC_S_CALL_FAILED}
        ),
        patterns=(
            r"rpc server is unavailable",
            r"object invoked has disconnected",
            r"not connected to solidworks",
            r"solidworks (application )?(is )?not connected",
            r"solidworks is not running",
        ),
    ),
    ErrorRule(
        error_type="com_wrong_thread",
        hint=(
            "A SolidWorks call ran off the thread that connected - a server "
            "bug. Report the tool name; restart the MCP server to recover."
        ),
        patterns=(r"belong to the thread that called connect",),
    ),
    ErrorRule(
        error_type="circuit_open",
        hint=(
            "Calls to this operation are paused after repeated failures. Fix "
            "the underlying error, then call `reset_circuit_breaker` (or wait "
            "for the breaker timeout, SOLIDWORKS_MCP_CIRCUIT_BREAKER_TIMEOUT "
            "seconds) and retry."
        ),
        patterns=(r"circuit breaker is (open|half[_-]open)",),
    ),
    ErrorRule(
        error_type="com_member_not_found",
        hint=(
            "SolidWorks could not resolve this API member. Usually a server "
            "bug: a method called without being flagged as one (report the "
            "tool name). After a SolidWorks upgrade it can be a stale type "
            "cache: delete %TEMP%\\gen_py and restart the MCP server."
        ),
        hresults=frozenset({DISP_E_MEMBERNOTFOUND}),
        patterns=(r"member not found",),
    ),
    ErrorRule(
        error_type="com_type_mismatch",
        hint=(
            "SolidWorks rejected an argument's COM type. This is a server bug; "
            "report the tool name and arguments."
        ),
        hresults=frozenset({DISP_E_TYPEMISMATCH}),
        patterns=(r"type mismatch",),
    ),
    ErrorRule(
        error_type="license_missing",
        hint=(
            "This SolidWorks licence doesn't include the add-in the tool needs; its "
            "`license:` tag says which does. Makers and Standard have neither Simulation "
            "nor Motion. Tell the user; don't retry."
        ),
        patterns=(r"solidworks (simulation|motion) is not available",),
    ),
    ErrorRule(
        error_type=NOT_SUPPORTED,
        hint=NOT_SUPPORTED_HINT,
        patterns=(
            r"does not support",
            r"no adapter capability",
            r"only available on windows",
            r"not available",
        ),
    ),
    ErrorRule(
        error_type="vba_source_refused",
        hint=(
            "Rewrite the macro without the refused names: use SolidWorks calls "
            "on the open documents only, and the tools (open_model, save_file, "
            "the exports) for files."
        ),
        patterns=(r"restricted mode refused this vba source",),
    ),
    ErrorRule(
        error_type="vba_source_off",
        hint=(
            "Ask the user whether to start the server with "
            "SOLIDWORKS_MCP_ALLOW_VBA_SOURCE=restricted (or full); don't set it yourself."
        ),
        patterns=(r"running vba source is turned off",),
    ),
    ErrorRule(
        error_type="macro_waited_for_user",
        hint=(
            "The macro opened a dialog and waited for an answer. Remove the "
            "MsgBox, form or prompt from the macro, then run it again."
        ),
        patterns=(r"the macro waited for the user",),
    ),
    ErrorRule(
        error_type="dialog_waiting",
        hint=(
            "A SolidWorks dialog is waiting. Close it, or set "
            "SOLIDWORKS_MCP_ALLOW_REBUILD_ON_SAVE if the prompt is the "
            "rebuild-before-save question, then call again."
        ),
        patterns=(r"solidworks dialog",),
    ),
    ErrorRule(
        error_type="unexpected_document",
        hint=(
            "Make the expected document active with activate_document (the "
            "server then works on it too), then repeat the call."
        ),
        patterns=(r"^Expected document '",),
    ),
    ErrorRule(
        error_type="wrong_document_type",
        hint=(
            "The active document is the wrong kind for this tool. Create or "
            "activate the right one (create_part, create_assembly, "
            "create_drawing or activate_document), then retry."
        ),
        patterns=(
            r"(requires|needs) an? (active )?(part|assembly|drawing)"
            r"( or (part|assembly|drawing))? document",
            r"needs a sheet-metal part",
        ),
    ),
    ErrorRule(
        error_type="no_active_sketch",
        hint="Create or open a sketch first (create_sketch), then retry.",
        patterns=(r"no active sketch",),
    ),
    ErrorRule(
        error_type="no_active_document",
        hint=(
            "Open or create a document first (open_model / create_part), or "
            "activate one with activate_document, then retry."
        ),
        patterns=(r"no active (model|document)",),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Use a name from the part's features the message lists, or read them "
            "with list_features."
        ),
        patterns=(r"No feature to edit",),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Read the saved views and display states with get_model_view, and the "
            "planes with list_features."
        ),
        patterns=(
            r"No view named '[^']*'\. Standard views",
            r"A view named '[^']*' exists already",
            r"No display state named '",
            r"No plane named '[^']*' to cut the view",
        ),
    ),
    ErrorRule(
        error_type="feature_not_built",
        hint=(
            "SolidWorks accepted the call but the geometry gave it nothing to "
            "build. For a cut: the profile must be a closed loop that overlaps "
            "the solid within the depth; one-direction cuts already try both "
            "directions, so change the sketch, its plane, the depth or use "
            "end_condition 'ThroughAll' rather than retrying as is."
        ),
        patterns=(r"built no feature",),
    ),
    ErrorRule(
        error_type="feature_not_built",
        hint=(
            "The sweep built nothing, or moved the volume the wrong way. The "
            "profile must be closed and lie where the path starts (draw it at "
            "create_helix's start_point_mm, on a plane through the path); a "
            "cut's profile must overlap the solid. Fix the profile or path "
            "rather than retrying as is."
        ),
        patterns=(r"swept nothing", r"should (add|remove) material but"),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Name sketches the message lists. A helix's base sketch holds one "
            "circle; a sweep's path is a sketch or a curve (create_helix's "
            "name) and its profile a different, closed sketch, or give "
            "circular_profile_diameter instead."
        ),
        patterns=(
            r"A helix's base sketch must hold exactly one circle",
            r"No sketch named '[^']*' for the helix",
            r"Found no sketch (or curve )?named '[^']*' for the (path|profile)",
            r"The profile '[^']*' is the path itself",
            r"A sweep needs a (profile sketch|'path')",
        ),
    ),
    ErrorRule(
        error_type="feature_not_built",
        hint=(
            "The body operation did nothing, so it was undone. Read the bodies "
            "with list_bodies: an add or common needs bodies that touch or "
            "overlap, a subtract a tool that overlaps the main body, and a "
            "split a plane or sketch that crosses a body all the way."
        ),
        patterns=(
            r"SolidWorks (combined|split|moved|copied|deleted|scaled)\b.* nothing",
            r"should .* but the part went from \d+ bodies",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Name bodies as list_bodies gives them, and planes or sketches as "
            "the feature tree does. Move by translate or rotate, one per call."
        ),
        patterns=(
            r"No body named '",
            r"Name at least one (tool )?body",
            r"can't also be a tool body",
            r"Give a translate or a rotate",
            r"copies must be 1 to",
            r"would delete every body",
            r"Keeping every body deletes nothing",
            r"Give scale \(one factor\)",
            r"Scale factors must be greater than 0",
            r"A scale of 1 on every axis",
            r"No plane or sketch named '[^']*' to split",
            r"The body tools read a part's solid bodies",
            r"(operation|about) must be one of",
            r"(translate|rotate|rotation_point|scale_xyz) must be \[x, y, z\]",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Give expressions in t, such as x 't' and y '5*sin(t/5)', with a value "
            "over the whole range, and two ends that differ."
        ),
        patterns=(
            r"Can't work out '",
            r"' isn't an expression in t",
            r"' has no value at t =",
            r"The curve starts and ends at \[",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint="list_features names the sketches; leave sketch_name out for the open one.",
        patterns=(
            r"No sketch is open; give sketch_name",
            r"No sketch is called '",
            r"' is not a sketch\.",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "List the faces or edges again with list_faces or list_edges and use "
            "an id from that reply. An id works only in the part it was listed in."
        ),
        patterns=(
            r"[FE]\d+ (no longer exists|can't be reached|was never issued)",
            r"[FE]\d+ (belongs to another document|is an id of)",
            r"is not an id; ids look like",
            r"no solid body; build one first",
            r"direction must not be \[0, 0, 0\]",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Give one target: a feature (list_features), a body (list_bodies) "
            "or a face_point [x, y, z] mm on a face, or none for the part. A "
            "color is [r, g, b] 0-255 or '#rrggbb'; reset removes a feature's, "
            "body's or face's own colour."
        ),
        patterns=(
            r"Give one target, not",
            r"No feature named '[^']*'; list_features names them",
            r"No face at \[",
            r"color .* (is not '#rrggbb'|must be \[r, g, b\])",
            r"Give a color",
            r"reset removes a feature's",
            r"transparency must be 0",
            r"(face_point|origin) must be \[x, y, z\]",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "A part has one Center of Mass point and one bounding box at most, "
            "and both need a solid body. Section properties need a point on a "
            "planar face."
        ),
        patterns=(
            r"The part has no solid body",
            r"The part has (a Center of Mass point|a bounding box) already",
            r"(couldn't take a section of|gave no section properties for) that face",
        ),
    ),
    ErrorRule(
        error_type="feature_not_built",
        hint=(
            "SolidWorks made nothing. Check the part has a solid body and the "
            "inputs, then read the tree with list_features."
        ),
        patterns=(
            r"SolidWorks (made no|drew no) (coordinate system|Center of Mass "
            r"point|bounding box|origin point)",
            r"SolidWorks did not keep the colour",
            r"SolidWorks cut nothing (by turning|between the profiles)",
            r"made no feature from the picked faces",
            r"SolidWorks showed no section",
            r"did not keep the view",
            r"SolidWorks would not move ('|the rollback bar)",
            r"SolidWorks made no folder",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Use a size from list_thread_sizes, and pick the circular edge where "
            "the thread starts: a rod of the nominal diameter (external) or a "
            "hole of about the tap drill (internal)."
        ),
        patterns=(
            r"No thread size '",
            r"No edge at \[",
            r"is not a circle; a thread starts",
            r"can't start a thread at",
            r"wants a (rod|hole \(about the tap drill\)) of about",
            r"(standard|kind|hand) must be",
            r"length must be greater than 0",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "A DIN 76-1 undercut needs an external metric thread longer than the "
            "undercut, and a lead-in an external thread, each with its axis on "
            "the Front, Top or Right Plane; otherwise use runout 'fade' and no "
            "lead-in."
        ),
        patterns=(
            r"runout must be one of",
            r"gives undercuts for external metric threads only",
            r"has no undercut for a [\d.]+ mm pitch",
            r"undercut is [\d.]+ mm wide",
            r"none of them holds this thread's axis",
            r"A lead-in chamfers an external thread",
        ),
    ),
    ErrorRule(
        error_type="feature_not_built",
        hint=(
            "SolidWorks made no thread. Check the edge is a cylinder's end and "
            "the size suits it, then retry."
        ),
        patterns=(r"SolidWorks made no thread",),
    ),
    ErrorRule(
        error_type="feature_not_built",
        hint=(
            "SolidWorks made the thread but not its runout or lead-in, so all of "
            "it was removed. Retry with runout 'none' or lead_in off."
        ),
        patterns=(r"SolidWorks made no (fade|undercut|lead-in)",),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Read the sheets with list_sheets; a new sheet needs a name not in "
            "use, a format such as 'a3 - iso' and a scale such as '1:2'."
        ),
        patterns=(
            r"No sheet named '",
            r"has a sheet named '[^']*' already",
            r"A new sheet needs a name",
            r"projection must be 'first' or 'third'",
        ),
    ),
    ErrorRule(
        error_type="feature_not_built",
        hint="SolidWorks refused the sheet; read the sheets with list_sheets and retry.",
        patterns=(r"SolidWorks (added no sheet|did not activate sheet)",),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "face_point must lie on a flat face of the active part's body, in "
            "mm. Read the faces' centres with select_face_edges, or sketch on "
            "a plane instead."
        ),
        patterns=(r"face_point \[[^\]]*\] mm is not on a flat face",),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Use a configuration name from list_configurations, 'this' for the "
            "active one or 'all'; create_configuration adds a new one."
        ),
        patterns=(r"No configuration named",),
    ),
    ErrorRule(
        error_type="equation_refused",
        hint=(
            "SolidWorks couldn't use that expression. Names in it go in double "
            "quotes and must exist: read them with list_equations (global "
            "variables) and list_model_dimensions (dimensions); give units, "
            "e.g. 60mm."
        ),
        patterns=(r"SolidWorks refused the equation",),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Use a name from list_equations, or for a dimension the full_name "
            "list_model_dimensions gives (e.g. D1@Sketch1)."
        ),
        patterns=(r"No equation named", r"No dimension named '[^']*' in the active"),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Positions are [x, y] in sheet mm. Read the views' outlines and the "
            "sheet size with check_drawing, then pick points inside a view (on "
            "its edges for a dimension) and on the sheet."
        ),
        patterns=(
            r"mm is off the sheet",
            r"doesn't cross view",
            r"isn't inside view",
            r"Nothing to dimension at",
            r"No sheet format '",
            r"paper_size must be one of",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Points are [x, y] in sketch mm: a corner where two entities meet "
            "(fillet, chamfer), or a point on an entity (trim, extend). Ids are "
            "the ones the sketch tools returned in this sketch."
        ),
        patterns=(
            r"No sketch point at corner",
            r"SolidWorks refused the (fillet|chamfer) at corner",
            r"No sketch entity at \[",
            r"SolidWorks refused to (trim|extend) at",
            r"Unknown sketch entity '",
        ),
    ),
    ErrorRule(
        error_type=INVALID_INPUT,
        hint=(
            "Give the full path of an existing .sldprt or .sldasm to put in "
            "the component's place."
        ),
        patterns=(r"No file at .* to replace",),
    ),
    ErrorRule(
        error_type="not_found",
        hint=(
            "Check the name or path - list what exists first (list_features, "
            "list_open_documents, list_drawing_views) and use an exact name."
        ),
        patterns=(
            r"\bnot found\b",
            r"does not exist",
            r"\bno such\b",
            r"\bno [\w.-]+( \w+)? found\b",
            r"\bhas no (\w+ )?(edges|faces)\b",
            r"\bhas no [\w-]+ body\b",
            r"\bno view named\b",
        ),
    ),
)

_FALLBACK_HINTS = {
    INVALID_INPUT: (
        "The document can't take this input, and nothing was changed. The message "
        "says what to give instead."
    ),
    OPERATION_FAILED: (
        "The SolidWorks operation failed. Read the message for the cause, "
        "adjust the inputs, and retry."
    ),
    INTERNAL: (
        "Unexpected server error - this is a bug, not a modelling problem. "
        "Report the tool name, arguments and this message."
    ),
}


def extract_hresult(message: str, exc: BaseException | None = None) -> int | None:
    """Return the COM HRESULT from a ``com_error`` or from flattened text."""
    if exc is not None:
        args = getattr(exc, "args", ())
        if args and isinstance(args[0], int):
            return args[0]
    match = _HRESULT_IN_TEXT.search(message)
    return int(match.group(1)) if match else None


class ErrorClassifier:
    """Map a failure to a :class:`Classification` using ordered rules."""

    def __init__(self, rules: tuple[ErrorRule, ...] = DEFAULT_RULES) -> None:
        self._rules = rules

    def classify(
        self,
        message: str,
        exc: BaseException | None = None,
        *,
        fallback: str = OPERATION_FAILED,
    ) -> Classification:
        """Classify ``message`` (and ``exc`` when there is one).

        Args:
            message: The error text the caller will see.
            exc: The exception, when the failure was raised rather than returned.
            fallback: Category for an unrecognised failure: ``operation_failed``
                for adapter errors, ``invalid_input`` for an input one refused, ``internal`` for unexpected exceptions.

        Returns:
            Classification: The first matching rule, else the fallback.
        """
        hresult = extract_hresult(message, exc)
        for rule in self._rules:
            if rule.matches(message, hresult):
                return Classification(rule.error_type, rule.hint)
        return Classification(fallback, _FALLBACK_HINTS[fallback])
