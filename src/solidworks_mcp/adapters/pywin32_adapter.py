"""PyWin32 SolidWorks adapter for Windows COM integration.

This adapter uses pywin32 to communicate with SolidWorks via COM, providing real
SolidWorks automation capabilities on Windows platforms.
"""

import asyncio
import contextlib
import os
import platform
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime
from types import SimpleNamespace
from typing import Any, TypeVar

from ..exceptions import InputRefused, SolidWorksMCPError
from . import sw_type_info
from .base import (
    AdapterHealth,
    AdapterResult,
    AdapterResultStatus,
    SolidWorksAdapter,
)
from .entity_ids import EntityIdRegistry
from .solidworks import (
    SolidWorksAppearanceMixin,
    SolidWorksAssemblyMixin,
    SolidWorksBodiesMixin,
    SolidWorksConfigurationsMixin,
    SolidWorksDesignMeasureMixin,
    SolidWorksDocumentationMixin,
    SolidWorksDrawingPackMixin,
    SolidWorksDrawingReviewMixin,
    SolidWorksDrawingSheetsMixin,
    SolidWorksDrawingStandardMixin,
    SolidWorksEntityIdsMixin,
    SolidWorksEquationsMixin,
    SolidWorksFeaturesMixin,
    SolidWorksIOMixin,
    SolidWorksModelViewsMixin,
    SolidWorksMotionAnalysisMixin,
    SolidWorksMotionMixin,
    SolidWorksPartFeaturesMixin,
    SolidWorksPointMarksMixin,
    SolidWorksReferenceExtrasMixin,
    SolidWorksSelectionMixin,
    SolidWorksSheetMetalMixin,
    SolidWorksSimulationAssemblyMixin,
    SolidWorksSimulationBeamMixin,
    SolidWorksSimulationConnectorMixin,
    SolidWorksSimulationFatigueMixin,
    SolidWorksSimulationMeshControlMixin,
    SolidWorksSimulationMixin,
    SolidWorksSimulationProbeMixin,
    SolidWorksSimulationSetupMixin,
    SolidWorksSimulationThermalMixin,
    SolidWorksSimulationTransientMixin,
    SolidWorksSketchCurvesMixin,
    SolidWorksSketchInspectionMixin,
    SolidWorksSketchMixin,
    SolidWorksSolidEditsMixin,
    SolidWorksSweptMixin,
    SolidWorksTemplatesMixin,
    SolidWorksThreadsMixin,
    SolidWorksTopologyMixin,
    SolidWorksTreeEditsMixin,
    bitmap,
    default_entities,
)
from .solidworks.com_utils import SAVE_AS_COPY, SAVE_AS_CURRENT_VERSION
from .solidworks.dialog_watch import DialogWatch, waited_message
from .solidworks.feature_walk import walk_feature_tree
from .solidworks.features import _null_callout, _select_feature_by_name
from .solidworks.io import _byref_int
from .view_rules import STANDARD_VIEWS

try:
    import pythoncom
    import pywintypes
    import win32com.client
    from win32com.client import dynamic as _dynamic_module

    PYWIN32_AVAILABLE = True
except ImportError:
    # Keep names defined for tests that patch module attributes on non-Windows CI.
    pythoncom = SimpleNamespace()
    pywintypes = SimpleNamespace(com_error=Exception)
    win32com = SimpleNamespace(client=SimpleNamespace())
    _dynamic_module = SimpleNamespace(Dispatch=lambda *_a, **_kw: None)
    PYWIN32_AVAILABLE = False


def _dynamic_dispatch(arg: Any) -> Any:
    """Forward to ``win32com.client.dynamic.Dispatch`` via the imported
    module reference. Forces late binding so VARIANT pass-by-ref params
    used by ``OpenDoc6`` keep working even when the makepy ``gen_py``
    wrapper is loaded.

    Tests that need to stub dispatch should monkeypatch
    ``win32com.client.dynamic.Dispatch`` directly — the monkeypatch
    propagates through this module reference because Python modules
    are singletons.
    """
    return _dynamic_module.Dispatch(arg)


from loguru import logger  # noqa: E402

T = TypeVar("T")


def _byref_long(initial: int = 0) -> Any:
    """Return a ``VT_BYREF | VT_I4`` VARIANT for a SolidWorks ByRef Long
    out-parameter.

    pywin32 late binding will not marshal a plain Python ``int`` into a
    ``ByRef Long`` argument - the call fails with ``DISP_E_TYPEMISMATCH``
    (``0x80020005``). ``RunMacro2``'s trailing ``nRetval`` needs the same
    treatment as ``OpenDoc6``'s ``errors``/``warnings`` (issue #91).

    Falls back to ``initial`` (a plain int) when pywin32 is unavailable so
    the mock/CI test path keeps working.
    """
    variant_ctor = getattr(getattr(win32com, "client", None), "VARIANT", None)
    if not callable(variant_ctor):
        return initial
    return variant_ctor(
        int(getattr(pythoncom, "VT_BYREF", 0)) | int(getattr(pythoncom, "VT_I4", 0)),
        initial,
    )


#: The note an STL export carries when SaveAs3 had to write it.
STL_OPTIONS_NOT_APPLIED = (
    "The STL was written by SaveAs3 because SaveAs2 wrote nothing, so its STL "
    "options (bodies merged into one file) were not applied."
)

# OLE2 / Compound File Binary Format magic. A real (SW-authored) ``.swp`` is a
# compound file; a hand-written text macro is not.
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# swRunMacroError_e - the code RunMacro2 writes into its ByRef error out-param.
# Not exposed in the SW type library, transcribed from swconst. Lets a failure
# say "22 (Invalidindex)" instead of a bare int.
_SW_RUN_MACRO_ERROR = {
    0: "NoError",
    1: "InvalidArg",
    2: "MacrosAreDisabled",
    3: "NotInDesignMode",
    4: "OnlyCodeModules",
    5: "OutOfMemory",
    6: "InvalidProcname",
    7: "InvalidPropertyType",
    8: "SuborfuncExpected",
    9: "BadParmCount",
    10: "BadVarType",
    11: "UserInterrupt",
    12: "Exception",
    13: "Overflow",
    14: "TypeMismatch",
    15: "ParmNotOptional",
    16: "UnknownLcid",
    17: "Busy",
    18: "ConnectionTerminated",
    19: "CallRejected",
    20: "CallFailed",
    21: "Zombied",
    22: "Invalidindex",
    23: "NoPermission",
    24: "Reverted",
    25: "TooManyOpenFiles",
    26: "DiskError",
    27: "CantSave",
    28: "OpenFileFailed",
}


def _headless_requested() -> bool:
    """True when ``SOLIDWORKS_MCP_HEADLESS`` asks the SW window to stay hidden.

    Off by default - a normal MCP session keeps the SolidWorks window visible.
    The live test suite sets it so ``connect()`` does not re-show the window on
    every per-test reconnect (each show/hide is a full window relayout).
    """
    return os.getenv("SOLIDWORKS_MCP_HEADLESS", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


# Operations that open, create, close or switch documents. SolidWorks rebuilds
# its UI (document window, CommandManager tabs, task panes) for each of these,
# so they get the longer settle pause.
_DOCUMENT_OPERATIONS = frozenset(
    {
        "activate_document",
        "close_model",
        "create_assembly",
        "create_drawing",
        "create_part",
        "create_technical_drawing",
        "open_model",
        "pack_and_go_assembly",
        "save_body_as_part",
        "standard_drawing_views",
    }
)
# Defaults in seconds; override with the environment variables below.
_DEFAULT_COM_SETTLE_SECONDS = 0.25
_DEFAULT_DOC_SETTLE_SECONDS = 1.0


def _settle_seconds(variable: str, default: float) -> float:
    """Read a non-negative settle pause from the environment."""
    try:
        return max(0.0, float(os.getenv(variable, default)))
    except ValueError:
        return default


def _settle_after(operation_name: str) -> None:
    """Pause after a COM operation so SolidWorks can finish its UI work.

    SolidWorks does part of each operation's work later, in its idle loop
    (CommandManager/task-pane refresh). Firing the next call while that is in
    progress re-enters it, and SolidWorks 2026 crashed there repeatedly under
    back-to-back API calls (COM pitfall #26). A human never drives it that
    fast. Tunable via ``SOLIDWORKS_MCP_COM_SETTLE_SECONDS`` (every operation)
    and ``SOLIDWORKS_MCP_DOC_SETTLE_SECONDS`` (document open/create/close).

    Args:
        operation_name: The ``_handle_com_operation`` name just completed.
    """
    if operation_name in _DOCUMENT_OPERATIONS:
        pause = _settle_seconds(
            "SOLIDWORKS_MCP_DOC_SETTLE_SECONDS", _DEFAULT_DOC_SETTLE_SECONDS
        )
    else:
        pause = _settle_seconds(
            "SOLIDWORKS_MCP_COM_SETTLE_SECONDS", _DEFAULT_COM_SETTLE_SECONDS
        )
    if pause > 0:
        time.sleep(pause)


def _run_macro_error_name(code: Any) -> str:
    """Render a swRunMacroError_e code as ``"<n> (<Name>)"`` when known."""
    try:
        code_int = int(code)
    except (TypeError, ValueError):
        return str(code)
    name = _SW_RUN_MACRO_ERROR.get(code_int)
    return f"{code_int} ({name})" if name else str(code_int)


def _parse_vb_module_name(macro_path: str) -> str:
    """Resolve the VB module name ``RunMacro2`` needs for a macro file.

    ``RunMacro2(path, ModuleName, ProcedureName, ...)`` fails with
    ``swRunMacroError_Invalidindex`` (22) when ``ModuleName`` does not match a
    module in the project, so the guess matters:

    - A real ``.swp`` authored by SOLIDWORKS is an OLE compound file. Its
      plaintext ``PROJECT`` stream carries ``Module=<name>``, and SW names that
      module ``<stem>1`` (``sample_macro`` -> ``sample_macro1``) - the file stem
      is the wrong guess. Read the real name out of the raw bytes.
    - A hand-written text macro carries ``Attribute VB_Name = "..."``.
    - Otherwise fall back to the file stem, then ``"SolidWorksMacro"`` (the name
      the macro recorder uses).

    Args:
        macro_path (str): The macro path value.

    Returns:
        str: The resulting text value.
    """
    try:
        with open(macro_path, "rb") as fh:
            raw = fh.read()
    except OSError:
        raw = b""

    if raw[:8] == _OLE2_MAGIC:
        # PROJECT stream line: Module=<name>  (CRLF-delimited ASCII)
        match = re.search(rb"[\r\n]Module=([^\r\n\x00]{1,255})", raw)
        if match:
            name = match.group(1).decode("latin-1", "replace").strip().strip('"')
            if name:
                return name
    else:
        for line in raw.decode("utf-8", "replace").splitlines():
            line = line.strip()
            if line.lower().startswith("attribute vb_name"):
                # Attribute VB_Name = "SolidWorksMacro"
                _, _, rhs = line.partition("=")
                return rhs.strip().strip('"').strip("'")

    stem = os.path.splitext(os.path.basename(macro_path))[0]
    if stem and not stem.startswith(".") and stem.strip("."):
        return stem
    return "SolidWorksMacro"


class _ComSessionCoordinator:
    """Coordinate COM apartment initialisation and SolidWorks application lifecycle.

    This collaborator is responsible for the low-level mechanics of connecting
    to the SolidWorks COM server: initialising the COM apartment, acquiring the
    ``SldWorks.Application`` object (with retries), waiting for the server to
    become ready, toggling automation preferences, and tearing everything down
    cleanly on disconnect.

    It is instantiated once inside ``PyWin32Adapter.__init__`` and accessed
    via ``self._com_coordinator``.

    Attributes:
        _adapter: Back-reference to the owning ``PyWin32Adapter`` instance.
    """

    def __init__(self, adapter: "PyWin32Adapter") -> None:
        """Store a back-reference to the owning adapter.

        Args:
            adapter: The ``PyWin32Adapter`` instance that created this
                coordinator.  Must remain alive for the full lifetime of the
                coordinator.
        """
        self._adapter = adapter

    def initialize_com_apartment(self) -> None:
        """Initialise the COM apartment via ``pythoncom.CoInitialize``.

        Safe to call multiple times; subsequent calls are no-ops if the
        apartment is already initialised (tracked via
        ``adapter._com_initialized``).

        Side Effects:
            Sets ``adapter._com_initialized`` to ``True`` on first call.
        """
        if self._adapter._com_initialized:
            return
        pythoncom.CoInitialize()
        self._adapter._com_initialized = True
        # SolidWorks COM objects are STA-bound: only this thread may use them.
        self._adapter._com_thread_id = threading.get_ident()

    def uninitialize_com_apartment(self) -> None:
        """Release the COM apartment via ``pythoncom.CoUninitialize``.

        Only called when this coordinator was the one that initialised the
        apartment (``adapter._com_initialized`` is ``True``).  Resets the
        flag afterwards so reconnect attempts work correctly.

        Side Effects:
            Sets ``adapter._com_initialized`` to ``False``.
        """
        if not self._adapter._com_initialized:
            return
        pythoncom.CoUninitialize()
        self._adapter._com_initialized = False
        self._adapter._com_thread_id = None

    async def acquire_solidworks_application(self) -> Any:
        """Acquire a live SolidWorks COM application object with retries.

        Attempts up to 8 connect-cycles.  Each cycle first tries
        ``win32com.client.GetActiveObject("SldWorks.Application")`` to bind to
        a running instance, then falls back to
        ``win32com.client.Dispatch("SldWorks.Application")`` to start one.
        Between cycles the coroutine sleeps 1 second so that a slow
        SolidWorks launch has time to register its COM class.

        Returns:
            Any: The live ``SldWorks.Application`` COM object.

        Raises:
            SolidWorksMCPError: After all retries are exhausted, wraps the
                last ``pywintypes.com_error`` or raises a generic message
                when the returned object is ``None``.

        Side Effects:
            Sets ``adapter.swApp`` to the acquired COM object.
        """
        self._adapter.swApp = None
        last_error: Exception | None = None
        # Force late binding (dynamic.Dispatch) — the gen_py wrapper provides
        # method-name lookup for flag_methods but early-bound dispatches
        # reject VARIANT pass-by-ref params used by OpenDoc6 and friends.
        for _ in range(8):
            try:
                raw = win32com.client.GetActiveObject("SldWorks.Application")
                app = _dynamic_dispatch(raw) if raw is not None else None
                if app is not None:
                    self._adapter.swApp = app
                    return app
            except pywintypes.com_error as active_error:
                last_error = active_error

            try:
                app = _dynamic_dispatch("SldWorks.Application")
                if app is not None:
                    self._adapter.swApp = app
                    return app
            except pywintypes.com_error as dispatch_error:
                last_error = dispatch_error

            await asyncio.sleep(1.0)

        if last_error is not None:
            raise SolidWorksMCPError(str(last_error))
        raise SolidWorksMCPError("SolidWorks COM application instance is None")

    async def wait_for_server_ready(self, app: Any) -> None:
        """Poll until the SolidWorks COM server is responsive.

        Reads ``app.RevisionNumber`` up to 10 times with 0.5-second pauses
        between attempts.  This guards against race conditions when SolidWorks
        is still loading after the COM object is first obtained.

        Args:
            app: The ``SldWorks.Application`` COM object returned by
                :meth:`acquire_solidworks_application`.

        Raises:
            SolidWorksMCPError: If the server does not respond within
                10 × 0.5 s = 5 seconds.
        """
        if not hasattr(app, "RevisionNumber"):
            return

        for _ in range(10):
            revision = self._adapter._attempt(
                lambda: self._adapter._get_attr_or_call(app, "RevisionNumber"),
                default=None,
            )
            if revision is not None:
                return
            await asyncio.sleep(0.5)

        raise SolidWorksMCPError(
            "SolidWorks COM server did not become ready in time. "
            "Confirm SolidWorks is fully launched and dismiss any startup dialogs."
        )

    @staticmethod
    def set_automation_preferences(app: Any, *, interactive: bool) -> None:
        """Toggle the SolidWorks warning and question dialog preferences.

        Sets user preference toggles 150 and 149 to suppress (or restore)
        popup dialogs during automated workflows. Also manages the
        sketch-dimension input toggles so sketch dimensions do not require the
        interactive Modify confirmation while automation is active.

        Verified against the SolidWorks 2026 constants type library, the
        relevant sketch-dimension toggles are:

        * ``swInputDimValOnCreate`` = 10
        * ``swSketchAcceptNumericInput`` = 372
        * ``swSketchCreateDimensionOnlyWhenEntered`` = 520
        * ``swScaleSketchOnFirstDimension`` = 642

        These stay disabled for the full automation session instead of being
        toggled around individual dimension calls, because once SolidWorks
        enters the modal approval flow, extra COM cleanup chatter tends to make
        recovery less reliable.

        Should be called with ``interactive=False`` immediately after
        connecting and ``interactive=True`` before disconnecting.

        Args:
            app: The live ``SldWorks.Application`` COM object.
            interactive: When ``False``, dialogs are suppressed for
                unattended operation.  When ``True``, normal interactive
                behaviour is restored.
        """
        app.SetUserPreferenceToggle(150, interactive)
        app.SetUserPreferenceToggle(149, interactive)
        if not interactive:
            app.SetUserPreferenceToggle(10, False)
            app.SetUserPreferenceToggle(372, False)
            app.SetUserPreferenceToggle(520, False)
            app.SetUserPreferenceToggle(642, False)

    async def connect(self) -> None:
        """Orchestrate the full SolidWorks connection sequence.

        Performs in order:

        1. Initialise the COM apartment.
        2. Acquire the ``SldWorks.Application`` COM object (with retries).
        3. Wait for the server to become ready.
        4. Show the application window (hidden instead when
           ``SOLIDWORKS_MCP_HEADLESS`` is set).
        5. Suppress interactive dialogs for automation.

        On any failure the adapter state is cleaned up (``swApp`` set to
        ``None``, COM apartment uninitialised) before re-raising.

        Raises:
            SolidWorksMCPError: Wraps any underlying COM or timeout error.
        """
        try:
            self.initialize_com_apartment()
            app = await self.acquire_solidworks_application()
            self._adapter._attempt(
                lambda: sw_type_info.flag_methods(app, "ISldWorks"), default=0
            )
            await self.wait_for_server_ready(app)
            app.Visible = not _headless_requested()
            self.set_automation_preferences(app, interactive=False)
        except Exception as exc:
            self._adapter.swApp = None
            self.uninitialize_com_apartment()
            raise SolidWorksMCPError(f"Failed to connect to SolidWorks: {exc}") from exc

    async def disconnect(self) -> None:
        """Clear session state and release the COM apartment.

        Resets all adapter model/sketch references to ``None`` and always
        uninitialises the COM apartment via ``finally`` so the apartment is
        freed even if the SolidWorks process is already unstable.

        Disconnect deliberately avoids additional UI preference COM calls.
        Real SolidWorks sessions can hit RPC teardown failures when toggles are
        restored during shutdown, so automation-safe preferences are applied on
        connect and left untouched during disconnect.

        Side Effects:
            Sets ``adapter.currentModel``, ``adapter.currentSketch``,
            ``adapter.currentSketchManager``, and ``adapter.swApp`` to
            ``None``.  Clears the sketch entity registry.  Calls
            ``CoUninitialize``.
        """
        try:
            self._adapter.point_marks = []  # released before COM is
            self._adapter.currentModel = None
            self._adapter.currentSketch = None
            self._adapter.currentSketchManager = None
            self._adapter._reset_sketch_entity_registry()
            self._adapter.swApp = None
        finally:
            self.uninitialize_com_apartment()


class _SketchGeometryService:
    """Manage transient sketch-entity storage and provide geometry helpers.

    Maintains a per-sketch registry that maps stable string IDs (e.g.
    ``"Line_1"``, ``"Circle_3"``) to live SolidWorks COM entity objects.  The
    registry is reset each time a new sketch is opened or closed.

    Also provides geometry primitives used by the sketch-dimension pipeline:
    coordinate extraction, segment endpoint reading, shared-vertex detection,
    and smart-dimension placement-point calculation.

    Attributes:
        _adapter: Back-reference to the owning ``PyWin32Adapter`` instance.
    """

    def __init__(self, adapter: "PyWin32Adapter") -> None:
        """Store a back-reference to the owning adapter.

        Args:
            adapter: The ``PyWin32Adapter`` instance that created this
                service.  Provides access to ``_sketch_entities`` and
                ``_sketch_entity_counter``.
        """
        self._adapter = adapter

    def reset_registry(self) -> None:
        """Clear the sketch entity registry and reset the ID counter.

        Should be called at the start of every new sketch (via
        ``adapter._reset_sketch_entity_registry``) so that entity IDs from a
        previous sketch do not bleed into the current session.

        Side Effects:
            Clears ``adapter._sketch_entities`` and sets
            ``adapter._sketch_entity_counter`` to ``0``.
        """
        self._adapter._sketch_entities.clear()
        self._adapter._sketch_entity_centers.clear()
        self._adapter._sketch_entity_counter = 0

    def register_entity(self, prefix: str, entity: Any) -> str:
        """Store a COM entity handle and return a stable string identifier.

        Increments the counter, derives an ID of the form
        ``"<prefix>_<counter>"`` (e.g. ``"Line_3"``), stores the entity in
        ``adapter._sketch_entities``, and returns the ID so callers can
        reference the entity in later dimension or constraint calls.

        Args:
            prefix: Descriptor for the entity type, e.g. ``"Line"``,
                ``"Circle"``, ``"Arc"``, ``"Rectangle"``.
            entity: Live SolidWorks COM entity object returned by the
                ``SketchManager`` create call.

        Returns:
            str: Stable entity ID, e.g. ``"Circle_2"``.

        Example::

            line_id = service.register_entity("Line", sw_line_obj)
            # line_id == "Line_1"
        """
        self._adapter._sketch_entity_counter += 1
        entity_id = f"{prefix}_{self._adapter._sketch_entity_counter}"
        self._adapter._sketch_entities[entity_id] = entity
        return entity_id

    def select_entity(self, entity: Any, append: bool) -> bool:
        """Select a COM entity in the SolidWorks selection manager.

        Tries three COM selection methods in decreasing API version order:
        ``Select4`` (modern), ``Select2`` (legacy), ``Select`` (oldest).  The
        first call that returns a truthy value terminates the search.

        Args:
            entity: Live SolidWorks COM sketch entity object (line, arc,
                circle, etc.).
            append: When ``True``, the entity is added to the existing
                selection set.  When ``False``, existing selections are
                cleared first.

        Returns:
            bool: ``True`` if any of the three select methods succeeded;
            ``False`` if all failed or raised.
        """
        selected = self._adapter._attempt(
            lambda: bool(entity.Select4(append, None)),
            default=False,
        )
        if selected:
            return True

        selected = self._adapter._attempt(
            lambda: bool(entity.Select2(append, 0)),
            default=False,
        )
        if selected:
            return True

        return bool(
            self._adapter._attempt(
                lambda: bool(entity.Select(append)),
                default=False,
            )
        )

    def set_display_dimension_value(self, display_dim: Any, value_mm: float) -> None:
        """Set the numeric value of a display-dimension object.

        Converts the value from millimetres to metres and tries three COM
        paths in order:

        1. ``GetDimension2(0).SetSystemValue3(value_m, 1, None)`` — modern.
        2. ``GetDimension().SetSystemValue2(value_m, 1)`` — legacy.
        3. Direct ``SystemValue`` property assignment — oldest.

        Args:
            display_dim: SolidWorks display-dimension COM object returned by
                ``Extension.AddDimension``.
            value_mm: Desired dimension value in **millimetres**.  Converted
                to metres internally.
        """
        value_m = value_mm / 1000.0
        dimension_obj = self._adapter._attempt(
            lambda: display_dim.GetDimension2(0), default=None
        )
        if dimension_obj is None:
            dimension_obj = self._adapter._attempt(
                lambda: display_dim.GetDimension(), default=None
            )
        if dimension_obj is None:
            dimension_obj = display_dim

        if (
            self._adapter._attempt(
                lambda: dimension_obj.SetSystemValue3(value_m, 1, None), default=None
            )
            is not None
        ):
            return
        if (
            self._adapter._attempt(
                lambda: dimension_obj.SetSystemValue2(value_m, 1), default=None
            )
            is not None
        ):
            return

        if hasattr(dimension_obj, "SystemValue"):
            dimension_obj.SystemValue = value_m

    def point_xyz(self, point_obj: Any) -> tuple[float, float, float] | None:
        """Extract the XYZ coordinates from a SolidWorks point-like COM object.

        Tries two access patterns:

        1. Direct attribute access — ``point_obj.X``, ``point_obj.Y``,
           ``point_obj.Z`` (``IMathPoint``, ``IVertex``).
        2. Method call — ``point_obj.GetCoords()`` returning a sequence of
           at least three numbers.

        All values are in **metres** (SolidWorks internal units).

        Args:
            point_obj: Any COM object that might expose XYZ coordinates.
                ``None`` is accepted and returns ``None`` immediately.

        Returns:
            tuple[float, float, float] | None: ``(x, y, z)`` in metres, or
            ``None`` when no coordinate pattern matches.
        """
        if point_obj is None:
            return None

        if (
            hasattr(point_obj, "X")
            and hasattr(point_obj, "Y")
            and hasattr(point_obj, "Z")
        ):
            x = self._adapter._attempt(lambda: float(point_obj.X), default=None)
            y = self._adapter._attempt(lambda: float(point_obj.Y), default=None)
            z = self._adapter._attempt(lambda: float(point_obj.Z), default=None)
            if x is not None and y is not None and z is not None:
                return (x, y, z)

        coords = self._adapter._attempt(lambda: point_obj.GetCoords(), default=None)
        if isinstance(coords, (list, tuple)) and len(coords) >= 3:
            return (float(coords[0]), float(coords[1]), float(coords[2]))

        return None

    def set_point_xyz(self, point_obj: Any, x: float, y: float, z: float) -> bool:
        """Set coordinates on a SolidWorks point-like COM object.

        Tries ``SetCoords(x, y, z)`` first (modern API), then
        ``SetCoords2(x, y, z)`` (older variant).  All values should be in
        **metres**.

        Args:
            point_obj: COM point object to update, or ``None``.
            x: New X coordinate in metres.
            y: New Y coordinate in metres.
            z: New Z coordinate in metres.

        Returns:
            bool: ``True`` when a setter call succeeded; ``False`` otherwise
            (including when ``point_obj`` is ``None``).
        """
        if point_obj is None:
            return False
        if (
            self._adapter._attempt(lambda: point_obj.SetCoords(x, y, z), default=None)
            is not None
        ):
            return True
        if (
            self._adapter._attempt(lambda: point_obj.SetCoords2(x, y, z), default=None)
            is not None
        ):
            return True
        return False

    def read_segment_endpoints(
        self, entity: Any
    ) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
        """Read the start and end coordinates of a sketch line or arc segment.

        Accesses ``entity.GetStartPoint`` and ``entity.GetEndPoint`` (as
        properties, not method calls).  Both must return sequences of at least
        three numeric values.

        Args:
            entity: SolidWorks ``ISketchLine`` or ``ISketchArc`` COM object.

        Returns:
            tuple[tuple, tuple] | None: ``((x1, y1, z1), (x2, y2, z2))`` in
            metres, or ``None`` when the attributes are absent or empty.
        """
        start = self._adapter._attempt(lambda: entity.GetStartPoint, default=None)
        end = self._adapter._attempt(lambda: entity.GetEndPoint, default=None)
        if (
            isinstance(start, tuple)
            and len(start) >= 3
            and isinstance(end, tuple)
            and len(end) >= 3
        ):
            return (
                (float(start[0]), float(start[1]), float(start[2])),
                (float(end[0]), float(end[1]), float(end[2])),
            )
        return None

    def segment_point_objects(self, entity: Any) -> tuple[Any | None, Any | None]:
        """Return the COM point objects at the start and end of a segment.

        Unlike :meth:`read_segment_endpoints`, this returns the raw COM
        objects (``ISketchPoint``) rather than coordinate tuples, so they can
        be used in selection calls for angular dimensioning.

        Args:
            entity: SolidWorks sketch segment COM object.

        Returns:
            tuple[Any | None, Any | None]: ``(start_point_obj, end_point_obj)``;
            either element may be ``None`` if the attribute is absent.
        """
        start = self._adapter._attempt(lambda: entity.GetStartPoint2, default=None)
        end = self._adapter._attempt(lambda: entity.GetEndPoint2, default=None)
        return (start, end)

    def shared_segment_vertex(
        self, entity1: Any, entity2: Any
    ) -> tuple[Any, Any, Any] | None:
        """Find a vertex point shared by two sketch segments.

        Compares all four endpoint-object pairs (2 from each segment) using a
        coordinate tolerance of 1e-6 m.  Used by the angular-dimension
        pipeline to locate the pivot vertex between two lines.

        Args:
            entity1: First SolidWorks sketch segment COM object.
            entity2: Second SolidWorks sketch segment COM object.

        Returns:
            tuple[Any, Any, Any] | None: ``(shared_point_obj, point1_obj,
            point2_obj)`` where ``shared_point_obj`` is the common vertex
            (same object as ``point1_obj`` in current implementation), or
            ``None`` when no shared vertex is found.
        """
        points1 = self.segment_point_objects(entity1)
        points2 = self.segment_point_objects(entity2)
        tol = 1e-6
        for point1 in points1:
            xyz1 = self.point_xyz(point1)
            if xyz1 is None:
                continue
            for point2 in points2:
                xyz2 = self.point_xyz(point2)
                if xyz2 is None:
                    continue
                if (
                    abs(xyz1[0] - xyz2[0]) <= tol
                    and abs(xyz1[1] - xyz2[1]) <= tol
                    and abs(xyz1[2] - xyz2[2]) <= tol
                ):
                    return (point1, point1, point2)
        return None

    def smart_dimension_direction(self, dx: float, dy: float) -> int:
        """Map a 2-D direction vector to a SolidWorks dimension-direction constant.

        The dominant axis determines horizontal vs vertical; within each axis
        the sign selects left/right or up/down.

        Args:
            dx: Horizontal component of the dimension normal vector.
            dy: Vertical component of the dimension normal vector.

        Returns:
            int: One of the four ``swSmartDimensionDirection*`` constants
            from ``adapter.constants``:
            ``swSmartDimensionDirectionRight``,
            ``swSmartDimensionDirectionLeft``,
            ``swSmartDimensionDirectionUp``, or
            ``swSmartDimensionDirectionDown``.
        """
        if abs(dx) >= abs(dy):
            return (
                self._adapter.constants["swSmartDimensionDirectionRight"]
                if dx >= 0.0
                else self._adapter.constants["swSmartDimensionDirectionLeft"]
            )
        return (
            self._adapter.constants["swSmartDimensionDirectionUp"]
            if dy >= 0.0
            else self._adapter.constants["swSmartDimensionDirectionDown"]
        )

    def single_line_dimension_placement(
        self, entity: Any
    ) -> tuple[float, float, float, int] | None:
        """Compute the text-placement point and direction for a linear dimension.

        Reads the segment midpoint, computes the outward normal (perpendicular
        to the segment direction), offsets the placement point by 35 % of the
        segment length (clamped to 10–20 mm), and converts the normal to a
        SolidWorks dimension-direction constant.

        Args:
            entity: SolidWorks ``ISketchLine`` or ``ISketchArc`` COM object.

        Returns:
            tuple[float, float, float, int] | None:
            ``(text_x, text_y, text_z, direction)`` in metres, or ``None``
            when endpoint data is unavailable.

        Example::

            placement = service.single_line_dimension_placement(line_obj)
            if placement:
                text_x, text_y, text_z, direction = placement
        """
        endpoints = self.read_segment_endpoints(entity)
        if endpoints is None:
            return None

        (x1, y1, z1), (x2, y2, z2) = endpoints
        dx = x2 - x1
        dy = y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        if length <= 1e-9:
            return None

        mid_x = (x1 + x2) / 2.0
        mid_y = (y1 + y2) / 2.0
        mid_z = (z1 + z2) / 2.0

        normal_x = -dy / length
        normal_y = dx / length
        offset = max(0.01, min(0.02, length * 0.35))
        text_x = mid_x + normal_x * offset
        text_y = mid_y + normal_y * offset
        direction = self.smart_dimension_direction(normal_x, normal_y)
        return (text_x, text_y, mid_z, direction)

    def angular_dimension_placement(
        self, entity1: Any, entity2: Any
    ) -> tuple[float, float, float, int] | None:
        """Compute the text-placement point for an angular dimension between two lines.

        Detects the shared vertex, derives the two ray directions, bisects
        the angle, offsets the placement point by 15–30 mm along the bisector
        (clamped to 60 % of the shorter leg), and converts the bisector to a
        dimension-direction constant.

        Args:
            entity1: First SolidWorks sketch-line COM object.
            entity2: Second SolidWorks sketch-line COM object (must share a
                vertex with ``entity1``).

        Returns:
            tuple[float, float, float, int] | None:
            ``(text_x, text_y, text_z, direction)`` in metres, or ``None``
            when no shared vertex is found or segment data is unavailable.
        """
        endpoints1 = self.read_segment_endpoints(entity1)
        endpoints2 = self.read_segment_endpoints(entity2)
        if endpoints1 is None or endpoints2 is None:
            return None

        pts1 = endpoints1
        pts2 = endpoints2
        tol = 1e-6
        vertex = None
        ray1 = None
        ray2 = None
        for p1 in pts1:
            for p2 in pts2:
                if (
                    abs(p1[0] - p2[0]) <= tol
                    and abs(p1[1] - p2[1]) <= tol
                    and abs(p1[2] - p2[2]) <= tol
                ):
                    vertex = p1
                    ray1 = pts1[1] if pts1[0] == p1 else pts1[0]
                    ray2 = pts2[1] if pts2[0] == p2 else pts2[0]
                    break
            if vertex is not None:
                break

        if vertex is None or ray1 is None or ray2 is None:
            return None

        v1x = ray1[0] - vertex[0]
        v1y = ray1[1] - vertex[1]
        v2x = ray2[0] - vertex[0]
        v2y = ray2[1] - vertex[1]
        l1 = (v1x * v1x + v1y * v1y) ** 0.5
        l2 = (v2x * v2x + v2y * v2y) ** 0.5
        if l1 <= 1e-9 or l2 <= 1e-9:
            return None

        b1x = v1x / l1
        b1y = v1y / l1
        b2x = v2x / l2
        b2y = v2y / l2
        bis_x = b1x + b2x
        bis_y = b1y + b2y
        if abs(bis_x) <= 1e-9 and abs(bis_y) <= 1e-9:
            bis_x = -b1y
            bis_y = b1x

        bis_len = (bis_x * bis_x + bis_y * bis_y) ** 0.5
        bis_x /= bis_len
        bis_y /= bis_len
        offset = max(0.015, min(0.03, min(l1, l2) * 0.6))
        text_x = vertex[0] + bis_x * offset
        text_y = vertex[1] + bis_y * offset
        direction = self.smart_dimension_direction(bis_x, bis_y)
        return (text_x, text_y, vertex[2], direction)


class _DocumentRoutingService:
    """Resolve document identity and select the export-target document.

    Provides two helpers that isolate the policy for identifying which COM
    document object to use during export operations.  The service prefers the
    SolidWorks ``ActiveDoc`` when it matches the adapter\'s current model, and
    falls back gracefully when path or title data is unavailable.

    Attributes:
        _adapter: Back-reference to the owning ``PyWin32Adapter`` instance.
    """

    def __init__(self, adapter: "PyWin32Adapter") -> None:
        """Store a back-reference to the owning adapter.

        Args:
            adapter: The ``PyWin32Adapter`` instance that created this
                service.
        """
        self._adapter = adapter

    def document_identity(self, document: Any) -> tuple[str | None, str | None]:
        """Return the normalised absolute path and display title for a COM document.

        Tries ``document.GetPathName()`` first; falls back to
        ``getattr(document, 'GetPathName', None)`` for COM objects that expose
        the path as a property rather than a method.  Applies the same
        two-step pattern for ``GetTitle``.

        Args:
            document: A SolidWorks ``IModelDoc2`` COM object, or ``None``.

        Returns:
            tuple[str | None, str | None]: ``(absolute_path, title)`` where
            ``absolute_path`` is ``os.path.abspath`` normalised and
            ``title`` is the raw display title.  Either element is ``None``
            when the corresponding attribute is absent or empty.
        """
        if document is None:
            return None, None

        raw_path = self._adapter._attempt(lambda: document.GetPathName(), default=None)
        if raw_path is None:
            raw_path = self._adapter._attempt(
                lambda: getattr(document, "GetPathName", None), default=None
            )
        path_value = str(raw_path).strip() if raw_path else ""
        normalized_path = os.path.abspath(path_value) if path_value else None

        raw_title = self._adapter._attempt(lambda: document.GetTitle(), default=None)
        if raw_title is None:
            raw_title = self._adapter._attempt(
                lambda: getattr(document, "GetTitle", None), default=None
            )
        title_value = str(raw_title).strip() if raw_title else ""

        return normalized_path, title_value or None

    def resolve_export_target_doc(self) -> Any:
        """Resolve the safest document to use for export operations.

        Policy (in order):

        1. If ``adapter.currentModel`` is ``None``, use ``swApp.ActiveDoc``.
        2. If ``swApp.ActiveDoc`` is ``None``, use ``adapter.currentModel``.
        3. If both have path strings and the paths match, prefer
           ``swApp.ActiveDoc`` (it may have a more up-to-date state).
        4. If both have title strings that match, prefer ``swApp.ActiveDoc``.
        5. Otherwise fall back to ``adapter.currentModel``.

        Returns:
            Any: The SolidWorks ``IModelDoc2`` COM object to use for export,
            or ``None`` when neither ``swApp`` nor ``currentModel`` is set.
        """
        active_doc = (
            getattr(self._adapter.swApp, "ActiveDoc", None)
            if self._adapter.swApp
            else None
        )
        if self._adapter.currentModel is None:
            return active_doc
        if active_doc is None:
            return self._adapter.currentModel

        current_path, current_title = self.document_identity(self._adapter.currentModel)
        active_path, active_title = self.document_identity(active_doc)

        if current_path and active_path:
            return (
                active_doc
                if current_path == active_path
                else self._adapter.currentModel
            )
        if current_title and active_title and current_title == active_title:
            return active_doc
        return self._adapter.currentModel


class _FeatureSelectionService:
    """Encapsulate feature-selection strategies and name-candidate expansion.

    SolidWorks allows features to be selected by bare name or by the
    ``<name>@<document>`` qualified syntax.  Several selection APIs also
    exist with different levels of support across SolidWorks versions.
    This service centralises all of that complexity so the main adapter
    methods stay thin.

    Attributes:
        _adapter: Back-reference to the owning ``PyWin32Adapter`` instance.
    """

    def __init__(self, adapter: "PyWin32Adapter") -> None:
        """Store a back-reference to the owning adapter.

        Args:
            adapter: The ``PyWin32Adapter`` instance that created this
                service.
        """
        self._adapter = adapter

    @staticmethod
    def normalize_feature_name(raw_name: str | None) -> str:
        """Normalise a feature name for case-insensitive comparison.

        Strips surrounding whitespace and quotes then converts to
        ``casefold``-lowercase so that mixed-case names such as
        ``'Boss-Extrude1'``, ``" boss-extrude1 "`` and ``'"Boss-Extrude1"'``
        all compare equal.

        Args:
            raw_name: Raw feature name string, or ``None``.

        Returns:
            str: Normalised name.  Empty string when ``raw_name`` is
            ``None`` or blank.

        Example::

            svc.normalize_feature_name('"Boss-Extrude1"') == 'boss-extrude1'
        """
        return str(raw_name or "").strip().strip('"').casefold()

    def build_feature_candidate_names(
        self, feature_name: str, target_doc: Any
    ) -> list[str]:
        """Build a list of bare and document-qualified selection candidates.

        SolidWorks requires the ``"<name>@<document>"`` syntax for
        ``SelectByID2`` on assembly contexts.  This method tries to read the
        document title and produces both bare and qualified variants so that
        callers do not need to duplicate that logic.

        Args:
            feature_name: The bare feature name as supplied by the caller
                (e.g. ``"Boss-Extrude1"``).
            target_doc: SolidWorks ``IModelDoc2`` COM object whose title is
                used to form the qualified name.  Errors reading the title
                are silently swallowed.

        Returns:
            list[str]: Candidate list, always including ``feature_name`` as
            the first element.  Qualified variants are appended when a non-
            empty title is available.  Example::

                ["Boss-Extrude1", "Boss-Extrude1@Part1", "Boss-Extrude1@Part1.SLDPRT"]
        """
        doc_title = ""
        doc_stem = ""
        try:
            raw_title = str(target_doc.GetTitle() or "").strip()
            if raw_title:
                doc_title = raw_title
                doc_stem = raw_title.rsplit(".", 1)[0]
        except Exception:
            pass

        candidates: list[str] = [feature_name]
        if doc_stem:
            candidates.append(f"{feature_name}@{doc_stem}")
        if doc_title and doc_title != doc_stem:
            candidates.append(f"{feature_name}@{doc_title}")
        return candidates

    def try_select_by_feature_name(
        self,
        target_doc: Any,
        feature_name: str,
        append: bool = False,
    ) -> dict[str, Any] | None:
        """Select via ``FeatureByName`` + ``IFeature::Select2`` (first strategy).

        Delegates to the shared ``features._select_feature_by_name`` helper -
        the path suppress/rename already rely on, and the one confirmed live
        on R2026x for solid features, sketches and reference planes. It does
        not resolve assembly components, which fall through to
        :meth:`try_select_by_component`.

        Args:
            target_doc: SolidWorks ``IModelDoc2`` COM object (the adapter's
                ``currentModel``; the helper reads it from the adapter).
            feature_name: Feature name; any ``@document`` qualifier is
                stripped by the helper.
            append: Add to the current selection. Defaults to False.

        Returns:
            dict[str, Any] | None: Success payload (same schema as
            :meth:`try_select_by_extension`) with ``entity_type`` set to
            ``"feature-name"``, or ``None`` when it could not be selected.
        """
        if "@" in feature_name:
            # FeatureByName only sees this document's own tree. A name
            # qualified with anything but this document (e.g. a component
            # path "Front Plane@Part1-1@Assem1") must reach the qualified
            # SelectByID2 strategies, or the assembly's own "Front Plane"
            # would be selected instead.
            bare = feature_name.split("@", 1)[0]
            own_names = self.build_feature_candidate_names(bare, target_doc)
            if feature_name not in own_names:
                return None
        feature = _select_feature_by_name(self._adapter, feature_name, append)
        if feature is None:
            return None
        selected_name = self._adapter._attempt(
            lambda: str(feature.Name or ""), default=""
        )
        return {
            "selected": True,
            "feature_name": feature_name,
            "selected_name": selected_name or feature_name.split("@", 1)[0],
            "entity_type": "feature-name",
        }

    def try_select_by_extension(
        self,
        target_doc: Any,
        candidate_names: list[str],
        feature_name: str,
        append: bool = False,
    ) -> dict[str, Any] | None:
        """Attempt feature selection via ``Extension.SelectByID2``.

        Iterates the Cartesian product of ``candidate_names`` × entity-type
        strings.  Entity types tried (in order): ``"BODYFEATURE"``,
        ``"COMPONENT"``, ``"SKETCH"``, ``"PLANE"``, ``"MATE"``, ``""`` (auto).
        Returns on the first successful selection.

        Args:
            target_doc: SolidWorks ``IModelDoc2`` COM object.
            candidate_names: Ordered list of name strings to try (bare and
                qualified variants from :meth:`build_feature_candidate_names`).
            feature_name: The original caller-supplied name, included in the
                result payload for traceability.
            append: Add to the current selection. Defaults to False.

        Returns:
            dict[str, Any] | None: On success, a result dict with keys
            ``selected``, ``feature_name``, ``selected_name``,
            ``entity_type``.  ``None`` when all attempts fail.
        """
        entity_types = ["BODYFEATURE", "COMPONENT", "SKETCH", "PLANE", "MATE", ""]
        for candidate in candidate_names:
            for entity_type in entity_types:
                try:
                    # Callout must be a VT_DISPATCH null; Python None is a
                    # Type mismatch (runbook #11, confirmed live 2026-10-13).
                    selected = target_doc.Extension.SelectByID2(
                        candidate,
                        entity_type,
                        0,
                        0,
                        0,
                        append,
                        0,
                        _null_callout(),
                        0,
                    )
                    if selected:
                        return {
                            "selected": True,
                            "feature_name": feature_name,
                            "selected_name": candidate,
                            "entity_type": entity_type or "auto",
                        }
                except Exception:
                    continue
        return None

    def try_select_by_component(
        self,
        target_doc: Any,
        candidate_names: list[str],
        feature_name: str,
        append: bool = False,
    ) -> dict[str, Any] | None:
        """Attempt component selection for assembly-context features.

        Calls ``target_doc.GetComponentByName`` (when available) and then
        tries three selector methods on the resulting component object:
        ``Select4(False, None, False)``, ``Select(False,)``, and
        ``Select2(False, 0)``.

        This path handles assembly components that are not reachable through
        ``SelectByID2`` alone.

        Args:
            target_doc: SolidWorks ``IAssemblyDoc`` or ``IModelDoc2`` COM
                object.
            candidate_names: List of candidate name strings.  Only the part
                before the first ``@`` is used as the component name.
            feature_name: Original caller-supplied name for the result
                payload.
            append: Add to the current selection. Defaults to False.

        Returns:
            dict[str, Any] | None: Success dict (same schema as
            :meth:`try_select_by_extension`) or ``None`` when not applicable
            or all attempts fail.
        """
        get_component_by_name = getattr(target_doc, "GetComponentByName", None)
        if not callable(get_component_by_name):
            return None

        for candidate in candidate_names:
            component_name = candidate.split("@", 1)[0]
            component = self._adapter._attempt(
                lambda name=component_name: get_component_by_name(name),
                default=None,
            )
            if component is None:
                continue
            for method_name, args in [
                ("Select4", (append, None, False)),
                ("Select", (append,)),
                ("Select2", (append, 0)),
            ]:
                selector = getattr(component, method_name, None)
                if not callable(selector):
                    continue
                try:
                    if bool(selector(*args)):
                        return {
                            "selected": True,
                            "feature_name": feature_name,
                            "selected_name": component_name,
                            "entity_type": f"component:{method_name}",
                        }
                except Exception:
                    continue
        return None

    def try_select_by_feature_tree(
        self,
        target_doc: Any,
        feature_name: str,
        candidate_names: list[str],
        append: bool = False,
    ) -> dict[str, Any] | None:
        """Walk the SolidWorks feature tree and select the first matching feature.

        Iterates via ``FirstFeature`` / ``GetNextFeature`` (up to 10 000
        features as a runaway guard) and compares each feature\'s ``Name``
        attribute against the normalised candidate set.  Matching is
        case-insensitive and also strips the ``@document`` qualifier.

        This is the most expensive selection strategy and is only attempted
        after :meth:`try_select_by_extension` and
        :meth:`try_select_by_component` have both failed.

        Args:
            target_doc: SolidWorks ``IModelDoc2`` COM object.
            feature_name: Original caller-supplied name for the result
                payload.
            candidate_names: Candidate names used to build the normalised
                match set.
            append: Add to the current selection. Defaults to False.

        Returns:
            dict[str, Any] | None: Success dict (same schema as
            :meth:`try_select_by_extension`) with ``entity_type`` set to
            ``"feature-tree"``, or ``None`` when no match is found.
        """
        normalized_candidates = {
            self.normalize_feature_name(c)
            for c in candidate_names
            if self.normalize_feature_name(c)
        }
        normalized_bases = {c.split("@", 1)[0] for c in normalized_candidates if c}

        feature = self._adapter._attempt(lambda: target_doc.FirstFeature())
        guard = 0
        while feature and guard < 10000:
            guard += 1
            feature_ref = feature
            # Unflagged, GetNextFeature/Select2 resolve as properties and the
            # walk dies with "Member not found" (confirmed live 2026-10-13).
            self._adapter._attempt(
                lambda f=feature_ref: sw_type_info.flag_members(
                    f, "GetNextFeature", "Select2"
                ),
                default=0,
            )
            tree_name = self._adapter._attempt(
                lambda current_feature=feature_ref: str(current_feature.Name or ""),
                default="",
            )
            if self._matches_candidate_name(
                tree_name, normalized_candidates, normalized_bases
            ):
                try:
                    if feature.Select2(append, 0):
                        return {
                            "selected": True,
                            "feature_name": feature_name,
                            "selected_name": tree_name or feature_name,
                            "entity_type": "feature-tree",
                        }
                except Exception:
                    pass
            next_feature = self._adapter._attempt(
                lambda current_feature=feature_ref: current_feature.GetNextFeature()
            )
            if next_feature is None:
                break
            feature = next_feature
        return None

    @classmethod
    def _matches_candidate_name(
        cls,
        raw_name: str | None,
        normalized_candidates: set[str],
        normalized_bases: set[str],
    ) -> bool:
        """Check whether a raw feature name matches candidate name sets.

        Args:
            raw_name: Name read from the feature tree.
            normalized_candidates: Full normalized candidate names.
            normalized_bases: Candidate names with any ``@doc`` suffix removed.

        Returns:
            bool: ``True`` when name matches either full or base candidate sets.
        """
        normalized_name = cls.normalize_feature_name(raw_name)
        if not normalized_name:
            return False
        if normalized_name in normalized_candidates:
            return True
        return normalized_name.split("@", 1)[0] in normalized_bases

    def select_feature(self, feature_name: str, append: bool = False) -> dict[str, Any]:
        """Run the feature-selection strategies in order; first success wins.

        Order: ``FeatureByName`` (cheapest, proven live), ``SelectByID2``
        over candidate names x entity types (planes, mates), component
        selection (assemblies), then a feature-tree walk.

        Args:
            feature_name: Feature name requested by caller.
            append: Add to the current selection. Defaults to False.

        Returns:
            dict[str, Any]: Selection payload; ``selected`` is False only when
            every strategy failed (the adapter maps that to an ERROR).
        """
        target_doc = self._adapter.currentModel
        # A default plane or the origin is found by its place in the tree,
        # in any language (#262, fixed in 2.2.0); the result keeps the caller's name.
        name = default_entities.entity_name(self._adapter, feature_name)

        result = self.try_select_by_feature_name(target_doc, name, append)
        if result:
            return {**result, "feature_name": feature_name}

        candidate_names = self.build_feature_candidate_names(name, target_doc)

        result = self.try_select_by_extension(
            target_doc, candidate_names, feature_name, append
        )
        if result:
            return result

        result = self.try_select_by_component(
            target_doc, candidate_names, feature_name, append
        )
        if result:
            return result

        result = self.try_select_by_feature_tree(
            target_doc, name, candidate_names, append
        )
        if result:
            return result

        return {
            "selected": False,
            "feature_name": feature_name,
            "selected_name": feature_name,
        }

    def list_features(
        self, include_suppressed: bool = False, max_assembly_depth: int = 2
    ) -> list[dict[str, Any]]:
        """Enumerate model features, including assembly component trees.

        For a Part document, returns that document's own feature list only
        (unchanged from prior behavior). For an Assembly document, also
        flattens in every resolved top-level component's features — and,
        recursively, sub-assembly components' features up to
        ``max_assembly_depth`` — tagged with ``component``/``component_path``
        so callers can tell which document each descriptor came from.

        Args:
            include_suppressed: Include suppressed features when ``True``.
            max_assembly_depth: Sub-assembly recursion budget. Ignored for
                Part documents.

        Returns:
            list[dict[str, Any]]: Ordered, flattened feature descriptors.
        """
        document = self._adapter.currentModel
        features = self._list_document_features(document, include_suppressed)

        # GetType resolves as a property (not a method) on some COM dispatch
        # instances - notably a freshly-fetched swApp.ActiveDoc, as opposed
        # to a document just returned by OpenDoc6/NewDocument. Calling it
        # with parens unconditionally raises "'int' object is not callable"
        # on those, silently swallowed by _attempt, which would otherwise
        # make every Assembly document look like doc_type 0. Route through
        # _get_attr_or_call so both forms work regardless of flagging state.
        doc_type = self._adapter._attempt(
            lambda: int(self._adapter._get_attr_or_call(document, "GetType") or 0),
            default=0,
        )
        if doc_type == self._adapter.constants.get("swDocASSEMBLY", 2):
            sw_type_info.flag_doc(document, doc_type)
            features.extend(
                self._list_assembly_component_features(
                    document, include_suppressed, max_assembly_depth - 1, None
                )
            )

        return features

    def _list_document_features(
        self,
        document: Any,
        include_suppressed: bool,
        component: str | None = None,
        component_path: str | None = None,
        component_parent: str | None = None,
    ) -> list[dict[str, Any]]:
        """Enumerate one document's own features using primary and fallback
        traversal paths.

        Args:
            document: SolidWorks ``IModelDoc2`` COM object to traverse.
            include_suppressed: Include suppressed features when ``True``.
            component: Owning component name to tag every descriptor with,
                or ``None`` for the document's own (non-component) features.
            component_path: Owning component's resolved document path, or
                ``None`` to match ``component``.
            component_parent: Immediate parent component's name (the
                sub-assembly instance ``component`` is nested inside), or
                ``None`` when ``component`` is a top-level component (or
                itself ``None``). Lets callers reconstruct the component
                tree from the flat result — see ``build_component_tree``.

        Returns:
            list[dict[str, Any]]: Ordered feature descriptors.
        """
        features: list[dict[str, Any]] = []
        # One walk, shared with list_model_dimensions: both passes, each
        # feature once, in tree order (see ``feature_walk``).
        for item in walk_feature_tree(self._adapter, document):
            suppressed = self._is_feature_suppressed(item.feature)
            if suppressed and not include_suppressed:
                continue
            features.append(
                {
                    "name": item.name,
                    "type": item.type_name,
                    "suppressed": suppressed,
                    "position": item.position,
                    "component": component,
                    "component_path": component_path,
                    "component_parent": component_parent,
                }
            )
        return features

    def _list_assembly_component_features(
        self,
        assembly_doc: Any,
        include_suppressed: bool,
        depth_remaining: int,
        parent_component: str | None,
    ) -> list[dict[str, Any]]:
        """Traverse an assembly's top-level components and flatten their
        features into the same shape ``_list_document_features`` produces.

        A component that resolves to another Assembly is expanded (its own
        features plus a recursive pass over its components) only while
        ``depth_remaining > 0``; beyond that it is represented by a single
        bare descriptor (name + path) instead of being expanded further.
        Part components are always expanded fully — they have no further
        nesting, so there is no unbounded-recursion risk from doing so.

        Args:
            assembly_doc: SolidWorks ``IAssemblyDoc``/``IModelDoc2`` COM
                object whose top-level components to traverse.
            include_suppressed: Include suppressed features when ``True``.
            depth_remaining: Sub-assembly recursion budget remaining.
            parent_component: Name of the component ``assembly_doc`` itself
                is nested inside, or ``None`` when ``assembly_doc`` is the
                top-level document. Tags every descriptor produced here
                with this as ``component_parent``.

        Returns:
            list[dict[str, Any]]: Flattened, component-tagged descriptors.
        """
        results: list[dict[str, Any]] = []
        assembly_swdoc_type = self._adapter.constants.get("swDocASSEMBLY", 2)

        components = self._adapter._attempt(
            lambda: assembly_doc.GetComponents(True), default=None
        )
        if not components:
            return results

        for component in components:
            component_name = str(
                self._adapter._attempt(
                    lambda c=component: self._adapter._get_attr_or_call(c, "Name2"),
                    default="",
                )
                or ""
            )

            # IComponent2.GetModelDoc2 raises "Member not found" on an
            # unflagged component dispatch under late binding - dynamic
            # dispatch returns a speculative callable for unknown attribute
            # names that only fails once actually invoked. Flag before
            # resolving, per the CLAUDE.md convention of flagging every
            # intermediate dispatch this code acquires.
            self._adapter._attempt(
                lambda c=component: sw_type_info.flag_methods(c, "IComponent2"),
                default=0,
            )
            resolved_doc = self._adapter._attempt(
                lambda c=component: self._adapter._get_attr_or_call(c, "GetModelDoc2"),
                default=None,
            )
            if resolved_doc is None:
                results.append(
                    {
                        "name": component_name,
                        "type": "UnresolvedComponent",
                        "suppressed": False,
                        "position": -1,
                        "component": component_name,
                        "component_path": None,
                        "component_parent": parent_component,
                    }
                )
                continue

            # Same property-vs-method ambiguity as the top-level GetType
            # check above - route through _get_attr_or_call rather than
            # calling GetType() directly.
            resolved_doc_type = self._adapter._attempt(
                lambda d=resolved_doc: int(
                    self._adapter._get_attr_or_call(d, "GetType") or 0
                ),
                default=0,
            )
            sw_type_info.flag_doc(resolved_doc, resolved_doc_type or 0)
            component_path, _title = self._adapter._document_routing.document_identity(
                resolved_doc
            )

            if resolved_doc_type == assembly_swdoc_type and depth_remaining <= 0:
                # Depth limit reached: identify the sub-assembly component
                # without expanding its own features or its components.
                results.append(
                    {
                        "name": component_name,
                        "type": "Component",
                        "suppressed": False,
                        "position": -1,
                        "component": component_name,
                        "component_path": component_path,
                        "component_parent": parent_component,
                    }
                )
                continue

            results.extend(
                self._list_document_features(
                    resolved_doc,
                    include_suppressed,
                    component=component_name,
                    component_path=component_path,
                    component_parent=parent_component,
                )
            )

            if resolved_doc_type == assembly_swdoc_type:
                results.extend(
                    self._list_assembly_component_features(
                        resolved_doc,
                        include_suppressed,
                        depth_remaining - 1,
                        component_name,
                    )
                )

        return results

    def _is_feature_suppressed(self, feature: Any) -> bool:
        """Determine feature suppression state across COM API variants.

        Args:
            feature: Feature COM object.

        Returns:
            bool: ``True`` when feature is suppressed.
        """
        suppressed_direct = self._adapter._attempt(
            lambda: feature.IsSuppressed(), default=None
        )
        if suppressed_direct is not None:
            return bool(suppressed_direct)

        suppressed_result = self._adapter._attempt(
            lambda: feature.IsSuppressed2(0, []), default=None
        )
        if isinstance(suppressed_result, (tuple, list)):
            return bool(suppressed_result[0]) if suppressed_result else False
        return bool(suppressed_result) if suppressed_result is not None else False


class PyWin32Adapter(
    SolidWorksDrawingSheetsMixin,
    SolidWorksThreadsMixin,
    SolidWorksAppearanceMixin,
    SolidWorksEntityIdsMixin,
    SolidWorksTopologyMixin,
    SolidWorksDesignMeasureMixin,
    SolidWorksPointMarksMixin,
    SolidWorksReferenceExtrasMixin,
    SolidWorksAssemblyMixin,
    SolidWorksBodiesMixin,
    SolidWorksSheetMetalMixin,
    SolidWorksSolidEditsMixin,
    SolidWorksTreeEditsMixin,
    SolidWorksDrawingReviewMixin,
    SolidWorksModelViewsMixin,
    SolidWorksMotionMixin,
    SolidWorksMotionAnalysisMixin,
    SolidWorksSimulationMixin,
    SolidWorksSimulationAssemblyMixin,
    SolidWorksSimulationBeamMixin,
    SolidWorksSimulationConnectorMixin,
    SolidWorksSimulationFatigueMixin,
    SolidWorksSimulationProbeMixin,
    SolidWorksSimulationSetupMixin,
    SolidWorksSimulationMeshControlMixin,
    SolidWorksSimulationThermalMixin,
    SolidWorksSimulationTransientMixin,
    SolidWorksSweptMixin,
    SolidWorksTemplatesMixin,
    SolidWorksDrawingPackMixin,
    SolidWorksDrawingStandardMixin,
    SolidWorksEquationsMixin,
    SolidWorksDocumentationMixin,
    SolidWorksSketchCurvesMixin,
    SolidWorksSketchInspectionMixin,
    SolidWorksSketchMixin,
    SolidWorksConfigurationsMixin,
    SolidWorksPartFeaturesMixin,
    SolidWorksFeaturesMixin,
    SolidWorksIOMixin,
    SolidWorksSelectionMixin,
    SolidWorksAdapter,
):
    """SolidWorks adapter using pywin32 COM integration.

    This adapter provides direct COM integration with SolidWorks using pywin32, enabling
    real-time automation and control of SolidWorks applications on Windows.

    Args:
        config (dict[str, Any] | None): Configuration values for the operation. Defaults to
                                        None.

    Raises:
        SolidWorksMCPError: PyWin32Adapter requires Windows platform.

    Attributes:
        constants (Any): The constants value.

    Example:
                        ```python
                        adapter = PyWin32Adapter({'timeout': 30})
                        result = await adapter.connect()
                        if result.status == AdapterResultStatus.SUCCESS:
                            print("Connected to SolidWorks successfully")
                        ```
    """

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialize PyWin32Adapter with configuration.

        Args:
            config (dict[str, Any] | None): Configuration values for the operation. Defaults to
                                            None.

        Returns:
            None: None.

        Raises:
            SolidWorksMCPError: PyWin32Adapter requires Windows platform.

        Example:
                            ```python
                            config = {
                                "timeout": 30,
                                "auto_connect": True,
                                "startup_timeout": 60
                            }
                            adapter = PyWin32Adapter(config)
                            ```
        """
        if not PYWIN32_AVAILABLE:
            raise SolidWorksMCPError(
                "pywin32 is not available. Install with: pip install pywin32"
            )

        if platform.system() != "Windows":
            raise SolidWorksMCPError("PyWin32Adapter requires Windows platform")

        super().__init__(config)

        self.swApp: Any | None = None
        self.currentModel: Any | None = None
        self.currentSketch: Any | None = None
        self.currentSketchManager: Any | None = None
        self._last_sketch_name: str | None = None
        self._sketch_count: int = 0  # incremented each time a sketch is created
        self._sketch_entities: dict[str, Any] = {}
        # The sketch exit_sketch closed last: its tree name and its entity
        # ids, for a feature made from it next (create_revolve's axis).
        self._closed_sketch: tuple[str | None, dict[str, Any]] = (None, {})
        # Cached (center_x_mm, center_y_mm) for entities whose center can't be
        # recovered via ``GetCenterPoint`` — currently polygons, which register
        # as a SAFEARRAY of segment handles (no single dispatch to read from).
        # ``sketch_circular_pattern`` reads this to derive the seed-to-axis
        # offset for polygon seeds.
        self._sketch_entity_centers: dict[str, tuple[float, float]] = {}
        self._sketch_entity_counter = 0
        #: The face and edge ids issued (list_faces, list_edges).
        self.entity_ids = EntityIdRegistry()
        #: The marks set_point_marks shows.
        self.point_marks = []
        self._com_initialized = False
        # Thread that initialised the COM apartment (see _handle_com_operation).
        self._com_thread_id: int | None = None

        # COM constants (equivalent to SolidWorks API constants)
        self.constants = {
            # Document types
            "swDocPART": 1,
            "swDocASSEMBLY": 2,
            "swDocDRAWING": 3,
            # Selection types
            "swSelFACES": 1,
            "swSelEDGES": 2,
            "swSelVERTICES": 3,
            "swSelSKETCHSEGS": 4,
            "swSelSKETCHPOINTS": 5,
            "swSelDATUMPLANES": 6,
            # Feature end conditions
            "swEndCondBlind": 0,
            "swEndCondThroughAll": 1,
            "swEndCondUpToNext": 2,
            "swEndCondUpToSurface": 3,
            "swEndCondOffset": 4,
            "swEndCondUpToVertex": 5,
            "swEndCondMidPlane": 6,
            "swEndCondThroughAllBoth": 9,
            # Dimension preferences / directions
            "swInputDimValOnCreate": 10,
            "swSketchAcceptNumericInput": 372,
            "swSketchCreateDimensionOnlyWhenEntered": 520,
            "swScaleSketchOnFirstDimension": 642,
            "swSmartDimensionDirectionRight": 0,
            "swSmartDimensionDirectionUp": 1,
            "swSmartDimensionDirectionLeft": 2,
            "swSmartDimensionDirectionDown": 3,
        }

        self._session_coordinator = _ComSessionCoordinator(self)
        self._sketch_geometry = _SketchGeometryService(self)
        self._document_routing = _DocumentRoutingService(self)
        self._feature_selector = _FeatureSelectionService(self)

    def _initialize_com_apartment(self) -> None:
        """Initialize COM apartment once per adapter lifetime until disconnect.

        This helper keeps COM initialization balanced and explicit so failure paths can
        deterministically release COM resources.
        """
        self._session_coordinator.initialize_com_apartment()

    def _uninitialize_com_apartment(self) -> None:
        """Uninitialize COM apartment when it was initialized by this adapter."""
        self._session_coordinator.uninitialize_com_apartment()

    async def _acquire_solidworks_application(self) -> Any:
        """Acquire a running SolidWorks COM server or start one with retries.

        Returns:
            Any: SolidWorks application COM object.

        Raises:
            SolidWorksMCPError: If no application instance can be obtained.
        """
        return await self._session_coordinator.acquire_solidworks_application()

    async def _wait_for_server_ready(self, app: Any) -> None:
        """Wait until the SolidWorks COM server reports readiness.

        Args:
            app: SolidWorks application COM object.

        Raises:
            SolidWorksMCPError: If readiness probe times out.
        """
        await self._session_coordinator.wait_for_server_ready(app)

    async def connect(self) -> None:
        """Connect to SolidWorks COM and prepare automation-safe session state.

        Raises:
            SolidWorksMCPError: If connection or readiness checks fail.
        """
        await self._session_coordinator.connect()

    async def disconnect(self) -> None:
        """Disconnect from SolidWorks application.

        Properly disconnects from SolidWorks COM interface and cleans up resources. This method
        should always be called when finished to prevent memory leaks.

        Note: - Clears references to current model and application - Uninitialize COM apartment
        - Does not close SolidWorks application itself

        Returns:
            None: None.

        Example:
                            ```python
                            try:
                                await adapter.connect()
                                # ... do work ...
                            finally:
                                await adapter.disconnect()
                            ```
        """
        await self._session_coordinator.disconnect()

    def is_connected(self) -> bool:
        """Check if connected to SolidWorks.

        Returns:
            bool: True if connected, otherwise False.

        Example:
                            ```python
                            if adapter.is_connected():
                                print("Ready to automate SolidWorks")
                            else:
                                await adapter.connect()
                            ```
        """
        return self.swApp is not None

    async def health_check(self) -> AdapterHealth:
        """Get adapter health status.

        Performs comprehensive health check including connection status, operation metrics, and
        SolidWorks application responsiveness.

        Returns:
            AdapterHealth: The result produced by the operation.

        Example:
                            ```python
                            health = await adapter.health_check()
                            if health.healthy:
                                print(f"Adapter healthy, {health.success_count} operations completed")
                            else:
                                print(f"Adapter unhealthy: {health.error_count} errors")
                            ```
        """
        healthy = self.is_connected()

        # Support both callable COM method and property-style RevisionNumber.
        sw_version: str | None = None
        if self.swApp:
            sw_version = self._attempt(
                lambda: self._get_attr_or_call(self.swApp, "RevisionNumber")
            )

        # Try a simple operation to verify connection
        if healthy:
            healthy = sw_version is not None

        return AdapterHealth(
            healthy=healthy,
            last_check=datetime.now(),
            error_count=int(self._metrics["errors_count"]),
            success_count=int(
                self._metrics["operations_count"] - self._metrics["errors_count"]
            ),
            average_response_time=self._metrics["average_response_time"],
            connection_status="connected" if healthy else "disconnected",
            metrics={
                "adapter_type": "pywin32",
                "sw_version": sw_version or "Unknown",
                "current_model": self.currentModel.GetTitle()
                if self.currentModel
                else None,
            },
        )

    def _handle_com_operation(  # type: ignore[override]
        self,
        operation_name: str,
        operation_func: Callable[..., T],
        *operation_args: Any,
        **operation_kwargs: Any,
    ) -> AdapterResult[T]:
        """Helper to handle COM operations with error handling and timing.

        Wraps COM operations with comprehensive error handling, performance metrics, and
        standardized result formatting. All SolidWorks COM calls should use this.

        Args:
            operation_name (str): The operation name value.
            operation_func (Callable[[], T]): The operation func value.

        Returns:
            AdapterResult[T]: The result produced by the operation.

        Example:
                            ```python
                            result = self._handle_com_operation(
                                "create_sketch",
                                lambda: self.swApp.ActiveDoc.SketchManager.InsertSketch(True)
                            )
                            if result.status == AdapterResultStatus.SUCCESS:
                                print("Sketch created successfully")
                            ```
        """
        owner = self._com_thread_id
        if owner is not None and threading.get_ident() != owner:
            # Using an STA-bound IDispatch from another thread fails with a
            # cryptic late-binding AttributeError (runbook #5); refuse clearly
            # before touching COM.
            return AdapterResult(
                status=AdapterResultStatus.ERROR,
                error=(
                    f"{operation_name} was called from thread "
                    f"{threading.current_thread().name!r}, but SolidWorks COM "
                    "objects belong to the thread that called connect()."
                ),
                execution_time=0.0,
            )
        start_time = time.time()

        try:
            result = operation_func(*operation_args, **operation_kwargs)
            execution_time = time.time() - start_time
            self.update_metrics(execution_time, True)
            return AdapterResult(
                status=AdapterResultStatus.SUCCESS,
                data=result,
                execution_time=execution_time,
            )
        except pywintypes.com_error as e:
            execution_time = time.time() - start_time
            self.update_metrics(execution_time, False)
            # Full traceback goes to the log file; the returned error string is
            # necessarily flattened (runbook item #5). Without this, a
            # late-binding AttributeError surfaces only as "Error in <op>: ..."
            # with no way to see where it came from.
            logger.exception("COM operation {} failed", operation_name)
            return AdapterResult(
                status=AdapterResultStatus.ERROR,
                error=f"COM error in {operation_name}: {e}",
                execution_time=execution_time,
            )
        except Exception as e:
            execution_time = time.time() - start_time
            self.update_metrics(execution_time, False)
            if isinstance(e, LookupError):
                # An expected answer ("no feature named X"), not a fault:
                # one line, no traceback.
                logger.warning("Operation {} found nothing: {}", operation_name, e)
            elif isinstance(e, InputRefused):
                logger.warning("Operation {} refused its input: {}", operation_name, e)
            else:
                logger.exception("Operation {} failed", operation_name)
            return AdapterResult(
                status=AdapterResultStatus.ERROR,
                error=f"Error in {operation_name}: {e}",
                execution_time=execution_time,
                refused=isinstance(e, InputRefused),
            )
        finally:
            # After the timing above, so execution_time stays the call itself.
            self.refresh_point_marks()
            _settle_after(operation_name)

    def _attempt(
        self, operation: Callable[..., T], default: T | None = None
    ) -> T | None:
        """Build internal attempt.

        Keep non-critical fallback handling in one place instead of scattering broad try/except
        blocks throughout operation code.

        Args:
            operation (Callable[..., T]): Called with no arguments (a lambda may
                bind loop values as defaults).
            default (T | None): Fallback value returned when the operation fails. Defaults to
                                None.

        Returns:
            T | None: The result produced by the operation.
        """
        try:
            return operation()
        except Exception:
            return default

    def _attempt_with_error(
        self, operation: Callable[[], T]
    ) -> tuple[T | None, Exception | None]:
        """Build internal attempt with error.

        Args:
            operation (Callable[[], T]): Callable object executed by the helper.

        Returns:
            tuple[T | None, Exception | None]: A tuple containing the resulting values.
        """
        try:
            return operation(), None
        except Exception as exc:
            return None, exc

    def _get_attr_or_call(self, obj: Any, attr_name: str) -> Any:
        """Read COM attribute exposed as a property or zero-arg method.

        Args:
            obj (Any): The obj value.
            attr_name (str): The attr name value.

        Returns:
            Any: The result produced by the operation.
        """
        attr = getattr(obj, attr_name, None)
        return attr() if callable(attr) else attr

    def _get_feature_id(self, feature: Any) -> str:
        """Extract a stable string feature ID from COM feature objects.

        Some SolidWorks COM bindings return an int-like value from GetID(), while others return
        a .NET object exposing ToString().

        Args:
            feature (Any): The feature value.

        Returns:
            str: The resulting text value.
        """
        feature_id_getter = getattr(feature, "GetID", None)
        feature_id_value = (
            feature_id_getter() if callable(feature_id_getter) else feature_id_getter
        )
        to_string = getattr(feature_id_value, "ToString", None)
        return str(to_string() if callable(to_string) else feature_id_value)

    def _reset_sketch_entity_registry(self) -> None:
        """Clear transient sketch entity handles tracked for dimensioning."""
        self._sketch_geometry.reset_registry()

    def _register_sketch_entity(self, prefix: str, entity: Any) -> str:
        """Store sketch entity COM handle and return a stable entity identifier."""
        return self._sketch_geometry.register_entity(prefix, entity)

    def _select_sketch_entity(self, entity: Any, append: bool) -> bool:
        """Select a sketch entity using compatible COM select methods."""
        return self._sketch_geometry.select_entity(entity, append)

    def _set_display_dimension_value(self, display_dim: Any, value_mm: float) -> None:
        """Set created display dimension to the requested value in meters."""
        self._sketch_geometry.set_display_dimension_value(display_dim, value_mm)

    def _set_view_orientation(
        self, target_doc: Any, orientation: str, view_const: int
    ) -> None:
        """Set SolidWorks view orientation with graceful fallback.

        ShowNamedView2 can fail for assemblies with lightweight components,
        but screenshot can still succeed with current view. Logs warning on failure.

        Args:
            target_doc: SolidWorks model document
            orientation: Orientation name (for logging)
            view_const: SolidWorks view constant (1-9)

        Returns:
            None (operation always succeeds or fails silently)
        """
        try:
            target_doc.ShowNamedView2("", view_const)
        except Exception as exc:
            logger.warning(
                "[pywin32.export_image] ShowNamedView2({}) failed ({}), "
                "continuing with current view",
                orientation,
                exc,
            )

    def _zoom_to_fit(self, target_doc: Any) -> None:
        """Redraw, zoom the model to fit its viewport, and redraw again.

        The member is ``ViewZoomtofit2`` (lower-case "tofit"). The old
        ``ViewZoomToFit2`` spelling is not in the type library's method map,
        so late binding resolved it as a property read and then raised on the
        call, and the ``IModelView.ZoomToFit`` fallback does not exist at
        all. Exports of a reopened part used to come out a few pixels tall;
        redrawing before the zoom fits it to the current view, and with this
        sequence a closed-and-reopened part exported framed as before
        (checked live on SW 2026). ``ViewZoomtofit`` is tried when the ``2``
        variant fails.

        Args:
            target_doc: SolidWorks model document

        Returns:
            None (operation always succeeds or fails silently)
        """
        self._attempt(
            lambda: sw_type_info.flag_members(
                target_doc, "GraphicsRedraw2", "ViewZoomtofit2", "ViewZoomtofit"
            )
        )
        self._attempt(lambda: target_doc.GraphicsRedraw2())
        try:
            target_doc.ViewZoomtofit2()
        except Exception:
            try:
                target_doc.ViewZoomtofit()
            except Exception as exc:
                logger.warning(
                    "[pywin32.export_image] ViewZoomtofit failed ({}), "
                    "screenshot may be zoomed out",
                    exc,
                )
        self._attempt(lambda: target_doc.GraphicsRedraw2())

    def _save_screenshot_sized(
        self, target_doc: Any, resolved_path: str, width: int, height: int
    ) -> bool:
        """Write a ``width`` x ``height`` image of the view via ``IModelDoc2.SaveBMP``.

        ``SaveBMP`` is the only call that takes a pixel size (an earlier
        ``SaveBitmapWithVariableSize`` is not a SolidWorks API, so every export
        fell through to ``SaveAs3`` at the window's size). It keeps the
        window's framing, so it renders at the window's aspect (see
        :meth:`_window_aspect`) inside the requested size, and the picture is
        padded out to that size; rendering straight at a narrower aspect
        cropped the zoomed-to-fit model. It writes BMP only, so the output is
        converted from a temporary BMP next to it.

        Args:
            target_doc: SolidWorks model document
            resolved_path: Full path where to save image
            width: Image width in pixels
            height: Image height in pixels

        Returns:
            True when the image was written at the requested size; False to
            fall back (unsupported extension, ``SaveBMP`` failed, or JPEG
            without Pillow).
        """
        stem, suffix = os.path.splitext(resolved_path)
        if suffix.lower() not in (".bmp", ".png", ".jpg", ".jpeg"):
            return False
        aspect = self._window_aspect(target_doc)
        render_w, render_h = (
            bitmap.fit_aspect(width, height, aspect) if aspect else (width, height)
        )
        bmp_path = stem + ".sizing.bmp"
        self._attempt(lambda: sw_type_info.flag_members(target_doc, "SaveBMP"))
        written = self._attempt(
            lambda: target_doc.SaveBMP(bmp_path, render_w, render_h), default=False
        )
        if not written or not os.path.exists(bmp_path):
            logger.debug("[pywin32.export_image] SaveBMP wrote nothing")
            return False
        try:
            bitmap.convert_bmp(bmp_path, resolved_path, size=(width, height))
        except (ImportError, ValueError) as exc:
            logger.debug("[pywin32.export_image] BMP conversion failed: {}", exc)
            return False
        finally:
            os.remove(bmp_path)
        return True

    def _window_aspect(self, target_doc: Any) -> float | None:
        """Width / height of the document's graphics window, or ``None``.

        Read from ``IModelView.FrameWidth`` / ``FrameHeight`` on
        ``ActiveView``; ``None`` when either is unreadable or not positive.
        """
        view = self._attempt(lambda: target_doc.ActiveView)
        width, height = (
            self._attempt(lambda name=name: int(getattr(view, name)))
            for name in ("FrameWidth", "FrameHeight")
        )
        if not width or not height or width < 0 or height < 0:
            return None
        return width / height

    def _save_screenshot_with_saveas3(
        self, target_doc: Any, resolved_path: str
    ) -> None:
        """Final fallback: SaveAs3 with image extension for screenshot.

        SolidWorks determines export format from file extension (.png, .jpg, .bmp, etc.).
        This path works on all SolidWorks versions without needing COM vtable access.

        Args:
            target_doc: SolidWorks model document
            resolved_path: Full path where to save image

        Raises:
            RuntimeError: If SaveAs3 fails or file is not created.
        """
        try:
            # A copy: the open document keeps its own path.
            target_doc.SaveAs3(resolved_path, SAVE_AS_CURRENT_VERSION, SAVE_AS_COPY)
            if os.path.exists(resolved_path):
                return
        except Exception as exc:
            logger.debug(
                "[pywin32.export_image] SaveAs3 failed: {}",
                exc,
            )

        raise RuntimeError(f"All screenshot methods failed for {resolved_path}")

    def _document_identity(self, document: Any) -> tuple[str | None, str | None]:
        """Return normalized path and title for a SolidWorks document.

        Args:
            document: SolidWorks document COM object.

        Returns:
            Tuple of normalized absolute path and title, either may be ``None``.
        """
        return self._document_routing.document_identity(document)

    def _resolve_export_target_doc(self) -> Any:
        """Choose the document that export operations should target.

        Prefer the adapter's tracked model. Use ``ActiveDoc`` only when it is the same
        document, which preserves the typed COM surface without exporting a different
        SolidWorks window that happens to be active.
        """
        return self._document_routing.resolve_export_target_doc()

    async def export_image(self, payload: dict) -> AdapterResult[dict]:
        """Export a screenshot of the current model to a PNG/JPG file.

        Payload keys (matching ExportImageInput): file_path (str): Output path including
        extension. format_type (str): "png" or "jpg". Default "png". width (int): Pixel width.
        Default 1280. height (int): Pixel height. Default 720. view_orientation (str): "front" |
        "top" | "right" | "isometric" | "current".

        Args:
            payload (dict): The payload value.

        Returns:
            AdapterResult[dict]: The result produced by the operation.

        Raises:
            RuntimeError: If the operation cannot be completed.
        """
        if not self.currentModel:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active model"
            )
        if not self.swApp:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="SolidWorks not connected"
            )

        orientation = str(payload.get("view_orientation", "current")).lower()
        file_path = payload.get("file_path", "")
        width = int(payload.get("width", 1280))
        height = int(payload.get("height", 720))

        def _screenshot_operation() -> dict:
            """Build internal screenshot operation.

            Returns:
                dict: A dictionary containing the resulting values.

            Raises:
                RuntimeError: If the operation cannot be completed.
            """

            import os as _os

            resolved = _os.path.abspath(file_path)
            _os.makedirs(_os.path.dirname(resolved), exist_ok=True)

            target_doc = self._resolve_export_target_doc()

            # Activate target_doc's own MDI window before capturing. Without
            # this, SaveBitmapWithVariableSize renders whatever document
            # window is currently frontmost in the SW frame -- which can be
            # a completely different open document if the user has clicked
            # around in SolidWorks since -- even though it's called on the
            # correct target_doc COM object. See com-api-pitfalls.md #21.
            _, target_title = self._document_identity(target_doc)
            if target_title:
                self._attempt(
                    lambda: self.swApp.ActivateDoc3(  # type: ignore[union-attr]
                        target_title, False, 0, _byref_int()
                    )
                )

            # Ensure SolidWorks window is focused so the viewport is rendered.
            # Required for both view changes and bitmap capture.
            self._attempt(lambda: self.swApp.Frame.SetFocus())  # type: ignore[union-attr]

            # Set view orientation if requested
            if orientation in STANDARD_VIEWS:
                view_const = STANDARD_VIEWS[orientation]
                self._set_view_orientation(target_doc, orientation, view_const)

            # Zoom to fit so the model fills the viewport before capture
            if not payload.get("keep_zoom"):
                self._zoom_to_fit(target_doc)

            # Remove any pre-existing file so SolidWorks never shows the
            # "already exists — replace?" confirmation dialog.
            if _os.path.exists(resolved):
                _os.remove(resolved)

            # SaveBMP at the requested size; SaveAs3 (window size) otherwise.
            saved = self._save_screenshot_sized(target_doc, resolved, width, height)
            if not saved:
                self._save_screenshot_with_saveas3(target_doc, resolved)
                saved = _os.path.exists(resolved)

            if not saved:
                raise RuntimeError(
                    f"All screenshot methods produced no output for {resolved}"
                )

            # Report the size actually written, not the one asked for: the
            # SaveAs3 fallback ignores width/height.
            size = bitmap.image_size(resolved)
            return {
                "file_path": resolved,
                "format": _os.path.splitext(resolved)[1].lstrip(".").upper() or "PNG",
                "dimensions": f"{size[0]}x{size[1]}" if size else "unknown",
                "requested_dimensions": f"{width}x{height}",
                "view": orientation,
            }

        return self._handle_com_operation("export_image", _screenshot_operation)

    def _prepare_stl_export_data(self) -> Any | None:
        """Prepare ISTLExportData for STL export with merged bodies option.

        Attempts to get and configure STL export settings from swApp.
        Returns None if swApp is unavailable or if COM operation fails.

        Returns:
            ISTLExportData object or None if unavailable/failed.
        """
        if self.swApp is None:
            return None

        try:
            # swExportDataFileType_e.swExportSTL = 2
            stl_data = self.swApp.GetExportFileData(2)
            if stl_data is None:
                return None

            # Configure for merged single-file export (best for assemblies)
            self._attempt(lambda: setattr(stl_data, "Merge", True))
            # swExportBodiesAs = 0 → swExportAsOneFile
            self._attempt(lambda: setattr(stl_data, "ExportBodiesAs", 0))

            return stl_data
        except Exception:
            return None

    def _save_stl_with_extension(
        self, ext: Any, stl_data: Any | None, resolved_path: str
    ) -> bool:
        """Export STL with ``IModelDocExtension.SaveAs2`` and the STL options.

        ``SaveAs2`` takes eight arguments: ``Name``, ``Version``, ``Options``,
        ``ExportData``, ``ReferencePrefixOrSuffixText`` (String),
        ``AddTextAsPrefix`` (Boolean), ``Errors`` and ``Warnings`` (both
        by-reference Longs). Leaving ``Warnings`` out fails with
        "Parameter not optional".
        ``ExportData`` is the ``ISTLExportData`` that merges the bodies, or a
        ``VT_DISPATCH`` null when SolidWorks gave none (runbook #11: a bare
        ``None`` marshals as ``VT_NULL`` and is rejected).

        Args:
            ext: The document's ``IModelDocExtension``.
            stl_data: The ``ISTLExportData``, or None.
            resolved_path: Full path of the STL file to write.

        Returns:
            bool: True when the file exists afterwards.
        """
        export_data = stl_data if stl_data is not None else _null_callout()
        errors = _byref_long(0)
        warnings = _byref_long(0)
        try:
            # A copy: the open document keeps its own path.
            ext.SaveAs2(
                resolved_path,
                SAVE_AS_CURRENT_VERSION,
                SAVE_AS_COPY,
                export_data,
                "",
                False,
                errors,
                warnings,
            )
        except Exception as exc:
            logger.warning(
                "[pywin32.export_file] Extension.SaveAs2 failed: {}", str(exc)
            )
            return False
        return os.path.exists(resolved_path)

    def _save_stl_with_fallback(self, target_doc: Any, resolved_path: str) -> None:
        """Fallback STL export using SaveAs3 if SaveAs2 didn't create file.

        Args:
            target_doc: SolidWorks model document
            resolved_path: Full path to save file to

        Raises:
            Exception: If both SaveAs2 and SaveAs3 fail to produce file.
        """
        logger.warning(
            "[pywin32.export_file] SaveAs2 did not produce {}, falling back to SaveAs3",
            resolved_path,
        )
        try:
            target_doc.SaveAs3(
                resolved_path,
                SAVE_AS_CURRENT_VERSION,
                SAVE_AS_COPY,  # the open document keeps its own path
            )
        except Exception as exc:
            logger.warning(
                "[pywin32.export_file] SaveAs3 also failed: {}",
                str(exc),
            )

        if not os.path.exists(resolved_path):
            raise Exception(
                f"STL export failed for {resolved_path} "
                "(tried Extension.SaveAs2 and SaveAs3)"
            )

    async def export_file(self, file_path: str, format_type: str) -> AdapterResult[Any]:
        """Export the current model to a file.

        Args:
            file_path (str): Path to the target file.
            format_type (str): The format type value.

        Returns:
            AdapterResult[Any]: No data, except an STL written by the SaveAs3
            fallback, whose data is ``{"warning": ...}``.

        Raises:
            Exception: If the operation cannot be completed.
            RuntimeError: No active SolidWorks document for export.
        """
        if not self.currentModel:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active model"
            )

        def _export_operation() -> dict[str, str] | None:
            """Build internal export operation.

            Returns:
                dict[str, str] | None: The fallback warning for an STL, else None.

            Raises:
                Exception: If the operation cannot be completed.
                RuntimeError: No active SolidWorks document for export.
            """
            format_map = {
                "step": 0,  # swSaveAsSTEP
                "iges": 1,  # swSaveAsIGS
                "stl": 2,  # swSaveAsSTL
                "pdf": 3,  # swSaveAsPDF
                "dwg": 4,  # swSaveAsDWG
                "jpg": 5,  # swSaveAsJPEG
                "glb": 41,  # swSaveAsGLTF (binary GLTF, SW 2023+)
                "gltf": 41,  # same enum value, text GLTF
            }

            format_lower = format_type.lower()
            if format_lower not in format_map:
                raise Exception(f"Unsupported export format: {format_type}")

            resolved_path = os.path.abspath(file_path)
            os.makedirs(os.path.dirname(resolved_path), exist_ok=True)

            if os.path.exists(resolved_path):
                self._attempt(lambda: os.remove(resolved_path))

            # Prefer swApp.ActiveDoc — more reliably typed than the late-bound
            # IDispatch reference stored in self.currentModel after OpenDoc6.
            # Use getattr so tests can pass a SimpleNamespace without ActiveDoc.
            target_doc = (
                getattr(self.swApp, "ActiveDoc", None) if self.swApp else None
            ) or self.currentModel

            # ----------------------------------------------------------------
            # STL export: use Extension.SaveAs2 + ISTLExportData
            # for both parts AND assemblies.  SaveAs3 with format=2 works for
            # parts but is unreliable for assemblies (only exports first body).
            # ----------------------------------------------------------------
            if format_lower == "stl":
                # For assemblies, resolve lightweight components first so all
                # geometry is available for the mesh export.
                self._attempt(lambda: target_doc.ResolveAllLightweightComponents(True))  # type: ignore[union-attr]

                ext = getattr(target_doc, "Extension", None)
                if ext is None:
                    raise RuntimeError("No Extension object available for STL export")

                stl_data = self._prepare_stl_export_data()
                if self._save_stl_with_extension(ext, stl_data, resolved_path):
                    return None
                # SaveAs2 wrote nothing: SaveAs3 writes the file without the
                # STL options, so the reply says they weren't applied.
                self._save_stl_with_fallback(target_doc, resolved_path)
                return {"warning": STL_OPTIONS_NOT_APPLIED}

            # ----------------------------------------------------------------
            # All other formats — classic SaveAs3 path.
            # SaveAs3 signature: SaveAs3(FileName, Version, Options)
            # Version = 0 means "current version" (swSaveAsCurrentVersion).
            # SolidWorks infers the export format from the file extension, so
            # we must NOT pass the format-enum value as the Version argument.
            # ----------------------------------------------------------------
            _ = format_map[format_lower]  # validate format is known; value unused
            logger.debug(
                "[pywin32.export_file] SaveAs3 {} (current version, as a copy)",
                resolved_path,
            )
            # An export writes a copy (swSaveAsOptions_Copy): the open document
            # keeps its own path; the format comes from the file's extension.
            success = target_doc.SaveAs3(  # type: ignore[union-attr]
                resolved_path,
                SAVE_AS_CURRENT_VERSION,
                SAVE_AS_COPY,
            )

            if not success and not os.path.exists(resolved_path):
                raise Exception(
                    f"SaveAs3 returned False and no file produced: {resolved_path}"
                )

            return None

        return self._handle_com_operation("export_file", _export_operation)

    def _get_document_type(self) -> str:
        """Helper method to get document type.

        Returns:
            str: The resulting text value.
        """
        if not self.currentModel:
            return "Unknown"

        doc_type = self._get_attr_or_call(self.currentModel, "GetType")
        type_map = {1: "Part", 2: "Assembly", 3: "Drawing"}
        return type_map.get(doc_type, "Unknown")

    def _invoke_run_macro2(
        self,
        macro_path: str,
        module_name: str,
        proc_name: str,
        dialog_timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Call swApp.RunMacro2 and parse the result into a result dict.

        A :class:`DialogWatch` runs beside the call: a dialog the macro leaves
        waiting longer than ``dialog_timeout`` is answered (Cancel, or its
        only button), so the call returns, and the run is then an error.

        Args:
            macro_path: Absolute path to the VBA macro file.
            module_name: VB module name (parsed from the file or stem fallback).
            proc_name: Entry-point procedure name, typically "main".
            dialog_timeout: Seconds a dialog may wait before it is answered.

        Returns:
            dict[str, Any]: {"macro_path", "module_name", "errors"} on success.

        Raises:
            SolidWorksMCPError: If RunMacro2 reports failure, or the macro
                waited on a dialog.
        """
        # nRetval (5th arg) is ByRef Long. Passing a plain 0 raises
        # DISP_E_TYPEMISMATCH ('Type mismatch.', arg index 5) under pywin32
        # late binding - it must be a VT_BYREF|VT_I4 VARIANT (issue #91).
        logger.debug(
            "RunMacro2: path={!r} module={!r} proc={!r}",
            macro_path,
            module_name,
            proc_name,
        )
        retval = _byref_long(0)
        pid = self._attempt(lambda: int(self.swApp.GetProcessID()))  # type: ignore[union-attr]
        watch = DialogWatch(pid, dialog_timeout) if pid else None
        with watch or contextlib.nullcontext():
            result = self.swApp.RunMacro2(  # type: ignore[union-attr]
                macro_path, module_name, proc_name, 0, retval
            )
        if watch is not None and watch.seen:
            raise SolidWorksMCPError(waited_message(watch.seen, dialog_timeout))
        if isinstance(result, (list, tuple)):
            success, errors = result[0], result[1]
        else:
            success, errors = bool(result), getattr(retval, "value", 0)
        logger.debug(
            "RunMacro2 returned success={} error={}",
            bool(success),
            _run_macro_error_name(errors),
        )
        if not success:
            hint = ""
            if _run_macro_error_name(errors).endswith("(Invalidindex)"):
                hint = (
                    " - RunMacro2 could not resolve the module/procedure; "
                    f"check that module {module_name!r} and procedure "
                    f"{proc_name!r} exist in the .swp"
                )
            raise SolidWorksMCPError(
                f"RunMacro2 failed for {macro_path}, module={module_name!r}, "
                f"proc={proc_name!r}, errors={_run_macro_error_name(errors)}{hint}"
            )
        return {
            "macro_path": macro_path,
            "module_name": module_name,
            "proc_name": proc_name,
            "errors": errors,
        }

    async def execute_macro(
        self, params: dict[str, Any]
    ) -> AdapterResult[dict[str, Any]]:
        """Provide execute macro support for the py win32 adapter.

        Args:
            params (dict[str, Any]): The params value.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.

        Raises:
            SolidWorksMCPError: If the operation cannot be completed.
        """
        macro_path = params.get("macro_path") or params.get("macro_file") or ""
        if not macro_path:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No macro_path provided"
            )
        if not os.path.isfile(macro_path):
            return AdapterResult(
                status=AdapterResultStatus.ERROR,
                error=f"Macro file not found: {macro_path}",
            )

        def _run() -> dict[str, Any]:
            """Resolve module/proc names and delegate to _invoke_run_macro2.

            Returns:
                dict[str, Any]: A dictionary containing the resulting values.

            Raises:
                SolidWorksMCPError: If the operation cannot be completed.
            """
            module_name = _parse_vb_module_name(macro_path)
            proc_name = params.get("proc_name", "main")
            return self._invoke_run_macro2(
                macro_path,
                module_name,
                proc_name,
                float(params.get("dialog_timeout") or 30.0),
            )

        return self._handle_com_operation("execute_macro", _run)
