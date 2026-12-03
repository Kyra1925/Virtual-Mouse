"""Unit tests for geometry helpers and One-Euro smoothing filter."""

import math

from virtual_mouse.geometry import (
    OneEuroFilter,
    calculate_angle,
    normalized_distance,
    palm_size,
)


def test_calculate_angle_handles_wraparound():
    # Crossing the -pi / +pi boundary (leftward vectors) must still yield acute angle <= 180.
    a = (0.0, 0.01)
    b = (1.0, 0.0)
    c = (0.0, -0.01)
    angle = calculate_angle(a, b, c)
    assert 0.0 <= angle <= 180.0
    assert angle < 5.0


def test_calculate_angle_right_and_straight():
    assert math.isclose(calculate_angle((1.0, 0.0), (0.0, 0.0), (0.0, 1.0)), 90.0, abs_tol=1e-6)
    assert math.isclose(calculate_angle((-1.0, 0.0), (0.0, 0.0), (1.0, 0.0)), 180.0, abs_tol=1e-6)


def test_palm_normalized_distance_is_scale_invariant():
    base_landmarks = [(0.5, 0.5)] * 21
    base_landmarks[0] = (0.5, 0.8)   # wrist
    base_landmarks[9] = (0.5, 0.6)   # middle MCP -> palm_size = 0.2
    base_landmarks[4] = (0.45, 0.6)  # thumb tip
    base_landmarks[5] = (0.55, 0.6)  # index MCP -> dist = 0.1 -> ratio = 0.5

    ratio_1 = normalized_distance(base_landmarks[4], base_landmarks[5], palm_size(base_landmarks))

    # Scale all coordinates by 0.5 around origin (simulating hand further from camera).
    scaled = [(x * 0.5, y * 0.5) for x, y in base_landmarks]
    ratio_2 = normalized_distance(scaled[4], scaled[5], palm_size(scaled))

    assert math.isclose(ratio_1, 0.5, rel_tol=1e-6)
    assert math.isclose(ratio_1, ratio_2, rel_tol=1e-6)


def test_one_euro_filter_smooths_jitter_and_tracks_step():
    filt = OneEuroFilter(min_cutoff=1.0, beta=0.05, d_cutoff=1.0)
    t = 0.0
    # Feed jittering samples around (100, 100)
    outputs = []
    for i in range(10):
        jitter = 4.0 if i % 2 == 0 else -4.0
        outputs.append(filt.filter(100.0 + jitter, 100.0 - jitter, t))
        t += 1.0 / 30.0

    # Filtered output should stay closer to 100 than raw +/-4 jitter
    last_x, last_y = outputs[-1]
    assert abs(last_x - 100.0) < 3.0
    assert abs(last_y - 100.0) < 3.0

    # Large step should move toward 500
    sx, sy = filt.filter(500.0, 500.0, t + 1.0 / 30.0)
    assert sx > 150.0 and sy > 150.0
