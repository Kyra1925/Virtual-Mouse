"""Automated tests for Thumb-Lock Mode, handedness, priority, and cursor smoothness."""

from __future__ import annotations

import math

import numpy as np
from pynput.mouse import Button

from virtual_mouse.config import EngineConfig, GestureConfig, MouseConfig
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.geometry import OneEuroFilter
from virtual_mouse.gesture_detector import DetectorState, GestureDetector, GestureType
from virtual_mouse.hand_tracker import HandObservation
from virtual_mouse.mouse_controller import MouseController


def _hand(
    *,
    handedness: str = "right",
    thumb_folded: bool = False,
    thumb_pinch_ti: bool = False,
    index_angle: float = 175.0,
    middle_angle: float = 175.0,
    ring_angle: float = 175.0,
    pinky_angle: float = 175.0,
    anchor: tuple[float, float] = (0.5, 0.5),
) -> HandObservation:
    """Build a left- or right-hand 21-landmark pose with controllable thumb-lock state."""
    ax, ay = anchor
    palm = 0.20
    sign = 1.0 if handedness == "right" else -1.0
    lms = [(ax, ay)] * 21
    lms[0] = (ax, ay + palm)
    lms[9] = (ax, ay)

    def _finger(mcp: int, pip: int, tip: int, x_off: float, angle_deg: float) -> None:
        mx, my = ax + sign * x_off, ay
        px, py = mx, my - 0.10
        theta = math.radians(180.0 - angle_deg)
        tx = px + 0.10 * math.sin(theta) * sign
        ty = py - 0.10 * math.cos(theta)
        lms[mcp] = (mx, my)
        lms[pip] = (px, py)
        lms[tip] = (tx, ty)

    _finger(5, 6, 8, -0.05, index_angle)
    _finger(9, 10, 12, 0.00, middle_angle)
    _finger(13, 14, 16, 0.05, ring_angle)
    _finger(17, 18, 20, 0.10, pinky_angle)

    # Palm width dist(5, 17) = 0.15.
    # Open thumb: tip outside index MCP -> dist(4, 17) / 0.15 >= 1.33 (> 1.12 exit ratio).
    # Folded thumb: tip tucked toward ring/pinky MCP -> dist(4, 17) / 0.15 <= 0.67 (< 0.95 enter ratio).
    if thumb_pinch_ti:
        lms[4] = (lms[8][0] - sign * 0.02, lms[8][1])
    elif thumb_folded:
        lms[4] = (ax + sign * 0.02, ay + 0.04)
    else:
        lms[4] = (ax - sign * 0.10, ay + 0.02)

    return HandObservation(landmarks=lms, index_finger_tip=lms[8])


class _RecordingMouseBackend:
    def __init__(self) -> None:
        self.position = (500, 500)
        self.clicks: list[tuple[Button, int]] = []
        self.scrolls: list[tuple[int, int]] = []
        self.presses: list[Button] = []
        self.releases: list[Button] = []

    def click(self, button: Button, count: int) -> None:
        self.clicks.append((button, count))

    def scroll(self, dx: int, dy: int) -> None:
        self.scrolls.append((dx, dy))

    def press(self, button: Button) -> None:
        self.presses.append(button)

    def release(self, button: Button) -> None:
        self.releases.append(button)


def test_thumb_open_and_closed_with_hysteresis_and_debounce() -> None:
    cfg = GestureConfig(thumb_lock_debounce_frames=3)
    det = GestureDetector(cfg)

    # Start with thumb open -> cursor active
    ev = det.update(_hand(thumb_folded=False), timestamp=1.00)
    assert ev.gesture == GestureType.MOVE and ev.triggered is True
    assert det.is_thumb_locked is False

    # 2 frames of folded thumb (< 3 debounce) -> must NOT lock yet (no flicker)
    det.update(_hand(thumb_folded=True), timestamp=1.03)
    ev2 = det.update(_hand(thumb_folded=True), timestamp=1.06)
    assert det.is_thumb_locked is False
    assert ev2.triggered is True

    # 3rd frame of folded thumb -> locks cursor!
    ev3 = det.update(_hand(thumb_folded=True), timestamp=1.09)
    assert det.is_thumb_locked is True
    assert det.state == DetectorState.THUMB_LOCKED
    assert ev3.triggered is False
    assert ev3.cursor_pos is None

    # Re-opening thumb requires 3 frames to unlock
    det.update(_hand(thumb_folded=False), timestamp=1.12)
    det.update(_hand(thumb_folded=False), timestamp=1.15)
    assert det.is_thumb_locked is True
    ev_unlock = det.update(_hand(thumb_folded=False), timestamp=1.18)
    assert det.is_thumb_locked is False
    assert ev_unlock.triggered is True
    assert ev_unlock.cursor_pos is not None


def test_thumb_lock_supports_both_left_and_right_hands() -> None:
    for handedness in ("right", "left"):
        det = GestureDetector(GestureConfig(thumb_lock_debounce_frames=2))
        det.update(_hand(handedness=handedness, thumb_folded=False), timestamp=1.0)
        assert det.is_thumb_locked is False

        det.update(_hand(handedness=handedness, thumb_folded=True), timestamp=1.03)
        det.update(_hand(handedness=handedness, thumb_folded=True), timestamp=1.06)
        assert det.is_thumb_locked is True

        det.update(_hand(handedness=handedness, thumb_folded=False), timestamp=1.09)
        det.update(_hand(handedness=handedness, thumb_folded=False), timestamp=1.12)
        assert det.is_thumb_locked is False


def test_clicks_and_scroll_work_while_thumb_locked_and_cursor_stays_still() -> None:
    cfg = GestureConfig(
        thumb_lock_debounce_frames=2,
        debounce_frames=2,
        scroll_debounce_frames=2,
    )
    backend = _RecordingMouseBackend()
    mc = MouseController(gesture_config=cfg, mouse_backend=backend, screen_size=(1920, 1080))
    det = GestureDetector(cfg)

    # Move cursor to an initial position
    ev_move = det.update(_hand(thumb_folded=False, anchor=(0.5, 0.5)), timestamp=1.0)
    mc.execute_gesture(ev_move, timestamp=1.0)
    locked_pos = backend.position

    # Lock thumb, even while hand translates to (0.8, 0.8) -> cursor MUST NOT move
    det.update(_hand(thumb_folded=True, anchor=(0.7, 0.7)), timestamp=1.03)
    ev_locked = det.update(_hand(thumb_folded=True, anchor=(0.8, 0.8)), timestamp=1.06)
    mc.execute_gesture(ev_locked, timestamp=1.06)
    assert det.is_thumb_locked is True
    assert backend.position == locked_pos

    # Left click while thumb is folded -> fires once, cursor stays at locked_pos
    det.update(_hand(thumb_folded=True, index_angle=30.0, anchor=(0.8, 0.8)), timestamp=1.10)
    ev_lc = det.update(_hand(thumb_folded=True, index_angle=30.0, anchor=(0.8, 0.8)), timestamp=1.13)
    assert ev_lc.gesture == GestureType.LEFT_CLICK and ev_lc.triggered is True
    mc.execute_gesture(ev_lc, timestamp=1.13)
    assert backend.position == locked_pos
    assert (Button.left, 1) in backend.clicks

    # Right click (original main.py: Index extended, Middle folded) while thumb is folded
    det.update(
        _hand(thumb_folded=True, middle_angle=30.0),
        timestamp=1.20,
    )
    ev_rc = det.update(
        _hand(thumb_folded=True, middle_angle=30.0),
        timestamp=1.23,
    )
    assert ev_rc.gesture == GestureType.RIGHT_CLICK and ev_rc.triggered is True
    mc.execute_gesture(ev_rc, timestamp=1.23)
    assert backend.position == locked_pos
    assert (Button.right, 1) in backend.clicks

    # Scroll (Peace sign) while thumb is folded -> scrolls cleanly!
    p0 = _hand(thumb_folded=True, ring_angle=30.0, pinky_angle=30.0, anchor=(0.5, 0.5))
    p1 = _hand(thumb_folded=True, ring_angle=30.0, pinky_angle=30.0, anchor=(0.5, 0.4))
    det.update(p0, timestamp=1.30)
    det.update(p0, timestamp=1.33)
    ev_sc = det.update(p1, timestamp=1.36)
    assert det.is_scrolling is True
    assert ev_sc.triggered is True
    assert ev_sc.scroll_delta is not None and ev_sc.scroll_delta[1] > 0


def test_drag_priority_and_tracking_loss_reset() -> None:
    cfg = GestureConfig(drag_hold_duration_s=0.20, thumb_lock_debounce_frames=2)
    det = GestureDetector(cfg)

    # Start drag via thumb-index pinch
    det.update(_hand(thumb_pinch_ti=True), timestamp=1.00)
    ev_ds = det.update(_hand(thumb_pinch_ti=True), timestamp=1.25)
    assert ev_ds.gesture == GestureType.DRAG_START
    assert det.is_dragging is True

    # Tracking loss resets both drag and thumb-lock
    ev_lost = det.update(None, timestamp=1.30)
    assert ev_lost.gesture == GestureType.DRAG_END and ev_lost.triggered is True
    assert det.is_dragging is False
    assert det.is_thumb_locked is False


def test_cursor_position_preserved_and_no_jump_on_resume() -> None:
    cfg = EngineConfig(
        gesture=GestureConfig(thumb_lock_debounce_frames=1),
        mouse=MouseConfig(jitter_deadzone_px=0.0, smoothing_min_cutoff=0.9, smoothing_beta=0.04),
    )
    backend = _RecordingMouseBackend()
    mc = MouseController(mouse_config=cfg.mouse, gesture_config=cfg.gesture, mouse_backend=backend, screen_size=(1920, 1080))

    class _SeqTracker:
        def __init__(self, seq):
            self.seq = iter(seq)

        def process(self, frame):
            return next(self.seq, None)

        def draw_landmarks(self, frame, obs):
            return None

        def close(self):
            return None

    # Move at (0.3, 0.3) -> lock at (0.8, 0.8) -> unlock at (0.8, 0.8)
    seq = [
        _hand(thumb_folded=False, anchor=(0.3, 0.3)),
        _hand(thumb_folded=True, anchor=(0.8, 0.8)),
        _hand(thumb_folded=False, anchor=(0.8, 0.8)),
    ]
    engine = VirtualMouseEngine(config=cfg, tracker=_SeqTracker(seq), mouse=mc)  # type: ignore[arg-type]
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    engine.process_frame(frame, timestamp=1.00, draw_overlay=False)
    pos_before_lock = backend.position

    engine.process_frame(frame, timestamp=1.03, draw_overlay=False)
    assert backend.position == pos_before_lock

    # On unlock after reset_smoothing, cursor maps cleanly to the new position without lagging from (0.3, 0.3)
    engine.process_frame(frame, timestamp=1.06, draw_overlay=False)
    expected_x, expected_y = mc.map_to_screen(*seq[2].index_finger_tip)  # type: ignore[misc]
    assert abs(backend.position[0] - expected_x) <= 2
    assert abs(backend.position[1] - expected_y) <= 2


def test_one_euro_smoothness_slow_stability_and_fast_responsiveness() -> None:
    filt = OneEuroFilter(min_cutoff=0.9, beta=0.04, d_cutoff=1.0)

    # Slow jittery input (+/- 3 px around 500) -> output variance should be strongly damped
    slow_outputs = []
    for i in range(20):
        jitter = 3.0 if i % 2 == 0 else -3.0
        fx, _ = filt.filter(500.0 + jitter, 500.0, timestamp=1.0 + i * 0.033)
        slow_outputs.append(fx)
    max_deviation = max(abs(x - 500.0) for x in slow_outputs[4:])
    assert max_deviation < 2.2

    # Fast step movement (+400 px) -> responsive catch-up within 3 frames (~100ms)
    last_x = 500.0
    for j in range(3):
        last_x, _ = filt.filter(900.0, 500.0, timestamp=2.0 + j * 0.033)
    assert last_x > 850.0
