<h1 align="center">Tracepose</h1>

<p align="center">
  <img src="src/assets/favicon.ico" alt="Tracepose icon" width="96" height="96">
</p>

<p align="center">
  <a href="https://github.com/isirmt/Tracepose/actions/workflows/tests.yml"><img src="https://github.com/isirmt/Tracepose/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/isirmt/Tracepose/releases/latest"><img src="https://img.shields.io/github/v/release/isirmt/Tracepose?label=release" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL%20v3-blue.svg" alt="License: GPL v3"></a>
</p>

<p align="center">
  <a href="https://github.com/isirmt/Tracepose/releases/latest"><img src="https://img.shields.io/badge/Download%20Windows%20installer-386f8c?style=for-the-badge&amp;logo=windows&amp;logoColor=white" alt="Download the latest Windows installer"></a>
</p>

## Screenshots

The results shown below use example data. No camera footage or personal data is included.

<table>
  <tr>
    <th width="50%">Home</th>
    <th width="50%">Practice results</th>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/home.png" alt="Tracepose home screen" width="480"></td>
    <td width="50%"><img src="docs/images/results.png" alt="Example practice results showing a score and progress chart" width="480"></td>
  </tr>
</table>

## Windows installer build

In a Windows development environment, install the application requirements and
`requirements-build.txt`, then run:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm installer/app.spec
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer/setup.iss
```

The second command requires Inno Setup 6; adjust its path if installed elsewhere.
The resulting installer is `dist/Tracepose-Setup.exe`. Application data is
stored separately in the user's local application data directory and is retained
when the application is uninstalled.

To build a draft release on GitHub, run **Build Windows release** from the Actions
tab and enter a new version such as `v0.1.0`. The workflow tests the selected
commit, builds the installer, and attaches it to a draft release for review.

## License

The application is distributed under [GPL version 3](LICENSE). Third-party
components, models and icons have their own license terms.

## How to launch the app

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

Routine data and practice history are stored in the user's local application data directory
(`%LOCALAPPDATA%\Tracepose\data` on Windows). On first launch after
this change, existing routine files, rep videos, reports, and score history are copied
from the previous locations; the originals are left in place.

## Video skeleton extractor

Place videos in labeled subdirectories under `dataset/raw_videos/`, then run the following from the project root to extract skeleton data into `dataset/extracted/skeleton_dataset.npz`:

```bash
python -m src.core.extract_skeleton_value
```

To view the extracted skeletons:

```bash
python src/core/view_skeleton.py
```
