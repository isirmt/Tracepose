"""Doctor preview and frame-by-frame review. Only coordinates are cached."""
from pathlib import Path
from queue import Empty, Queue
from time import monotonic_ns

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtMultimedia import QVideoSink
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QSlider, QVBoxLayout, QWidget,
)

from core.mediapipe_skeleton_extractor import detect_rgb, image_joints, video_detector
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
    preview = pyqtSignal(object, object)
    progress = pyqtSignal(str)
    analyzed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, path=None):
        super().__init__()
        self.path = path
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

    def live(self, detector):
        last = -1
        while not self.isInterruptionRequested():
            try:
                image, timestamp = self.frames.get(timeout=0.05)
            except Empty:
                continue
            image = image.convertToFormat(QImage.Format.Format_RGB888)
            raw = image.constBits().asstring(image.sizeInBytes())
            rows = np.frombuffer(raw, np.uint8).reshape(image.height(), image.bytesPerLine())
            rgb = rows[:, :image.width()*3].copy().reshape(image.height(), image.width(), 3)
            last = max(last + 1, timestamp)
            joints = image_joints(detect_rgb(detector, rgb, last))
            self.preview.emit(rgb, joints)

    def analyze(self, detector):
        video = cv2.VideoCapture(str(self.path))
        poses = []
        try:
            fps = video.get(cv2.CAP_PROP_FPS) or 30
            while not self.isInterruptionRequested():
                ok, frame = video.read()
                if not ok:
                    if not poses:
                        raise ValueError("Cannot decode video")
                    self.analyzed.emit(poses)
                    return
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                timestamp = round(len(poses) * 1000 / fps)
                poses.append(image_joints(detect_rgb(detector, rgb, timestamp)))
                if len(poses) % 10 == 0:
                    self.progress.emit(f"Analyzing frame {len(poses)}...")
        finally:
            video.release()

    def shutdown(self):
        self.requestInterruption()
        self.wait()


class PoseView(QWidget):
    def __init__(self):
        super().__init__()
        self.picture = QLabel()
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
        self.picture.setPixmap(QPixmap.fromImage(image).scaled(
            self.picture.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))


class LivePreview(PoseView):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.submit)

    def start(self):
        self.total = self.detected = self.complete = self.received = 0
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
            return
        image = frame.toImage()
        if image.isNull():
            return
        if self.worker.isRunning():
            self.worker.frames.put_nowait((image, monotonic_ns() // 1000000))
        else:
            self.picture.setPixmap(QPixmap.fromImage(image).scaled(
                self.picture.size(), Qt.AspectRatioMode.KeepAspectRatio))

    def render(self, rgb, joints):
        if self.sender() != self.worker or not self.worker:
            return
        self.total += 1
        self.detected += bool(joints)
        self.complete += len(joints) == 12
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
        self.play = QPushButton("Play")
        self.play.clicked.connect(self.toggle)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, max(0, int(self.video.get(cv2.CAP_PROP_FRAME_COUNT))-1))
        self.slider.valueChanged.connect(self.show_frame)
        self.overlay = QCheckBox("Skeleton")
        self.overlay.setChecked(True)
        self.overlay.toggled.connect(self.show_current)
        controls = QHBoxLayout()
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        for widget in (self.play, self.slider, self.overlay, close):
            controls.addWidget(widget)
        layout = QVBoxLayout(self)
        layout.addWidget(self.view, 1)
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
        self.worker = PoseWorker(path)
        if self.rgb is None:
            self.view.status.setText("Cannot open this video. Check the file or try another format.")
            self.play.setEnabled(False)
            self.slider.setEnabled(False)
            self.overlay.setEnabled(False)
            return
        self.worker.progress.connect(self.view.status.setText)
        self.worker.failed.connect(self.view.status.setText)
        self.worker.analyzed.connect(self.ready)
        self.worker.start()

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
        else:
            if self.slider.value() == self.slider.maximum():
                self.slider.setValue(0)
            self.timer.start()
            self.play.setText("Pause")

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
