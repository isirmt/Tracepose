"""Text input with a radius that follows its height."""

from PyQt6.QtWidgets import QLineEdit


class RoundedLineEdit(QLineEdit):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        marker = "\n/* RoundedLineEdit radius */"
        stylesheet = self.styleSheet().split(marker, 1)[0]
        selector = f"QLineEdit#{self.objectName()}" if self.objectName() else "QLineEdit"
        self.setStyleSheet(f"{stylesheet}{marker}\n{selector} {{ border-radius: {self.height() // 2}px; }}")
