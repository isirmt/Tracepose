# Build from the repository root: python -m PyInstaller --clean installer/app.spec
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs
from pathlib import Path

root = Path(SPECPATH).parent

datas = [
    (str(root / "src/ui/styles.qss"), "ui"),
    (str(root / "src/assets"), "assets"),
    (str(root / "models/pose_landmarker_full.task"), "models"),
    (str(root / "models/LICENSE-APACHE-2.0.txt"), "licenses"),
    (str(root / "LICENSE"), "."),
] + collect_data_files("mediapipe")
binaries = collect_dynamic_libs("mediapipe") + collect_dynamic_libs("imageio_ffmpeg")

a = Analysis([str(root / "src/app.py")], pathex=[str(root / "src")], binaries=binaries, datas=datas,
             hiddenimports=[], hookspath=[], runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Tracepose",
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, icon=str(root / "src/assets/favicon.ico"))
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Tracepose")
