"""The gear menu owns theme options and previews changes without dimming."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QComboBox, QToolBar, QToolButton, QWidget

from sonicake_manager.gui.main_window import MainWindow
from sonicake_manager.gui.settings_dialog import SettingsDialog
from sonicake_manager.gui.theme import ThemeManager, theme_keys
from sonicake_manager.i18n import t


def test_settings_dialog_applies_theme_live(tmp_path):
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    manager = ThemeManager(settings=settings)
    manager.apply()
    original = manager.key

    dialog = SettingsDialog(manager)
    assert not dialog.isModal()  # the themed window behind stays visible
    assert dialog.theme_combo.count() == len(theme_keys())
    assert dialog.theme_combo.currentData() == original

    target = next(key for key in theme_keys() if key != original)
    dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData(target))
    assert manager.key == target
    assert manager.palette.color("accent").name() in QApplication.instance().styleSheet()

    manager.set_key(original)


def test_gear_replaces_toolbar_theme_controls():
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    window = MainWindow()

    gear = window.findChild(QToolButton, "settingsButton")
    assert gear is not None
    assert gear.toolTip() == t("action_settings")
    spacer = window.findChild(QWidget, "toolbarSpacer")
    assert spacer is not None and "transparent" in spacer.styleSheet()
    toolbar_combos = [
        combo
        for toolbar in window.findChildren(QToolBar)
        for combo in toolbar.findChildren(QComboBox)
    ]
    theme_items = set(theme_keys())
    assert not any(
        combo.itemData(i) in theme_items
        for combo in toolbar_combos
        for i in range(combo.count())
    )

    gear.click()
    assert window._settings_dialog is not None
    assert window._settings_dialog.isVisible()
    assert not window._settings_dialog.isModal()
