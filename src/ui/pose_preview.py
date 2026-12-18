"""Doctor preview and frame-by-frame review. Only coordinates are cached."""
import logging
from pathlib import Path
from queue import Empty, Queue
from time import monotonic_ns

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtMultimedia import QVideoSink
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QSizePolicy,
    QVBoxLayout, QWidget,
)

from ui.button import Button
from ui.clip_timeline import SeekTimeline
from ui.rounded_preview import RoundedPreview

from core.mediapipe_skeleton_extractor import MODEL, detect_rgb, image_joints, video_detector
from core.timing import Measurement, measured, parameters, stage
from core.motion_profile import JOINT_NAMES, PROFILE_VERSION, extract_motion_profile
from core.pose_sequence import PoseSequence, SequenceBuilder, video_results
from models.app_state import Routine

BONES = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
         (11, 23), (12, 24), (23, 24), (23, 25), (25, 27), (24, 26), (26, 28)]


def draw_pose(rgb, joints):
    h, w = rgb.shape[:2]
    points = {i: (int(x*w), int(y*h)) for i, (x, y) in joints.items()}
    width = max(2, min(h, w) // 180)
    for a, b in BONES:
        if a in points and b in points:
            cv2.line(rgb, points[a], points[b], (0, 245, 160), width, cv2.LINE_AA)
    for point in points.values():
        cv2.circle(rgb, point, width * 2, (255, 150, 20), -1, cv2.LINE_AA)


class PoseWorker(QThread):
    live_frame = pyqtSignal(object, object)
    sample = pyqtSignal(object, object)
    preview = pyqtSignal(object, object)
    progress = pyqtSignal(str)
    analyzed = pyqtSignal(object)
    profiled = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, path=None, template=None):
        super().__init__()
        self.path = path
        self.template = template
        self.frames = Queue(maxsize=1)

    def run(self):
        try:
            with video_detector() as detector:
                if self.path is None:
                    self.live(detector)
                else:
                    self.analyze(detector)
        except Exception as error:
            self.failed.emit(str(error))

    @measured("camera")
    def live(self, detector):
        last = -1
        first = None
        parameters(model=MODEL.name)
        while not self.isInterruptionRequested():
            try:
                image, timestamp = self.frames.get(timeout=0.05)
            except Empty:
                continue
            with stage("color_conversion"):
                image = image.convertToFormat(QImage.Format.Format_RGB888)
                raw = image.constBits().asstring(image.sizeInBytes())
                rows = np.frombuffer(raw, np.uint8).reshape(image.height(), image.bytesPerLine())
                rgb = rows[:, :image.width()*3].copy().reshape(image.height(), image.width(), 3)
            last = max(last + 1, timestamp)
            if first is None:
                first = last
            parameters(width=image.width(), height=image.height(), last_timestamp_ms=last,
                       capture_span_ms=last - first)
            with stage("pose_inference"):
                result = detect_rgb(detector, rgb, last)
            self.live_frame.emit(last, rgb)
            self.sample.emit(last, result)
            joints = image_joints(result)
            self.preview.emit(rgb, joints)

    @measured("review")
    def analyze(self, detector):
        parameters(interrupted=False, cached_template=bool(self.template and self.template.is_file()))
        poses = []
        builder = None
        if self.template and self.template.is_file():
            try:
                sequence = PoseSequence.load(self.template)
                profile = sequence.metadata.get("motion_profile")
                if not isinstance(profile, dict) or profile.get("version") != PROFILE_VERSION:
                    profile = extract_motion_profile(sequence)
                self.profiled.emit(profile)
            except Exception:
                logging.exception("Cannot review motion profile")
                self.profiled.emit({"reason": "Cannot read this skeleton template."})
        else:
            # Reuse this review's inference for video-only clips. Do not write back.
            builder = SequenceBuilder()
        for timestamp, result, _ in video_results(self.path, detector):
            if self.isInterruptionRequested():
                parameters(interrupted=True)
                return
            poses.append(image_joints(result))
            if builder is not None:
                builder.append(timestamp, result)
            if len(poses) % 10 == 0:
                self.progress.emit(f"Analyzing frame {len(poses)}...")
        self.analyzed.emit(poses)
        if builder is not None:
            try:
                self.profiled.emit(extract_motion_profile(builder.finish()))
            except Exception:
                logging.exception("Cannot profile video-only clip")
                self.profiled.emit({"reason": "Cannot analyze this movement."})

    def shutdown(self):
        self.requestInterruption()
        self.wait()


class PoseView(QWidget):
    def __init__(self):
        super().__init__()
        self.mirror_preview = False
        self.picture = RoundedPreview()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self.picture, 1)
        layout.addWidget(self.status)

    def display(self, rgb, joints):
        if joints:
            rgb = rgb.copy()
            draw_pose(rgb, joints)
        h, w = rgb.shape[:2]
        image = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format.Format_RGB888)
        if self.mirror_preview:
            image = image.mirrored(True, False)
        self.picture.setPixmap(QPixmap.fromImage(image).scaled(
            self.picture.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))


class LivePreview(PoseView):
    def __init__(self):
        super().__init__()
        self.mirror_preview = True
        self.preview_time = None
        self.worker = None
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.submit)

    def start(self):
        self.total = self.detected = self.complete = self.received = 0
        self.preview_time = Measurement("live_preview", mirrored=self.mirror_preview, queue_full=0)
        self.worker = PoseWorker()
        self.worker.preview.connect(self.render)
        self.worker.failed.connect(self.error)
        self.status.setText("Starting pose detection...")
        self.worker.start()

    def submit(self, frame):
        if not self.worker or not frame.isValid():
            return
        self.received += 1
        if self.worker.frames.full() and self.worker.isRunning():
            self.preview_time.parameters["queue_full"] += 1
            return
        with stage("to_image", self.preview_time):
            image = frame.toImage()
        if image.isNull():
            return
        if self.worker.isRunning():
            self.worker.frames.put_nowait((image, monotonic_ns() // 1000000))
        else:
            if self.mirror_preview:
                image = image.mirrored(True, False)
            self.picture.setPixmap(QPixmap.fromImage(image).scaled(
                self.picture.size(), Qt.AspectRatioMode.KeepAspectRatio))

    def render(self, rgb, joints):
        if self.sender() != self.worker or not self.worker:
            return
        self.total += 1
        self.detected += bool(joints)
        self.complete += len(joints) == 12
        with stage("render", self.preview_time):
            self.display(rgb, joints)
        self.status.setText(f"Live | Joints {len(joints)}/12 | Detected {self.detected}/{self.total}"
                            f" analyzed | Received {self.received}")

    def counts(self):
        if self.worker and self.total:
            return self.received, self.total, self.detected, self.complete
        return None

    def error(self, message):
        if self.worker and self.sender() == self.worker:
            self.status.setText(f"Pose detection unavailable: {message}")

    def shutdown(self):
        if self.worker:
            self.worker.shutdown()
            self.worker = None
        if self.preview_time is not None:
            self.preview_time.parameters.update(received=self.received, rendered=self.total,
                                                detected=self.detected, complete=self.complete)
            self.preview_time.finish()
            self.preview_time = None
        self.picture.clear()
        self.status.clear()



class ReviewDialog(QDialog):
    def __init__(self, source: Routine | Path, parent):
        super().__init__(parent)
        path = source.video_path if isinstance(source, Routine) else source
        self.setWindowTitle(source.name)
        self.resize(800, 600)
        self.view = PoseView()
        self.video = cv2.VideoCapture(str(path))
        self.timer = QTimer(self)
        self.timer.setInterval(max(1, round(1000 / (self.video.get(cv2.CAP_PROP_FPS) or 30))))
        self.timer.timeout.connect(self.advance)
        self.play = Button("Play")
        self.play.set_icon("play")
        self.play.clicked.connect(self.toggle)
        self.slider = SeekTimeline()
        self.slider.set_source(path)
        self.slider.setRange(0, max(0, int(self.video.get(cv2.CAP_PROP_FRAME_COUNT))-1))
        self.slider.valueChanged.connect(self.show_frame)
        self.overlay = QCheckBox("Skeleton")
        self.overlay.setChecked(True)
        self.overlay.toggled.connect(self.show_current)
        controls = QHBoxLayout()
        close = Button("Close")
        close.clicked.connect(self.reject)
        for widget in (self.play, self.overlay, close):
            controls.addWidget(widget)
        layout = QVBoxLayout(self)
        layout.addWidget(self.view, 1)
        layout.addWidget(self.slider)
        profile_row = QHBoxLayout()
        self.profile_label = QLabel("Analyzing motion…")
        self.profile_label.setTextFormat(Qt.TextFormat.PlainText)
        self.profile_label.setWordWrap(True)
        profile_row.addWidget(self.profile_label, 1)
        self.turn = Button("Show turning pose")
        self.turn.hide()
        self.turn.clicked.connect(self.show_turn)
        profile_row.addWidget(self.turn)
        layout.addLayout(profile_row)
        if isinstance(source, Routine) and source.live_counts:
            received, total, detected, complete = source.live_counts
            summary = QLabel(f"Live (before trimming) | Received {received} | "
                             f"Detected {detected}/{total} analyzed | All 12 joints {complete}/{total}")
            summary.setWordWrap(True)
            layout.addWidget(summary)
        layout.addLayout(controls)
        self.poses = None
        self.rgb = None
        self.view.status.setText("Analyzing...")
        self.show_frame(0)
        self.worker = PoseWorker(path, source.motion_template if isinstance(source, Routine) else None)
        if self.rgb is None:
            self.profile_label.hide()
            self.view.status.setText("Cannot open this video. Check the file or try another format.")
            self.play.setEnabled(False)
            self.slider.setEnabled(False)
            self.overlay.setEnabled(False)
            return
        self.worker.progress.connect(self.view.status.setText)
        self.worker.failed.connect(self.view.status.setText)
        self.worker.analyzed.connect(self.ready)
        self.worker.profiled.connect(self.show_profile)
        self.worker.start()

    def show_profile(self, profile):
        if profile.get("status") != "ok":
            self.profile_label.setText(f"Motion profile unavailable · {profile.get('reason', 'Invalid data')}")
            return
        try:
            names = ", ".join(JOINT_NAMES[j] for j in profile["joint_ids"])
            excluded = ", ".join(JOINT_NAMES[j] for j in profile["excluded_ids"])
            turns = profile["turns"]
            self.turn_frames = [int(p["frame"]) for p in turns]
            self.turn_frame = self.turn_frames[0]
            times = "   →   ".join(f"{p['timestamp_ms'] / 1000:.2f} s" for p in turns)
            duration = profile["duration_ms"] / 1000
        except (KeyError, TypeError, ValueError):
            self.profile_label.setText("Invalid motion profile.")
            return
        text = f"Start 0.00 s   →   {times}   →   End {duration:.2f} s\nActive joints: {names}"
        if len(turns) > 1:
            self.turn.setText("Next key pose")
        if excluded:
            text += f"\nInsufficient tracking: {excluded}"
        self.profile_label.setText(text)
        self.turn.show()

    def show_turn(self):
        if self.timer.isActive():
            self.toggle()
        self.slider.setValue(self.turn_frame)
        index = self.turn_frames.index(self.turn_frame)
        self.turn_frame = self.turn_frames[(index + 1) % len(self.turn_frames)]

    def ready(self, poses):
        self.poses = poses
        self.detected = sum(map(bool, poses))
        self.complete = sum(len(joints) == 12 for joints in poses)
        self.slider.setMaximum(len(poses)-1)
        self.show_current()

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText("Play")
            self.play.set_icon("play")
        else:
            if self.slider.value() == self.slider.maximum():
                self.slider.setValue(0)
            self.timer.start()
            self.play.setText("Pause")
            self.play.set_icon("pause")

    def advance(self):
        if self.slider.value() == self.slider.maximum():
            self.toggle()
        else:
            self.slider.setValue(self.slider.value()+1)

    def show_frame(self, index):
        if int(self.video.get(cv2.CAP_PROP_POS_FRAMES)) != index:
            self.video.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, frame = self.video.read()
        if ok:
            self.rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.show_current()
        else:
            self.rgb = None
            self.view.picture.clear()
            self.view.status.setText("Cannot read frame")

    def show_current(self):
        if self.rgb is None:
            return
        index = self.slider.value()
        joints = self.poses[index] if self.poses else {}
        if self.poses:
            self.view.status.setText(f"Offline | Frame {index+1}/{len(self.poses)} | "
                                     f"Joints {len(joints)}/12 | Detected {self.detected}/{len(self.poses)}"
                                     f" | All 12 joints {self.complete}/{len(self.poses)}")
        self.view.display(self.rgb, joints if self.overlay.isChecked() else {})

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.show_current()

    def done(self, result):
        self.timer.stop()
        self.worker.shutdown()
        self.video.release()
        super().done(result)
