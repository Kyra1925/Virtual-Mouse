"""Main orchestration engine tying camera, tracking, gesture state, mappings, and mouse control."""

from __future__ import annotations

import logging
import time

import cv2
import numpy as np

from virtual_mouse.actions import ActionRegistry, GestureMappingConfig
from virtual_mouse.camera import CameraCapture
from virtual_mouse.config import EngineConfig
from virtual_mouse.gesture_detector import GestureDetector, GestureEvent, GestureType
from virtual_mouse.hand_tracker import HandTracker
from virtual_mouse.mouse_controller import MouseController

logger = logging.getLogger("virtual_mouse.engine")


class VirtualMouseEngine:
    """Coordinates webcam capture, hand tracking, gesture detection, and mapped OS actions."""

    WINDOW_TITLE = "AI Virtual Mouse (Stage 2)"

    def __init__(
        self,
        config: EngineConfig | None = None,
        camera: CameraCapture | None = None,
        tracker: HandTracker | None = None,
        detector: GestureDetector | None = None,
        mouse: MouseController | None = None,
        mappings: GestureMappingConfig | None = None,
        action_registry: ActionRegistry | None = None,
    ) -> None:
        self.config = config or EngineConfig()
        self.camera = camera or CameraCapture(self.config.camera)
        self.tracker = tracker or HandTracker(self.config.tracking)
        self.detector = detector or GestureDetector(self.config.gesture)
        self.mouse = mouse or MouseController(
            mouse_config=self.config.mouse,
            gesture_config=self.config.gesture,
        )
        if mappings is not None:
            self.mappings = mappings
        elif self.config.mappings_file:
            self.mappings = GestureMappingConfig.from_json(self.config.mappings_file)
        else:
            self.mappings = GestureMappingConfig()

        self.action_registry = action_registry or ActionRegistry()
        self._last_label: str = ""
        self._label_until: float = 0.0
        self.last_event: GestureEvent | None = None

    def process_frame(
        self,
        frame: np.ndarray,
        timestamp: float | None = None,
        draw_overlay: bool = True,
    ) -> GestureEvent:
        """Process a single BGR frame through tracking, gesture state, and action dispatch."""
        now = time.monotonic() if timestamp is None else timestamp
        observation = self.tracker.process(frame)
        if observation is None:
            self.mouse.reset_smoothing()

        event = self.detector.update(observation, timestamp=now)
        if self.detector.is_thumb_locked and not self.detector.is_dragging:
            self.mouse.reset_cursor_smoothing()

        action_label = self.action_registry.dispatch(
            self.mouse, event, self.mappings, timestamp=now
        )
        if event.gesture == GestureType.RIGHT_CLICK:
            event.debug_info.right_click_dispatched = bool(action_label)
        if event.gesture == GestureType.SCROLL:
            event.debug_info.scroll_dispatched = bool(action_label)

        # Safety: if tracking was lost and no drag_end binding handled release, force release.
        if observation is None and self.mouse.is_dragging:
            self.mouse.release_all_buttons()

        if action_label and event.gesture not in (GestureType.MOVE, GestureType.DRAG_MOVE):
            self._last_label = action_label
            self._label_until = now + 0.8

        self.last_event = event
        if self.config.gesture.debug_mode:
            dbg = event.debug_info
            logger.debug(
                "state=%s gesture=%s triggered=%s fingers=%s ti_ratio=%.3f conf=%.2f scroll=%s drag=%s",
                dbg.state,
                dbg.detected_gesture,
                event.triggered,
                dbg.finger_states,
                dbg.thumb_index_ratio,
                dbg.confidence,
                dbg.scroll_active,
                dbg.drag_active,
            )

        if draw_overlay:
            self._draw_overlay(frame, observation, event, now)

        return event

    def _draw_overlay(
        self,
        frame: np.ndarray,
        observation: object,
        event: GestureEvent,
        now: float,
    ) -> None:
        """Render active-zone box, optional landmarks, gesture label, and debug HUD."""
        h, w = frame.shape[:2]
        margin = self.config.mouse.frame_margin
        x1, y1 = int(w * margin), int(h * margin)
        x2, y2 = int(w * (1.0 - margin)), int(h * (1.0 - margin))
        cv2.rectangle(frame, (x1, y1), (x2, y2), (180, 180, 180), 1)

        if self.config.gesture.show_landmarks:
            self.tracker.draw_landmarks(frame, observation)  # type: ignore[arg-type]

        label = self._last_label if now < self._label_until else event.gesture.value
        if label and label != GestureType.NONE.value:
            color = (
                (0, 255, 0)
                if event.gesture in (GestureType.MOVE, GestureType.DRAG_MOVE)
                else (0, 220, 255)
            )
            cv2.putText(
                frame,
                label,
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                color,
                2,
            )

        if self.config.gesture.debug_mode:
            dbg = event.debug_info
            fs = dbg.finger_states
            finger_str = (
                f"I:{int(fs.get('index', False))} "
                f"M:{int(fs.get('middle', False))} "
                f"R:{int(fs.get('ring', False))} "
                f"P:{int(fs.get('pinky', False))}"
            )
            lines = [
                f"State: {dbg.state} | Gesture: {dbg.detected_gesture}",
                f"Thumb: {'FOLDED' if dbg.thumb_locked else 'OPEN'} | Lock: {'ACTIVE' if dbg.thumb_locked else 'INACTIVE'} (ratio={dbg.thumb_palm_ratio:.2f})",
                f"Fingers: {finger_str} | Conf: {dbg.confidence:.2f}",
                f"RC Cand: {dbg.right_click_candidate} ({dbg.right_click_debounce_progress}) CD: {dbg.right_click_cooldown_remaining:.2f}s Disp: {dbg.right_click_dispatched}",
                f"Scroll: det={dbg.scroll_gesture_detected} act={dbg.scroll_active} raw=({dbg.scroll_raw_delta[0]:.3f},{dbg.scroll_raw_delta[1]:.3f}) out=({dbg.scroll_output[0]:.2f},{dbg.scroll_output[1]:.2f}) disp={dbg.scroll_dispatched} sens={dbg.scroll_sensitivity:.2f}",
                f"Reason: {dbg.rejection_reason or 'ok'}",
            ]
            y_pos = 72
            for line in lines:
                cv2.putText(
                    frame,
                    line,
                    (20, y_pos),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 0),
                    1,
                )
                y_pos += 20

    def run(self, show_window: bool = True, max_frames: int | None = None) -> int:
        """Run the live virtual mouse loop. Always releases held buttons on exit."""
        frames_processed = 0
        self.camera.open()
        try:
            while self.camera.is_opened:
                if max_frames is not None and frames_processed >= max_frames:
                    break
                frame = self.camera.read_frame()
                if frame is None:
                    break

                self.process_frame(frame, draw_overlay=show_window)
                frames_processed += 1

                if show_window:
                    cv2.imshow(self.WINDOW_TITLE, frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord("q"):
                        break
                    if key == ord("r"):
                        self.mouse.release_all_buttons()
                        self.mouse.reset_smoothing()
                        self.detector.reset()
        finally:
            self.mouse.release_all_buttons()
            self.camera.release()
            self.tracker.close()
            if show_window:
                cv2.destroyAllWindows()

        return frames_processed
