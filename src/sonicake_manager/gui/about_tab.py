"""About tab."""

from __future__ import annotations

from PySide6.QtCore import QSettings, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..i18n import current_language, t
from ..logging_setup import log_path, read_log_lines


class AboutTab(QWidget):
    language_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.text = QLabel(
            t("about_text", version=__version__, language=current_language().upper())
        )
        self.text.setWordWrap(True)

        self.language = QComboBox()
        self.language.addItem(t("lang_en"), "en")
        self.language.addItem(t("lang_pt"), "pt")
        index = self.language.findData(current_language())
        if index >= 0:
            self.language.setCurrentIndex(index)
        self.language.currentIndexChanged.connect(self._on_language)

        form = QFormLayout()
        form.addRow(t("about_language"), self.language)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(150)
        self.open_log_button = QPushButton(t("about_open_log"))
        self.open_log_button.setCursor(Qt.PointingHandCursor)
        self.open_log_button.clicked.connect(self._open_log)
        log_header = QHBoxLayout()
        log_header.addWidget(QLabel(t("about_logs")))
        log_header.addStretch(1)
        log_header.addWidget(self.open_log_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.text)
        layout.addLayout(form)
        layout.addLayout(log_header)
        layout.addWidget(self.log_view)
        layout.addStretch(1)
        self.refresh_logs()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().showEvent(event)
        self.refresh_logs()

    def refresh_logs(self) -> None:
        """Reload the tail of the persistent error log."""
        lines = read_log_lines(200)
        self.log_view.setPlainText("\n".join(lines) if lines else t("about_logs_empty"))
        bar = self.log_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _open_log(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_path())))

    def _on_language(self, _index: int) -> None:
        code = str(self.language.currentData())
        settings = QSettings("sonicake-manager", "sonicake-manager")
        settings.setValue("language", code)
        self.language_changed.emit(code)
