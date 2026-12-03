"""PySide6 desktop GUI package for the AI Virtual Mouse (Stage 3)."""

from virtual_mouse.gui.main_window import MainWindow
from virtual_mouse.gui.worker import FrameTelemetry, TrackingWorker, WorkerState

__all__ = [
    "FrameTelemetry",
    "MainWindow",
    "TrackingWorker",
    "WorkerState",
]
