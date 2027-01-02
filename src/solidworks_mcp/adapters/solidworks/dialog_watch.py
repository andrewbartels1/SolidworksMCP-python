"""Answer a dialog a running macro left waiting for the user (issue #97).

``RunMacro2`` doesn't return while a macro waits on a dialog (a ``MsgBox``, a
user form, a SolidWorks prompt), and COM calls can't move off the connect
thread to time it out. :class:`DialogWatch` runs beside the call on its own
thread and uses only Win32 window calls, never COM. When a dialog the
SolidWorks process opened stays up longer than the timeout, it reads the
dialog and answers it with the non-committal choice:

- **Cancel**, when the dialog has that button;
- else its **only button**, when it has just one (an OK acknowledgement);
- else, with **no buttons** (a VBA user form), it closes the window.

A dialog with several buttons and no Cancel (Yes/No) is left for the user
and logged: pressing Yes or No could change the model.

The same watch can cover every tool call (#339). One outer watch runs per
call. A nested ``DialogWatch`` (``execute_macro``, Simulation) shares that
watch and does not answer the same dialog twice. ``execute_macro`` keeps
its own watch when no outer watch is running.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any, Protocol

from loguru import logger

#: Window classes of a message box or common dialog, and of a VBA user form.
DIALOG_CLASSES = frozenset({"#32770", "ThunderDFrame"})
_WM_CLOSE = 0x0010
_WM_COMMAND = 0x0111
#: The outer watch for the tool call now running, if any.
_ACTIVE: DialogWatch | None = None
_ACTIVE_LOCK = threading.Lock()


@dataclass(frozen=True)
class DialogSeen:
    """A dialog the watch found waiting, and what it did.

    Attributes:
        title: The dialog's title.
        text: Its message, the static texts joined.
        buttons: Its button labels, without ``&``.
        answer: ``"Cancel"``, the single button's label, ``"closed"``, or
            None when it was left for the user.
    """

    title: str
    text: str
    buttons: tuple[str, ...]
    answer: str | None

    def describe(self) -> str:
        """One line: the dialog, its text, and how it was answered."""
        said = f": {self.text!r}" if self.text else ""
        if self.answer is None:
            how = "left open: it has no Cancel and more than one button"
        elif self.answer == "closed":
            how = "closed"
        else:
            how = f"answered {self.answer!r}"
        return f"{self.title!r}{said} ({how})"


class Windows(Protocol):
    """The Win32 window calls the watch makes."""

    def dialogs(self, pid: int) -> list[int]:
        """Visible top-level dialog windows of process ``pid``."""

    def title(self, hwnd: int) -> str:
        """A window's title."""

    def children(self, hwnd: int) -> list[tuple[int, str, str]]:
        """A window's children as ``(hwnd, class name, text)``."""

    def control_id(self, hwnd: int) -> int:
        """A child control's ID."""

    def post(self, hwnd: int, message: int, wparam: int, lparam: int) -> None:
        """Post a message to a window without waiting for it."""


class Win32Windows:
    """:class:`Windows` over ``win32gui`` and ``win32process``.

    Args:
        gui: The ``win32gui`` module; imported when None.
        process: The ``win32process`` module; imported when None.
    """

    def __init__(self, gui: Any = None, process: Any = None) -> None:
        """Keep the two modules."""
        if gui is None or process is None:
            import win32gui
            import win32process

            gui, process = gui or win32gui, process or win32process
        self._gui = gui
        self._process = process

    def dialogs(self, pid: int) -> list[int]:
        """Visible top-level dialog windows of process ``pid``."""
        found: list[int] = []

        def _visit(hwnd: int, _extra: Any) -> bool:
            if (
                self._gui.IsWindowVisible(hwnd)
                and self._gui.GetClassName(hwnd) in DIALOG_CLASSES
                and self._process.GetWindowThreadProcessId(hwnd)[1] == pid
            ):
                found.append(hwnd)
            return True

        self._gui.EnumWindows(_visit, None)
        return found

    def title(self, hwnd: int) -> str:
        """A window's title."""
        return str(self._gui.GetWindowText(hwnd))

    def children(self, hwnd: int) -> list[tuple[int, str, str]]:
        """A window's children as ``(hwnd, class name, text)``."""
        kids: list[tuple[int, str, str]] = []

        def _visit(child: int, _extra: Any) -> bool:
            kids.append(
                (child, self._gui.GetClassName(child), self._gui.GetWindowText(child))
            )
            return True

        self._gui.EnumChildWindows(hwnd, _visit, None)
        return kids

    def control_id(self, hwnd: int) -> int:
        """A child control's ID."""
        return int(self._gui.GetDlgCtrlID(hwnd))

    def post(self, hwnd: int, message: int, wparam: int, lparam: int) -> None:
        """Post a message to a window without waiting for it."""
        self._gui.PostMessage(hwnd, message, wparam, lparam)


@dataclass
class DialogWatch:
    """Watch process ``pid`` for a dialog left waiting, while a call runs.

    Use it as a context manager around the blocking call. Dialogs already
    open when it starts are ignored.

    Attributes:
        pid: The SolidWorks process ID.
        timeout: Seconds a dialog may stay open before it is answered.
        windows: The window calls; the real Win32 ones by default.
        poll: Seconds between looks.
        clock: The time source, in seconds.
        seen: Every dialog answered or left, in the order found.
        include_existing: Also watch dialogs that were already open.
        allow_rebuild: Answer the rebuild-before-save prompt with Yes.
        close_whats_wrong: Close a What's Wrong dialog; closing changes nothing.
        close_left: After the timeout, close a dialog left for the user so
            the COM call can return.
    """

    pid: int
    timeout: float
    windows: Windows = field(default_factory=Win32Windows)
    poll: float = 0.5
    clock: Callable[[], float] = time.monotonic
    seen: list[DialogSeen] = field(default_factory=list)
    include_existing: bool = False
    allow_rebuild: bool = False
    close_whats_wrong: bool = False
    close_left: bool = False

    def __post_init__(self) -> None:
        """Set up the thread state."""
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._before: set[int] = set()
        self._first: dict[int, float] = {}
        self._handled: set[int] = set()

    def __enter__(self) -> DialogWatch:
        """Note the dialogs already open and start watching.

        A nested watch shares the outer one and does not start a second thread.
        """
        global _ACTIVE
        with _ACTIVE_LOCK:
            if _ACTIVE is not None:
                self._nested = True
                self._outer = _ACTIVE
                self._seen_from = len(_ACTIVE.seen)
                return self
            self._nested = False
            _ACTIVE = self
        self._before = (
            set() if self.include_existing else set(self.windows.dialogs(self.pid))
        )
        self._thread = threading.Thread(
            target=self._run, name="macro-dialog-watch", daemon=True
        )
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Stop watching."""
        if getattr(self, "_nested", False):
            outer = getattr(self, "_outer", None)
            if outer is not None:
                self.seen = list(outer.seen[getattr(self, "_seen_from", 0) :])
            return
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        global _ACTIVE
        with _ACTIVE_LOCK:
            if _ACTIVE is self:
                _ACTIVE = None

    def _run(self) -> None:
        """Look every ``poll`` seconds until stopped; a failure ends the watch."""
        try:
            while not self._stop.wait(self.poll):
                self.check()
        except Exception as exc:  # noqa: BLE001 - a watch never fails the macro
            logger.warning("[macro] the dialog watch stopped: {}", exc)

    def check(self, force: bool = False) -> None:
        """Answer any new dialog that has been open longer than the timeout."""
        if getattr(self, "_nested", False):
            outer = getattr(self, "_outer", None)
            if outer is None:
                return
            outer.check(force=force)
            self.seen = list(outer.seen[getattr(self, "_seen_from", 0) :])
            return
        now = self.clock()
        for hwnd in self.windows.dialogs(self.pid):
            if hwnd in self._before or hwnd in self._handled:
                continue
            opened = self._first.setdefault(hwnd, now)
            if force or now - opened >= self.timeout:
                self._handled.add(hwnd)
                self._answer(hwnd)

    def _answer(self, hwnd: int) -> None:
        """Read one dialog and answer it with the non-committal choice."""
        kids = self.windows.children(hwnd)
        text = " ".join(
            t.strip() for _h, cls, t in kids if cls == "Static" and t.strip()
        )
        buttons = [
            (h, t.replace("&", "").strip()) for h, cls, t in kids if cls == "Button"
        ]
        labels = tuple(label for _h, label in buttons)
        cancel = [h for h, label in buttons if label.lower() == "cancel"]
        title = self.windows.title(hwnd)
        answer: str | None
        if self.close_whats_wrong and _is_whats_wrong(title, text):
            answer = "closed"
            self.windows.post(hwnd, _WM_CLOSE, 0, 0)
        elif self.allow_rebuild and _is_rebuild_prompt(title, text):
            yes = [h for h, label in buttons if label.lower() in {"yes", "ok"}]
            if yes:
                answer = "Yes"
                self.windows.post(
                    hwnd, _WM_COMMAND, self.windows.control_id(yes[0]), yes[0]
                )
            else:
                answer = None
        elif cancel or len(buttons) == 1:
            button = cancel[0] if cancel else buttons[0][0]
            answer = "Cancel" if cancel else buttons[0][1]
            # The button's own click: WM_COMMAND with its ID (BN_CLICKED is 0).
            self.windows.post(
                hwnd, _WM_COMMAND, self.windows.control_id(button), button
            )
        elif not buttons:
            answer = "closed"
            self.windows.post(hwnd, _WM_CLOSE, 0, 0)
        else:
            answer = None
        seen = DialogSeen(title, text, labels, answer)
        self.seen.append(seen)
        outer = getattr(self, "_outer", None)
        if outer is not None and outer.seen is not self.seen:
            outer.seen.append(seen)
        if answer is None:
            logger.warning("[macro] a dialog needs the user: {}", seen.describe())
        else:
            logger.warning("[macro] a dialog was waiting: {}", seen.describe())


def _is_whats_wrong(title: str, text: str) -> bool:
    """Whether this is SolidWorks' What's Wrong dialog."""
    blob = f"{title} {text}".casefold().replace("'", "")
    return "whats wrong" in blob


def _is_rebuild_prompt(title: str, text: str) -> bool:
    """Whether this asks to rebuild the document before saving."""
    blob = f"{title} {text}".casefold()
    return "rebuild" in blob and ("saving" in blob or "save" in blob)


def dialog_record(seen: DialogSeen) -> dict[str, Any]:
    """One dialog as a tool result lists it."""
    return {
        "title": seen.title,
        "text": seen.text,
        "buttons": list(seen.buttons),
        "answer": seen.answer,
    }


def left_for_user(seen: list[DialogSeen]) -> DialogSeen | None:
    """The first dialog that was left open or closed without a choice."""
    for item in seen:
        if item.answer is None:
            return item
    return None


def solidworks_pid(adapter: Any) -> int | None:
    """The SolidWorks process id, or None when this adapter has none."""
    given = getattr(adapter, "dialog_pid", None)
    if isinstance(given, int):
        return given
    app = getattr(adapter, "swApp", None)
    if app is None:
        return None
    try:
        return int(app.GetProcessID())
    except Exception:
        return None


@contextmanager
def watch_call(adapter: Any, tool_name: str) -> Iterator[DialogWatch | None]:
    """Watch SolidWorks dialogs for one tool call.

    ``execute_macro`` keeps its own watch when nothing else is watching.
    On a machine with no Win32 windows the watch is skipped.
    """
    if tool_name == "execute_macro" and _ACTIVE is None:
        yield None
        return
    pid = solidworks_pid(adapter)
    windows = getattr(adapter, "dialog_windows", None)
    if pid is None or (windows is None and os.name != "nt"):
        yield None
        return
    timeout = float(os.getenv("SOLIDWORKS_MCP_DIALOG_TIMEOUT", "2"))
    allow = os.getenv("SOLIDWORKS_MCP_ALLOW_REBUILD_ON_SAVE", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    watch = DialogWatch(
        pid,
        timeout,
        windows=windows or Win32Windows(),
        include_existing=True,
        allow_rebuild=allow,
        close_whats_wrong=True,
        close_left=False,
        poll=0.05,
    )
    with watch:
        # Dialogs already open block the next COM call; answer them now.
        watch.check(force=True)
        yield watch


def waited_message(seen: list[DialogSeen], timeout: float) -> str:
    """The error for a macro that waited on dialogs.

    Args:
        seen: The dialogs the watch found.
        timeout: The timeout that was used, in seconds.

    Returns:
        str: What happened, and that macros here must not wait for the user.
    """
    dialogs = "; ".join(d.describe() for d in seen)
    return (
        f"The macro waited for the user: after {timeout:g} s a dialog was still "
        f"open, {dialogs}. It may have done part of its work before that. "
        "Macros run by execute_macro must not wait for the user: remove the "
        "MsgBox, form or prompt, or raise dialog_timeout."
    )
