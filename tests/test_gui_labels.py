"""Save-mode labels and names must match what the pedal stores."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from sonicake_manager.gui.common import preset_entry_label
from sonicake_manager.gui.editor_tab import EditorTab
from sonicake_manager.i18n import t


def test_preset_entry_label():
    assert preset_entry_label(32, "Meu Tom") == "P33 - Meu Tom"
    assert preset_entry_label(32, "") == "P33"


def test_bpm_is_read_only_with_explanation():
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    editor = EditorTab()
    editor.setEnabled(True)

    assert not editor.bpm.isEnabled()
    assert editor.bpm.toolTip() == t("editor_bpm_note")
    assert editor.bpm.testAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)

    # Loading a preset still fills the readout, but never re-enables it.
    editor.load_state(
        {
            "presetBpm": 140,
            "moduleStates": {},
            "selectedEffects": {},
            "parameters": {},
        },
        None,
    )
    assert editor.bpm.value() == 140
    assert not editor.bpm.isEnabled()


def test_left_combo_is_named_preset_and_groups_factory():
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    editor = EditorTab()
    editor.setEnabled(True)
    captions = [label.text() for label in editor.findChildren(QLabel)]
    assert t("editor_preset_label") in captions
    assert t("editor_preset_slot") in captions  # only the save panel keeps "Slot"

    names = ["" for _ in range(100)]
    names[32] = "Meu Tom"
    names[70] = "Fabrica"
    editor.set_presets(names, 32)
    combo = editor.preset_combo
    assert combo.count() == 50
    assert combo.itemData(0) == 0
    assert combo.itemData(49) == 49
    assert combo.currentData() == 32
    assert combo.itemText(32) == "P33 - Meu Tom"
    assert editor.user_preset_button.isChecked()
    assert editor.user_preset_button.text() == t("editor_preset_user")
    assert editor.factory_preset_button.text() == t("editor_preset_factory")

    requests = []
    editor.preset_group_requested.connect(requests.append)
    editor.factory_preset_button.click()
    assert requests == [True]
    assert editor.user_preset_button.isChecked()  # mode stays until accepted

    editor.set_current(50)  # accepted switch: first factory preset
    assert editor.factory_preset_button.isChecked()
    assert combo.count() == 50
    assert combo.itemData(0) == 50
    assert combo.itemData(49) == 99
    assert combo.itemText(20) == "F21 - Fabrica"
    assert combo.currentData() == 50

    editor.set_current(99)
    assert combo.currentData() == 99
    editor.set_current(10)
    assert editor.user_preset_button.isChecked()
    assert combo.currentData() == 10


def test_save_from_factory_keeps_the_edited_preset_name():
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    editor = EditorTab()
    editor.setEnabled(True)
    names = ["" for _ in range(100)]
    names[:50] = ["METAL"] * 50
    names[50] = "PocketMast"  # device limit is 10 characters
    editor.set_presets(names, 50)  # factory preset loaded and edited

    editor.show_save_target()
    assert editor.save_slot.currentIndex() == 0
    assert editor.save_slot.itemText(0) == "P01 - METAL"
    assert editor.save_name.text() == "PocketMast"  # not the destination name

    editor.save_slot.setCurrentIndex(1)
    assert editor.save_name.text() == "PocketMast"


def test_preset_combo_and_group_buttons_are_compact():
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    editor = EditorTab()
    assert editor.preset_combo.minimumWidth() <= 130
    assert editor.user_preset_button.minimumWidth() <= 45
    assert editor.factory_preset_button.minimumWidth() <= 45


def test_save_mode_hides_floppy_and_global_reset():
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    editor = EditorTab()
    editor.setEnabled(True)
    editor.set_presets(["" for _ in range(100)], 0)

    assert not editor.save_button.isHidden()
    assert not editor.reset_all_button.isHidden()

    editor.show_save_target()
    assert editor.save_button.isHidden()
    assert editor.reset_all_button.isHidden()

    editor.save_cancel.click()
    assert not editor.save_button.isHidden()
    assert not editor.reset_all_button.isHidden()

    editor.show_save_target()
    editor.save_name.setText("Meu Tom")
    editor.save_confirm.click()
    assert not editor.save_button.isHidden()
    assert not editor.reset_all_button.isHidden()


def test_save_dropdown_shows_names_and_keeps_case():
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    editor = EditorTab()
    editor.setEnabled(True)  # normally enabled by MainWindow after connecting
    names = ["" for _ in range(100)]
    names[32] = "Meu Tom"
    editor.set_presets(names, 32)

    assert editor.save_slot.itemText(32) == "P33 - Meu Tom"
    assert editor.preset_combo.itemText(32) == "P33 - Meu Tom"

    editor.show_save_target()
    assert editor.save_name.text() == "Meu Tom"

    names[17] = "Outro Slot"
    editor.set_presets(names, 32)
    editor.save_slot.setCurrentIndex(17)
    assert editor.save_name.text() == "Meu Tom"  # changing slot keeps the edited name

    editor.save_name.setText("outro Nome")
    editor.save_confirm.click()
    assert editor.save_target() == (17, "outro Nome")
