from collections.abc import Callable
from pathlib import Path
import zipfile

from PyQt6.QtCore import QStandardPaths, QThreadPool, Qt
from PyQt6.QtGui import QIcon, QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QVBoxLayout, QWidget,
)

from ui.button import BackButton, Button, LinkButton
from ui.confirmation_dialog import confirm
from ui.page_title import PageTitle
from ui.rounded_line_edit import RoundedLineEdit
from ui.routine_thumbnails import ThumbnailTask, square_thumbnail

from models.app_state import AppState
from core.routine_validation import routine_problem
from core.routine_preset import export_presets, import_presets
from ui.routes import Page
from views.reps_page import rep_clips


class RoutineRow(QWidget):
    def __init__(self, open_reps=None):
        super().__init__()
        self.setObjectName("doctorRoutineRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.open_reps = open_reps
        if open_reps:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.review_hint = QWidget()
        self.review_hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        hint_layout = QHBoxLayout(self.review_hint)
        hint_layout.setContentsMargins(0, 0, 0, 0)
        icon = QLabel()
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "clapperboard.svg"
        icon.setPixmap(QIcon(str(icon_path)).pixmap(18, 18))
        hint_layout.addWidget(icon)
        hint_layout.addWidget(QLabel("View Reps"))
        policy = self.review_hint.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.review_hint.setSizePolicy(policy)
        self.review_hint.hide()

    def enterEvent(self, event):
        if self.open_reps:
            self.review_hint.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.review_hint.hide()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.open_reps and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.open_reps()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if self.open_reps and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.open_reps()
            event.accept()
            return
        super().keyPressEvent(event)


class PresetSelectionDialog(QDialog):
    def __init__(self, routines, parent=None):
        super().__init__(parent)
        self.setObjectName("presetSelectionDialog")
        self.setWindowTitle("Export routines")
        self.resize(420, 360)
        self.routines = list(routines)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Select routines to export"))
        self.items = QListWidget()
        self.items.setObjectName("presetRoutineList")
        self.items.setAccessibleName("Routines to export")
        for routine in self.routines:
            item = QListWidgetItem(routine.name, self.items)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
        layout.addWidget(self.items)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        export_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        export_button.setText("Export")
        export_button.setObjectName("primaryButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.items.itemChanged.connect(lambda _: buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(bool(self.selected())))
        layout.addWidget(buttons)

    def selected(self):
        return [routine for index, routine in enumerate(self.routines)
                if self.items.item(index).checkState() == Qt.CheckState.Checked]


class DoctorPage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.state = state
        self.navigate = navigate
        self.thumbnail_generation = 0
        self.thumbnail_tasks = {}
        self.setObjectName("styledPage")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 9, 12)
        actions = QVBoxLayout()
        actions.setSpacing(12)
        register = Button("Record with Camera")
        register.set_icon("video")
        title = PageTitle("Doctor", icon="stethoscope")
        actions.addWidget(title)
        self.preset_directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        register.setObjectName("primaryButton")
        register.setMinimumHeight(72)
        register.clicked.connect(self.register)
        back = BackButton()
        back.clicked.connect(lambda: navigate(Page.HOME))
        actions.addStretch()
        register_label = QLabel("Register a routine")
        register_label.setObjectName("registerRoutineHeading")
        actions.addWidget(register_label)
        actions.addWidget(register)
        self.video_directory = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.MoviesLocation
        )
        open_video = Button("Choose Video File")
        open_video.set_icon("file-up")
        open_video.setShortcut(QKeySequence.StandardKey.Open)
        open_video.setToolTip("Register a routine from a video file on this computer (Ctrl+O)")
        open_video.clicked.connect(self.open_video)
        actions.addWidget(open_video)
        separator = QLabel("or")
        separator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        actions.addWidget(separator)
        self.import_button = Button("Import Routine (.zip)")
        self.import_button.set_icon("arrow-up-from-line")
        self.import_button.clicked.connect(self.import_preset)
        actions.addWidget(self.import_button)
        self.export_button = LinkButton("Export (.zip)")
        self.export_button.setObjectName("presetExportLink")
        self.export_button.clicked.connect(self.export_preset)
        actions.addWidget(self.export_button, alignment=Qt.AlignmentFlag.AlignCenter)
        actions.addStretch()
        actions.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(actions, 2)
        column = QVBoxLayout()
        heading_row = QHBoxLayout()
        self.heading = QLabel()
        heading_row.addWidget(self.heading)
        heading_row.addStretch()
        self.remove_invalid = Button("Delete Data Wrong")
        self.remove_invalid.setObjectName("removeInvalidRoutines")
        self.remove_invalid.set_icon("trash")
        self.remove_invalid.setToolTip("Delete all routines marked Data Wrong")
        self.remove_invalid.clicked.connect(self.remove_invalid_routines)
        policy = self.remove_invalid.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.remove_invalid.setSizePolicy(policy)
        heading_row.addWidget(self.remove_invalid)
        column.addLayout(heading_row)
        self.items = QListWidget()
        self.items.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        column.addWidget(self.items)
        if state.load_errors:
            warning = QLabel("Some routines could not be loaded.")
            warning.setToolTip("\n".join(state.load_errors))
            column.addWidget(warning)
        layout.addLayout(column, 3)
        state.routines_changed.connect(self.refresh)
        self.refresh()

    def register(self):
        self.state.begin_registration()
        self.navigate(Page.ROUTINE_NAME)

    def open_video(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open Video", self.video_directory,
            "Video files (*.mp4 *.mov *.avi *.mkv *.m4v *.webm);;All files (*)",
        )
        if filename:
            path = Path(filename)
            self.video_directory = str(path.parent)
            # Same steps as camera recording, but the video comes from a file.
            self.state.begin_registration()
            self.state.registration.recording = path
            self.state.registration.from_file = True
            self.navigate(Page.ROUTINE_NAME)

    def refresh(self):
        self.thumbnail_generation += 1
        generation = self.thumbnail_generation
        thumbnails = []
        self.items.clear()
        self.heading.setText(f"Registered routines ({len(self.state.routines)})")
        has_invalid = False
        has_exportable = False
        for routine in self.state.routines:
            clips = rep_clips(routine, self.state.directory)
            reps = len(clips)
            problem = routine_problem(routine, clips)
            has_invalid |= bool(problem)
            has_exportable |= not problem
            row = RoutineRow((lambda r=routine: self.view_reps(r)) if reps else None)
            row.setAccessibleName(f"View reps for {routine.name}" if reps else f"{routine.name}: no repetition videos")
            layout = QHBoxLayout(row)
            row.thumbnail = QLabel()
            row.thumbnail.setFixedSize(72, 72)
            row.thumbnail.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(row.thumbnail)
            name = QLabel(routine.name)
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setWordWrap(True)
            name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(name, 1)
            tooltip = None
            if problem:
                info = QWidget()
                info_layout = QHBoxLayout(info)
                info_layout.setContentsMargins(0, 0, 0, 0)
                info_layout.setSpacing(4)
                icon = QLabel()
                icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "triangle-exclamation-point.svg"
                icon.setPixmap(QIcon(str(icon_path)).pixmap(18, 18))
                label = QLabel("Data Wrong")
                label.setObjectName("missingData")
                tooltip = problem
                info_layout.addWidget(icon)
                info_layout.addWidget(label)
                layout.addWidget(info)
                layout.addSpacing(8)
            layout.addWidget(row.review_hint)
            remove = Button()
            remove.setObjectName("removeRoutineButton")
            remove.set_icon("x", 20)
            remove.setFixedSize(40, 40)
            remove.setAccessibleName(f"Delete {routine.name}")
            remove.clicked.connect(lambda _, r=routine: self.remove(r))
            layout.addWidget(remove)
            if tooltip:
                row.setToolTip(tooltip)
                for widget in row.findChildren(QWidget):
                    widget.setToolTip(tooltip)
            item = QListWidgetItem(self.items)
            item.setData(Qt.ItemDataRole.UserRole, routine.routine_id)
            item.setSizeHint(row.sizeHint())
            self.items.setItemWidget(item, row)
            if clips:
                thumbnails.append((routine, clips))
        self.remove_invalid.setVisible(has_invalid)
        self.export_button.setEnabled(has_exportable)
        if thumbnails:
            task = ThumbnailTask(generation, thumbnails)
            self.thumbnail_tasks[generation] = task
            task.signals.ready.connect(self.thumbnail_ready)
            task.signals.finished.connect(self.thumbnail_finished)
            QThreadPool.globalInstance().start(task)

    def import_preset(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Import routine presets", self.preset_directory,
                                                  "Routine presets (*.zip)")
        if not filename:
            return
        self.preset_directory = str(Path(filename).parent)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            count = import_presets(filename, self.state)
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as error:
            message = str(error)
        else:
            message = None
        finally:
            QApplication.restoreOverrideCursor()
        if message is not None:
            QMessageBox.warning(self, "Import failed", f"Could not import the preset: {message}")
        else:
            QMessageBox.information(self, "Import complete", f"Imported {count} routine(s).")

    def export_preset(self):
        routines = [routine for routine in self.state.routines
                    if not routine_problem(routine, rep_clips(routine, self.state.directory))]
        if not routines:
            QMessageBox.information(self, "Export routines", "No valid routines are available to export.")
            return
        dialog = PresetSelectionDialog(routines, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        routines = dialog.selected()
        if not routines:
            return
        filename, _ = QFileDialog.getSaveFileName(self, "Export routine presets",
                                                  str(Path(self.preset_directory) / "routine-presets.zip"),
                                                  "Routine presets (*.zip)")
        if not filename:
            return
        path = Path(filename if Path(filename).suffix else filename + ".zip")
        if str(path) != filename and path.exists():
            if not confirm(self, "Replace preset?", f"Replace the existing file {path.name}?"):
                return
        self.preset_directory = str(path.parent)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            export_presets(path, routines)
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as error:
            message = str(error)
        else:
            message = None
        finally:
            QApplication.restoreOverrideCursor()
        if message is not None:
            QMessageBox.warning(self, "Export failed", f"Could not export the preset: {message}")
        else:
            QMessageBox.information(self, "Export complete", f"Exported {len(routines)} routine(s).")

    def thumbnail_ready(self, generation, routine_id, image):
        if generation != self.thumbnail_generation:
            return
        for index in range(self.items.count()):
            item = self.items.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == routine_id:
                self.items.itemWidget(item).thumbnail.setPixmap(square_thumbnail(image))
                break

    def thumbnail_finished(self, generation):
        self.thumbnail_tasks.pop(generation, None)

    def remove_invalid_routines(self):
        routines = [r for r in self.state.routines
                    if routine_problem(r, rep_clips(r, self.state.directory))]
        if not routines:
            return
        confirmed = confirm(
            self, "Delete Data Wrong routines",
            f"Delete {len(routines)} Data Wrong routine(s) and their saved data?\n\n"
            + "\n".join(r.name for r in routines),
        )
        if not confirmed:
            return
        for routine in routines:
            if not routine_problem(routine, rep_clips(routine, self.state.directory)):
                continue
            try:
                self.state.delete_routine(routine.routine_id)
            except OSError as error:
                QMessageBox.warning(self, "Deletion error", f"Could not delete {routine.name}: {error}")
                break

    def view_reps(self, routine):
        self.state.viewing = routine
        self.navigate(Page.REPS)

    def remove(self, routine):
        if confirm(self, "Delete routine", f"Delete {routine.name} and its video?"):
            try:
                self.state.delete_routine(routine.routine_id)
            except OSError as error:
                QMessageBox.warning(self, "Deletion error", str(error))


class RoutineNamePage(QWidget):
    def __init__(self, state: AppState, navigate: Callable[[Page], None]) -> None:
        super().__init__()
        self.setObjectName("styledPage")
        self.state = state
        self.navigate = navigate
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 12)
        layout.addStretch()
        label = QLabel("Enter Routine Name")
        label.setObjectName("routineNameHeading")
        layout.addWidget(label, alignment=Qt.AlignmentFlag.AlignCenter)
        self.name = RoundedLineEdit()
        self.name.setObjectName("routineNameInput")
        self.name.setPlaceholderText("e.g. Knee Raise")
        self.name.setFixedWidth(360)
        layout.addWidget(self.name, alignment=Qt.AlignmentFlag.AlignCenter)
        self.hint = QLabel()
        layout.addWidget(self.hint, alignment=Qt.AlignmentFlag.AlignCenter)
        next_button = Button("Next")
        next_button.setObjectName("primaryButton")
        next_button.set_icon("arrow-right")
        next_button.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        next_button.setEnabled(False)
        self.name.textChanged.connect(lambda text: next_button.setEnabled(bool(text.strip())))
        self.name.returnPressed.connect(next_button.click)
        next_button.clicked.connect(self.confirm)
        layout.addStretch()
        back = BackButton()
        back.clicked.connect(self.cancel)
        controls = QHBoxLayout()
        controls.addWidget(back)
        controls.addStretch()
        controls.addWidget(next_button, alignment=Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(controls)

    def showEvent(self, event):
        super().showEvent(event)
        self.name.setText(self.state.registration.name)
        self.name.setFocus()
        if self.state.registration.from_file:
            self.hint.setText("Next: choose the part of the video to keep.")
        else:
            self.hint.setText("Recording starts automatically after Next.")

    def cancel(self):
        self.state.begin_registration()
        self.navigate(Page.DOCTOR)

    def confirm(self):
        self.state.registration.name = self.name.text().strip()
        if self.state.registration.from_file:
            self.navigate(Page.CLIPPING)
        else:
            self.navigate(Page.REGISTER_CAMERA)
