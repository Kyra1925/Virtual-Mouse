"""Integration tests for config persistence, HandTracker, and live camera pipeline."""

from virtual_mouse.config import EngineConfig
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.hand_tracker import HandTracker
from virtual_mouse.mouse_controller import MouseController


class _NoOpMouseBackend:
    def __init__(self) -> None:
        self.position = (0, 0)

    def click(self, button: object, count: int) -> None:
        pass


def test_engine_config_json_roundtrip(tmp_path):
    cfg = EngineConfig()
    cfg.mouse.sensitivity = 1.45
    cfg.gesture.debounce_frames = 3
    path = tmp_path / "config.json"
    cfg.to_json(path)

    loaded = EngineConfig.from_json(path)
    assert loaded.mouse.sensitivity == 1.45
    assert loaded.gesture.debounce_frames == 3


def test_find_finger_tip_returns_none_not_tuple():
    assert HandTracker.find_finger_tip([]) is None
    assert HandTracker.find_finger_tip([(0.1, 0.2)] * 5) is None
    pts = [(float(i), float(i)) for i in range(21)]
    assert HandTracker.find_finger_tip(pts) == (8.0, 8.0)


def test_live_camera_pipeline_processes_frames():
    cfg = EngineConfig()
    mouse = MouseController(
        mouse_config=cfg.mouse,
        gesture_config=cfg.gesture,
        mouse_backend=_NoOpMouseBackend(),
        screen_size=(1920, 1080),
    )
    engine = VirtualMouseEngine(config=cfg, mouse=mouse)
    processed = engine.run(show_window=False, max_frames=8)
    assert processed == 8
