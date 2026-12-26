"""Stage 6: find the face in every frame and decide which frames are safe to redraw."""

from __future__ import annotations

import csv
import logging
import time
from collections import Counter

import cv2
import numpy as np

from ..core.pose import Detection, estimate_yaw, smooth_boxes, usable_frames
from ..errors import UserError
from .base import StageContext


def detect(detector, frame: np.ndarray) -> Detection:
    _, found = detector.detect(frame)
    if found is None or len(found) == 0:
        return Detection(None)
    face = max(found, key=lambda f: f[2] * f[3])
    x, y, w, h = face[:4]
    right_eye, left_eye, nose = face[4:6], face[6:8], face[8:10]
    return Detection((float(x), float(y), float(x + w), float(y + h)), float(face[14]),
                     estimate_yaw(right_eye, left_eye, nose), len(found))


def run(ctx: StageContext) -> None:
    cfg = ctx.settings
    if not cfg.yunet_path.exists():
        raise UserError(f"Face detector missing: {cfg.yunet_path}. Run download_models.sh")
    video = cv2.VideoCapture(str(ctx.work_dir("ingest") / "video.mp4"))
    width = int(video.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(video.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    detector = cv2.FaceDetectorYN.create(str(cfg.yunet_path), "", (width, height), 0.5, 0.3, 50)

    detections: list[Detection] = []
    started = time.perf_counter()
    while True:
        ok, frame = video.read()
        if not ok:
            break
        detections.append(detect(detector, frame))
        if len(detections) % 25 == 0:
            ctx.progress(min(0.95, len(detections) / total), f"frame {len(detections)}")
    video.release()
    if not detections:
        raise UserError("Could not read any frames from the video")

    verdicts = usable_frames(detections, cfg.face_min_score, cfg.face_score_drop, cfg.max_yaw_deg)
    usable = [ok for ok, _ in verdicts]
    padded = []
    for det in detections:
        if det.box is None:
            padded.append(None)
            continue
        x1, y1, x2, y2 = det.box
        y2 += (y2 - y1) * cfg.face_pad_bottom  # keep the chin inside the crop
        padded.append((max(0, x1), max(0, y1), min(width, x2), min(height, y2)))
    usable = [ok and b is not None and b[2] - b[0] >= 16 and b[3] - b[1] >= 16
              for ok, b in zip(usable, padded, strict=True)]
    boxes = smooth_boxes(padded, usable)

    with open(ctx.out_dir / "detections.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["frame", "faces", "score", "yaw_deg", "usable", "skip_reason",
                         "x1", "y1", "x2", "y2"])
        for i, (det, (_, reason), box) in enumerate(
            zip(detections, verdicts, boxes, strict=True)
        ):
            writer.writerow([i, det.faces, round(det.score, 4), round(det.yaw, 2),
                             int(box is not None), reason, *(box or ("", "", "", ""))])
            ctx.log("frame", level=logging.DEBUG, frame=i, faces=det.faces,
                    score=round(det.score, 4), yaw=round(det.yaw, 2), skip=reason, box=box)

    good = sum(b is not None for b in boxes)
    scores = [d.score for d in detections if d.box]
    summary = {
        "frames": len(detections),
        "usable": good,
        "usable_ratio": round(good / len(detections), 3),
        "skipped_by_reason": dict(Counter(r for _, r in verdicts if r)),
        "median_score": round(float(np.median(scores)), 4) if scores else 0,
        "median_yaw_deg": round(float(np.median([d.yaw for d in detections if d.box])), 2)
        if scores else None,
        "multi_face_frames": sum(d.faces > 1 for d in detections),
        "frames_per_second": round(len(detections) / (time.perf_counter() - started), 1),
    }
    ctx.log("face summary", **summary)
    if summary["multi_face_frames"] > len(detections) * 0.1:
        ctx.log("more than one face seen; only the largest is dubbed", level=logging.WARNING)
    if summary["usable_ratio"] < cfg.min_usable_face_ratio:
        raise UserError(
            f"A clear, front-facing face was found in only {summary['usable_ratio']:.0%} of frames"
        )
    ctx.write("boxes.json", boxes)
    ctx.write("summary.json", summary)
    ctx.progress(1.0)
