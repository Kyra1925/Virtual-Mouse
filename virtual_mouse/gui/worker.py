"""Background worker thread running webcam capture, hand tracking, and mouse control."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import threading
import time
from typing import Callable

import cv2
import numpy as np
from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QImage

from virtual_mouse.actions import GestureMappingConfig
from virtual_mouse.config import EngineConfig
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.gesture_detector import GestureDebugInfo, GestureType


class WorkerState(str, Enum):
    """Lifecycle states of the background tracking worker."""

    STOPPED = "Stopped"
    RUNNING = "Running"
    PAUSED = "Paused"
    ERROR = "Error"


@dataclass
class FrameTelemetry:
    """Per-frame tracking telemetry emitted from the worker to the UI."""

    gesture: str
    action_label: str
    fps: float
    hand_detected: bool
    is_dragging: bool
    is_scrolling: bool
    state: WorkerState
    debug_info: GestureDebugInfo | None = None


def bgr_to_qimage(frame: np.ndarray) -> QImage:
    """Convert an OpenCV BGR ndarray into an owned RGB QImage."""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    bytes_per_line = ch * w
    return QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888).copy()


class TrackingWorker(QObject):
    """Runs VirtualMouseEngine in a dedicated QThread without blocking the UI."""

    frame_ready = Signal(QImage)
    telemetry_updated = Signal(object)
    state_changed = Signal(object)
    error_occurred = Signal(str)
    finished = Signal()

    def __init__(
        self,
        config: EngineConfig | None = None,
        mappings: GestureMappingConfig | None = None,
        engine_factory: Callable[
            [EngineConfig, GestureMappingConfig], VirtualMouseEngine
        ]
        | None = None,
    ) -> None:
        super().__init__()
        self._config = config or EngineConfig()
        self._mappings = mappings or GestureMappingConfig()
        self._engine_factory = engine_factory or self._default_engine_factory

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._paused_event = threading.Event()
        self._engine: VirtualMouseEngine | None = None
        self._state: WorkerState = WorkerState.STOPPED

    @staticmethod
    def _default_engine_factory(
        config: EngineConfig, mappings: GestureMappingConfig
    ) -> VirtualMouseEngine:
        return VirtualMouseEngine(config=config, mappings=mappings)

    @property
    def state(self) -> WorkerState:
        return self._state

    def request_stop(self) -> None:
        """Signal the worker loop to exit cleanly."""
        self._stop_event.set()

    def pause(self) -> None:
        """Pause gesture dispatch and mouse control while keeping camera alive."""
        self._paused_event.set()

    def resume(self) -> None:
        """Resume gesture dispatch and mouse control."""
        self._paused_event.clear()

    def update_mappings(self, mappings: GestureMappingConfig) -> None:
        """Update gesture-to-action mappings thread-safely."""
        with self._lock:
            self._mappings = mappings
            if self._engine is not None:
                self._engine.mappings = mappings

    def update_config(self, config: EngineConfig) -> None:
        """Update engine configuration thread-safely for live parameters."""
        with self._lock:
            self._config = config
            if self._engine is not None:
                self._engine.config = config
                self._engine.detector.config = config.gesture
                self._engine.mouse.mouse_config = config.mouse
                self._engine.mouse.gesture_config = config.gesture

    def _safe_cleanup(self, engine: VirtualMouseEngine | None) -> None:
        """Always release held mouse buttons, camera, and MediaPipe tracker."""
        if engine is None:
            return
        for fn in (
            engine.mouse.release_all_buttons,
            engine.mouse.reset_smoothing,
            engine.detector.reset,
            engine.camera.release,
            engine.tracker.close,
        ):
            try:
                fn()
            except Exception:
                pass

    @Slot()
    def run(self) -> None:
        """Main worker loop executed on the background QThread."""
        self._stop_event.clear()
        had_error = False
        engine: VirtualMouseEngine | None = None

        try:
            with self._lock:
                engine = self._engine_factory(self._config, self._mappings)
                self._engine = engine

            engine.camera.open()
            self._state = WorkerState.RUNNING
            self.state_changed.emit(WorkerState.RUNNING)

            was_paused = False
            fps_ema = 0.0
            prev_ts = time.perf_counter()

            while not self._stop_event.is_set() and engine.camera.is_opened:
                is_paused = self._paused_event.is_set()
                if is_paused:
                    if not was_paused:
                        with self._lock:
                            engine.mouse.release_all_buttons()
                            engine.mouse.reset_smoothing()
                            engine.detector.reset()
                        was_paused = True
                        self._state = WorkerState.PAUSED
                        self.state_changed.emit(WorkerState.PAUSED)

                    frame = engine.camera.read_frame()
                    if frame is not None:
                        self.frame_ready.emit(bgr_to_qimage(frame))

                    self.telemetry_updated.emit(
                        FrameTelemetry(
                            gesture=GestureType.NONE.value,
                            action_label="Paused",
                            fps=0.0,
                            hand_detected=False,
                            is_dragging=False,
                            is_scrolling=False,
                            state=WorkerState.PAUSED,
                        )
                    )
                    time.sleep(0.03)
                    prev_ts = time.perf_counter()
                    continue

                if was_paused:
                    was_paused = False
                    self._state = WorkerState.RUNNING
                    self.state_changed.emit(WorkerState.RUNNING)
                    prev_ts = time.perf_counter()

                frame = engine.camera.read_frame()
                if frame is None:
                    if self._stop_event.is_set():
                        break
                    raise RuntimeError(
                        "Failed to read frame from webcam. Please check that your camera "
                        "is connected, not blocked by another application, and enabled in "
                        "Windows Camera privacy settings."
                    )

                now_perf = time.perf_counter()
                dt = max(now_perf - prev_ts, 1e-6)
                prev_ts = now_perf
                inst_fps = 1.0 / dt
                fps_ema = inst_fps if fps_ema == 0.0 else (0.2 * inst_fps + 0.8 * fps_ema)

                with self._lock:
                    event = engine.process_frame(frame, draw_overlay=True)
                    action_label = (
                        engine._last_label
                        if time.monotonic() < engine._label_until
                        else ""
                    )
                    is_dragging = engine.mouse.is_dragging
                    is_scrolling = engine.detector.is_scrolling

                hand_detected = (
                    event.gesture != GestureType.NONE or bool(event.metrics)
                )
                self.frame_ready.emit(bgr_to_qimage(frame))
                self.telemetry_updated.emit(
                    FrameTelemetry(
                        gesture=event.gesture.value,
                        action_label=action_label,
                        fps=fps_ema,
                        hand_detected=hand_detected,
                        is_dragging=is_dragging,
                        is_scrolling=is_scrolling,
                        state=WorkerState.RUNNING,
                        debug_info=event.debug_info,
                    )
                )

        except Exception as exc:
            had_error = True
            self._state = WorkerState.ERROR
            self.error_occurred.emit(str(exc))
            self.state_changed.emit(WorkerState.ERROR)
        finally:
            self._safe_cleanup(engine)
            with self._lock:
                self._engine = None
            if not had_error:
                self._state = WorkerState.STOPPED
                self.state_changed.emit(WorkerState.STOPPED)
            self.finished.emit()
