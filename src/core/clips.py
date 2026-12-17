"""Cut the counted repetitions out of a patient's recording (one short mp4 per repetition)."""
from pathlib import Path

from .video_library import trim_video


def save_repetition_clips(video_path, detections, clips_dir):
    """Write rep-01.mp4, rep-02.mp4 ... into clips_dir.  Returns the paths, in order."""
    out_dir = Path(clips_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for number, detection in enumerate(detections, 1):
        destination = out_dir / f"rep-{number:02d}.mp4"
        trim_video(Path(video_path), destination, max(0.0, detection.start_t), detection.end_t)
        paths.append(str(destination))
    return paths
