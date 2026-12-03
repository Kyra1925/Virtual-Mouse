"""Configuration dataclasses and JSON serialization for the virtual mouse engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any


@dataclass
class CameraConfig:
    """Webcam capture configuration."""

    device_index: int = 0
    width: int = 640
    height: int = 480
    fps: int = 30
    flip_horizontal: bool = True


@dataclass
class TrackingConfig:
    """MediaPipe hand tracking configuration."""

    static_image_mode: bool = False
    model_complexity: int = 1
    min_detection_confidence: float = 0.7
    min_tracking_confidence: float = 0.7
    max_num_hands: int = 1


@dataclass
class GestureConfig:
    """Gesture classification, hysteresis, debouncing, and cooldown settings."""

    angle_bent_threshold: float = 65.0
    angle_extended_threshold: float = 115.0
    # Palm-relative pinch hysteresis: thumb-tip (4) to index-tip (8).
    thumb_index_pinch_ratio: float = 0.35
    thumb_index_release_ratio: float = 0.45
    # Thumb-Lock hysteresis: dist(4, 17) / dist(5, 17) (handedness-agnostic).
    thumb_lock_enabled: bool = True
    thumb_lock_enter_ratio: float = 0.95
    thumb_lock_exit_ratio: float = 1.12
    thumb_lock_debounce_frames: int = 3
    thumb_lock_sensitivity: float = 1.0
    debounce_frames: int = 3
    scroll_debounce_frames: int = 2
    scroll_exit_frames: int = 2
    drag_enabled: bool = True
    drag_hold_duration_s: float = 0.45
    scroll_deadzone: float = 0.004
    scroll_speed: float = 45.0
    scroll_sensitivity: float = 1.0
    scroll_smoothing: float = 0.65
    scroll_horizontal_enabled: bool = True
    debug_mode: bool = False
    show_landmarks: bool = True
    cooldowns: dict[str, float] = field(
        default_factory=lambda: {
            "left_click": 0.35,
            "right_click": 0.45,
            "double_click": 0.60,
            "screenshot": 1.50,
        }
    )
    screenshot_dir: str = "screenshots"


@dataclass
class MouseConfig:
    """Cursor mapping, smoothing, and edge-handling settings."""

    sensitivity: float = 1.0
    # Normalized margin [0.0, 0.45) trimmed from each camera edge so corners are reachable.
    frame_margin: float = 0.12
    screen_edge_padding_px: int = 1
    jitter_deadzone_px: float = 2.0
    # One-Euro filter parameters for responsive low-jitter smoothing.
    smoothing_min_cutoff: float = 0.9
    smoothing_beta: float = 0.04
    smoothing_d_cutoff: float = 1.0


@dataclass
class EngineConfig:
    """Top-level configuration aggregating all subsystem configs."""

    camera: CameraConfig = field(default_factory=CameraConfig)
    tracking: TrackingConfig = field(default_factory=TrackingConfig)
    gesture: GestureConfig = field(default_factory=GestureConfig)
    mouse: MouseConfig = field(default_factory=MouseConfig)
    mappings_file: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EngineConfig:
        """Create an EngineConfig from a dictionary, applying defaults for missing keys."""
        return cls(
            camera=CameraConfig(**data.get("camera", {})),
            tracking=TrackingConfig(**data.get("tracking", {})),
            gesture=GestureConfig(**data.get("gesture", {})),
            mouse=MouseConfig(**data.get("mouse", {})),
            mappings_file=data.get("mappings_file"),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> EngineConfig:
        """Load configuration from a JSON file."""
        with Path(path).open("r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def to_json(self, path: str | Path) -> None:
        """Persist configuration to a JSON file."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fh:
            json.dump(asdict(self), fh, indent=2)
