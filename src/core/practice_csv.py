"""Export one practice session as a UTF-8 CSV."""

import csv

from .timing import measured, parameters


def _safe_text(value):
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


@measured("practice_csv")
def export_practice_csv(path, routine, results, target_reps, recorded_at):
    parameters(target=target_reps, rows=0)
    threshold = routine.dtw_threshold
    with open(path, "w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["recorded_at_utc", "routine_id", "routine_name", "target_reps", "threshold",
                         "score_version", "rep_number", "dtw_distance", "result", "score", "reason"])
        for number, result in enumerate(results, 1):
            status = "Not evaluated" if result.distance is None else (
                "Matched" if result.matched(threshold) else "Above limit")
            writer.writerow([recorded_at or "", _safe_text(routine.routine_id), _safe_text(routine.name),
                             target_reps, threshold, "quadratic_v1", number,
                             "" if result.distance is None else result.distance, status,
                             "" if result.distance is None else result.score(threshold), _safe_text(result.reason)])
            parameters(rows=number)
