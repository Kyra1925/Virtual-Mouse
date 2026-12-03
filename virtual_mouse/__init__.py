"""Modular AI-powered Virtual Mouse core engine package."""

from virtual_mouse.actions import (
    ActionBinding,
    ActionRegistry,
    GestureMappingConfig,
)
from virtual_mouse.config import (
    CameraConfig,
    EngineConfig,
    GestureConfig,
    MouseConfig,
    TrackingConfig,
)
from virtual_mouse.engine import VirtualMouseEngine
from virtual_mouse.gesture_detector import GestureDetector, GestureEvent, GestureType

__all__ = [
    "ActionBinding",
    "ActionRegistry",
    "CameraConfig",
    "EngineConfig",
    "GestureConfig",
    "GestureDetector",
    "GestureEvent",
    "GestureMappingConfig",
    "GestureType",
    "MouseConfig",
    "TrackingConfig",
    "VirtualMouseEngine",
]
