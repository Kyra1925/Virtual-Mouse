"""Comprehensive tests for the optimized scrolling pipeline."""

from __future__ import annotations

import numpy as np

from virtual_mouse.config import EngineConfig, GestureConfig
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.gesture_detector import DetectorState, GestureDetector, GestureType
from virtual_mouse.mouse_controller import MouseController
from tests.test_thumb_lock_and_smoothness import _RecordingMouseBackend, _hand


def _peace(
    anchor: tuple[float, float] = (0.5, 0.5),
    *,
    thumb_folded: bool = False,
):
    return _hand(
        thumb_folded=thumb_folded,
        index_angle=175.0,
        middle_angle=175.0,
        ring_angle=30.0,
        pinky_angle=30.0,
        anchor=anchor,
    )


def test_scroll_activation_and_deactivation() -> None:
    cfg = GestureConfig(scroll_debounce_frames=2, scroll_exit_frames=2)
    det = GestureDetector(cfg)

    det.update(_peace((0.5, 0.5)), timestamp=1.00)
    assert det.is_scrolling is False

    ev = det.update(_peace((0.5, 0.5)), timestamp=1.03)
    assert det.is_scrolling is True
    assert det.state == DetectorState.SCROLL
    assert ev.debug_info.scroll_gesture_detected is True
    assert ev.debug_info.scroll_active is True

    # Release to open hand -> deactivates predictably within scroll_exit_frames
    det.update(_hand(thumb_folded=False), timestamp=1.06)
    det.update(_hand(thumb_folded=False), timestamp=1.09)
    assert det.is_scrolling is False
    assert det.state == DetectorState.CURSOR


def test_small_slow_movements_accumulate_and_large_movements_scroll_faster() -> None:
    cfg = GestureConfig(
        scroll_debounce_frames=2,
        scroll_deadzone=0.005,
        scroll_speed=50.0,
        scroll_sensitivity=1.0,
        scroll_smoothing=1.0,
    )
    det = GestureDetector(cfg)

    # Enter scroll at y=0.500
    det.update(_peace((0.5, 0.500)), timestamp=1.00)
    det.update(_peace((0.5, 0.500)), timestamp=1.03)

    # Move slowly upward by 0.003 per frame (< deadzone 0.005):
    # Frame 1: delta=0.003 (< 0.005) -> anchor NOT discarded!
    ev1 = det.update(_peace((0.5, 0.497)), timestamp=1.06)
    assert ev1.triggered is False
    # Frame 2: cumulative delta=0.006 (>= 0.005) -> scrolls upward!
    ev2 = det.update(_peace((0.5, 0.494)), timestamp=1.09)
    assert ev2.triggered is True
    assert ev2.scroll_delta is not None and ev2.scroll_delta[1] > 0.0
    small_dy = ev2.scroll_delta[1]

    # Large movement (0.08 upward) -> scrolls substantially faster
    ev_large = det.update(_peace((0.5, 0.414)), timestamp=1.12)
    assert ev_large.triggered is True
    assert ev_large.scroll_delta is not None and ev_large.scroll_delta[1] > small_dy * 10.0


def test_upward_downward_and_horizontal_scrolling() -> None:
    cfg = GestureConfig(
        scroll_debounce_frames=2,
        scroll_deadzone=0.004,
        scroll_speed=50.0,
        scroll_smoothing=1.0,
        scroll_horizontal_enabled=True,
    )
    det = GestureDetector(cfg)
    det.update(_peace((0.5, 0.5)), timestamp=1.00)
    det.update(_peace((0.5, 0.5)), timestamp=1.03)

    # Upward (y decreases -> +dy)
    ev_up = det.update(_peace((0.5, 0.46)), timestamp=1.06)
    assert ev_up.scroll_delta is not None and ev_up.scroll_delta[1] > 0

    # Downward (y increases -> -dy)
    ev_down = det.update(_peace((0.5, 0.52)), timestamp=1.09)
    assert ev_down.scroll_delta is not None and ev_down.scroll_delta[1] < 0

    # Horizontal right (x increases -> +dx) & left (-dx)
    ev_right = det.update(_peace((0.56, 0.52)), timestamp=1.12)
    assert ev_right.scroll_delta is not None and ev_right.scroll_delta[0] > 0
    ev_left = det.update(_peace((0.48, 0.52)), timestamp=1.15)
    assert ev_left.scroll_delta is not None and ev_left.scroll_delta[0] < 0


def test_rapid_direction_changes_and_no_buffering_on_stop() -> None:
    cfg = GestureConfig(
        scroll_debounce_frames=2,
        scroll_deadzone=0.004,
        scroll_speed=50.0,
        scroll_smoothing=0.65,
    )
    det = GestureDetector(cfg)
    det.update(_peace((0.5, 0.5)), timestamp=1.00)
    det.update(_peace((0.5, 0.5)), timestamp=1.03)

    # Move up strongly, then immediately reverse down -> must reverse on the VERY NEXT frame
    ev_up = det.update(_peace((0.5, 0.42)), timestamp=1.06)
    assert ev_up.scroll_delta is not None and ev_up.scroll_delta[1] > 0

    ev_down = det.update(_peace((0.5, 0.48)), timestamp=1.09)
    assert ev_down.scroll_delta is not None and ev_down.scroll_delta[1] < 0

    # Stop hand immediately -> ZERO buffered coasting on the very next frame!
    ev_stop = det.update(_peace((0.5, 0.48)), timestamp=1.12)
    assert ev_stop.triggered is False
    assert ev_stop.scroll_delta == (0.0, 0.0)


def test_fractional_scroll_accumulation_with_thumb_lock_active_in_engine() -> None:
    cfg = EngineConfig(
        gesture=GestureConfig(
            thumb_lock_debounce_frames=2,
            scroll_debounce_frames=2,
            scroll_deadzone=0.004,
            scroll_speed=20.0,
            scroll_sensitivity=1.0,
            scroll_smoothing=1.0,
        )
    )
    backend = _RecordingMouseBackend()
    mc = MouseController(
        mouse_config=cfg.mouse,
        gesture_config=cfg.gesture,
        mouse_backend=backend,
        screen_size=(1920, 1080),
    )

    # 2 frames to activate Thumb-Lock, then 2 frames to enter Scroll with thumb folded,
    # then 3 small upward moves that each produce ~0.4 ticks (< 1.0) -> must accumulate to >= 1 tick!
    seq = iter(
        [
            _hand(thumb_folded=True),
            _hand(thumb_folded=True),
            _peace((0.5, 0.500), thumb_folded=True),
            _peace((0.5, 0.500), thumb_folded=True),
            _peace((0.5, 0.480), thumb_folded=True),
            _peace((0.5, 0.460), thumb_folded=True),
            _peace((0.5, 0.440), thumb_folded=True),
        ]
    )

    class _SeqTracker:
        def process(self, frame):
            return next(seq, None)

        def draw_landmarks(self, frame, obs):
            return None

        def close(self):
            return None

    engine = VirtualMouseEngine(config=cfg, tracker=_SeqTracker(), mouse=mc)  # type: ignore[arg-type]
    frame = np.zeros((100, 100, 3), dtype=np.uint8)

    for i in range(7):
        ev = engine.process_frame(frame, timestamp=1.0 + i * 0.03, draw_overlay=False)

    assert engine.detector.is_thumb_locked is True
    assert engine.detector.is_scrolling is True
    assert ev.debug_info.scroll_dispatched is True
    assert len(backend.scrolls) >= 1
    assert sum(dy for _, dy in backend.scrolls) >= 1


def test_tracking_loss_and_no_accidental_scroll() -> None:
    cfg = GestureConfig(scroll_debounce_frames=2, scroll_deadzone=0.01)
    det = GestureDetector(cfg)

    # 1-frame peace sign must NOT activate scroll
    det.update(_peace((0.5, 0.5)), timestamp=1.00)
    assert det.is_scrolling is False

    # Activate scroll, then lose tracking -> resets cleanly
    det.update(_peace((0.5, 0.5)), timestamp=1.03)
    assert det.is_scrolling is True
    ev_lost = det.update(None, timestamp=1.06)
    assert ev_lost.gesture == GestureType.NONE
    assert det.is_scrolling is False
