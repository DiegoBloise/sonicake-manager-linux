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
    assert applied == [(50, True)]  # first factory preset, never visited yet


def test_group_switch_restores_last_preset_of_each_group(monkeypatch):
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
    window._remember_preset(10)
    window.editor.set_presets(["" for _ in range(100)], 10)

    applied = []
    monkeypatch.setattr(
        window, "_apply_preset_selection", lambda *args: applied.append(args)
    )

    window.editor.factory_preset_button.click()
    assert applied == [(50, True)]

    # The user then picks another factory preset and goes back to user.
    window._remember_preset(71)
    window.current_index = 71
    window.editor.set_current(71)
    applied.clear()
    window.editor.user_preset_button.click()
    assert applied == [(10, False)]  # last user preset, not P01


def test_saved_slot_is_selected_after_group_switch_save(monkeypatch):
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    window = MainWindow()

    class FakeDev:
        def __getattr__(self, _name):
            return lambda *_args, **_kwargs: "ack"

    window.dev = FakeDev()
    window.current_index = 50  # edited a factory preset
    window._pending_preset_selection = (0, False)  # switch to first user preset
    window.editor.set_presets(["" for _ in range(100)], 50)
    window.editor._save_target_pending = True
    window.editor._save_target_index = 17
    window.editor._save_target_name = "Novo Nome"

    saved = []
    monkeypatch.setattr(
        window,
        "_save_editor_buffer",
        lambda index, name: saved.append((index, name)) or True,
    )
    applied = []
    monkeypatch.setattr(
        window, "_apply_preset_selection", lambda *args: applied.append(args)
    )

    window._on_save_from_editor()
    assert saved == [(17, "Novo Nome")]
    assert applied == [(17, False)]  # freshly saved slot, not the first user slot
    assert window._pending_preset_selection is None


def test_global_reset_reloads_preset_in_one_command(monkeypatch):
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    window = MainWindow()
    window.dev = object()
    window.current_index = 16
    window.editor.setEnabled(False)

    applied = []
    monkeypatch.setattr(
        window, "_apply_preset_selection", lambda *args: applied.append(args)
    )
    window.editor.bulk_reset_requested.emit("")
    assert applied == [(16, False)]
    assert window.editor.isEnabled()  # re-enabled after the batch


def test_module_reset_sends_one_batch_and_keeps_other_changes():
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    window = MainWindow()

    class FakeDev:
        def __init__(self):
            self.batches: list[list[bytes]] = []

        def write_batch(self, frames):
            self.batches.append(list(frames))
            return "ack"

        def __getattr__(self, _name):
            return lambda *_args, **_kwargs: "ack"

    dev = FakeDev()
    window.dev = dev
    state = {
        "presetVolume": 15,
        "presetBpm": 120,
        "cloneMode": False,
        "moduleStates": {"FX1": True, "DLY": True},
        "selectedEffects": {},
        "parameters": {},
    }
    window._changes.capture(state)
    window._changes.set(("module", "FX1"), False)
    window._changes.set(("module", "DLY"), False)
    window.current_index = 0
    window.editor.load_state(state, None)
    window.editor.set_change_tracker(window._changes)

    window.editor.bulk_reset_requested.emit("FX1")
    assert len(dev.batches) == 1
    assert len(dev.batches[0]) == 1  # only the changed FX1 switch
    assert not window._changes.is_modified(("module", "FX1"))
    assert window._changes.is_modified(("module", "DLY"))
    assert window._changes.dirty()
    assert window.editor.isEnabled()
