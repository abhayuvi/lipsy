"""Pure logic: head yaw estimate, usable-frame selection and box smoothing."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

# Nose tip protrusion relative to interocular distance for an average face.
NOSE_DEPTH_RATIO = 0.55


def estimate_yaw(right_eye, left_eye, nose) -> float:
    """Approximate absolute yaw in degrees from three 2D landmarks (roll invariant)."""
    eyes = np.asarray(left_eye, float) - np.asarray(right_eye, float)
    span = float(np.linalg.norm(eyes))
    if span < 1e-6:
        return 90.0
    middle = (np.asarray(left_eye, float) + np.asarray(right_eye, float)) / 2
    offset = float(np.dot(np.asarray(nose, float) - middle, eyes / span)) / span
    return math.degrees(math.atan(abs(offset) / NOSE_DEPTH_RATIO))


@dataclass
class Detection:
    box: tuple[float, float, float, float] | None  # x1, y1, x2, y2
    score: float = 0.0
    yaw: float = 0.0
    faces: int = 0


def usable_frames(
    detections: list[Detection], min_score: float, score_drop: float, max_yaw: float
) -> list[tuple[bool, str]]:
    """Decide per frame whether to redraw the mouth, with the reason if not."""
    scores = [d.score for d in detections if d.box is not None]
    typical = float(np.median(scores)) if scores else 0.0
    verdicts = []
    for det in detections:
        if det.box is None:
            verdicts.append((False, "no_face"))
        elif det.score < min_score or det.score < typical - score_drop:
            verdicts.append((False, "low_confidence"))
        elif det.yaw > max_yaw:
            verdicts.append((False, "head_turned"))
        else:
            verdicts.append((True, ""))
    return verdicts


def smooth_boxes(
    boxes: list[tuple | None], usable: list[bool], window: int = 5
) -> list[tuple[int, int, int, int] | None]:
    """Moving average that never mixes frames across a skipped gap."""
    result: list[tuple[int, int, int, int] | None] = [None] * len(boxes)
    half = window // 2
    for i, ok in enumerate(usable):
        if not ok:
            continue
        lo = i
        while lo > 0 and lo > i - half and usable[lo - 1]:
            lo -= 1
        hi = i
        while hi < len(boxes) - 1 and hi < i + half and usable[hi + 1]:
            hi += 1
        mean = np.mean([boxes[j] for j in range(lo, hi + 1)], axis=0)
        result[i] = tuple(int(round(v)) for v in mean)
    return result
