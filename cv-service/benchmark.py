"""Measure how fast the occupancy pipeline runs on this machine.

    python benchmark.py --source clip.mp4

Every frame goes through the whole chain: pose model, feet anchor, tracker, floor
projection and occupancy. Frames are decoded first, so disk speed does not count.
"""
from __future__ import annotations

import argparse
import statistics
import time

import cv2

from detector import YoloPoseDetector
from pipeline import OccupancyPipeline


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", required=True, help="path to a video file")
    ap.add_argument("--max-frames", type=int, default=600)
    args = ap.parse_args()

    cap, frames = cv2.VideoCapture(args.source), []
    while len(frames) < args.max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    if len(frames) < 30:
        raise SystemExit("need a clip with at least 30 frames")

    pipeline = OccupancyPipeline(YoloPoseDetector())
    for frame in frames[:15]:  # warm-up, not counted
        pipeline.process_frame(frame)

    times = []
    for frame in frames:
        start = time.perf_counter()
        pipeline.process_frame(frame)
        times.append(time.perf_counter() - start)

    h, w = frames[0].shape[:2]
    print(f"{len(times)} frames at {w}x{h}")
    print(f"{len(times) / sum(times):.1f} frames per second")
    print(f"{statistics.median(times) * 1000:.1f} ms per frame (median)")


if __name__ == "__main__":
    main()
