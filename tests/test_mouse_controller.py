"""Unit tests for MouseController full-screen mapping, deadzone, and dispatch."""

from pathlib import Path

from pynput.mouse import Button

from virtual_mouse.config import GestureConfig, MouseConfig
from virtual_mouse.gesture_detector import GestureEvent, GestureType
from virtual_mouse.mouse_controller import MouseController


class _FakeMouseBackend:
    def __init__(self) -> None:
        self.position = (0, 0)
        self.clicks: list[tuple[Button, int]] = []

    def click(self, button: Button, count: int) -> None:
        self.clicks.append((button, count))


class _FakeImage:
    def __init__(self) -> None:
        self.saved_paths: list[Path] = []

    def save(self, path: Path) -> None:
        self.saved_paths.append(path)


def test_fullscreen_mapping_covers_entire_screen_including_bottom_half():
    backend = _FakeMouseBackend()
    mc = MouseController(
        mouse_config=MouseConfig(frame_margin=0.1, sensitivity=1.0, screen_edge_padding_px=0),
        mouse_backend=backend,
        screen_size=(1920, 1080),
    )

    top_left = mc.map_to_screen(0.1, 0.1)
    center = mc.map_to_screen(0.5, 0.5)
    bottom_right = mc.map_to_screen(0.9, 0.9)

    assert top_left == (0.0, 0.0)
    assert center == (1919.0 / 2.0, 1079.0 / 2.0)
    assert bottom_right == (1919.0, 1079.0)


def test_jitter_deadzone_suppresses_tiny_moves():
    backend = _FakeMouseBackend()
    mc = MouseController(
        mouse_config=MouseConfig(
            frame_margin=0.0,
            jitter_deadzone_px=5.0,
            smoothing_min_cutoff=100.0,  # minimal lag for deterministic test
        ),
        mouse_backend=backend,
        screen_size=(1000, 1000),
    )

    first = mc.move_cursor(0.5, 0.5, timestamp=1.0)
    assert first is not None

    # 1px move is within 5px deadzone -> suppressed
    second = mc.move_cursor(0.501, 0.501, timestamp=1.033)
    assert second is None


def test_execute_gesture_respects_triggered_flag_and_saves_screenshot(tmp_path):
    backend = _FakeMouseBackend()
    fake_img = _FakeImage()
    mc = MouseController(
        gesture_config=GestureConfig(screenshot_dir=str(tmp_path)),
        mouse_backend=backend,
        screen_size=(1920, 1080),
        screenshot_fn=lambda: fake_img,
    )

    # Un-triggered click event must NOT click
    mc.execute_gesture(GestureEvent(GestureType.LEFT_CLICK, triggered=False))
    assert backend.clicks == []

    # Triggered clicks & screenshot dispatch properly
    mc.execute_gesture(GestureEvent(GestureType.LEFT_CLICK, triggered=True))
    mc.execute_gesture(GestureEvent(GestureType.RIGHT_CLICK, triggered=True))
    mc.execute_gesture(GestureEvent(GestureType.DOUBLE_CLICK, triggered=True))
    label = mc.execute_gesture(GestureEvent(GestureType.SCREENSHOT, triggered=True))

    assert backend.clicks == [
        (Button.left, 1),
        (Button.right, 1),
        (Button.left, 2),
    ]
    assert label is not None and label.startswith("Screenshot: screenshot_")
    assert len(fake_img.saved_paths) == 1
