"""MediaPipe hand tracking and landmark extraction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import mediapipe as mp
import numpy as np

from virtual_mouse.config import TrackingConfig
from virtual_mouse.geometry import Point2D


@dataclass
class HandObservation:
    """Normalized 2D hand landmarks extracted from a single frame."""

    landmarks: list[Point2D]
    index_finger_tip: Point2D | None
    raw_landmarks: Any = None


class HandTracker:
    """Wraps MediaPipe Hands for landmark detection and optional overlay rendering."""

    INDEX_FINGER_TIP_IDX = 8

    def __init__(self, config: TrackingConfig | None = None) -> None:
        self.config = config or TrackingConfig()
        self._mp_hands = mp.solutions.hands
        self._draw_utils = mp.solutions.drawing_utils
        self._hands = self._mp_hands.Hands(
            static_image_mode=self.config.static_image_mode,
            model_complexity=self.config.model_complexity,
            min_detection_confidence=self.config.min_detection_confidence,
            min_tracking_confidence=self.config.min_tracking_confidence,
            max_num_hands=self.config.max_num_hands,
        )

    def process(self, bgr_frame: np.ndarray) -> HandObservation | None:
        """Run hand landmark detection on a BGR frame and return HandObservation or None."""
        frame_rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        results = self._hands.process(frame_rgb)
        if not results.multi_hand_landmarks:
            return None

        hand_landmarks = results.multi_hand_landmarks[0]
        landmarks: list[Point2D] = [(lm.x, lm.y) for lm in hand_landmarks.landmark]
        tip = self.find_finger_tip(landmarks)
        return HandObservation(
            landmarks=landmarks,
            index_finger_tip=tip,
            raw_landmarks=hand_landmarks,
        )

    @classmethod
    def find_finger_tip(cls, landmarks: list[Point2D]) -> Point2D | None:
        """Return normalized (x, y) of the index finger tip, or None if unavailable."""
        if len(landmarks) <= cls.INDEX_FINGER_TIP_IDX:
            return None
        return landmarks[cls.INDEX_FINGER_TIP_IDX]

    def draw_landmarks(
        self, bgr_frame: np.ndarray, observation: HandObservation | None
    ) -> None:
        """Draw detected hand skeleton onto bgr_frame in place."""
        if observation is None or observation.raw_landmarks is None:
            return
        self._draw_utils.draw_landmarks(
            bgr_frame,
            observation.raw_landmarks,
            self._mp_hands.HAND_CONNECTIONS,
        )

    def close(self) -> None:
        """Release MediaPipe Hands resources."""
        self._hands.close()

    def __enter__(self) -> HandTracker:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
