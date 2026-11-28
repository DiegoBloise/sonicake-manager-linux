"""Unsaved state should follow the value, not the device's sticky flag."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtWidgets import QApplication, QMessageBox

from sonicake_manager.gui.change_tracker import ChangeTracker
from sonicake_manager.gui.main_window import MainWindow

STATE = {
    "presetVolume": 15,
    "presetBpm": 120,
    "cloneMode": False,
    "moduleStates": {"FX1": True},
    "selectedEffects": {"FX1": "COMP 1"},
    "parameters": {"FX1": {"Sustain": 15, "Vol": 50}},
}


def test_tracker_clears_when_value_is_restored():
    tracker = ChangeTracker()
    tracker.capture(STATE)
    assert not tracker.dirty()

    tracker.set(("param", "FX1", 0), 18)
    assert tracker.dirty()
    tracker.set(("param", "FX1", 0), 15)
    assert not tracker.dirty()

    tracker.set(("volume",), 18)
    assert tracker.dirty()
    tracker.set(("volume",), 15)
    assert not tracker.dirty()


def test_effect_switch_back_restores_clean_state():
    tracker = ChangeTracker()
    tracker.capture(STATE)

    tracker.drop_parameters("FX1")
    tracker.set(("effect", "FX1"), 102)
    assert tracker.dirty()
    tracker.drop_parameters("FX1")
    tracker.set(("effect", "FX1"), 101)
    assert not tracker.dirty()

    tracker.set(("param", "FX1", 0), 22)
    assert tracker.dirty()
    tracker.accept()
    assert not tracker.dirty()
    assert tracker.value(("param", "FX1", 0)) == 22


def test_gui_indicator_follows_restored_values():
    app = QApplication.instance() or QApplication([])
    del app
    window = MainWindow()

    class FakeDev:
        def __getattr__(self, _name):
            return lambda *_args, **_kwargs: "ack"

    window.dev = FakeDev()
    window.setEnabled(True)
    window.editor.setEnabled(True)
    window._changes.capture(STATE)
    window._sync_unsaved()
    assert not window.editor._dirty

    window.editor.volume_changed.emit(18)
    assert window.editor._dirty
    assert window.unsaved_label.text()
    window.editor.volume_changed.emit(15)
    assert not window.editor._dirty
    assert not window.unsaved_label.text()

    window.editor.parameter_changed.emit("FX1", 0, 18)
    assert window.editor._dirty
    window.editor.parameter_changed.emit("FX1", 0, 15)
    assert not window.editor._dirty


def test_group_switch_asks_before_changing_mode(monkeypatch):
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    window = MainWindow()

    class FakeDev:
        def __getattr__(self, _name):
            return lambda *_args, **_kwargs: "ack"

    window.dev = FakeDev()
    window.setEnabled(True)
    window.editor.setEnabled(True)
    window.current_index = 10
    window._changes.capture(STATE)
    window._changes.set(("param", "FX1", 0), 18)
    window._sync_unsaved()

    applied = []
    monkeypatch.setattr(
        window, "_apply_preset_selection", lambda *args: applied.append(args)
    )
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Cancel,
    )

    window.editor.factory_preset_button.click()
    assert applied == []
    assert window.editor.user_preset_button.isChecked()
    assert window._changes.dirty()

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.No,
    )
    applied.clear()
    window.editor.factory_preset_button.click()
    assert applied == [(50, True)]  # first factory preset
