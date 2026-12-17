"""Shared warning when either ankle is not reliably visible."""

from pathlib import Path

from PyQt6.QtCore import QPropertyAnimation, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QWidget

from core.mediapipe_skeleton_extractor import LEFT_ANKLE, RIGHT_ANKLE, image_joints


class FeetVisibilityWarning(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("feetWarning")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(Path(__file__).with_name("styles.qss").read_text(encoding="utf-8"))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "footprints.svg"
        icon = QIcon(str(icon_path))
        layout.addStretch()
        left_icon = QLabel()
        left_icon.setPixmap(icon.pixmap(24, 24))
        layout.addWidget(left_icon)
        text = QLabel("Keep both feet visible in the camera.")
        text.setObjectName("feetWarningText")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text.setWordWrap(True)
        layout.addWidget(text)
        right_icon = QLabel()
        right_icon.setPixmap(icon.pixmap(24, 24))
        layout.addWidget(right_icon)
        layout.addStretch()
        policy = self.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.setSizePolicy(policy)
        opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(opacity)
        self.animation = QPropertyAnimation(opacity, b"opacity", self)
        self.animation.setDuration(1800)
        self.animation.setStartValue(1.0)
        self.animation.setKeyValueAt(0.5, 0.55)
        self.animation.setEndValue(1.0)
        self.animation.setLoopCount(-1)
        self.missing_since = None
        self.last_sample = None
        self.hide()

    def on_sample(self, ms, result):
        visible = image_joints(result)
        if self.last_sample is not None and (ms <= self.last_sample or ms - self.last_sample > 500):
            self.reset()
        self.last_sample = ms
        if LEFT_ANKLE in visible and RIGHT_ANKLE in visible:
            self.missing_since = None
            self.animation.stop()
            self.hide()
        elif self.missing_since is None:
            self.missing_since = ms
        elif ms - self.missing_since >= 1500 and self.isHidden():
            self.show()
            self.animation.start()

    def reset(self):
        self.missing_since = None
        self.last_sample = None
        self.animation.stop()
        self.hide()
