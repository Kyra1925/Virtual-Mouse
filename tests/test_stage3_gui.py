"""Stage 3 tests for the PySide6 desktop GUI, worker thread, settings, and mappings."""

from __future__ import annotations

import os
import time

import numpy as np
import pytest
from PySide6.QtCore import QCoreApplication, QThread
from PySide6.QtWidgets import QApplication, QMessageBox

from virtual_mouse.actions import ActionRegistry, GestureMappingConfig
from virtual_mouse.config import EngineConfig
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.gesture_detector import GestureDetector, GestureType
from virtual_mouse.gui.main_window import MainWindow
from virtual_mouse.gui.widgets import (
    GESTURE_GUIDE_ITEMS,
    GestureGuideWidget,
    MappingEditorWidget,
    SettingsWidget,
)
from virtual_mouse.gui.worker import FrameTelemetry, TrackingWorker, WorkerState
from virtual_mouse.hand_tracker import HandObservation
from virtual_mouse.mouse_controller import MouseController


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    yield app


class FakeCamera:
    def __init__(self, fail_open: bool = False, fail_read: bool = False) -> None:
        self.fail_open = fail_open
        self.fail_read = fail_read
        self.is_opened = False
        self.released = False

    def open(self) -> None:
        if self.fail_open:
            raise RuntimeError("No camera available")
        self.is_opened = True

    def read_frame(self) -> np.ndarray | None:
        if self.fail_read:
            return None
        time.sleep(0.01)
        return np.zeros((120, 160, 3), dtype=np.uint8)

    def release(self) -> None:
        self.is_opened = False
        self.released = True


class FakeTracker:
    def __init__(self, fail_process: bool = False) -> None:
        self.fail_process = fail_process
        self.closed = False

    def process(self, frame: np.ndarray) -> HandObservation | None:
        if self.fail_process:
            raise RuntimeError("Tracker crashed")
        return None

    def draw_landmarks(self, frame: np.ndarray, observation: object) -> None:
        return None

    def close(self) -> None:
        self.closed = True


class FakeMouseBackend:
    def __init__(self) -> None:
        self.position = (0, 0)
        self.released_buttons: list[object] = []

    def move(self, dx: int, dy: int) -> None:
        pass

    def click(self, button: object, count: int = 1) -> None:
        pass

    def press(self, button: object) -> None:
        pass

    def release(self, button: object) -> None:
        self.released_buttons.append(button)

    def scroll(self, dx: int, dy: int) -> None:
        pass


def _make_fake_engine(
    config: EngineConfig,
    mappings: GestureMappingConfig,
    *,
    fail_open: bool = False,
    fail_read: bool = False,
    fail_process: bool = False,
    simulate_drag: bool = False,
) -> tuple[VirtualMouseEngine, FakeCamera, FakeTracker, MouseController]:
    cam = FakeCamera(fail_open=fail_open, fail_read=fail_read)
    tracker = FakeTracker(fail_process=fail_process)
    mouse = MouseController(
        mouse_config=config.mouse,
        gesture_config=config.gesture,
        mouse_backend=FakeMouseBackend(),
        screen_size=(1920, 1080),
    )
    if simulate_drag:
        mouse.start_drag()
    engine = VirtualMouseEngine(
        config=config,
        camera=cam,  # type: ignore[arg-type]
        tracker=tracker,  # type: ignore[arg-type]
        detector=GestureDetector(config.gesture),
        mouse=mouse,
        mappings=mappings,
    )
    return engine, cam, tracker, mouse


def _pump_until(predicate, timeout_s: float = 2.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("Timed out waiting for Qt condition")


def test_worker_lifecycle_pause_resume_and_cleanup(qapp) -> None:
    created: dict[str, object] = {}

    def factory(cfg: EngineConfig, maps: GestureMappingConfig) -> VirtualMouseEngine:
        engine, cam, tracker, mouse = _make_fake_engine(cfg, maps, simulate_drag=True)
        created.update(engine=engine, cam=cam, tracker=tracker, mouse=mouse)
        return engine

    thread = QThread()
    worker = TrackingWorker(engine_factory=factory)
    worker.moveToThread(thread)

    states: list[WorkerState] = []
    telemetry: list[FrameTelemetry] = []
    frames: list[object] = []

    thread.started.connect(worker.run)
    worker.state_changed.connect(states.append)
    worker.telemetry_updated.connect(telemetry.append)
    worker.frame_ready.connect(frames.append)
    worker.finished.connect(thread.quit)

    thread.start()
    _pump_until(lambda: len(frames) >= 2 and WorkerState.RUNNING in states)

    worker.pause()
    _pump_until(lambda: WorkerState.PAUSED in states)
    assert created["mouse"].is_dragging is False  # type: ignore[attr-defined]

    worker.resume()
    _pump_until(lambda: states.count(WorkerState.RUNNING) >= 2)

    worker.request_stop()
    thread.wait(2000)
    QCoreApplication.processEvents()

    assert states[-1] == WorkerState.STOPPED
    assert created["cam"].released is True  # type: ignore[attr-defined]
    assert created["tracker"].closed is True  # type: ignore[attr-defined]
    assert created["mouse"].is_dragging is False  # type: ignore[attr-defined]


def test_worker_releases_mouse_and_resources_on_failure(qapp) -> None:
    created: dict[str, object] = {}

    def factory(cfg: EngineConfig, maps: GestureMappingConfig) -> VirtualMouseEngine:
        engine, cam, tracker, mouse = _make_fake_engine(
            cfg, maps, fail_process=True, simulate_drag=True
        )
        created.update(engine=engine, cam=cam, tracker=tracker, mouse=mouse)
        return engine

    thread = QThread()
    worker = TrackingWorker(engine_factory=factory)
    worker.moveToThread(thread)

    errors: list[str] = []
    states: list[WorkerState] = []

    thread.started.connect(worker.run)
    worker.error_occurred.connect(errors.append)
    worker.state_changed.connect(states.append)
    worker.finished.connect(thread.quit)

    thread.start()
    _pump_until(lambda: WorkerState.ERROR in states)
    thread.wait(2000)
    QCoreApplication.processEvents()

    assert errors and "Tracker crashed" in errors[0]
    assert created["mouse"].is_dragging is False  # type: ignore[attr-defined]
    assert created["cam"].released is True  # type: ignore[attr-defined]
    assert created["tracker"].closed is True  # type: ignore[attr-defined]


def test_main_window_controls_and_safe_close(qapp, monkeypatch) -> None:
    monkeypatch.setattr(QMessageBox, "critical", lambda *args, **kwargs: None)
    created: dict[str, object] = {}

    def factory(cfg: EngineConfig, maps: GestureMappingConfig) -> VirtualMouseEngine:
        engine, cam, tracker, mouse = _make_fake_engine(cfg, maps, simulate_drag=True)
        created.update(engine=engine, cam=cam, tracker=tracker, mouse=mouse)
        return engine

    win = MainWindow(engine_factory=factory)
    assert win.start_btn.isEnabled()
    assert not win.pause_btn.isEnabled()
    assert not win.resume_btn.isEnabled()
    assert not win.stop_btn.isEnabled()

    win.start_tracking()
    _pump_until(lambda: win.pause_btn.isEnabled())
    assert not win.start_btn.isEnabled()
    assert win.stop_btn.isEnabled()

    win.pause_tracking()
    _pump_until(lambda: win.resume_btn.isEnabled())
    assert not win.pause_btn.isEnabled()

    win.resume_tracking()
    _pump_until(lambda: win.pause_btn.isEnabled())

    win.close()
    assert created["cam"].released is True  # type: ignore[attr-defined]
    assert created["tracker"].closed is True  # type: ignore[attr-defined]
    assert created["mouse"].is_dragging is False  # type: ignore[attr-defined]


def test_gesture_guide_covers_all_supported_gestures(qapp) -> None:
    guide_gestures = {g for g, _, _, _ in GESTURE_GUIDE_ITEMS}
    expected = {g for g in GestureType if g != GestureType.NONE}
    assert guide_gestures == expected

    mappings = GestureMappingConfig()
    guide = GestureGuideWidget(mappings)
    mappings.set_binding("left_click", "hotkey", {"keys": ["ctrl", "c"]})
    guide.refresh_mappings(mappings)
    assert "hotkey (ctrl+c)" in guide._action_labels["left_click"].text()


def test_mapping_editor_uses_registry_and_updates_config(qapp) -> None:
    registry = ActionRegistry()
    mappings = GestureMappingConfig()
    editor = MappingEditorWidget(mappings, registry)

    emitted: list[GestureMappingConfig] = []
    editor.mappings_applied.connect(emitted.append)

    combo = editor._combos["screenshot"]
    assert combo.count() == len(registry.list_actions())
    combo.setCurrentText("hotkey")
    editor._param_edits["screenshot"].setText("ctrl+shift+s")
    editor.apply_btn.click()

    assert len(emitted) == 1
    binding = emitted[0].get_binding("screenshot")
    assert binding is not None
    assert binding.action == "hotkey"
    assert binding.params == {"keys": ["ctrl", "shift", "s"]}

    editor.reset_btn.click()
    assert emitted[-1].get_binding("screenshot").action == "screenshot"  # type: ignore[union-attr]


def test_settings_widget_binds_engine_config(qapp) -> None:
    cfg = EngineConfig()
    widget = SettingsWidget(cfg)

    emitted: list[EngineConfig] = []
    widget.settings_applied.connect(emitted.append)

    widget.cam_device.setValue(2)
    widget.mse_sensitivity.setValue(1.75)
    widget.gst_drag_enabled.setChecked(False)
    widget.trk_det_conf.setValue(0.85)
    widget.apply_btn.click()

    assert len(emitted) == 1
    updated = emitted[0]
    assert updated.camera.device_index == 2
    assert updated.mouse.sensitivity == pytest.approx(1.75)
    assert updated.gesture.drag_enabled is False
    assert updated.tracking.min_detection_confidence == pytest.approx(0.85)

    widget.reset_btn.click()
    assert emitted[-1].camera.device_index == 0
    assert emitted[-1].gesture.drag_enabled is True
