"""Offline completion-event evaluation. Run with python -m core.event_eval."""
from .timing import measured, parameters, stage
import argparse
import csv
from pathlib import Path
from statistics import mean

TRUTH = ("start_ms", "turns_ms", "end_ms")
DETECTION = (*TRUTH, "dtw_distance", "reason")
EVENT = ("tolerance_ms", "status", "truth_id", "detected_id", "truth_end_ms",
         "detected_end_ms", "start_error_ms", "end_error_ms")
SUMMARY = ("tolerance_ms", "actual", "detected", "tp", "fp", "fn", "precision",
           "recall", "f1", "start_mae_ms", "end_mae_ms", "end_bias_ms")


def save(path, fields, rows):
    temp = path.with_suffix(".csv.tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)
    temp.replace(path)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"start_ms", "end_ms"} <= set(reader.fieldnames or []):
            raise ValueError(f"{path}: expected start_ms,end_ms")
        intervals = []
        for row in reader:
            start, end = int(row["start_ms"] or ""), int(row["end_ms"] or "")
            if not 0 <= start < end or (intervals and end <= intervals[-1][1]):
                raise ValueError(f"{path}:{reader.line_num}: invalid interval or completion order")
            intervals.append((start, end))
        return intervals


def match(truth, detected, tolerance):
    """Ordered one-to-one pairs: maximize TP, then minimize absolute end error."""
    # For ordered timestamps crossing pairs can always be uncrossed without
    # increasing absolute error or exceeding the tolerance.
    n, m = len(truth), len(detected)
    best = [[(0, 0)] * (m + 1) for _ in range(n + 1)]
    for i, (_, actual) in enumerate(truth, 1):
        for j, (_, predicted) in enumerate(detected, 1):
            value = max(best[i-1][j], best[i][j-1])
            delta = abs(predicted - actual)
            if delta <= tolerance:
                count, cost = best[i-1][j-1]
                value = max(value, (count + 1, cost - delta))
            best[i][j] = value

    pairs = []
    i, j = n, m
    while i or j:
        if i and best[i][j] == best[i-1][j]:
            i -= 1
            pairs.append((i, None))
        elif j and best[i][j] == best[i][j-1]:
            j -= 1
            pairs.append((None, j))
        else:
            i -= 1
            j -= 1
            pairs.append((i, j))
    return reversed(pairs)


def evaluate(truth, detected, tolerance):
    events, starts, ends = [], [], []
    for i, j in match(truth, detected, tolerance):
        start = end = ""
        if i is None:
            status = "FP"
        elif j is None:
            status = "FN"
        else:
            status = "TP"
            start = detected[j][0] - truth[i][0]
            end = detected[j][1] - truth[i][1]
            starts.append(start)
            ends.append(end)
        events.append((tolerance, status, i+1 if i is not None else "",
                       j+1 if j is not None else "", truth[i][1] if i is not None else "",
                       detected[j][1] if j is not None else "", start, end))
    a, d, tp = len(truth), len(detected), len(ends)
    summary = (tolerance, a, d, tp, d-tp, a-tp, tp/d if d else "",
               tp/a if a else "", 2*tp/(a+d) if a+d else "",
               mean(map(abs, starts)) if tp else "", mean(map(abs, ends)) if tp else "",
               mean(ends) if tp else "")
    return events, summary


@measured("event_score")
def score(folder, tolerances):
    truth = read(folder / "ground_truth.csv")
    detected = read(folder / "detections.csv")
    tolerances = list(tolerances)
    parameters(actual=len(truth), detected=len(detected), tolerances_ms=tolerances)
    events, summaries = [], []
    for tolerance in tolerances:
        with stage("match_events"):
            rows, summary = evaluate(truth, detected, tolerance)
        events.extend(rows)
        summaries.append(summary)
        print(dict(zip(SUMMARY, summary)))
    save(folder / "events.csv", EVENT, events)
    save(folder / "summary.csv", SUMMARY, summaries)


@measured("event_detect")
def detect(video, reference_path, folder):
    from .compare_recordings import load_recording
    from .mediapipe_skeleton_extractor import video_detector
    from .motion_tracker import MotionReference, MotionTracker
    from .pose_sequence import video_results
    from .practice import assess

    with stage("prepare_reference"):
        reference = MotionReference(load_recording(reference_path))
    tracker = MotionTracker(reference)
    rows = []
    with video_detector() as detector:
        for ms, result, _ in video_results(video, detector):
            with stage("track"):
                completed = tracker.append(ms, result)
            if completed:
                rep, trace = completed
                assessment = assess(reference, trace)
                rows.append((rep.start_ms, ";".join(map(str, rep.turns_ms)), rep.end_ms,
                             assessment.distance, assessment.reason))
    parameters(repetitions=len(rows), joints=len(reference.joints))
    save(folder / "detections.csv", DETECTION, rows)
    save(folder / "inputs.csv", ("video", "reference"), [(video.name, reference_path.name)])
    print(f"Detected {len(rows)} repetitions in {video.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("annotate", "detect", "score"):
        sub = commands.add_parser(command)
        sub.add_argument("folder", type=Path)
        if command != "score":
            sub.add_argument("video", type=Path)
        if command == "detect":
            sub.add_argument("reference", type=Path)
        if command == "score":
            sub.add_argument("--ms", type=int, nargs="+", default=[250, 500, 1000])
    args = parser.parse_args()
    folder = args.folder
    try:
        if args.command == "score":
            if min(args.ms) < 0:
                parser.error("Tolerance must be non-negative")
            score(folder, sorted(set(args.ms)))
            return
        import hashlib
        with args.video.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        folder.mkdir(parents=True, exist_ok=True)
        identity = folder / "video.sha256"
        if identity.exists() and identity.read_text() != digest:
            parser.error("Different video: use a separate folder per video")
        identity.write_text(digest)
        if args.command == "detect":
            detect(args.video, args.reference, folder)
        else:
            from .event_annotator import annotate
            annotate(args.video, folder / "ground_truth.csv")
    except (OSError, ValueError, RuntimeError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
