"""Replaceable asynchronous video export backend."""

from imageio_ffmpeg import get_ffmpeg_exe
from PyQt6.QtCore import QProcess


def export_clip(process: QProcess, draft, output):
    process.start(get_ffmpeg_exe(), [
        "-nostdin", "-loglevel", "error", "-n", "-abort_on", "empty_output",
        "-ss", str(draft.start_ms / 1000), "-i", str(draft.recording),
        "-t", str((draft.end_ms - draft.start_ms) / 1000),
        "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(output),
    ])
