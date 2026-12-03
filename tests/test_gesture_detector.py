"""Unit tests for gesture classification, debouncing, latching, and cooldowns."""

from virtual_mouse.config import GestureConfig
from virtual_mouse.gesture_detector import GestureDetector, GestureType
from virtual_mouse.hand_tracker import HandObservation


def _make_pose(
    *,
    index_bent: bool = False,
    middle_bent: bool = False,
    ring_bent: bool = False,
    pinky_bent: bool = False,
    pinch_ti: bool = False,
    pinch_tm: bool = False,
    scale: float = 1.0,
) -> HandObservation:
    """Build a synthetic 21-landmark hand pose with controllable angles & tip pinches."""
    lms = [(0.5, 0.5)] * 21
    # Palm reference: wrist (0) to middle MCP (9) = 0.2 * scale
    lms[0] = (0.5, 0.5 + 0.2 * scale)
    lms[9] = (0.5, 0.5)

    def _set_finger(mcp: int, pip: int, tip: int, x_off: float, bent: bool) -> None:
        lms[mcp] = (0.5 + x_off * scale, 0.5)
        lms[pip] = (0.5 + x_off * scale, 0.5 - 0.1 * scale)
        lms[tip] = (
            (0.5 + (x_off + 0.02) * scale, 0.5)
            if bent
            else (0.5 + x_off * scale, 0.5 - 0.2 * scale)
        )

    _set_finger(5, 6, 8, -0.05, index_bent)
    _set_finger(9, 10, 12, 0.00, middle_bent)
    _set_finger(13, 14, 16, 0.05, ring_bent)
    _set_finger(17, 18, 20, 0.10, pinky_bent)

    if pinch_ti:
        lms[4] = (lms[8][0] - 0.02 * scale, lms[8][1])
    elif pinch_tm:
        lms[4] = (lms[12][0] + 0.04 * scale, lms[12][1])
    else:
        lms[4] = (0.5 - 0.20 * scale, 0.5)

    return HandObservation(landmarks=lms, index_finger_tip=lms[8])


def test_classify_all_core_gestures():
    detector = GestureDetector()
    # Default cursor move: open hand or 1-finger index point
    assert detector.classify(_make_pose().landmarks)[0] == GestureType.MOVE
    assert (
        detector.classify(
            _make_pose(middle_bent=True, ring_bent=True, pinky_bent=True).landmarks
        )[0]
        == GestureType.MOVE
    )
    # Left click: index folded, middle extended
    assert detector.classify(_make_pose(index_bent=True).landmarks)[0] == GestureType.LEFT_CLICK
    # Right click (original main.py): index extended, middle folded
    assert detector.classify(_make_pose(middle_bent=True).landmarks)[0] == GestureType.RIGHT_CLICK
    # Double click: closed fist
    assert (
        detector.classify(
            _make_pose(
                index_bent=True, middle_bent=True, ring_bent=True, pinky_bent=True
            ).landmarks
        )[0]
        == GestureType.DOUBLE_CLICK
    )
    # Screenshot: pinky out (shaka)
    assert (
        detector.classify(
            _make_pose(
                index_bent=True, middle_bent=True, ring_bent=True, pinky_bent=False
            ).landmarks
        )[0]
        == GestureType.SCREENSHOT
    )


def test_classification_is_scale_invariant():
    detector = GestureDetector()
    for scale in (0.4, 1.0, 1.8):
        g, _ = detector.classify(_make_pose(index_bent=True, scale=scale).landmarks)
        assert g == GestureType.LEFT_CLICK


def test_debounce_latch_and_cooldown_prevent_repeated_clicks():
    cfg = GestureConfig(
        debounce_frames=2,
        cooldowns={"left_click": 0.5, "right_click": 0.5, "double_click": 0.5, "screenshot": 1.0},
    )
    detector = GestureDetector(cfg)
    click_pose = _make_pose(index_bent=True)
    move_pose = _make_pose()

    # Frame 1: debounce not yet met
    ev1 = detector.update(click_pose, timestamp=1.00)
    assert ev1.gesture == GestureType.LEFT_CLICK
    assert ev1.triggered is False

    # Frame 2: debounce met -> fires once
    ev2 = detector.update(click_pose, timestamp=1.03)
    assert ev2.triggered is True

    # Frames 3..10 while held (even past cooldown): latched -> must NOT re-trigger
    for i in range(8):
        ev_held = detector.update(click_pose, timestamp=1.10 + i * 0.2)
        assert ev_held.triggered is False

    # Release to MOVE, then immediately try clicking again before cooldown (1.03 + 0.5 = 1.53)
    detector.update(move_pose, timestamp=1.20)
    detector.update(click_pose, timestamp=1.25)
    ev_early = detector.update(click_pose, timestamp=1.30)
    assert ev_early.triggered is False

    # After cooldown expires and released, clicking again triggers once
    detector.update(move_pose, timestamp=1.60)
    detector.update(click_pose, timestamp=1.65)
    ev_after = detector.update(click_pose, timestamp=1.70)
    assert ev_after.triggered is True
