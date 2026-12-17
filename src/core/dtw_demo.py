"""Demo of calculate_dtw: runs the checks from the team handoff and shows the result.

Run from the `src` folder (or from the repo root as `python -m src.core.dtw_demo`):

    python -m core.dtw_demo                                    # sample squat video
    python -m core.dtw_demo --save dtw_demo.png                # save the picture, no window
    python -m core.dtw_demo --reference ..\\dataset\\routine-XXXX.template --patient patient.mp4

What it does, in the order of the handoff:
  1. extract the skeleton and select the joints (default: left hip, knee, ankle)
  2. compare the movement with ITSELF            -> must be 0
  3. compare it with the SAME movement at other speeds -> must stay small
  4. compare it with someone who does NOT move   -> must be clearly larger
  5. (optional) compare the doctor's reference with a real patient recording
"""
import argparse
import sys
from pathlib import Path

import numpy as np

from .dtw import calculate_dtw
from .motion_io import load_sequence

SAMPLE = Path(__file__).resolve().parents[2] / "dataset" / "raw_videos" / "squats" / "Squat 1.mp4"
NAMES = {11: "L shoulder", 12: "R shoulder", 13: "L elbow", 14: "R elbow", 15: "L wrist",
         16: "R wrist", 23: "L hip", 24: "R hip", 25: "L knee", 26: "R knee", 27: "L ankle",
         28: "R ankle"}


def stretch(x, factor):
    """The same movement played `factor` times slower (>1) or faster (<1)."""
    n = max(2, round(len(x) * factor))
    source = np.linspace(0, len(x) - 1, n)
    return np.stack([np.interp(source, np.arange(len(x)), x[:, k]) for k in range(x.shape[1])],
                    axis=1).astype(np.float32)


def features(path, joints):
    """(frames, 3 * joints) float32 at 30 Hz, or exit with the reason if it cannot be scored."""
    try:
        return load_sequence(path).features(joints, rate_hz=30)
    except ValueError as error:           # missing endpoint, long gap, undecodable video ...
        sys.exit(f"Cannot score {Path(path).name}: {error}\n"
                 "Skip scoring and report this; missing coordinates are never filled with zeros.")


def make_figure(x, variants, rows, joints, patient=None):
    import matplotlib.pyplot as plt

    column = 1 * 3 + 1 if len(joints) > 1 else 1            # y of the second joint (the knee)
    label = f"{NAMES.get(joints[min(1, len(joints) - 1)], joints[0])} height (torso lengths, down = +)"
    fig, (ax_wave, ax_bar) = plt.subplots(1, 2, figsize=(13, 5), gridspec_kw={"width_ratios": [3, 2]})
    ax_wave.plot(np.arange(len(x)) / 30, x[:, column], lw=2.5, color="black", label="reference")
    for (name, y), color in zip(variants, ("tab:blue", "tab:orange", "tab:green")):
        ax_wave.plot(np.arange(len(y)) / 30, y[:, column], lw=1.5, color=color, label=name)
    if patient is not None:
        ax_wave.plot(np.arange(len(patient)) / 30, patient[:, column], lw=1.5, ls="--",
                     color="tab:green", label="patient")
    ax_wave.set_title("The same movement at different speeds: DTW aligns them in time")
    ax_wave.set_xlabel("time [s]")
    ax_wave.set_ylabel(label)
    ax_wave.legend(fontsize=8)

    names = [r[0] for r in rows]
    values = [r[1] for r in rows]
    colors = ["tab:green" if n.startswith("patient") else "tab:red" if "not move" in n
              else "tab:blue" for n in names]
    ax_bar.barh(names[::-1], values[::-1], color=colors[::-1])
    for i, v in enumerate(values[::-1]):
        ax_bar.text(v, i, f" {v:.3f}", va="center", fontsize=9)
    ax_bar.set_title("calculate_dtw distance (lower = more similar)")
    ax_bar.set_xlim(0, max(values) * 1.25 or 1)
    fig.tight_layout()
    return fig


def main():
    p = argparse.ArgumentParser(description="Demo of calculate_dtw")
    p.add_argument("--reference", default=str(SAMPLE), help="video or routine .template")
    p.add_argument("--patient", help="optional patient video (or saved sequence) to compare")
    p.add_argument("--joints", type=int, nargs="+", default=[23, 25, 27],
                   help="joint ids, e.g. 23 25 27 = left hip, knee, ankle")
    p.add_argument("--save", help="save the figure as a PNG instead of opening a window")
    a = p.parse_args()

    print(f"1. Extracting the skeleton from {Path(a.reference).name} ...")
    x = features(a.reference, a.joints)
    print(f"   joints {a.joints} -> array {x.shape}, dtype {x.dtype}  ({len(x) / 30:.1f} s at 30 Hz)\n")

    rows = [("itself", calculate_dtw(x, x))]
    variants = []
    for factor in (2.0, 0.5):
        y = stretch(x, factor)
        variants.append((f"same movement, {1 / factor:g}x speed", y))
        rows.append((variants[-1][0], calculate_dtw(x, y)))
    still = np.repeat(x[:1], len(x), axis=0)
    rows.append(("person does not move", calculate_dtw(x, still)))
    patient = None
    if a.patient:
        patient = features(a.patient, a.joints)
        rows.append((f"patient ({Path(a.patient).name})", calculate_dtw(x, patient)))

    print("2.-5. calculate_dtw(reference, other):")
    for name, value in rows:
        print(f"   {name:34s} {value:8.4f}")

    same_speed = [v for n, v in rows if "speed" in n]
    checks = [("itself is exactly 0", rows[0][1] == 0.0),
              ("other speeds are far below 'does not move'", max(same_speed) < 0.25 * rows[3][1])]
    print()
    for text, ok in checks:
        print(f"   [{'OK' if ok else 'CHECK'}] {text}")

    fig = make_figure(x, variants, rows, a.joints, patient)
    if a.save:
        fig.savefig(a.save, dpi=110)
        print(f"\nSaved {a.save}")
    else:
        import matplotlib.pyplot as plt
        plt.show()
    return 0 if all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())