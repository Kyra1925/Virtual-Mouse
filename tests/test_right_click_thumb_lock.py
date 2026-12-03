"""Tests for original main.py Right-Click (index > ext, middle < bent) + Thumb-Lock."""

from __future__ import annotations

import numpy as np
from pynput.mouse import Button

from virtual_mouse.actions import ActionRegistry, GestureMappingConfig
from virtual_mouse.config import EngineConfig, GestureConfig
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.gesture_detector import GestureDetector, GestureType
from virtual_mouse.mouse_controller import MouseController
from tests.test_thumb_lock_and_smoothness import _RecordingMouseBackend, _hand


def _orig_rc_pose(
    handedness: str = "right",
    thumb_folded: bool = True,
    ring_angle: float = 175.0,
    pinky_angle: float = 175.0,
    anchor: tuple[float, float] = (0.5, 0.5),
):
    """Original main.py right-click: index extended, middle bent (< 50 deg)."""
    return _hand(
        handedness=handedness,
        thumb_folded=thumb_folded,
        index_angle=175.0,
        middle_angle=30.0,
        ring_angle=ring_angle,
        pinky_angle=pinky_angle,
        anchor=anchor,
    )


def test_original_right_click_with_thumb_folded_and_thumb_lock_active() -> None:
    cfg = GestureConfig(
        thumb_lock_debounce_frames=2,
        debounce_frames=3,
        cooldowns={"right_click": 0.4},
    )
    det = GestureDetector(cfg)

    # Activate Thumb-Lock
    det.update(_hand(thumb_folded=True), timestamp=1.00)
    det.update(_hand(thumb_folded=True), timestamp=1.03)
    assert det.is_thumb_locked is True

    rc_pose = _orig_rc_pose(thumb_folded=True)
    ev1 = det.update(rc_pose, timestamp=1.10)
    assert ev1.triggered is False
    assert ev1.debug_info.right_click_candidate is True
    assert ev1.debug_info.right_click_debounce_progress == "1/3"

    ev2 = det.update(rc_pose, timestamp=1.13)
    assert ev2.triggered is False
    assert ev2.debug_info.right_click_debounce_progress == "2/3"

    ev3 = det.update(rc_pose, timestamp=1.16)
    assert ev3.gesture == GestureType.RIGHT_CLICK
    assert ev3.triggered is True
    assert det.is_thumb_locked is True
    assert ev3.debug_info.right_click_dispatched is True
    assert ev3.debug_info.rejection_reason == ""


def test_original_right_click_fires_once_and_repeats_after_release() -> None:
    cfg = GestureConfig(
        thumb_lock_debounce_frames=2,
        debounce_frames=2,
        cooldowns={"right_click": 0.25},
    )
    det = GestureDetector(cfg)
    det.update(_hand(thumb_folded=True), timestamp=1.00)
    det.update(_hand(thumb_folded=True), timestamp=1.03)

    rc_pose = _orig_rc_pose(thumb_folded=True)
    open_locked = _hand(thumb_folded=True)

    det.update(rc_pose, timestamp=1.10)
    ev_fire = det.update(rc_pose, timestamp=1.13)
    assert ev_fire.gesture == GestureType.RIGHT_CLICK and ev_fire.triggered is True

    # Held past cooldown -> must NOT fire again while latched
    for i in range(6):
        ev_held = det.update(rc_pose, timestamp=1.20 + i * 0.1)
        assert ev_held.triggered is False
        assert "latched" in ev_held.debug_info.rejection_reason

    # Release to open hand (still thumb-locked), wait past cooldown, then repeat
    det.update(open_locked, timestamp=1.90)
    det.update(rc_pose, timestamp=2.00)
    ev_repeat = det.update(rc_pose, timestamp=2.03)
    assert ev_repeat.gesture == GestureType.RIGHT_CLICK
    assert ev_repeat.triggered is True


def test_original_right_click_supports_both_left_and_right_hands() -> None:
    for handedness in ("right", "left"):
        det = GestureDetector(
            GestureConfig(thumb_lock_debounce_frames=2, debounce_frames=2)
        )
        det.update(_hand(handedness=handedness, thumb_folded=True), timestamp=1.00)
        det.update(_hand(handedness=handedness, thumb_folded=True), timestamp=1.03)
        assert det.is_thumb_locked is True

        rc = _orig_rc_pose(handedness=handedness, thumb_folded=True)
        det.update(rc, timestamp=1.10)
        ev = det.update(rc, timestamp=1.13)
        assert ev.gesture == GestureType.RIGHT_CLICK
        assert ev.triggered is True


def test_open_hand_and_index_point_move_do_not_false_trigger_right_click() -> None:
    det = GestureDetector(GestureConfig(debounce_frames=2))
    # Open hand (I=1, M=1, R=1, P=1)
    for i in range(4):
        ev = det.update(_hand(thumb_folded=False), timestamp=1.0 + i * 0.03)
        assert ev.gesture == GestureType.MOVE

    # 1-finger Index point with thumb open (I=1, M=0, R=0, P=0) -> MOVE, not RIGHT_CLICK
    for i in range(4):
        ev = det.update(
            _hand(thumb_folded=False, middle_angle=30.0, ring_angle=30.0, pinky_angle=30.0),
            timestamp=1.2 + i * 0.03,
        )
        assert ev.gesture == GestureType.MOVE


def test_action_registry_and_engine_dispatch_keep_cursor_stationary() -> None:
    cfg = EngineConfig(
        gesture=GestureConfig(thumb_lock_debounce_frames=2, debounce_frames=2)
    )
    backend = _RecordingMouseBackend()
    mc = MouseController(
        mouse_config=cfg.mouse,
        gesture_config=cfg.gesture,
        mouse_backend=backend,
        screen_size=(1920, 1080),
    )

    locked_open = _hand(thumb_folded=True, anchor=(0.6, 0.6))
    locked_rc = _orig_rc_pose(thumb_folded=True, anchor=(0.7, 0.7))
    seq = iter([locked_open, locked_open, locked_rc, locked_rc])

    class _SeqTracker:
        def process(self, frame):
            return next(seq, None)

        def draw_landmarks(self, frame, obs):
            return None

        def close(self):
            return None

    engine = VirtualMouseEngine(config=cfg, tracker=_SeqTracker(), mouse=mc)  # type: ignore[arg-type]
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    for i in range(2):
        engine.process_frame(frame, timestamp=1.0 + i * 0.03, draw_overlay=False)
    locked_pos = backend.position

    for i in range(2, 4):
        ev = engine.process_frame(frame, timestamp=1.0 + i * 0.03, draw_overlay=False)

    assert ev.gesture == GestureType.RIGHT_CLICK
    assert ev.debug_info.right_click_dispatched is True
    assert (Button.right, 1) in backend.clicks
    assert backend.position == locked_pos

    mappings = GestureMappingConfig()
    assert mappings.get_binding("right_click").action == "right_click"  # type: ignore[union-attr]
    assert ActionRegistry().has_action("right_click")
