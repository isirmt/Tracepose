"""Generate a short, anonymous video for media and UI tests."""

import subprocess
from pathlib import Path

import imageio_ffmpeg


def make_video(directory):
    path = Path(directory) / "test-video.mp4"
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=10:duration=8",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        check=True, capture_output=True,
    )
    return path
