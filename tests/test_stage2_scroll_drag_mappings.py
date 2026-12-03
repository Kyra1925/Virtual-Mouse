"""Stage 2 tests: scroll control, drag-and-drop state machine, mappings, and safety."""

from unittest.mock import MagicMock

import numpy as np
from pynput.mouse import Button

from virtual_mouse.actions import ActionRegistry, GestureMappingConfig
from virtual_mouse.config import EngineConfig, GestureConfig
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.gesture_detector import GestureDetector, GestureType
from virtual_mouse.hand_tracker import HandObservation
from virtual_mouse.mouse_controller import MouseController


def _make_hand_pose(
    *,
    index_bent: bool = False,
    middle_bent: bool = False,
    ring_bent: bool = False,
    pinky_bent: bool = False,
    thumb_pinched: bool = False,
    anchor_xy: tuple[float, float] = (0.5, 0.5),
) -> HandObservation:
    """Build a synthetic 21-landmark hand pose with full 4-finger + thumb control."""
    ax, ay = anchor_xy
    lms = [(ax, ay)] * 21
    lms[0] = (ax, ay + 0.20)  # wrist
    lms[9] = (ax, ay)         # middle MCP (palm_size = 0.20)

    def _set_finger(mcp_idx: int, pip_idx: int, tip_idx: int, x_off: float, bent: bool) -> None:
        lms[mcp_idx] = (ax + x_off, ay)
        lms[pip_idx] = (ax + x_off, ay - 0.10)
        lms[tip_idx] = (ax + x_off + 0.02, ay) if bent else (ax + x_off, ay - 0.20)

    _set_finger(5, 6, 8, -0.05, index_bent)
    _set_finger(9, 10, 12, 0.00, middle_bent)
    _set_finger(13, 14, 16, 0.05, ring_bent)
    _set_finger(17, 18, 20, 0.10, pinky_bent)

    if thumb_pinched:
        lms[4] = (lms[8][0] - 0.02, lms[8][1])
    else:
        lms[4] = (ax - 0.25, ay)
    return HandObservation(landmarks=lms, index_finger_tip=lms[8])


class _RecordingMouseBackend:
    def __init__(self) -> None:
        self.position = (0, 0)
        self.events: list[tuple] = []

    def press(self, button: Button) -> None:
        self.events.append(("press", button))

    def release(self, button: Button) -> None:
        self.events.append(("release", button))

    def click(self, button: Button, count: int) -> None:
        self.events.append(("click", button, count))

    def scroll(self, dx: int, dy: int) -> None:
        self.events.append(("scroll", dx, dy))


class _RecordingKeyboardBackend:
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def press(self, key: object) -> None:
        self.events.append(("press", key))

    def release(self, key: object) -> None:
        self.events.append(("release", key))


def test_scroll_gesture_detection_and_conflict_resolution():
    detector = GestureDetector()

    # Index + middle extended, ring + pinky folded, no pinch -> SCROLL
    scroll_pose = _make_hand_pose(
        index_bent=False, middle_bent=False, ring_bent=True, pinky_bent=True, thumb_pinched=False
    )
    assert detector.classify(scroll_pose.landmarks)[0] == GestureType.SCROLL

    # All fingers extended (or index point) without pinch -> MOVE (not SCROLL)
    move_pose = _make_hand_pose(
        index_bent=False, middle_bent=False, ring_bent=False, pinky_bent=False, thumb_pinched=False
    )
    assert detector.classify(move_pose.landmarks)[0] == GestureType.MOVE

    # Thumb-index pinch -> MOVE/DRAG (never SCROLL)
    pinch_pose = _make_hand_pose(
        index_bent=False, middle_bent=False, ring_bent=True, pinky_bent=True, thumb_pinched=True
    )
    assert detector.classify(pinch_pose.landmarks)[0] == GestureType.MOVE


def test_scroll_relative_movement_threshold_speed_and_release():
    cfg = GestureConfig(
        scroll_debounce_frames=2,
        scroll_deadzone=0.01,
        scroll_speed=100.0,
        scroll_smoothing=1.0,
    )
    detector = GestureDetector(cfg)

    p0 = _make_hand_pose(ring_bent=True, pinky_bent=True, anchor_xy=(0.5, 0.5))
    # Frame 1 (debounce) & Frame 2 (enter scroll mode, anchor set)
    assert detector.update(p0, timestamp=1.0).triggered is False
    ev_enter = detector.update(p0, timestamp=1.03)
    assert ev_enter.gesture == GestureType.SCROLL
    assert ev_enter.triggered is False
    assert detector.is_scrolling is True

    # Tiny tremor (< 0.01) -> stationary, must NOT scroll
    p_tremor = _make_hand_pose(ring_bent=True, pinky_bent=True, anchor_xy=(0.502, 0.503))
    ev_tremor = detector.update(p_tremor, timestamp=1.06)
    assert ev_tremor.triggered is False
    assert ev_tremor.scroll_delta == (0.0, 0.0)

    # Move hand upward (y decreases by 0.05) -> positive vertical scroll (+5.0)
    p_up = _make_hand_pose(ring_bent=True, pinky_bent=True, anchor_xy=(0.502, 0.453))
    ev_up = detector.update(p_up, timestamp=1.09)
    assert ev_up.triggered is True
    assert ev_up.scroll_delta is not None and ev_up.scroll_delta[1] > 4.0

    # Release scroll gesture -> exits scroll mode after scroll_exit_frames
    open_pose = _make_hand_pose(
        index_bent=False, middle_bent=False, ring_bent=False, pinky_bent=False, thumb_pinched=False
    )
    detector.update(open_pose, timestamp=1.12)
    detector.update(open_pose, timestamp=1.15)
    assert detector.is_scrolling is False


def test_scroll_speed_configuration_scales_output():
    slow_det = GestureDetector(GestureConfig(scroll_debounce_frames=1, scroll_speed=20.0, scroll_smoothing=1.0))
    fast_det = GestureDetector(GestureConfig(scroll_debounce_frames=1, scroll_speed=80.0, scroll_smoothing=1.0))

    p0 = _make_hand_pose(ring_bent=True, pinky_bent=True, anchor_xy=(0.5, 0.5))
    p1 = _make_hand_pose(ring_bent=True, pinky_bent=True, anchor_xy=(0.5, 0.4))

    slow_det.update(p0, timestamp=1.0)
    fast_det.update(p0, timestamp=1.0)

    ev_slow = slow_det.update(p1, timestamp=1.03)
    ev_fast = fast_det.update(p1, timestamp=1.03)

    assert ev_slow.scroll_delta is not None and ev_fast.scroll_delta is not None
    assert ev_fast.scroll_delta[1] > ev_slow.scroll_delta[1] * 3.5


def test_drag_activation_hold_duration_and_release():
    cfg = GestureConfig(drag_enabled=True, drag_hold_duration_s=0.60)
    detector = GestureDetector(cfg)
    backend = _RecordingMouseBackend()
    mc = MouseController(gesture_config=cfg, mouse_backend=backend, screen_size=(1920, 1080))

    pinch_pose = _make_hand_pose(thumb_pinched=True, anchor_xy=(0.5, 0.5))
    open_pose = _make_hand_pose(thumb_pinched=False, anchor_xy=(0.5, 0.5))

    # t=1.00: initial pinch -> normal MOVE
    ev1 = detector.update(pinch_pose, timestamp=1.00)
    assert ev1.gesture == GestureType.MOVE
    mc.execute_gesture(ev1, timestamp=1.00)
    assert not mc.is_dragging

    # t=1.40 (< 0.60s): still normal MOVE
    ev2 = detector.update(pinch_pose, timestamp=1.40)
    assert ev2.gesture == GestureType.MOVE
    assert not detector.is_dragging

    # t=1.65 (>= 0.60s): transitions to DRAG_START and presses left button
    ev3 = detector.update(pinch_pose, timestamp=1.65)
    assert ev3.gesture == GestureType.DRAG_START
    assert ev3.triggered is True
    mc.execute_gesture(ev3, timestamp=1.65)
    assert mc.is_dragging is True

    # t=1.70: continues moving while dragging (DRAG_MOVE)
    pinch_moved = _make_hand_pose(thumb_pinched=True, anchor_xy=(0.6, 0.6))
    ev4 = detector.update(pinch_moved, timestamp=1.70)
    assert ev4.gesture == GestureType.DRAG_MOVE
    mc.execute_gesture(ev4, timestamp=1.70)

    # Release pinch -> DRAG_END releases left button
    ev5 = detector.update(open_pose, timestamp=1.75)
    assert ev5.gesture == GestureType.DRAG_END
    assert ev5.triggered is True
    mc.execute_gesture(ev5, timestamp=1.75)
    assert mc.is_dragging is False
    assert ("press", Button.left) in backend.events
    assert ("release", Button.left) in backend.events


def test_tracking_loss_during_drag_releases_button():
    cfg = GestureConfig(drag_enabled=True, drag_hold_duration_s=0.50)
    detector = GestureDetector(cfg)
    backend = _RecordingMouseBackend()
    mc = MouseController(gesture_config=cfg, mouse_backend=backend, screen_size=(1920, 1080))

    pinch_pose = _make_hand_pose(thumb_pinched=True)
    detector.update(pinch_pose, timestamp=1.00)
    ev_start = detector.update(pinch_pose, timestamp=1.55)
    mc.execute_gesture(ev_start, timestamp=1.55)
    assert mc.is_dragging is True

    # Hand disappears (observation=None)
    ev_lost = detector.update(None, timestamp=1.60)
    assert ev_lost.gesture == GestureType.DRAG_END
    assert ev_lost.triggered is True
    mc.execute_gesture(ev_lost, timestamp=1.60)
    assert mc.is_dragging is False
    assert backend.events.count(("press", Button.left)) == 1
    assert backend.events.count(("release", Button.left)) == 1


def test_mapping_json_persistence_and_extensible_registry(tmp_path):
    mappings = GestureMappingConfig()
    mappings.set_binding("screenshot", "hotkey", {"keys": ["ctrl", "c"]})

    out_path = tmp_path / "gesture_mappings.json"
    mappings.to_json(out_path)
    loaded = GestureMappingConfig.from_json(out_path)

    kb = _RecordingKeyboardBackend()
    registry = ActionRegistry(keyboard_backend=kb)

    custom_calls = []
    registry.register("custom_ping", lambda m, e, p, ts: custom_calls.append(p.get("tag")) or "Ping")
    loaded.set_binding("right_click", "custom_ping", {"tag": "ok"})

    backend = _RecordingMouseBackend()
    mc = MouseController(mouse_backend=backend, screen_size=(1920, 1080))

    from virtual_mouse.gesture_detector import GestureEvent

    lbl1 = registry.dispatch(mc, GestureEvent(GestureType.SCREENSHOT, triggered=True), loaded)
    lbl2 = registry.dispatch(mc, GestureEvent(GestureType.RIGHT_CLICK, triggered=True), loaded)

    assert lbl1 == "Hotkey: ctrl+c"
    assert len(kb.events) == 4  # 2 press + 2 release
    assert lbl2 == "Ping"
    assert custom_calls == ["ok"]


def test_safe_shutdown_releases_buttons_on_exception():
    backend = _RecordingMouseBackend()
    mc = MouseController(mouse_backend=backend, screen_size=(1920, 1080))
    mc.start_drag()
    assert mc.is_dragging is True

    fake_camera = MagicMock()
    fake_camera.is_opened = True
    fake_camera.read_frame.side_effect = RuntimeError("Camera disconnected")

    fake_tracker = MagicMock()
    engine = VirtualMouseEngine(
        config=EngineConfig(),
        camera=fake_camera,
        tracker=fake_tracker,
        mouse=mc,
    )

    try:
        engine.run(show_window=False)
    except RuntimeError:
        pass

    assert mc.is_dragging is False
    assert ("release", Button.left) in backend.events
    fake_camera.release.assert_called_once()
    fake_tracker.close.assert_called_once()
