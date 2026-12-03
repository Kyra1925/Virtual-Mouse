"""Extensible gesture-to-action mapping configuration and action registry."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any, Callable, TYPE_CHECKING

from pynput.keyboard import Controller as PynputKeyboardController, Key

if TYPE_CHECKING:
    from virtual_mouse.gesture_detector import GestureEvent
    from virtual_mouse.mouse_controller import MouseController

ActionHandler = Callable[
    ["MouseController", "GestureEvent", dict[str, Any], float | None], str | None
]

_SPECIAL_KEYS: dict[str, Key] = {
    "ctrl": Key.ctrl,
    "control": Key.ctrl,
    "alt": Key.alt,
    "shift": Key.shift,
    "win": Key.cmd,
    "cmd": Key.cmd,
    "super": Key.cmd,
    "enter": Key.enter,
    "return": Key.enter,
    "tab": Key.tab,
    "esc": Key.esc,
    "escape": Key.esc,
    "space": Key.space,
    "backspace": Key.backspace,
    "delete": Key.delete,
    "up": Key.up,
    "down": Key.down,
    "left": Key.left,
    "right": Key.right,
}


@dataclass
class ActionBinding:
    """Binds a gesture name to a registered action and optional parameters."""

    action: str
    params: dict[str, Any] = field(default_factory=dict)


def default_gesture_bindings() -> dict[str, ActionBinding]:
    """Return default Stage 2 gesture-to-action mappings."""
    return {
        "move": ActionBinding(action="move_cursor"),
        "left_click": ActionBinding(action="left_click"),
        "right_click": ActionBinding(action="right_click"),
        "double_click": ActionBinding(action="double_click"),
        "screenshot": ActionBinding(action="screenshot"),
        "scroll": ActionBinding(action="scroll"),
        "drag_start": ActionBinding(action="drag_start"),
        "drag_move": ActionBinding(action="drag_move"),
        "drag_end": ActionBinding(action="drag_end"),
    }


@dataclass
class GestureMappingConfig:
    """JSON-serializable collection of gesture-to-action bindings."""

    bindings: dict[str, ActionBinding] = field(default_factory=default_gesture_bindings)

    def get_binding(self, gesture_name: str) -> ActionBinding | None:
        return self.bindings.get(gesture_name)

    def set_binding(
        self, gesture_name: str, action: str, params: dict[str, Any] | None = None
    ) -> None:
        self.bindings[gesture_name] = ActionBinding(
            action=action, params=params or {}
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GestureMappingConfig:
        raw_bindings = data.get("bindings", data)
        bindings = default_gesture_bindings()
        for gesture_name, entry in raw_bindings.items():
            if isinstance(entry, str):
                bindings[gesture_name] = ActionBinding(action=entry)
            elif isinstance(entry, dict) and "action" in entry:
                bindings[gesture_name] = ActionBinding(
                    action=entry["action"],
                    params=dict(entry.get("params", {})),
                )
        return cls(bindings=bindings)

    @classmethod
    def from_json(cls, path: str | Path) -> GestureMappingConfig:
        with Path(path).open("r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def to_json(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "bindings": {
                name: asdict(binding) for name, binding in self.bindings.items()
            }
        }
        with target.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)


class ActionRegistry:
    """Registry of named actions that can be triggered by GestureEvents."""

    def __init__(self, keyboard_backend: Any | None = None) -> None:
        self._handlers: dict[str, ActionHandler] = {}
        self._keyboard = keyboard_backend
        self._register_defaults()

    def register(self, action_name: str, handler: ActionHandler) -> None:
        """Register or override an action handler by name."""
        self._handlers[action_name] = handler

    def has_action(self, action_name: str) -> bool:
        return action_name in self._handlers

    def list_actions(self) -> list[str]:
        return sorted(self._handlers.keys())

    def dispatch(
        self,
        mouse: MouseController,
        event: GestureEvent,
        mappings: GestureMappingConfig,
        timestamp: float | None = None,
    ) -> str | None:
        """Look up the binding for event.gesture and invoke its registered handler."""
        binding = mappings.get_binding(event.gesture.value)
        if binding is None:
            return None

        handler = self._handlers.get(binding.action)
        if handler is None:
            return None

        # Continuous gestures (move, scroll, drag_move) dispatch when triggered=True;
        # discrete gestures also have triggered=True only on activation.
        if not event.triggered:
            return None

        return handler(mouse, event, binding.params, timestamp)

    def _get_keyboard(self) -> Any:
        if self._keyboard is None:
            self._keyboard = PynputKeyboardController()
        return self._keyboard

    def _trigger_hotkey(self, keys: list[str]) -> str | None:
        if not keys:
            return None
        kb = self._get_keyboard()
        resolved = [_SPECIAL_KEYS.get(k.lower(), k) for k in keys]
        pressed: list[Any] = []
        try:
            for key_obj in resolved:
                kb.press(key_obj)
                pressed.append(key_obj)
        finally:
            for key_obj in reversed(pressed):
                kb.release(key_obj)
        return f"Hotkey: {'+'.join(keys)}"

    def _register_defaults(self) -> None:
        def _move(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str | None:
            if event.cursor_pos is None:
                return None
            mouse.move_cursor(event.cursor_pos[0], event.cursor_pos[1], ts)
            return "Move"

        def _left_click(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str:
            mouse.left_click()
            return "Left Click"

        def _right_click(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str:
            mouse.right_click()
            return "Right Click"

        def _double_click(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str:
            mouse.double_click()
            return "Double Click"

        def _screenshot(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str:
            path = mouse.take_screenshot()
            return f"Screenshot: {path.name}"

        def _scroll(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str | None:
            if event.scroll_delta is None:
                return None
            dx, dy = event.scroll_delta
            mouse.scroll(dx, dy)
            return "Scroll"

        def _drag_start(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str:
            mouse.start_drag()
            if event.cursor_pos is not None:
                mouse.move_cursor(event.cursor_pos[0], event.cursor_pos[1], ts)
            return "Drag Start"

        def _drag_move(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str | None:
            if event.cursor_pos is not None:
                mouse.move_cursor(event.cursor_pos[0], event.cursor_pos[1], ts)
            return "Dragging"

        def _drag_end(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str:
            mouse.end_drag()
            return "Drag End"

        def _hotkey(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str | None:
            keys = params.get("keys", [])
            return self._trigger_hotkey(list(keys))

        def _noop(
            mouse: MouseController,
            event: GestureEvent,
            params: dict[str, Any],
            ts: float | None,
        ) -> str | None:
            return None

        self.register("move_cursor", _move)
        self.register("left_click", _left_click)
        self.register("right_click", _right_click)
        self.register("double_click", _double_click)
        self.register("screenshot", _screenshot)
        self.register("scroll", _scroll)
        self.register("drag_start", _drag_start)
        self.register("drag_move", _drag_move)
        self.register("drag_end", _drag_end)
        self.register("hotkey", _hotkey)
        self.register("noop", _noop)
