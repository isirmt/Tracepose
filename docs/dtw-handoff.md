# Skeleton extraction → DTW
**Team handoff · feature/skeleton-detection**

The skeleton module prepares the motion data. [calculate_dtw](../src/core/dtw.py) compares one reference repetition with one patient repetition.

```python
def calculate_dtw(reference: np.ndarray, patient: np.ndarray) -> float:
    ...
```

## What the function receives

Both inputs are **float32 NumPy arrays**. Each row is one frame. Use the same joint order and sampling rate for both inputs. The number of frames can differ.

| Input | Shape | Example for a left knee raise |
|---|---|---|
| Doctor's reference | (N, D) | 90 frames × 9 values |
| Patient's movement | (M, D) | 150 frames × 9 values |

For joint IDs `[23, 25, 27]`, each row contains **left hip XYZ, left knee XYZ, left ankle XYZ**, in that order. Coordinates are in torso lengths. Positive Y points down. The lower ankle sets Y = 0. Left and right refer to the person in the video.

## Try it with the included video

From the repository root, run `.\.venv\Scripts\python.exe` in PowerShell and paste this Python code.

```python
from src.core.dtw import calculate_dtw
from src.core.pose_sequence import PoseSequence, extract_sequence

clip = extract_sequence("dataset/raw_videos/squats/Squat 1.mp4")
joints = [23, 25, 27]  # Left hip, knee, ankle
X = clip.features(joints, rate_hz=30)
print(X.shape, X.dtype)  # 9 columns, float32
print(calculate_dtw(X, X))  # 0.0
```

To check the distance calculation without a camera or video, run the [unit tests](../tests/test_dtw.py) from PowerShell at the repository root.

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_dtw.py -v
```

## Use real recordings

Doctor mode saves the trimmed segment as a compressed NumPy archive beside the MP4. Replace the example paths below with actual files. Use one repetition per input.

```python
reference = PoseSequence.load("dataset/routine-xxxx.template")
patient = extract_sequence("patient.mp4")
X = reference.features(joints, rate_hz=30)
Y = patient.features(joints, rate_hz=30)
print(calculate_dtw(X, Y))
```

- **Joint IDs (left/right)** — shoulders 11/12, elbows 13/14, wrists 15/16, hips 23/24, knees 25/26, ankles 27/28.
- **Missing data** — features() interpolates short gaps. It raises ValueError for missing endpoints or gaps over 100 ms by default. Skip scoring and report the issue. Never fill missing coordinates with zeros.
- **Video only** — if no template exists, use extract_sequence() on the saved MP4. Both shoulders, hips and ankles must be visible for normalization.

## Interpreting the result

All selected joints share one alignment path. The function minimizes total Euclidean distance between paired frames, preferring shorter paths on ties. It divides the resulting cost by the number of frame pairs. Lower values mean more similar movements. Confirm the joint selection and thresholds with the team before turning distances into scores.
