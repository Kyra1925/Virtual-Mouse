"""Geometry helpers and One-Euro smoothing filter for hand landmarks and cursor control."""

from __future__ import annotations

import math
from typing import Sequence

Point2D = tuple[float, float]


def calculate_angle(a: Point2D, b: Point2D, c: Point2D) -> float:
    """Return the interior angle ABC in degrees, normalized to [0.0, 180.0]."""
    radians = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(
        a[1] - b[1], a[0] - b[0]
    )
    angle = abs(math.degrees(radians))
    if angle > 180.0:
        angle = 360.0 - angle
    return angle


def euclidean_distance(a: Point2D, b: Point2D) -> float:
    """Return 2D Euclidean distance between two points."""
    return math.hypot(b[0] - a[0], b[1] - a[1])


def palm_size(landmarks: Sequence[Point2D]) -> float:
    """Return reference palm scale (wrist 0 to middle-finger MCP 9)."""
    if len(landmarks) < 10:
        raise ValueError("At least 10 landmarks are required to compute palm size.")
    return max(euclidean_distance(landmarks[0], landmarks[9]), 1e-6)


def normalized_distance(a: Point2D, b: Point2D, ref_scale: float) -> float:
    """Return Euclidean distance between a and b normalized by ref_scale."""
    return euclidean_distance(a, b) / max(ref_scale, 1e-6)


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a numeric value to [low, high]."""
    return max(low, min(high, value))


class _LowPassFilter:
    """First-order exponential low-pass filter."""

    def __init__(self) -> None:
        self._initialized = False
        self._y = 0.0

    def reset(self) -> None:
        self._initialized = False
        self._y = 0.0

    def apply(self, value: float, alpha: float) -> float:
        if not self._initialized:
            self._y = value
            self._initialized = True
            return value
        self._y = alpha * value + (1.0 - alpha) * self._y
        return self._y


class OneEuroFilter:
    """2D One-Euro filter balancing low-speed jitter reduction and fast responsiveness."""

    def __init__(
        self,
        min_cutoff: float = 1.2,
        beta: float = 0.05,
        d_cutoff: float = 1.0,
    ) -> None:
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._last_time: float | None = None
        self._prev_x: float | None = None
        self._prev_y: float | None = None
        self._x_filter = _LowPassFilter()
        self._y_filter = _LowPassFilter()
        self._dx_filter = _LowPassFilter()
        self._dy_filter = _LowPassFilter()

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-6))
        return 1.0 / (1.0 + tau / max(dt, 1e-6))

    def reset(self) -> None:
        """Reset filter state (e.g., when hand tracking is lost)."""
        self._last_time = None
        self._prev_x = None
        self._prev_y = None
        self._x_filter.reset()
        self._y_filter.reset()
        self._dx_filter.reset()
        self._dy_filter.reset()

    def filter(self, x: float, y: float, timestamp: float) -> Point2D:
        """Filter a 2D coordinate at the given monotonic timestamp (seconds)."""
        if (
            self._last_time is None
            or self._prev_x is None
            or self._prev_y is None
            or (timestamp - self._last_time) > 0.25
        ):
            self.reset()
            self._last_time = timestamp
            self._prev_x = x
            self._prev_y = y
            return (
                self._x_filter.apply(x, 1.0),
                self._y_filter.apply(y, 1.0),
            )

        dt = max(timestamp - self._last_time, 1e-4)
        self._last_time = timestamp

        alpha_d = self._alpha(self.d_cutoff, dt)
        dx = self._dx_filter.apply((x - self._prev_x) / dt, alpha_d)
        dy = self._dy_filter.apply((y - self._prev_y) / dt, alpha_d)

        cutoff_x = self.min_cutoff + self.beta * abs(dx)
        cutoff_y = self.min_cutoff + self.beta * abs(dy)

        fx = self._x_filter.apply(x, self._alpha(cutoff_x, dt))
        fy = self._y_filter.apply(y, self._alpha(cutoff_y, dt))

        self._prev_x = fx
        self._prev_y = fy
        return (fx, fy)
