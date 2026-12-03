"""OS mouse control, full-screen coordinate mapping, smoothing, and screenshot capture."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import time
from typing import Any, Callable

import pyautogui
from pynput.mouse import Button, Controller as PynputMouseController

from virtual_mouse.config import GestureConfig, MouseConfig
from virtual_mouse.geometry import OneEuroFilter, Point2D, clamp, euclidean_distance
from virtual_mouse.gesture_detector import GestureEvent, GestureType


class MouseController:
    """Translates GestureEvents into smoothed, full-screen Windows mouse actions."""

    def __init__(
        self,
        mouse_config: MouseConfig | None = None,
        gesture_config: GestureConfig | None = None,
        mouse_backend: Any | None = None,
        screen_size: tuple[int, int] | None = None,
        screenshot_fn: Callable[[], Any] | None = None,
    ) -> None:
        self.mouse_config = mouse_config or MouseConfig()
        self.gesture_config = gesture_config or GestureConfig()

        # Disable PyAutoGUI's default 100ms blocking pause per call.
        pyautogui.PAUSE = 0
        pyautogui.FAILSAFE = False

        self._mouse = mouse_backend or PynputMouseController()
        self.screen_width, self.screen_height = screen_size or pyautogui.size()
        self._screenshot_fn = screenshot_fn or pyautogui.screenshot

        self._filter = OneEuroFilter(
            min_cutoff=self.mouse_config.smoothing_min_cutoff,
            beta=self.mouse_config.smoothing_beta,
            d_cutoff=self.mouse_config.smoothing_d_cutoff,
        )
        self._last_dispatched_pos: Point2D | None = None
        self._is_left_pressed: bool = False
        self._scroll_accum_x: float = 0.0
        self._scroll_accum_y: float = 0.0

    @property
    def is_dragging(self) -> bool:
        """Return True if the left mouse button is currently held down."""
        return self._is_left_pressed

    def reset_cursor_smoothing(self) -> None:
        """Reset only cursor smoothing state (preserves fractional scroll accumulators)."""
        self._filter.reset()
        self._last_dispatched_pos = None

    def reset_smoothing(self) -> None:
        """Reset cursor smoothing and scroll accumulator state."""
        self.reset_cursor_smoothing()
        self._scroll_accum_x = 0.0
        self._scroll_accum_y = 0.0

    def map_to_screen(self, nx: float, ny: float) -> Point2D:
        """Map normalized camera coords [0, 1] to full-screen pixel coords."""
        margin = clamp(self.mouse_config.frame_margin, 0.0, 0.45)
        span = max(1.0 - 2.0 * margin, 1e-6)

        ux = clamp((nx - margin) / span, 0.0, 1.0)
        uy = clamp((ny - margin) / span, 0.0, 1.0)

        sens = max(self.mouse_config.sensitivity, 0.1)
        sx = clamp(0.5 + (ux - 0.5) * sens, 0.0, 1.0)
        sy = clamp(0.5 + (uy - 0.5) * sens, 0.0, 1.0)

        pad = max(0, self.mouse_config.screen_edge_padding_px)
        max_x = max(self.screen_width - 1 - pad, pad)
        max_y = max(self.screen_height - 1 - pad, pad)

        px = pad + sx * (max_x - pad)
        py = pad + sy * (max_y - pad)
        return (px, py)

    def move_cursor(
        self, nx: float, ny: float, timestamp: float | None = None
    ) -> tuple[int, int] | None:
        """Smooth, deadzone-filter, and move the OS cursor to mapped (nx, ny)."""
        now = time.monotonic() if timestamp is None else timestamp
        self._filter.min_cutoff = self.mouse_config.smoothing_min_cutoff
        self._filter.beta = self.mouse_config.smoothing_beta
        self._filter.d_cutoff = self.mouse_config.smoothing_d_cutoff
        target_x, target_y = self.map_to_screen(nx, ny)
        smooth_x, smooth_y = self._filter.filter(target_x, target_y, now)

        pad = max(0, self.mouse_config.screen_edge_padding_px)
        clamped_x = clamp(smooth_x, pad, max(self.screen_width - 1 - pad, pad))
        clamped_y = clamp(smooth_y, pad, max(self.screen_height - 1 - pad, pad))

        if self._last_dispatched_pos is not None:
            if (
                euclidean_distance((clamped_x, clamped_y), self._last_dispatched_pos)
                < self.mouse_config.jitter_deadzone_px
            ):
                return None

        ix, iy = int(round(clamped_x)), int(round(clamped_y))
        self._mouse.position = (ix, iy)
        self._last_dispatched_pos = (float(ix), float(iy))
        return (ix, iy)

    def left_click(self) -> None:
        """Perform a single left mouse click."""
        self._mouse.click(Button.left, 1)

    def right_click(self) -> None:
        """Perform a single right mouse click."""
        self._mouse.click(Button.right, 1)

    def double_click(self) -> None:
        """Perform a left double-click."""
        self._mouse.click(Button.left, 2)

    def start_drag(self) -> None:
        """Press and hold the left mouse button for drag-and-drop."""
        if not self._is_left_pressed:
            self._mouse.press(Button.left)
            self._is_left_pressed = True

    def end_drag(self) -> None:
        """Release the left mouse button if currently held for dragging."""
        if self._is_left_pressed:
            self._mouse.release(Button.left)
            self._is_left_pressed = False

    def release_all_buttons(self) -> None:
        """Safety release for any held mouse buttons."""
        self.end_drag()

    def scroll(self, dx: float, dy: float) -> tuple[int, int]:
        """Accumulate fractional scroll deltas and dispatch integer scroll ticks."""
        if dx * self._scroll_accum_x < 0.0:
            self._scroll_accum_x = 0.0
        if dy * self._scroll_accum_y < 0.0:
            self._scroll_accum_y = 0.0
        self._scroll_accum_x += dx
        self._scroll_accum_y += dy
        sx = int(self._scroll_accum_x)
        sy = int(self._scroll_accum_y)
        if sx != 0 or sy != 0:
            self._mouse.scroll(sx, sy)
            self._scroll_accum_x -= sx
            self._scroll_accum_y -= sy
        return (sx, sy)

    def take_screenshot(self) -> Path:
        """Capture and save a timestamped screenshot to screenshot_dir."""
        out_dir = Path(self.gesture_config.screenshot_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        out_path = out_dir / f"screenshot_{stamp}.png"
        image = self._screenshot_fn()
        image.save(out_path)
        return out_path

    def execute_gesture(
        self, event: GestureEvent, timestamp: float | None = None
    ) -> str | None:
        """Execute the OS action corresponding to a GestureEvent. Returns status label."""
        if event.gesture == GestureType.MOVE and event.cursor_pos is not None:
            self.move_cursor(event.cursor_pos[0], event.cursor_pos[1], timestamp)
            return "Move"

        if event.gesture == GestureType.DRAG_START:
            self.start_drag()
            if event.cursor_pos is not None:
                self.move_cursor(event.cursor_pos[0], event.cursor_pos[1], timestamp)
            return "Drag Start"

        if event.gesture == GestureType.DRAG_MOVE and event.cursor_pos is not None:
            self.move_cursor(event.cursor_pos[0], event.cursor_pos[1], timestamp)
            return "Dragging"

        if event.gesture == GestureType.DRAG_END:
            self.end_drag()
            return "Drag End"

        if event.gesture == GestureType.SCROLL and event.scroll_delta is not None:
            if event.triggered:
                self.scroll(event.scroll_delta[0], event.scroll_delta[1])
            return "Scroll"

        if not event.triggered:
            return None

        if event.gesture == GestureType.LEFT_CLICK:
            self.left_click()
            return "Left Click"
        if event.gesture == GestureType.RIGHT_CLICK:
            self.right_click()
            return "Right Click"
        if event.gesture == GestureType.DOUBLE_CLICK:
            self.double_click()
            return "Double Click"
        if event.gesture == GestureType.SCREENSHOT:
            path = self.take_screenshot()
            return f"Screenshot: {path.name}"
        return None
