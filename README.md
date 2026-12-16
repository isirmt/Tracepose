# SIIT-CU group1 subject

## How to launch demo app

in the project root,

```
python -m venv .venv
```

Next,

```
(Windows)
.\.venv\Scripts\Activate.ps1

(Mac/Linux)
./.venv/bin/activate
```

Next,

```
pip install -r ./requirements.txt
```

Final,

```
(Windows)
python .\src\app.py

(Mac/Linux)
python ./src/app.py
```

### Alternative setup with uv (Windows)

From the project root, using [uv](https://docs.astral.sh/uv/getting-started/installation/):

```powershell
uv venv --python 3.13 .venv
uv pip install -r requirements.txt
.\.venv\Scripts\python.exe .\src\app.py
```

## Doctor mode

Select **For Doctor** to register or delete routine videos. Enter a routine name and select **Next**; recording starts when the camera is ready. You can also open an existing video and select the intervals to save.

See the [doctor mode documentation](docs/doctor-mode.md) for the workflow, data sharing, storage, and tests (in Japanese).

## Video skeleton extractor

Place videos in labeled subdirectories under `dataset/raw_videos/`, then run the following from the project root to extract skeleton data into `dataset/extracted/skeleton_dataset.npz`:

```bash
python -m src.core.extract_skeleton_value
```

To view the extracted skeletons:

```bash
python src/core/view_skeleton.py
```
