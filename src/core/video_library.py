"""Demonstration video library: save, trim, list and delete videos.

There is no GUI code in this file, so any page can import it:

    from core.video_library import save_video, list_videos, VideoError
"""
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from imageio_ffmpeg import get_ffmpeg_exe

ALLOWED_EXT = {".mp4", ".webm", ".mov"}

# <project root>/uploads  (this file lives in <project root>/src/core/)
UPLOADS = Path(__file__).resolve().parents[2] / "uploads"


class VideoError(Exception):
    """Something went wrong. The message is ok to show to the user."""


def ffmpeg_available() -> bool:
    try:
        get_ffmpeg_exe()
        return True
    except (OSError, RuntimeError):
        return False


def list_videos() -> list:
    """Names of all saved videos, sorted."""
    UPLOADS.mkdir(exist_ok=True)
    return sorted(p.name for p in UPLOADS.iterdir() if p.suffix.lower() in ALLOWED_EXT)


def video_path(name: str) -> Path:
    """Full path of a saved video (use it for QMediaPlayer, OpenCV, ...)."""
    path = UPLOADS / Path(name).name  # .name drops any folder part
    if not path.is_file():
        raise VideoError(f"'{name}' is not in the library.")
    return path


def trim_video(src: Path, dst: Path, start: float, end: float) -> None:
    """Cut src from start to end (seconds) and write it to dst as mp4."""
    if start < 0 or end <= start:
        raise VideoError("The end has to be after the start.")
    if not ffmpeg_available():
        raise VideoError("Trimming needs ffmpeg installed on this computer.")

    cmd = [
        get_ffmpeg_exe(), "-y", "-i", str(src),
        "-ss", str(start), "-t", str(end - start),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-movflags", "+faststart",
        str(dst),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError:
        raise VideoError("Trimming failed. Is the video file ok?")
    except (OSError, RuntimeError):
        raise VideoError("Could not start ffmpeg.")


def save_video(src, start: Optional[float] = None, end: Optional[float] = None) -> Path:
    """Put a video into the library and return its new path.

    Give start and end (seconds) to save only that part, as an .mp4.
    Leave them out to save the whole video as it is.
    """
    src = Path(src)
    if not src.is_file():
        raise VideoError("That file does not exist.")
    if src.suffix.lower() not in ALLOWED_EXT:
        raise VideoError("Only .mp4, .webm or .mov files please.")

    UPLOADS.mkdir(exist_ok=True)

    if start is None or end is None:
        dst = UPLOADS / src.name
        if dst.exists() and dst.samefile(src):
            raise VideoError("That video is already in the library.")
        shutil.copy2(src, dst)
        return dst

    dst = UPLOADS / (src.stem + ".mp4")
    if dst.exists() and dst.samefile(src):
        raise VideoError("That video is already in the library. Pick the original file to trim it.")
    trim_video(src, dst, start, end)
    return dst


def delete_video(name: str) -> None:
    """Remove a saved video from the library."""
    path = video_path(name)
    try:
        path.unlink()
    except OSError:
        raise VideoError("Could not delete the video. Is it open in another program?")
