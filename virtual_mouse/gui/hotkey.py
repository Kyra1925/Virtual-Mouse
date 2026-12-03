"""Global keyboard hotkey parsing, validation, persistence, and listener."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

from PySide6.QtCore import QObject, QSettings, Qt, Signal

DEFAULT_HOTKEY = "Ctrl+Alt+M"

_MODIFIER_ORDER = ("Ctrl", "Alt", "Shift", "Win")
_RESERVED_COMBOS = {
    "Ctrl+Alt+Delete",
    "Ctrl+Alt+Del",
    "Alt+Tab",
    "Alt+F4",
    "Win+L",
}

_QT_KEY_NAMES: dict[int, str] = {
    Qt.Key.Key_Space: "Space",
    Qt.Key.Key_Return: "Enter",
    Qt.Key.Key_Enter: "Enter",
    Qt.Key.Key_Tab: "Tab",
    Qt.Key.Key_Backspace: "Backspace",
    Qt.Key.Key_Escape: "Esc",
    Qt.Key.Key_Delete: "Delete",
    Qt.Key.Key_Insert: "Insert",
    Qt.Key.Key_Home: "Home",
    Qt.Key.Key_End: "End",
    Qt.Key.Key_PageUp: "PageUp",
    Qt.Key.Key_PageDown: "PageDown",
    Qt.Key.Key_Up: "Up",
    Qt.Key.Key_Down: "Down",
    Qt.Key.Key_Left: "Left",
    Qt.Key.Key_Right: "Right",
}
for _fn in range(1, 13):
    _QT_KEY_NAMES[int(getattr(Qt.Key, f"Key_F{_fn}"))] = f"F{_fn}"

_QT_MODIFIER_KEYS = {
    int(Qt.Key.Key_Control),
    int(Qt.Key.Key_Alt),
    int(Qt.Key.Key_AltGr),
    int(Qt.Key.Key_Shift),
    int(Qt.Key.Key_Meta),
    int(Qt.Key.Key_Super_L),
    int(Qt.Key.Key_Super_R),
}


def load_saved_hotkey() -> str:
    """Load persisted global hotkey combination from QSettings."""
    settings = QSettings("VirtualMouse", "VirtualMouse")
    raw = str(settings.value("ui/hotkey", DEFAULT_HOTKEY)).strip()
    try:
        mods, main_key = parse_hotkey(raw)
        return canonicalize_hotkey(mods, main_key)
    except ValueError:
        return DEFAULT_HOTKEY


def save_hotkey(combo: str) -> None:
    """Persist global hotkey combination to QSettings."""
    settings = QSettings("VirtualMouse", "VirtualMouse")
    settings.setValue("ui/hotkey", combo)


def format_hotkey_display(combo: str) -> str:
    """Format 'Ctrl+Alt+M' as 'Ctrl + Alt + M' for clean UI display."""
    parts = [p.strip() for p in combo.split("+") if p.strip()]
    return " + ".join(parts)


def canonicalize_hotkey(modifiers: frozenset[str] | set[str], main_key: str) -> str:
    """Return canonical string such as 'Ctrl+Alt+M'."""
    ordered = [m for m in _MODIFIER_ORDER if m in modifiers]
    return "+".join([*ordered, main_key])


def parse_hotkey(combo: str) -> tuple[frozenset[str], str]:
    """Validate and parse a hotkey string into (modifiers, main_key).

    Raises ValueError with a human-readable message if invalid or reserved.
    """
    if not combo or not combo.strip():
        raise ValueError("Hotkey cannot be empty.")

    tokens = [t.strip() for t in combo.split("+") if t.strip()]
    if not tokens:
        raise ValueError("Hotkey cannot be empty.")

    mod_aliases = {
        "ctrl": "Ctrl",
        "control": "Ctrl",
        "alt": "Alt",
        "shift": "Shift",
        "win": "Win",
        "meta": "Win",
        "cmd": "Win",
        "super": "Win",
    }

    mods: set[str] = set()
    keys: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in mod_aliases:
            mods.add(mod_aliases[low])
        else:
            norm_key = tok.upper() if len(tok) == 1 else tok.capitalize()
            if low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 12:
                norm_key = f"F{int(low[1:])}"
            keys.append(norm_key)

    if len(keys) == 0:
        raise ValueError("Include a non-modifier key (e.g. M, K, or F8).")
    if len(keys) > 1:
        raise ValueError("Use only one primary key with modifiers.")

    main_key = keys[0]
    is_function_key = main_key.startswith("F") and main_key[1:].isdigit()
    if not mods and not is_function_key:
        raise ValueError("Include at least one modifier (Ctrl, Alt, Shift) to avoid typing conflicts.")

    canonical = canonicalize_hotkey(mods, main_key)
    if canonical in _RESERVED_COMBOS:
        raise ValueError(f"{format_hotkey_display(canonical)} is reserved by the operating system.")

    return frozenset(mods), main_key


def combo_from_qt_key_event(key: int, modifiers: Qt.KeyboardModifiers) -> tuple[str | None, str | None]:
    """Convert a Qt key press event into (canonical_combo, error_message).

    Returns (None, None) when only modifier keys are currently pressed.
    """
    if key in _QT_MODIFIER_KEYS or key == Qt.Key.Key_unknown:
        return None, None

    mods: set[str] = set()
    if modifiers & Qt.KeyboardModifier.ControlModifier:
        mods.add("Ctrl")
    if modifiers & Qt.KeyboardModifier.AltModifier:
        mods.add("Alt")
    if modifiers & Qt.KeyboardModifier.ShiftModifier:
        mods.add("Shift")
    if modifiers & Qt.KeyboardModifier.MetaModifier:
        mods.add("Win")

    if key in _QT_KEY_NAMES:
        main_key = _QT_KEY_NAMES[key]
    elif Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        main_key = chr(key)
    elif Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        main_key = chr(key)
    else:
        return None, "Unsupported key. Try a letter, number, or function key (F1–F12)."

    candidate = canonicalize_hotkey(mods, main_key)
    try:
        parsed_mods, parsed_key = parse_hotkey(candidate)
        return canonicalize_hotkey(parsed_mods, parsed_key), None
    except ValueError as exc:
        return None, str(exc)


def _normalize_pynput_key(key: Any) -> str | None:
    """Normalize a pynput key object into our canonical key token."""
    try:
        from pynput.keyboard import Key
    except Exception:
        Key = None  # type: ignore[assignment]

    if Key is not None and isinstance(key, Key):
        if key in (Key.ctrl, Key.ctrl_l, Key.ctrl_r):
            return "Ctrl"
        if key in (Key.alt, Key.alt_l, Key.alt_r, Key.alt_gr):
            return "Alt"
        if key in (Key.shift, Key.shift_l, Key.shift_r):
            return "Shift"
        if key in (Key.cmd, Key.cmd_l, Key.cmd_r):
            return "Win"
        special_map = {
            Key.space: "Space",
            Key.enter: "Enter",
            Key.tab: "Tab",
            Key.backspace: "Backspace",
            Key.esc: "Esc",
            Key.delete: "Delete",
            Key.insert: "Insert",
            Key.home: "Home",
            Key.end: "End",
            Key.page_up: "PageUp",
            Key.page_down: "PageDown",
            Key.up: "Up",
            Key.down: "Down",
            Key.left: "Left",
            Key.right: "Right",
        }
        if key in special_map:
            return special_map[key]
        for fn in range(1, 13):
            if hasattr(Key, f"f{fn}") and key == getattr(Key, f"f{fn}"):
                return f"F{fn}"

    # Virtual-key fallback (essential on Windows when Ctrl/Alt transforms char)
    vk = getattr(key, "vk", None)
    if isinstance(vk, int):
        if 0x41 <= vk <= 0x5A:  # A-Z
            return chr(vk)
        if 0x30 <= vk <= 0x39:  # 0-9
            return chr(vk)
        if 0x70 <= vk <= 0x7B:  # F1-F12
            return f"F{vk - 0x6F}"

    char = getattr(key, "char", None)
    if isinstance(char, str) and len(char) == 1 and char.isprintable():
        return char.upper()

    return None


class GlobalHotkeyManager(QObject):
    """Thread-safe global keyboard listener that triggers on a single hotkey combo."""

    hotkey_triggered = Signal()
    listener_error = Signal(str)

    def __init__(
        self,
        hotkey: str = DEFAULT_HOTKEY,
        listener_factory: Callable[..., Any] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._lock = threading.Lock()
        self._mods, self._main_key = parse_hotkey(hotkey)
        self._hotkey = canonicalize_hotkey(self._mods, self._main_key)
        self._listener_factory = listener_factory
        self._listener: Any | None = None
        self._pressed: set[str] = set()
        self._latched: bool = False
        self._last_trigger_ts: float = 0.0

    @property
    def hotkey(self) -> str:
        return self._hotkey

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._listener is not None

    def set_hotkey(self, combo: str) -> str:
        """Validate and update the active hotkey combination."""
        mods, main_key = parse_hotkey(combo)
        canonical = canonicalize_hotkey(mods, main_key)
        with self._lock:
            self._mods = mods
            self._main_key = main_key
            self._hotkey = canonical
            self._pressed.clear()
            self._latched = False
        return canonical

    def start(self) -> bool:
        """Start the global keyboard listener if not already running."""
        with self._lock:
            if self._listener is not None:
                return True
            try:
                if self._listener_factory is not None:
                    listener = self._listener_factory(
                        on_press=self._on_press,
                        on_release=self._on_release,
                    )
                else:
                    from pynput.keyboard import Listener

                    listener = Listener(
                        on_press=self._on_press,
                        on_release=self._on_release,
                    )
                listener.daemon = True
                listener.start()
                self._listener = listener
                self._pressed.clear()
                self._latched = False
                return True
            except Exception as exc:
                self._listener = None
                self.listener_error.emit(f"Global hotkey listener unavailable: {exc}")
                return False

    def stop(self) -> None:
        """Stop and release the global keyboard listener safely."""
        with self._lock:
            listener = self._listener
            self._listener = None
            self._pressed.clear()
            self._latched = False
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass

    def _on_press(self, key: Any) -> None:
        token = _normalize_pynput_key(key)
        if token is None:
            return
        should_emit = False
        with self._lock:
            self._pressed.add(token)
            required = set(self._mods) | {self._main_key}
            if required.issubset(self._pressed) and not self._latched:
                self._latched = True
                self._last_trigger_ts = time.monotonic()
                should_emit = True
        if should_emit:
            self.hotkey_triggered.emit()

    def _on_release(self, key: Any) -> None:
        token = _normalize_pynput_key(key)
        if token is None:
            return
        with self._lock:
            self._pressed.discard(token)
            required = set(self._mods) | {self._main_key}
            if not required.issubset(self._pressed):
                self._latched = False
