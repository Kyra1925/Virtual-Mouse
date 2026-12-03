"""Mutually exclusive gesture classification, Thumb-Lock Mode, and state machine."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import time
from typing import Sequence

from virtual_mouse.config import GestureConfig
from virtual_mouse.geometry import (
    Point2D,
    calculate_angle,
    clamp,
    euclidean_distance,
    normalized_distance,
    palm_size,
)
from virtual_mouse.hand_tracker import HandObservation


class GestureType(str, Enum):
    """Supported hand gestures and drag lifecycle events."""

    NONE = "none"
    MOVE = "move"
    LEFT_CLICK = "left_click"
    RIGHT_CLICK = "right_click"
    DOUBLE_CLICK = "double_click"
    SCREENSHOT = "screenshot"
    SCROLL = "scroll"
    DRAG_START = "drag_start"
    DRAG_MOVE = "drag_move"
    DRAG_END = "drag_end"


class DetectorState(str, Enum):
    """Explicit state machine modes for gesture recognition."""

    IDLE = "idle"
    CURSOR = "cursor"
    THUMB_LOCKED = "thumb_locked"
    SCROLL = "scroll"
    DRAG = "drag"
    CLICK_PENDING = "click_pending"


@dataclass
class GestureDebugInfo:
    """Diagnostic snapshot of finger states, Thumb-Lock, pinch ratios, and state machine."""

    detected_gesture: str = GestureType.NONE.value
    state: str = DetectorState.IDLE.value
    finger_states: dict[str, bool] = field(
        default_factory=lambda: {
            "index": False,
            "middle": False,
            "ring": False,
            "pinky": False,
        }
    )
    thumb_index_distance: float = 0.0
    thumb_index_ratio: float = 1.0
    thumb_palm_ratio: float = 1.3
    thumb_angle: float = 180.0
    thumb_locked: bool = False
    pinch_index_active: bool = False
    right_click_candidate: bool = False
    right_click_debounce_progress: str = "0/3"
    right_click_cooldown_remaining: float = 0.0
    right_click_dispatched: bool = False
    rejection_reason: str = ""
    confidence: float = 0.0
    scroll_gesture_detected: bool = False
    scroll_active: bool = False
    scroll_raw_delta: tuple[float, float] = (0.0, 0.0)
    scroll_filtered_delta: tuple[float, float] = (0.0, 0.0)
    scroll_output: tuple[float, float] = (0.0, 0.0)
    scroll_dispatched: bool = False
    scroll_sensitivity: float = 1.0
    drag_active: bool = False
    tracking_ok: bool = False


@dataclass
class GestureEvent:
    """Output of the gesture state machine for a single frame."""

    gesture: GestureType
    triggered: bool
    cursor_pos: Point2D | None = None
    scroll_delta: Point2D | None = None
    metrics: dict[str, float] = field(default_factory=dict)
    debug_info: GestureDebugInfo = field(default_factory=GestureDebugInfo)


class GestureDetector:
    """Classifies hand landmarks with Thumb-Lock, hysteresis, debouncing, and priority."""

    def __init__(self, config: GestureConfig | None = None) -> None:
        self.config = config or GestureConfig()
        self._state: DetectorState = DetectorState.IDLE
        self._candidate: GestureType = GestureType.NONE
        self._streak: int = 0
        self._latched_gesture: GestureType | None = None
        self._last_trigger_time: dict[GestureType, float] = {}

        # Hysteresis memory for fingers and pinch
        self._finger_states: dict[str, bool] = {
            "index": False,
            "middle": False,
            "ring": False,
            "pinky": False,
        }
        self._pinch_index_active: bool = False

        # Thumb-Lock state machine (handedness-agnostic)
        self._thumb_locked: bool = False
        self._thumb_lock_candidate: bool = False
        self._thumb_lock_streak: int = 0

        # Drag state machine
        self._pinch_start_time: float | None = None
        self._is_dragging: bool = False

        # Scroll state machine
        self._scroll_active: bool = False
        self._scroll_miss_streak: int = 0
        self._scroll_anchor: Point2D | None = None
        self._scroll_ema_dx: float = 0.0
        self._scroll_ema_dy: float = 0.0
        self._last_scroll_raw: tuple[float, float] = (0.0, 0.0)
        self._last_scroll_filtered: tuple[float, float] = (0.0, 0.0)
        self._last_scroll_output: tuple[float, float] = (0.0, 0.0)

    @property
    def state(self) -> DetectorState:
        """Return the current state machine mode."""
        return self._state

    @property
    def is_thumb_locked(self) -> bool:
        """Return True when Thumb-Lock Mode has locked cursor movement."""
        return self._thumb_locked

    @property
    def is_dragging(self) -> bool:
        """Return True when a drag-and-drop operation is currently active."""
        return self._is_dragging

    @property
    def is_scrolling(self) -> bool:
        """Return True when scroll mode is currently active."""
        return self._scroll_active

    def _reset_scroll(self) -> None:
        self._scroll_active = False
        self._scroll_miss_streak = 0
        self._scroll_anchor = None
        self._scroll_ema_dx = 0.0
        self._scroll_ema_dy = 0.0
        self._last_scroll_raw = (0.0, 0.0)
        self._last_scroll_filtered = (0.0, 0.0)
        self._last_scroll_output = (0.0, 0.0)

    def reset(self) -> None:
        """Reset all state machine and hysteresis tracking (e.g., on tracking loss)."""
        self._state = DetectorState.IDLE
        self._candidate = GestureType.NONE
        self._streak = 0
        self._latched_gesture = None
        self._finger_states = {
            "index": False,
            "middle": False,
            "ring": False,
            "pinky": False,
        }
        self._pinch_index_active = False
        self._thumb_locked = False
        self._thumb_lock_candidate = False
        self._thumb_lock_streak = 0
        self._pinch_start_time = None
        self._is_dragging = False
        self._reset_scroll()

    def compute_metrics(self, landmarks: Sequence[Point2D]) -> dict[str, float]:
        """Compute scale-normalized distances and joint angles for all fingers and thumb."""
        scale = palm_size(landmarks)
        palm_width = max(euclidean_distance(landmarks[5], landmarks[17]), 1e-6)

        index_angle = calculate_angle(landmarks[5], landmarks[6], landmarks[8])
        middle_angle = calculate_angle(landmarks[9], landmarks[10], landmarks[12])
        ring_angle = calculate_angle(landmarks[13], landmarks[14], landmarks[16])
        pinky_angle = calculate_angle(landmarks[17], landmarks[18], landmarks[20])
        thumb_angle = calculate_angle(landmarks[2], landmarks[3], landmarks[4])

        thumb_index_dist = euclidean_distance(landmarks[4], landmarks[8])
        thumb_index_ratio = normalized_distance(landmarks[4], landmarks[8], scale)
        # Handedness-agnostic thumb openness: dist(thumb_tip=4, pinky_mcp=17) / palm_width(5, 17).
        thumb_palm_ratio = euclidean_distance(landmarks[4], landmarks[17]) / palm_width

        return {
            "palm_scale": scale,
            "palm_width": palm_width,
            "index_angle": index_angle,
            "middle_angle": middle_angle,
            "ring_angle": ring_angle,
            "pinky_angle": pinky_angle,
            "thumb_angle": thumb_angle,
            "thumb_index_distance": thumb_index_dist,
            "thumb_index_ratio": thumb_index_ratio,
            "thumb_palm_ratio": thumb_palm_ratio,
        }

    def _update_thumb_lock(self, metrics: dict[str, float]) -> bool:
        """Update Thumb-Lock state with hysteresis and debounce (handedness-agnostic)."""
        if not self.config.thumb_lock_enabled:
            self._thumb_locked = False
            self._thumb_lock_streak = 0
            return False

        sens = clamp(self.config.thumb_lock_sensitivity, 0.5, 1.5)
        enter_ratio = clamp(self.config.thumb_lock_enter_ratio * sens, 0.4, 1.35)
        exit_ratio = max(enter_ratio + 0.12, self.config.thumb_lock_exit_ratio * sens)

        ratio = metrics["thumb_palm_ratio"]
        desired = self._thumb_locked
        if ratio <= enter_ratio:
            desired = True
        elif ratio >= exit_ratio:
            desired = False

        if desired == self._thumb_locked:
            self._thumb_lock_candidate = desired
            self._thumb_lock_streak = 0
            return self._thumb_locked

        if desired == self._thumb_lock_candidate:
            self._thumb_lock_streak += 1
        else:
            self._thumb_lock_candidate = desired
            self._thumb_lock_streak = 1

        required = max(1, self.config.thumb_lock_debounce_frames)
        if self._thumb_lock_streak >= required:
            self._thumb_locked = desired
            self._thumb_lock_streak = 0
        return self._thumb_locked

    def _apply_hysteresis(
        self, metrics: dict[str, float]
    ) -> tuple[dict[str, bool], bool, float]:
        """Update finger extension and thumb-index pinch states using dual-threshold hysteresis."""
        bent = self.config.angle_bent_threshold
        extended = self.config.angle_extended_threshold

        angle_map = {
            "index": metrics["index_angle"],
            "middle": metrics["middle_angle"],
            "ring": metrics["ring_angle"],
            "pinky": metrics["pinky_angle"],
        }
        margins: list[float] = []
        span = max(extended - bent, 1.0)
        for name, angle in angle_map.items():
            if angle >= extended:
                self._finger_states[name] = True
                margins.append(clamp((angle - extended) / 45.0 + 0.5, 0.5, 1.0))
            elif angle <= bent:
                self._finger_states[name] = False
                margins.append(clamp((bent - angle) / 45.0 + 0.5, 0.5, 1.0))
            else:
                dist_to_edge = min(abs(angle - bent), abs(extended - angle))
                margins.append(clamp(0.5 - (dist_to_edge / span) * 0.3, 0.2, 0.5))

        ti_ratio = metrics["thumb_index_ratio"]
        if ti_ratio < self.config.thumb_index_pinch_ratio:
            self._pinch_index_active = True
        elif ti_ratio >= self.config.thumb_index_release_ratio:
            self._pinch_index_active = False

        confidence = sum(margins) / len(margins) if margins else 0.0
        return dict(self._finger_states), self._pinch_index_active, confidence

    def _classify_from_states(
        self,
        fingers: dict[str, bool],
        pinch_ti: bool,
        thumb_locked: bool | None = None,
    ) -> GestureType:
        """Mutually exclusive pose classification matching original main.py gestures + Thumb-Lock."""
        idx = fingers["index"]
        mid = fingers["middle"]
        ring = fingers["ring"]
        pinky = fingers["pinky"]
        is_thumb_locked = self._thumb_locked if thumb_locked is None else thumb_locked

        # 1. Explicit Scroll (Peace sign: Index + Middle up, Ring + Pinky down)
        if idx and mid and not ring and not pinky and not (pinch_ti and not is_thumb_locked):
            return GestureType.SCROLL

        # 2. Thumb-Index Pinch -> Drag/Move (requires Index not tightly folded)
        if pinch_ti and idx and not is_thumb_locked:
            return GestureType.MOVE

        # 3. Original main.py Right Click: Index extended, Middle folded.
        #    When Thumb-Lock is active, cursor is frozen so any idx=1, mid=0 triggers RIGHT_CLICK.
        #    When Thumb-Open, require ring or pinky extended so 1-finger Index Point stays MOVE.
        if idx and not mid and (is_thumb_locked or ring or pinky):
            return GestureType.RIGHT_CLICK

        # 4. Original main.py Left Click: Index folded, Middle extended (thumb-independent)
        if not idx and mid:
            return GestureType.LEFT_CLICK

        # 5. Screenshot (Pinky out / Shaka: Index, Middle, Ring folded; Pinky up)
        if not idx and not mid and not ring and pinky:
            return GestureType.SCREENSHOT

        # 6. Original main.py Double Click: Index folded, Middle folded (Closed Fist)
        if not idx and not mid and not ring and not pinky:
            return GestureType.DOUBLE_CLICK

        # 7. Default Cursor Movement (Open Hand or 1-finger Index Point when Thumb Open)
        if idx and ((mid and ring and pinky) or (not mid and not ring and not pinky)):
            return GestureType.MOVE

        return GestureType.NONE

    def classify(
        self, landmarks: Sequence[Point2D]
    ) -> tuple[GestureType, dict[str, float]]:
        """Classify a 21-landmark hand pose into a raw GestureType using current thresholds."""
        if len(landmarks) < 21:
            return GestureType.NONE, {}

        m = self.compute_metrics(landmarks)
        fingers = {
            "index": m["index_angle"] >= self.config.angle_extended_threshold,
            "middle": m["middle_angle"] >= self.config.angle_extended_threshold,
            "ring": m["ring_angle"] >= self.config.angle_extended_threshold,
            "pinky": m["pinky_angle"] >= self.config.angle_extended_threshold,
        }
        pinch_ti = m["thumb_index_ratio"] < self.config.thumb_index_pinch_ratio
        sens = clamp(self.config.thumb_lock_sensitivity, 0.5, 1.5)
        enter_ratio = clamp(self.config.thumb_lock_enter_ratio * sens, 0.4, 1.35)
        thumb_locked = (
            self.config.thumb_lock_enabled and m["thumb_palm_ratio"] <= enter_ratio
        )
        return self._classify_from_states(fingers, pinch_ti, thumb_locked=thumb_locked), m

    def _build_debug_info(
        self,
        gesture: GestureType,
        metrics: dict[str, float],
        fingers: dict[str, bool],
        pinch_ti: bool,
        confidence: float,
        tracking_ok: bool,
        dispatched: bool = False,
        now: float | None = None,
        rejection_reason: str = "",
    ) -> GestureDebugInfo:
        required = max(1, self.config.debounce_frames)
        rc_candidate = self._candidate == GestureType.RIGHT_CLICK or gesture == GestureType.RIGHT_CLICK
        rc_streak = self._streak if self._candidate == GestureType.RIGHT_CLICK else 0
        rc_progress = f"{min(rc_streak, required)}/{required}"
        ts = time.monotonic() if now is None else now
        rc_cooldown = self.config.cooldowns.get(GestureType.RIGHT_CLICK.value, 0.0)
        rc_last = self._last_trigger_time.get(GestureType.RIGHT_CLICK, float("-inf"))
        rc_remaining = max(0.0, rc_cooldown - (ts - rc_last))
        return GestureDebugInfo(
            detected_gesture=gesture.value,
            state=self._state.value,
            finger_states=dict(fingers),
            thumb_index_distance=metrics.get("thumb_index_distance", 0.0),
            thumb_index_ratio=metrics.get("thumb_index_ratio", 1.0),
            thumb_palm_ratio=metrics.get("thumb_palm_ratio", 1.3),
            thumb_angle=metrics.get("thumb_angle", 180.0),
            thumb_locked=self._thumb_locked,
            pinch_index_active=pinch_ti,
            right_click_candidate=rc_candidate,
            right_click_debounce_progress=rc_progress,
            right_click_cooldown_remaining=rc_remaining,
            right_click_dispatched=dispatched and gesture == GestureType.RIGHT_CLICK,
            rejection_reason=rejection_reason,
            confidence=confidence,
            scroll_gesture_detected=(gesture == GestureType.SCROLL),
            scroll_active=self._scroll_active,
            scroll_raw_delta=self._last_scroll_raw,
            scroll_filtered_delta=self._last_scroll_filtered,
            scroll_output=self._last_scroll_output,
            scroll_dispatched=dispatched and gesture == GestureType.SCROLL,
            scroll_sensitivity=self.config.scroll_sensitivity,
            drag_active=self._is_dragging,
            tracking_ok=tracking_ok,
        )

    def _update_scroll(
        self, landmarks: Sequence[Point2D], metrics: dict[str, float]
    ) -> GestureEvent:
        """Process scroll mode entry, relative motion, deadzone, and responsive smoothing."""
        self._scroll_miss_streak = 0
        if self._candidate == GestureType.SCROLL:
            self._streak += 1
        else:
            self._candidate = GestureType.SCROLL
            self._streak = 1
            self._latched_gesture = None

        anchor = landmarks[9]
        required = max(1, self.config.scroll_debounce_frames)
        if self._streak < required:
            self._scroll_anchor = anchor
            self._state = (
                DetectorState.THUMB_LOCKED
                if self._thumb_locked
                else DetectorState.CURSOR
            )
            return GestureEvent(
                gesture=GestureType.SCROLL,
                triggered=False,
                metrics=metrics,
            )

        self._state = DetectorState.SCROLL
        if not self._scroll_active:
            self._scroll_active = True
            self._scroll_ema_dx = 0.0
            self._scroll_ema_dy = 0.0
            if self._scroll_anchor is None:
                self._scroll_anchor = anchor
                self._last_scroll_raw = (0.0, 0.0)
                self._last_scroll_filtered = (0.0, 0.0)
                self._last_scroll_output = (0.0, 0.0)
                return GestureEvent(
                    gesture=GestureType.SCROLL,
                    triggered=False,
                    scroll_delta=(0.0, 0.0),
                    metrics=metrics,
                )

        assert self._scroll_anchor is not None
        raw_dx = anchor[0] - self._scroll_anchor[0]
        raw_dy = anchor[1] - self._scroll_anchor[1]
        self._last_scroll_raw = (raw_dx, -raw_dy)

        deadzone = max(0.0, self.config.scroll_deadzone)
        eff_dy = -raw_dy if abs(raw_dy) >= deadzone else 0.0
        eff_dx = (
            raw_dx
            if (self.config.scroll_horizontal_enabled and abs(raw_dx) >= deadzone)
            else 0.0
        )

        # Only advance anchor along axes that exceeded deadzone so slow moves accumulate!
        new_ax = anchor[0] if abs(raw_dx) >= deadzone else self._scroll_anchor[0]
        new_ay = anchor[1] if abs(raw_dy) >= deadzone else self._scroll_anchor[1]
        self._scroll_anchor = (new_ax, new_ay)

        alpha = max(0.05, min(1.0, self.config.scroll_smoothing))
        # Snap EMA on direction reversal or stop so there is zero buffering/lag.
        if eff_dx == 0.0:
            self._scroll_ema_dx = 0.0
        elif eff_dx * self._scroll_ema_dx < 0.0:
            self._scroll_ema_dx = eff_dx
        else:
            self._scroll_ema_dx = alpha * eff_dx + (1.0 - alpha) * self._scroll_ema_dx

        if eff_dy == 0.0:
            self._scroll_ema_dy = 0.0
        elif eff_dy * self._scroll_ema_dy < 0.0:
            self._scroll_ema_dy = eff_dy
        else:
            self._scroll_ema_dy = alpha * eff_dy + (1.0 - alpha) * self._scroll_ema_dy

        self._last_scroll_filtered = (self._scroll_ema_dx, self._scroll_ema_dy)

        gain = self.config.scroll_speed * max(0.1, self.config.scroll_sensitivity)
        boost_x = 1.0 + min(abs(self._scroll_ema_dx) * 6.0, 1.5)
        boost_y = 1.0 + min(abs(self._scroll_ema_dy) * 6.0, 1.5)
        out_dx = self._scroll_ema_dx * gain * boost_x if self._scroll_ema_dx != 0.0 else 0.0
        out_dy = self._scroll_ema_dy * gain * boost_y if self._scroll_ema_dy != 0.0 else 0.0
        self._last_scroll_output = (out_dx, out_dy)

        triggered = (out_dx != 0.0) or (out_dy != 0.0)
        return GestureEvent(
            gesture=GestureType.SCROLL,
            triggered=triggered,
            scroll_delta=(out_dx, out_dy),
            metrics=metrics,
        )

    def _update_move_or_drag(
        self,
        observation: HandObservation,
        pinch_ti: bool,
        now: float,
        metrics: dict[str, float],
    ) -> GestureEvent:
        """Handle cursor movement (suppressed if Thumb-Locked) and pinch-hold drag."""
        self._candidate = GestureType.MOVE
        self._streak = 1
        self._latched_gesture = None

        if self._is_dragging:
            self._state = DetectorState.DRAG
            return GestureEvent(
                gesture=GestureType.DRAG_MOVE,
                triggered=True,
                cursor_pos=observation.index_finger_tip,
                metrics=metrics,
            )

        # Priority 4: Thumb-Lock freezes cursor at its last position.
        if self._thumb_locked:
            self._pinch_start_time = None
            self._state = DetectorState.THUMB_LOCKED
            return GestureEvent(
                gesture=GestureType.MOVE,
                triggered=False,
                cursor_pos=None,
                metrics=metrics,
            )

        if not pinch_ti:
            self._pinch_start_time = None
            self._state = DetectorState.CURSOR
            return GestureEvent(
                gesture=GestureType.MOVE,
                triggered=True,
                cursor_pos=observation.index_finger_tip,
                metrics=metrics,
            )

        if self._pinch_start_time is None:
            self._pinch_start_time = now
            self._state = DetectorState.CURSOR
            return GestureEvent(
                gesture=GestureType.MOVE,
                triggered=True,
                cursor_pos=observation.index_finger_tip,
                metrics=metrics,
            )

        held_for = now - self._pinch_start_time
        if self.config.drag_enabled and held_for >= self.config.drag_hold_duration_s:
            self._is_dragging = True
            self._state = DetectorState.DRAG
            return GestureEvent(
                gesture=GestureType.DRAG_START,
                triggered=True,
                cursor_pos=observation.index_finger_tip,
                metrics=metrics,
            )

        self._state = DetectorState.CURSOR
        return GestureEvent(
            gesture=GestureType.MOVE,
            triggered=True,
            cursor_pos=observation.index_finger_tip,
            metrics=metrics,
        )

    def update(
        self,
        observation: HandObservation | None,
        timestamp: float | None = None,
    ) -> GestureEvent:
        """Advance the 6-level priority gesture state machine and return a GestureEvent."""
        # Priority 1: Tracking loss & safety reset
        if observation is None or len(observation.landmarks) < 21:
            was_dragging = self._is_dragging
            self.reset()
            dbg = GestureDebugInfo(
                detected_gesture=GestureType.DRAG_END.value
                if was_dragging
                else GestureType.NONE.value,
                state=DetectorState.IDLE.value,
                tracking_ok=False,
            )
            if was_dragging:
                return GestureEvent(
                    gesture=GestureType.DRAG_END, triggered=True, debug_info=dbg
                )
            return GestureEvent(
                gesture=GestureType.NONE, triggered=False, debug_info=dbg
            )

        now = time.monotonic() if timestamp is None else timestamp
        metrics = self.compute_metrics(observation.landmarks)
        fingers, pinch_ti, confidence = self._apply_hysteresis(metrics)

        # Priority 2: Active drag (ends immediately when thumb-index pinch is released)
        if self._is_dragging:
            if not pinch_ti:
                self._is_dragging = False
                self._pinch_start_time = None
                self._state = (
                    DetectorState.THUMB_LOCKED
                    if self._thumb_locked
                    else DetectorState.CURSOR
                )
                dbg = self._build_debug_info(
                    GestureType.DRAG_END, metrics, fingers, pinch_ti, confidence, True
                )
                return GestureEvent(
                    gesture=GestureType.DRAG_END,
                    triggered=True,
                    metrics=metrics,
                    debug_info=dbg,
                )
            ev = self._update_move_or_drag(observation, True, now, metrics)
            ev.debug_info = self._build_debug_info(
                ev.gesture, metrics, fingers, pinch_ti, confidence, True
            )
            return ev

        # Update Thumb-Lock state (Priority 4), evaluated before pose classification
        self._update_thumb_lock(metrics)
        raw_gesture = self._classify_from_states(fingers, pinch_ti)

        # Priority 3: Active scroll (works even when thumb is folded; exits cleanly)
        if self._scroll_active and raw_gesture != GestureType.SCROLL:
            self._scroll_miss_streak += 1
            if self._scroll_miss_streak < max(1, self.config.scroll_exit_frames):
                self._state = DetectorState.SCROLL
                dbg = self._build_debug_info(
                    GestureType.SCROLL, metrics, fingers, pinch_ti, confidence, True
                )
                return GestureEvent(
                    gesture=GestureType.SCROLL,
                    triggered=False,
                    scroll_delta=(0.0, 0.0),
                    metrics=metrics,
                    debug_info=dbg,
                )
            self._reset_scroll()
            self._candidate = GestureType.NONE
            self._streak = 0
            self._latched_gesture = None

        if raw_gesture == GestureType.SCROLL:
            self._pinch_start_time = None
            ev = self._update_scroll(observation.landmarks, metrics)
            ev.debug_info = self._build_debug_info(
                ev.gesture,
                metrics,
                fingers,
                pinch_ti,
                confidence,
                True,
                dispatched=ev.triggered,
                now=now,
            )
            return ev

        # Priority 6: Cursor movement (suppressed inside _update_move_or_drag if Thumb-Locked)
        if raw_gesture == GestureType.MOVE:
            self._reset_scroll()
            ev = self._update_move_or_drag(observation, pinch_ti, now, metrics)
            ev.debug_info = self._build_debug_info(
                ev.gesture, metrics, fingers, pinch_ti, confidence, True
            )
            return ev

        self._pinch_start_time = None
        self._reset_scroll()

        if raw_gesture == GestureType.NONE:
            self._candidate = GestureType.NONE
            self._streak = 0
            self._latched_gesture = None
            self._state = (
                DetectorState.THUMB_LOCKED
                if self._thumb_locked
                else DetectorState.IDLE
            )
            dbg = self._build_debug_info(
                GestureType.NONE, metrics, fingers, pinch_ti, confidence, True
            )
            return GestureEvent(
                gesture=GestureType.NONE,
                triggered=False,
                metrics=metrics,
                debug_info=dbg,
            )

        # Priority 5: Discrete click & screenshot actions (work whether thumb is open or locked)
        self._state = DetectorState.CLICK_PENDING
        if raw_gesture == self._candidate:
            self._streak += 1
        else:
            self._candidate = raw_gesture
            self._streak = 1
            self._latched_gesture = None

        if self._latched_gesture == raw_gesture:
            dbg = self._build_debug_info(
                raw_gesture,
                metrics,
                fingers,
                pinch_ti,
                confidence,
                True,
                now=now,
                rejection_reason="latched (release pose to repeat)",
            )
            return GestureEvent(
                gesture=raw_gesture,
                triggered=False,
                metrics=metrics,
                debug_info=dbg,
            )

        required_frames = max(1, self.config.debounce_frames)
        if self._streak < required_frames:
            dbg = self._build_debug_info(
                raw_gesture,
                metrics,
                fingers,
                pinch_ti,
                confidence,
                True,
                now=now,
                rejection_reason=f"debouncing ({self._streak}/{required_frames})",
            )
            return GestureEvent(
                gesture=raw_gesture,
                triggered=False,
                metrics=metrics,
                debug_info=dbg,
            )

        cooldown = self.config.cooldowns.get(raw_gesture.value, 0.0)
        last_time = self._last_trigger_time.get(raw_gesture, float("-inf"))
        if (now - last_time) < cooldown:
            rem = max(0.0, cooldown - (now - last_time))
            dbg = self._build_debug_info(
                raw_gesture,
                metrics,
                fingers,
                pinch_ti,
                confidence,
                True,
                now=now,
                rejection_reason=f"cooldown ({rem:.2f}s remaining)",
            )
            return GestureEvent(
                gesture=raw_gesture,
                triggered=False,
                metrics=metrics,
                debug_info=dbg,
            )

        self._last_trigger_time[raw_gesture] = now
        self._latched_gesture = raw_gesture
        dbg = self._build_debug_info(
            raw_gesture,
            metrics,
            fingers,
            pinch_ti,
            confidence,
            True,
            dispatched=True,
            now=now,
        )
        return GestureEvent(
            gesture=raw_gesture,
            triggered=True,
            metrics=metrics,
            debug_info=dbg,
        )
