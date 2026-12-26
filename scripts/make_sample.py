"""Create a synthetic English test clip (drawn face + macOS system voice). macOS only.

A drawn face avoids using a real person's likeness for testing. It exercises every
stage, but says nothing about lipsync quality on real footage.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

from lipsy.media.ffmpeg import ffmpeg, probe

TEXT = (
    "Hello everyone and welcome. [[slnc 900]] Today I want to talk about our new project. "
    "[[slnc 900]] We are going to translate videos from English into Spanish. [[slnc 900]] "
    "Thank you very much for your attention."
)


def draw_face() -> np.ndarray:
    img = np.full((720, 1280, 3), (185, 170, 155), np.uint8)
    skin, shade, hair = (140, 175, 220), (110, 145, 195), (35, 45, 60)
    cv2.ellipse(img, (640, 760), (330, 170), 0, 180, 360, (90, 70, 50), -1)
    cv2.rectangle(img, (575, 500), (705, 620), shade, -1)
    cv2.ellipse(img, (640, 290), (190, 230), 0, 0, 360, hair, -1)
    cv2.ellipse(img, (640, 345), (165, 215), 0, 0, 360, skin, -1)
    cv2.ellipse(img, (640, 205), (172, 95), 0, 180, 360, hair, -1)
    for x in (572, 708):
        cv2.ellipse(img, (x, 310), (34, 17), 0, 0, 360, (235, 238, 240), -1)
        cv2.circle(img, (x, 310), 13, (60, 80, 110), -1)
        cv2.circle(img, (x, 310), 6, (15, 15, 15), -1)
        cv2.ellipse(img, (x, 276), (44, 12), 0, 190, 350, hair, 8)
    cv2.line(img, (640, 320), (628, 405), shade, 5)
    cv2.ellipse(img, (640, 405), (26, 11), 0, 0, 180, shade, 5)
    cv2.ellipse(img, (640, 462), (58, 20), 0, 0, 360, (95, 95, 175), -1)
    cv2.line(img, (586, 462), (694, 462), (60, 55, 110), 4)
    noise = np.random.default_rng(1).normal(0, 3, img.shape)
    return np.clip(cv2.GaussianBlur(img, (5, 5), 1.2) + noise, 0, 255).astype(np.uint8)


def main(output: Path, voice: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        image, speech = Path(tmp) / "face.png", Path(tmp) / "speech.aiff"
        cv2.imwrite(str(image), draw_face())
        subprocess.run(["say", "-v", voice, "-o", str(speech), TEXT], check=True)
        length = probe(speech).duration_s + 0.5
        ffmpeg("-loop", "1", "-framerate", "25", "-i", image, "-i", speech, "-af", "apad",
               "-t", f"{length:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
               output)
    print(f"Wrote {output} ({length:.1f}s)")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "samples/english_sample.mp4"),
         sys.argv[2] if len(sys.argv) > 2 else "Samantha")
