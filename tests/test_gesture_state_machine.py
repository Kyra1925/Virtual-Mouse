"""Comprehensive audit tests for the redesigned mutually exclusive gesture state machine."""

from __future__ import annotations

from virtual_mouse.config import GestureConfig
from virtual_mouse.gesture_detector import DetectorState, GestureDetector, GestureType
from virtual_mouse.hand_tracker import HandObservation


def _pose(
    *,
    index_angle: float = 175.0,
    middle_angle: float = 175.0,
    ring_angle: float = 175.0,
    pinky_angle: float = 175.0,
    ti_ratio: float = 0.90,
    tm_ratio: float = 0.90,
    anchor: tuple[float, float] = (0.5, 0.5),
) -> HandObservation:
    """Build a 21-landmark observation with exact joint angles and palm-relative pinch ratios."""
    import math

    ax, ay = anchor
    palm = 0.20
    lms = [(ax, ay)] * 21
    lms[0] = (ax, ay + palm)
    lms[9] = (ax, ay)

    def _place_finger(mcp: int, pip: int, tip: int, x_off: float, angle_deg: float) -> None:
        mx, my = ax + x_off, ay
        px, py = mx, my - 0.10
        # Angle ABC where A=(mx, my), B=(px, py). Segment BA points +Y (downward).
        # Extending straight up = 180 deg -> tip at (px, py - 0.10).
        theta = math.radians(180.0 - angle_deg)
        tx = px + 0.10 * math.sin(theta)
        ty = py - 0.10 * math.cos(theta)
        lms[mcp] = (mx, my)
        lms[pip] = (px, py)
        lms[tip] = (tx, ty)

    _place_finger(5, 6, 8, -0.05, index_angle)
    _place_finger(9, 10, 12, 0.00, middle_angle)
    _place_finger(13, 14, 16, 0.05, ring_angle)
    _place_finger(17, 18, 20, 0.10, pinky_angle)

    if ti_ratio < tm_ratio:
        lms[4] = (lms[8][0] - ti_ratio * palm, lms[8][1])
    else:
        lms[4] = (lms[12][0] + tm_ratio * palm, lms[12][1])

    return HandObservation(landmarks=lms, index_finger_tip=lms[8])


def test_every_individual_gesture_fires_cleanly() -> None:
    cfg = GestureConfig(debounce_frames=2, scroll_debounce_frames=2, drag_hold_duration_s=0.3)
    det = GestureDetector(cfg)

    # 1. Cursor movement (Open hand & 1-finger index point)
    ev_open = det.update(_pose(), timestamp=1.0)
    assert ev_open.gesture == GestureType.MOVE and ev_open.triggered is True
    assert det.state == DetectorState.CURSOR

    ev_point = det.update(
        _pose(middle_angle=30.0, ring_angle=30.0, pinky_angle=30.0), timestamp=1.03
    )
    assert ev_point.gesture == GestureType.MOVE and ev_point.triggered is True

    # 2. Left click (Index folded, Middle extended)
    det.update(_pose(index_angle=30.0), timestamp=1.10)
    ev_lc = det.update(_pose(index_angle=30.0), timestamp=1.13)
    assert ev_lc.gesture == GestureType.LEFT_CLICK and ev_lc.triggered is True

    # 3. Right click (original main.py: Index extended, Middle folded)
    rc_pose = _pose(middle_angle=30.0)
    det.update(rc_pose, timestamp=1.20)
    ev_rc = det.update(rc_pose, timestamp=1.23)
    assert ev_rc.gesture == GestureType.RIGHT_CLICK and ev_rc.triggered is True

    # 4. Double click (Closed fist)
    fist = _pose(index_angle=30.0, middle_angle=30.0, ring_angle=30.0, pinky_angle=30.0)
    det.update(fist, timestamp=1.30)
    ev_dc = det.update(fist, timestamp=1.33)
    assert ev_dc.gesture == GestureType.DOUBLE_CLICK and ev_dc.triggered is True

    # 5. Screenshot (Pinky out / Shaka)
    shaka = _pose(index_angle=30.0, middle_angle=30.0, ring_angle=30.0, pinky_angle=170.0)
    det.update(shaka, timestamp=1.40)
    ev_ss = det.update(shaka, timestamp=1.43)
    assert ev_ss.gesture == GestureType.SCREENSHOT and ev_ss.triggered is True

    # 6. Scroll (Peace sign)
    peace = _pose(ring_angle=30.0, pinky_angle=30.0)
    det.update(peace, timestamp=1.50)
    ev_sc = det.update(peace, timestamp=1.53)
    assert ev_sc.gesture == GestureType.SCROLL
    assert det.is_scrolling is True

    # 7-9. Drag start, drag move, drag end
    det.reset()
    pinch = _pose(ti_ratio=0.20)
    det.update(pinch, timestamp=2.00)
    ev_ds = det.update(pinch, timestamp=2.35)
    assert ev_ds.gesture == GestureType.DRAG_START and ev_ds.triggered is True
    ev_dm = det.update(_pose(ti_ratio=0.20, anchor=(0.6, 0.6)), timestamp=2.40)
    assert ev_dm.gesture == GestureType.DRAG_MOVE and ev_dm.triggered is True
    ev_de = det.update(_pose(ti_ratio=0.80), timestamp=2.45)
    assert ev_de.gesture == GestureType.DRAG_END and ev_de.triggered is True


def test_cursor_to_scroll_and_scroll_to_cursor_transitions() -> None:
    cfg = GestureConfig(scroll_debounce_frames=2, scroll_exit_frames=2)
    det = GestureDetector(cfg)

    # Start in default cursor mode
    ev = det.update(_pose(), timestamp=1.0)
    assert ev.gesture == GestureType.MOVE
    assert not det.is_scrolling

    # Transition to Peace sign -> enters scroll after debounce
    peace0 = _pose(ring_angle=30.0, pinky_angle=30.0, anchor=(0.5, 0.5))
    peace1 = _pose(ring_angle=30.0, pinky_angle=30.0, anchor=(0.5, 0.42))
    det.update(peace0, timestamp=1.05)
    det.update(peace0, timestamp=1.08)
    assert det.is_scrolling is True
    assert det.state == DetectorState.SCROLL

    ev_scroll = det.update(peace1, timestamp=1.11)
    assert ev_scroll.triggered is True
    assert ev_scroll.scroll_delta is not None and ev_scroll.scroll_delta[1] > 0

    # Release to Open Hand -> exits scroll reliably within scroll_exit_frames
    det.update(_pose(), timestamp=1.14)
    ev_back = det.update(_pose(), timestamp=1.17)
    assert det.is_scrolling is False
    assert ev_back.gesture == GestureType.MOVE
    assert det.state == DetectorState.CURSOR


def test_pinch_hysteresis_and_angle_false_positive_prevention() -> None:
    cfg = GestureConfig(
        angle_bent_threshold=65.0,
        angle_extended_threshold=115.0,
        thumb_index_pinch_ratio=0.35,
        thumb_index_release_ratio=0.45,
        drag_hold_duration_s=0.20,
    )
    det = GestureDetector(cfg)

    # Enter pinch at 0.30 (< 0.35)
    det.update(_pose(ti_ratio=0.30), timestamp=1.00)
    ev_drag = det.update(_pose(ti_ratio=0.30), timestamp=1.25)
    assert ev_drag.gesture == GestureType.DRAG_START

    # Ratio rises to 0.40 (in hysteresis band [0.35, 0.45]) -> must stay dragging!
    ev_hold = det.update(_pose(ti_ratio=0.40), timestamp=1.30)
    assert ev_hold.gesture == GestureType.DRAG_MOVE
    assert det.is_dragging is True

    # Ratio rises to 0.48 (>= 0.45) -> exits pinch and ends drag
    ev_rel = det.update(_pose(ti_ratio=0.48), timestamp=1.35)
    assert ev_rel.gesture == GestureType.DRAG_END
    assert det.is_dragging is False

    # Angle hysteresis: Open hand (170°), then ring/pinky dip to 85° (inside [65, 115] deadband)
    # Must NOT falsely enter SCROLL!
    det.update(_pose(), timestamp=2.00)
    for i in range(5):
        ev_deadband = det.update(
            _pose(ring_angle=85.0, pinky_angle=85.0), timestamp=2.05 + i * 0.03
        )
        assert ev_deadband.gesture == GestureType.MOVE
        assert det.is_scrolling is False


def test_accidental_click_prevention_during_transitions() -> None:
    cfg = GestureConfig(debounce_frames=3)
    det = GestureDetector(cfg)

    # Moving cursor with open hand
    det.update(_pose(), timestamp=1.00)

    # User transitions to Closed Fist (double_click), but index bends 1 frame early
    det.update(_pose(index_angle=30.0), timestamp=1.03)  # 1 transient left_click frame
    det.update(_pose(index_angle=30.0, middle_angle=30.0, ring_angle=30.0, pinky_angle=30.0), timestamp=1.06)
    ev2 = det.update(_pose(index_angle=30.0, middle_angle=30.0, ring_angle=30.0, pinky_angle=30.0), timestamp=1.09)
    ev3 = det.update(_pose(index_angle=30.0, middle_angle=30.0, ring_angle=30.0, pinky_angle=30.0), timestamp=1.12)

    # Left click must NEVER have fired; double_click fires cleanly on 3rd fist frame
    assert ev2.triggered is False
    assert ev3.gesture == GestureType.DOUBLE_CLICK and ev3.triggered is True


def test_conflicting_gestures_drag_and_scroll_never_overlap() -> None:
    cfg = GestureConfig(drag_hold_duration_s=0.20, scroll_debounce_frames=2)
    det = GestureDetector(cfg)

    # Start drag
    det.update(_pose(ti_ratio=0.20), timestamp=1.00)
    ev_ds = det.update(_pose(ti_ratio=0.20), timestamp=1.25)
    assert ev_ds.gesture == GestureType.DRAG_START
    assert det.is_dragging is True

    # Even if ring & pinky fold into a peace-like pose while pinch is held, scroll must NOT activate
    for i in range(4):
        ev = det.update(
            _pose(ring_angle=30.0, pinky_angle=30.0, ti_ratio=0.20),
            timestamp=1.30 + i * 0.03,
        )
        assert ev.gesture == GestureType.DRAG_MOVE
        assert det.is_scrolling is False


def test_tracking_loss_and_state_reset() -> None:
    cfg = GestureConfig(drag_hold_duration_s=0.20, scroll_debounce_frames=2)
    det = GestureDetector(cfg)

    # Enter scroll, then lose tracking -> scroll resets immediately
    peace = _pose(ring_angle=30.0, pinky_angle=30.0)
    det.update(peace, timestamp=1.00)
    det.update(peace, timestamp=1.03)
    assert det.is_scrolling is True

    ev_lost = det.update(None, timestamp=1.06)
    assert ev_lost.gesture == GestureType.NONE
    assert det.is_scrolling is False
    assert det.state == DetectorState.IDLE
    assert ev_lost.debug_info.tracking_ok is False

    # Enter drag, then lose tracking -> emits DRAG_END and resets state
    det.update(_pose(ti_ratio=0.20), timestamp=2.00)
    det.update(_pose(ti_ratio=0.20), timestamp=2.25)
    assert det.is_dragging is True

    ev_drag_lost = det.update(None, timestamp=2.30)
    assert ev_drag_lost.gesture == GestureType.DRAG_END
    assert ev_drag_lost.triggered is True
    assert det.is_dragging is False
    assert det.state == DetectorState.IDLE
