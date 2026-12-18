"""Replay a recording through the same automatic tracker as patient practice."""
from .timing import measured, parameters, stage
import argparse
from pathlib import Path

from .compare_recordings import load_recording
from .mediapipe_skeleton_extractor import video_detector
from .motion_tracker import MotionReference, MotionTracker
from .pose_sequence import video_results
from .practice import assess


@measured("replay_motion")
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="One complete cycle (.template or video)")
    parser.add_argument("patient", type=Path, help="Patient video, any number of cycles")
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--max-width", type=int)
    args = parser.parse_args()
    if args.stride < 1 or (args.max_width is not None and args.max_width < 1):
        parser.error("Stride and width must be positive")
    try:
        reference = MotionReference(load_recording(args.reference))
        tracker = MotionTracker(reference)
        print(f"Joints={reference.joints} poses={len(reference.active)}")
        parameters(joints=len(reference.joints))
        count = 0
        with video_detector() as detector:
            for ms, result, _ in video_results(args.patient, detector, stride=args.stride,
                                               max_width=args.max_width):
                with stage("track"):
                    completed = tracker.append(ms, result)
                if completed:
                    count += 1
                    rep, trace = completed
                    score = assess(reference, trace)
                    distance = "unavailable" if score.distance is None else f"{score.distance:.4f}"
                    print(f"#{count} {rep.start_ms}-{rep.end_ms} ms "
                          f"DTW={distance} {score.reason}", flush=True)
        print(f"Completed: {count}")
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
