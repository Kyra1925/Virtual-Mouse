"""Webcam capture abstraction built on OpenCV."""

from __future__ import annotations

import cv2
import numpy as np

from virtual_mouse.config import CameraConfig


class CameraCapture:
    """Manages webcam lifecycle, frame acquisition, and optional horizontal mirroring."""

    def __init__(self, config: CameraConfig | None = None) -> None:
        self.config = config or CameraConfig()
        self._cap: cv2.VideoCapture | None = None

    def open(self) -> None:
        """Open the configured camera device and apply resolution/FPS hints."""
        if self._cap is not None and self._cap.isOpened():
            return
        cap = cv2.VideoCapture(self.config.device_index)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(
                f"Unable to open camera device index {self.config.device_index}. "
                "Please ensure a webcam is connected, not in use by another app, "
                "and allowed in Windows Settings > Privacy & security > Camera "
                "('Let desktop apps access your camera')."
            )
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.height)
        cap.set(cv2.CAP_PROP_FPS, self.config.fps)
        self._cap = cap

    @property
    def is_opened(self) -> bool:
        """Return True if the underlying VideoCapture is currently open."""
        return self._cap is not None and self._cap.isOpened()

    def read_frame(self) -> np.ndarray | None:
        """Capture and return a BGR frame, or None if reading failed."""
        if not self.is_opened:
            return None
        assert self._cap is not None
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return None
        if self.config.flip_horizontal:
            frame = cv2.flip(frame, 1)
        return frame

    def release(self) -> None:
        """Release the camera device if open."""
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def __enter__(self) -> CameraCapture:
        self.open()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.release()
