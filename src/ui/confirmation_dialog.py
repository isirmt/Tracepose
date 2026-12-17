"""Confirmation dialogs with the safe choice styled as the primary action."""

from PyQt6.QtWidgets import QMessageBox


def confirm(parent, title, message):
    dialog = QMessageBox(QMessageBox.Icon.Question, title, message, parent=parent)
    dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    no_button = dialog.button(QMessageBox.StandardButton.No)
    no_button.setObjectName("primaryButton")
    no_button.style().unpolish(no_button)
    no_button.style().polish(no_button)
    dialog.setDefaultButton(no_button)
    return dialog.exec() == QMessageBox.StandardButton.Yes
