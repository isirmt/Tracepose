"""Step 6 - evaluation: count error, event precision/recall/F1, latency, speed.

Manifest CSV (one row per test video):
    video,true_times,group
    test_front_01.mp4,"2.9;6.3;10.1;13.8",front
    test_side_01.mp4,"3.1;6.8;10.0",side
`true_times` = hand-annotated completion time (seconds) of every repetition,
separated by semicolons.  `group` is optional (e.g. front / oblique / side) and
is used for a per-group summary.
"""
import csv
import os
from collections import defaultdict

import numpy as np
from scipy.optimize import linear_sum_assignment

from .counter import count_offline, simulate_live
from .motion_io import load_cycle_template, load_landmarks


def match_events(pred, gt, tol):
    """One-to-one matching of predicted and true times within +-tol seconds."""
    if len(pred) == 0 or len(gt) == 0:
        return []
    diff = np.abs(np.array(pred)[:, None] - np.array(gt)[None, :])
    big = 1e6
    cost = np.where(diff <= tol, diff, big)
    rows, cols = linear_sum_assignment(cost)
    return [(int(i), int(j)) for i, j in zip(rows, cols) if cost[i, j] < big]


def score(pred, gt, tol=1.0):
    """Metrics for one video.  pred/gt are lists of completion times."""
    pairs = match_events(pred, gt, tol)
    tp = len(pairs)
    fp, fn = len(pred) - tp, len(gt) - tp
    prec = tp / (tp + fp) if tp + fp else (1.0 if not gt else 0.0)
    rec = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return dict(true=len(gt), pred=len(pred), count_err=abs(len(pred) - len(gt)),
                tp=tp, fp=fp, fn=fn, precision=prec, recall=rec, f1=f1,
                time_err=[abs(pred[i] - gt[j]) for i, j in pairs], pairs=pairs)


def load_manifest(path):
    base = os.path.dirname(os.path.abspath(path))
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            times = [float(x) for x in r["true_times"].split(";") if x.strip()]
            video = r["video"] if os.path.isabs(r["video"]) else os.path.join(base, r["video"])
            rows.append((video, times, (r.get("group") or "all").strip()))
    return rows


def summarize(results, title):
    """results: list of (video, group, metrics dict, latency list, fps).  Prints a table."""
    print(f"\n=== {title} ===")
    print(f"{'video':32s}{'group':9s}{'true':>5s}{'pred':>5s}{'TP':>4s}{'FP':>4s}{'FN':>4s}{'F1':>6s}")
    for v, g, m, _, _ in results:
        print(f"{os.path.basename(v)[:31]:32s}{g[:8]:9s}{m['true']:5d}{m['pred']:5d}"
              f"{m['tp']:4d}{m['fp']:4d}{m['fn']:4d}{m['f1']:6.2f}")

    def totals(rs):
        tp = sum(m["tp"] for _, _, m, _, _ in rs)
        fp = sum(m["fp"] for _, _, m, _, _ in rs)
        fn = sum(m["fn"] for _, _, m, _, _ in rs)
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        mae = np.mean([m["count_err"] for _, _, m, _, _ in rs])
        terr = [e for _, _, m, _, _ in rs for e in m["time_err"]]
        return mae, p, r, f1, (np.mean(terr) if terr else float("nan"))

    groups = defaultdict(list)
    for r in results:
        groups[r[1]].append(r)
    print("\nsummary          videos  countMAE   prec    rec     F1   timeErr(s)")
    for g, rs in list(groups.items()) + [("ALL", results)]:
        mae, p, r, f1, te = totals(rs)
        print(f"{g[:16]:16s}{len(rs):7d}{mae:10.2f}{p:7.2f}{r:7.2f}{f1:7.2f}{te:12.2f}")
    lat = [x for _, _, _, l, _ in results for x in l]
    speeds = [s for *_, s in results if s]
    if lat:
        print(f"\nlive latency (announce - completion): mean {np.mean(lat):.2f}s, "
              f"max {np.max(lat):.2f}s")
    if speeds:
        print(f"matching speed: {np.mean(speeds):.0f} frames/s "
              "(feature + DTW stage only, pose estimation not included)")


def evaluate_manifest(manifest, template_paths, tol=1.0, min_amp=0.6,
                      threshold=None, live=True):
    rows = load_manifest(manifest)
    for tp in template_paths:
        tpl = load_cycle_template(tp)      # a routine .template, a demo video or a saved Template
        results = []
        for video, gt, group in rows:
            lm = load_landmarks(video, cache=True)
            dets = count_offline(tpl, lm, threshold, min_amp)
            metrics = score([d.end_t for d in dets], gt, tol)
            lat, fps = [], None
            if live:
                ldets, fps = simulate_live(tpl, lm, threshold=threshold, min_amp=min_amp)
                lat = [d.reported_t - d.end_t for d in ldets]
            results.append((video, group, metrics, lat, fps))
        summarize(results, f"template {os.path.basename(tp)} (mode {tpl.mode}, "
                           f"features {', '.join(tpl.names)})")
