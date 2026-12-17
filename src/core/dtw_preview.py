"""Visual preview of the DTW matching (the team's DynamicTimeWarping(DTW).py).

Run from the `src` folder:

    python -m core.dtw_preview                        # simulated skeletons, no camera needed
    python -m core.dtw_preview --yaw 90               # simulated camera angle (0, 45, 90)
    python -m core.dtw_preview --demo demo.mp4 --video patient.mp4     # real videos
    python -m core.dtw_preview --save preview.png     # save the picture instead of opening it

It shows four panels:
  1. the one-cycle TEMPLATE learned from the demonstration
  2. the PATIENT waveform, with every repetition found by DTW shaded green
  3. the DTW cost matrix (dark = good match) with the warping path of the best match
  4. the end-cost curve DTW uses to find where each repetition finishes
"""
import argparse

import numpy as np

from .counter import prepare
from .dtw import detect, subsequence_dtw
from .template import register


def warping_path(dirs, m, j_end):
    """Cells (template frame i, stream frame j) of the DTW path ending at (m-1, j_end)."""
    i, j, path = m - 1, j_end, [(m - 1, j_end)]
    while i > 0:
        d = dirs[i, j]
        if d == 0:
            i, j = i - 1, j - 1
        elif d == 1:
            i -= 1
        else:
            j -= 1
        path.append((i, j))
    return path[::-1]


def load_inputs(args):
    """Return (template, patient features X, time axis t, true completion times or None)."""
    if args.demo and args.video:
        from .motion_io import load_landmarks
        demo_lm, test_lm, truth = load_landmarks(args.demo), load_landmarks(args.video), None
    else:
        from .selftest import DEMO, TEST
        from .synthetic import synth_landmarks
        demo_lm, _ = synth_landmarks(DEMO, 0, seed=1)
        test_lm, truth = synth_landmarks(TEST, args.yaw, seed=10 + args.yaw)
    tpl, _ = register(demo_lm, mode=args.mode)
    X, t = prepare(tpl, test_lm)
    return tpl, X, t, truth


def make_preview(tpl, X, t, truth=None, threshold=None, min_amp=0.6):
    import matplotlib.pyplot as plt

    thr = threshold or tpl.threshold
    dets = detect(tpl.data, X, t, thr, tpl.rom, min_amp, tpl_duration=tpl.duration)
    D, dirs = subsequence_dtw(tpl.data, X)
    m = len(tpl.data)
    e = D[-1] / m
    fps = 1.0 / np.median(np.diff(t))

    fig = plt.figure(figsize=(13, 9))
    gs = fig.add_gridspec(3, 2, width_ratios=[1, 3], height_ratios=[1, 1.5, 1])
    ax_t, ax_p = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])
    ax_d, ax_e = fig.add_subplot(gs[1, :]), fig.add_subplot(gs[2, :], sharex=ax_p)

    # 1. template
    for k, name in enumerate(tpl.names):
        ax_t.plot(np.arange(m) / tpl.fps, tpl.data[:, k], label=name)
    ax_t.set_title(f"1. Template (one repetition, {tpl.duration:.1f} s)")
    ax_t.set_xlabel("time [s]")
    ax_t.legend(fontsize=8)

    # 2. patient waveform with detected repetitions
    for k, name in enumerate(tpl.names):
        ax_p.plot(t, X[:, k], label=name)
    for n, d in enumerate(dets, 1):
        ax_p.axvspan(d.start_t, d.end_t, color="tab:green", alpha=0.18)
        ax_p.text((d.start_t + d.end_t) / 2, ax_p.get_ylim()[1], f"{n}", ha="center", va="top")
    for g in truth or []:
        ax_p.plot([g], [ax_p.get_ylim()[0]], marker="^", color="red")
    ax_p.set_title(f"2. Patient waveform: {len(dets)} repetitions found "
                   "(green = DTW match" + (", red triangles = truth)" if truth else ")"))
    ax_p.legend(fontsize=8, loc="upper right")

    # 3. cost matrix + warping path of the best match
    shown = np.where(np.isfinite(D), D, np.nan)
    im = ax_d.imshow(shown, aspect="auto", origin="upper", cmap="viridis_r",
                     extent=[t[0], t[-1], m - 1, 0],
                     vmax=np.nanpercentile(shown, 90))
    if dets:
        best = min(dets, key=lambda d: d.cost)
        entry = int(np.argmin(np.abs(t - best.end_t)))
        hi = min(len(t) - 1, entry + max(3, int(0.5 * fps)))
        j_end = entry + int(np.argmin(e[entry:hi + 1]))
        path = warping_path(dirs, m, j_end)
        ax_d.plot([t[j] for _, j in path], [i for i, _ in path], color="red", lw=2,
                  label=f"warping path of the best match (cost {best.cost:.3f})")
        ax_d.legend(loc="upper right", fontsize=8)
    ax_d.set_title("3. DTW accumulated cost (template frame vs. patient time)")
    ax_d.set_ylabel("template frame")
    fig.colorbar(im, ax=ax_d, pad=0.01, label="accumulated cost")

    # 4. end-cost curve
    ax_e.plot(t, np.where(np.isfinite(e), e, np.nan), color="tab:purple")
    for d in dets:
        ax_e.axvline(d.end_t, color="tab:green", lw=1.5)
    ax_e.set_title("4. End-cost curve (low = a repetition ends here; green lines = counted)")
    ax_e.set_xlabel("time [s]")
    ax_e.set_ylim(0, np.nanpercentile(e[np.isfinite(e)], 95))
    fig.tight_layout()
    return fig, dets


def main():
    p = argparse.ArgumentParser(description="Preview of the DTW matching")
    p.add_argument("--demo", help="demonstration video (or a routine .template)")
    p.add_argument("--video", help="patient video (or a saved .pose.npz)")
    p.add_argument("--mode", choices=["2d", "3d"], default="3d")
    p.add_argument("--yaw", type=int, choices=[0, 45, 90], default=45,
                   help="simulated camera angle (only without --demo/--video)")
    p.add_argument("--threshold", type=float)
    p.add_argument("--min-amp", type=float, default=0.6)
    p.add_argument("--save", help="save the preview as a PNG instead of opening a window")
    a = p.parse_args()

    import matplotlib
    if a.save:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    tpl, X, t, truth = load_inputs(a)
    fig, dets = make_preview(tpl, X, t, truth, a.threshold, a.min_amp)
    print(f"{len(dets)} repetitions found by DTW:")
    for n, d in enumerate(dets, 1):
        print(f"  {n}: {d.start_t:5.1f} s -> {d.end_t:5.1f} s   cost {d.cost:.3f}   "
              f"range {d.amp_ratio:.2f}")
    if a.save:
        fig.savefig(a.save, dpi=110)
        print("Saved", a.save)
    else:
        plt.show()


if __name__ == "__main__":
    main()