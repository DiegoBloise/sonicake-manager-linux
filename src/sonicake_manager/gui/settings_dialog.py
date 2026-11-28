"""Gear-menu settings with a live theme preview."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..i18n import t
from .common import WheelComboBox
from .theme import (
    ThemeCustomDialog,
    ThemeManager,
    mood_keys,
    mood_label,
    theme_keys,
    theme_label,
    theme_manager,
)


class SettingsDialog(QDialog):
    """Theme options that recolor the app immediately, while still visible."""

    def __init__(
        self, manager: ThemeManager | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._manager = manager or theme_manager()
        self.setWindowTitle(t("settings_title"))
        # Modeless on purpose: a blocking modal dims/desaturates the window
        # behind it, hiding the theme change the user is trying to preview.
        self.setModal(False)

        self.theme_combo = WheelComboBox()
        for key in theme_keys():
            self.theme_combo.addItem(theme_label(key), key)
        index = self.theme_combo.findData(self._manager.key)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_selected)

        self.mood_combo = WheelComboBox()
        for key in mood_keys():
            self.mood_combo.addItem(mood_label(key), key)
        index = self.mood_combo.findData(self._manager.mood)
        if index >= 0:
            self.mood_combo.setCurrentIndex(index)
        self.mood_combo.currentIndexChanged.connect(self._on_mood_selected)

        form = QFormLayout()
        form.addRow(t("theme_label"), self.theme_combo)
        form.addRow(t("theme_style"), self.mood_combo)

        custom_button = QPushButton(t("theme_customize"))
        custom_button.clicked.connect(self._on_customize_theme)

        hint = QLabel(t("settings_hint"))
        hint.setObjectName("hint")
        hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(custom_button)
        layout.addWidget(hint)

    def _on_theme_selected(self, _index: int) -> None:
        key = self.theme_combo.currentData()
        if key is not None:
            self._manager.set_key(str(key))

    def _on_mood_selected(self, _index: int) -> None:
        key = self.mood_combo.currentData()
        if key is not None:
            self._manager.set_mood(str(key))

    def _on_customize_theme(self) -> None:
        ThemeCustomDialog(self._manager, self).exec()
