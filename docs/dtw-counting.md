# DTW distance and repetition counting

Everything here lives in `src/core/` and has no UI code. Nothing is connected to the patient
screen yet (see *Open items*).

## 1. `calculate_dtw` (the handoff function)

```python
from core.dtw import calculate_dtw           # from the repo root: src.core.dtw

x = reference.features([23, 25, 27], rate_hz=30)    # (N, 9) float32
y = patient.features([23, 25, 27], rate_hz=30)      # (M, 9) float32
distance = calculate_dtw(x, y)                      # float, lower = more similar
```

One shared warping path for all columns. The local cost is the Euclidean distance between the two
frame vectors, and the cost of the cheapest path is divided by its length. Identical inputs give
exactly `0.0`. NaN/inf, empty input, or a different number of columns raise `ValueError`, so a
missing value is never silently filled: skip the scoring and report it, as the handoff says.
Inputs must be float32 NumPy arrays. Ties prefer diagonal, then up, then left; consequently,
swapping the reference and patient can change the normalized distance.

## 2. Counting repetitions

| Module | What it does |
|---|---|
| `dtw.py` | `calculate_dtw`, plus `subsequence_dtw` / `detect`: slide a one-cycle template along a long recording and return every completed repetition |
| `features.py` | Joint angles + body-centred coordinates. `landmarks_from_sequence()` feeds it from a `PoseSequence` |
| `template.py` | `register_sequence(seq)` learns the one-cycle template from the doctor's `.template` (several reps are cut automatically; a single-rep clip is used whole) |
| `counter.py` | `count_offline` for a finished recording, `LiveCounter` for frame-by-frame |
| `service.py` | `evaluate_recording(...)` → `Evaluation` (count, match %, range %, pace %, per-rep clips) |
| `live.py` | `LiveSession` (no UI), `LiveWorker` (QThread with signals), `python -m core.live` preview window. Stops at the doctor's goal, flags reps faster than `min_rep_s` |
| `evaluate.py` | Count error, precision/recall/F1 and latency against a manifest CSV of hand-annotated times |
| `motion_io.py` | One loader for videos, routine `.template` files, `*.pose.npz` caches and saved cycle templates |
| `workers.py` | `TaskThread` for running the slow calls off the UI thread |
| `synthetic.py`, `selftest.py`, `dtw_preview.py` | Simulated skeletons, `python -m core.selftest` (run from `src`), and the 4-panel DTW picture |

```python
from core.service import evaluate_recording
from core.workers import TaskThread

self.task = TaskThread(evaluate_recording, routine.motion_template, video_path,
                       routine_name=routine.name, goal=10)
self.task.succeeded.connect(self.show_result)      # receives an Evaluation
self.task.failed.connect(self.show_error)
self.task.start()                                  # keep a reference
```

For live counting create `LiveWorker(load_cycle_template(routine.motion_template), source=0, goal=10)`
and connect `frame_ready`, `rep_counted`, `goal_reached`, `failed`. Close the Qt camera preview first:
only one thing can open the camera.

## 3. How it fits the existing code

* **One pose pipeline.** The counting code uses the app's `PoseSequence` (12 normalised 3D joints),
  not a second MediaPipe wrapper. Doctor-mode `Save` already produces what it needs.
* **No new storage.** The cycle template is derived from `routine-<id>.template` when needed
  (a few milliseconds), so `AppState` and its delete logic are unchanged.
* **3D only.** The app has no 2D landmarks, so templates built from it are always 3D. The 2D mode is
  kept for the synthetic comparison in `selftest.py` (2D fails at 45° and 90°, 3D does not).
* **Two cost scales.** `calculate_dtw` uses the Euclidean distance (handoff). `detect` uses the RMS
  difference (Euclidean / sqrt(D)) because its thresholds were tuned that way. Do not compare numbers
  between the two.

## 4. Tests

```powershell
$env:PYTHONPATH = 'src'; $env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m core.selftest        # from src; simulated skeletons, no camera
```

`tests/test_dtw.py` covers the handoff checks (zero self-distance, other speeds, bad input) and
`tests/test_counting.py` covers templates, offline and live counting, the saved-file formats and the
metrics.

## 5. Open items

* **Thresholds are not validated.** `Template.threshold` (0.3 × mean range of motion) and
  `sync_percent` are heuristics from the synthetic data and one squat video. Confirm joint selection
  and scoring thresholds with the team before turning distances into scores.
* **Long gaps are interpolated when counting.** `features.resample_features` fills any gap
  linearly, unlike `PoseSequence.features` (100 ms limit). A patient who leaves the frame for seconds
  gets a straight line through that time.
* **The goal (e.g. 10 reps) is a parameter.** The doctor cannot set it yet: `Registration`/`Routine`
  have no goal field and `RoutineNamePage` no input for it.
* **`PatientPage` is still a layout preview** ("0 / 10 times"). It needs a routine selection, a
  `LiveWorker`, and a result view.
* **Size.** `calculate_dtw` takes O(N·M) time but keeps only one row of distances and accumulated
  costs. Use `detect` to locate repetitions in whole recordings.
