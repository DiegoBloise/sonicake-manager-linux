"""Restore buttons must use the snapshot taken when the preset was loaded."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtWidgets import QApplication

from sonicake_manager.gui.change_tracker import ChangeTracker
from sonicake_manager.gui.editor_tab import EditorTab
from sonicake_manager.gui.theme import _unsaved_marker_color, theme_manager
from sonicake_manager.i18n import t

STATE = {
    "presetVolume": 15,
    "presetBpm": 120,
    "cloneMode": False,
    "moduleStates": {"FX1": True},
    "selectedEffects": {"FX1": "COMP 1"},
    "parameters": {"FX1": {"Sustain": 15, "Vol": 50}},
}

NR_STATE = {
    "presetVolume": 15,
    "presetBpm": 120,
    "cloneMode": False,
    "moduleStates": {"NR": True},
    "selectedEffects": {"NR": "Gate"},
    "parameters": {"NR": {"THRE": 12}},
}


def _editor_with_snapshot(state=None, selected="FX1"):
    state = state if state is not None else STATE
    app = QApplication.instance() or QApplication([])
    del app  # keep the application alive for the widgets
    editor = EditorTab()
    editor.setEnabled(True)
    tracker = ChangeTracker()
    tracker.capture(state)

    editor.parameter_changed.connect(
        lambda module, alg, value: (
            tracker.set(("param", module, alg), value),
            editor.set_dirty(tracker.dirty()),
            editor.refresh_reset_states(),
        )
    )
    editor.module_toggled.connect(
        lambda module, on: (
            tracker.set(("module", module), on),
            editor.set_dirty(tracker.dirty()),
            editor.refresh_reset_states(),
        )
    )
    editor.effect_changed.connect(
        lambda module, effect_id: (
            tracker.drop_parameters(module),
            tracker.set(("effect", module), effect_id),
            editor.set_dirty(tracker.dirty()),
            editor.refresh_reset_states(),
        )
    )
    editor.volume_changed.connect(
        lambda value: (
            tracker.set(("volume",), value),
            editor.set_dirty(tracker.dirty()),
            editor.refresh_reset_states(),
        )
    )
    editor._selected = selected  # start on the pedal described by the state
    editor.load_state(state, None)
    editor.set_change_tracker(tracker)
    return editor, tracker


def test_hint_and_reset_button_share_the_same_row():
    editor, tracker = _editor_with_snapshot()
    editor.detail.show()
    QApplication.processEvents()
    hint = editor.detail.hint
    button = editor.detail.reset_all_button
    hint_y = hint.mapToGlobal(hint.rect().center()).y()
    button_y = button.mapToGlobal(button.rect().center()).y()
    assert abs(hint_y - button_y) <= 2


def test_per_parameter_button_restores_only_that_value():
    editor, tracker = _editor_with_snapshot()
    rows = {row.alg_id: row for row in editor.detail.rows}

    assert not rows[0].reset_button.isEnabled()
    rows[0].set_value(18)
    rows[0].value_changed.emit(18)
    assert rows[0].reset_button.isEnabled()
    assert not rows[1].reset_button.isEnabled()
    assert tracker.dirty()

    rows[0].reset_button.click()
    assert rows[0].current_value() == 15
    assert not rows[0].reset_button.isEnabled()
    assert not tracker.dirty()


def test_row_button_still_works_after_selecting_another_pedal():
    editor, tracker = _editor_with_snapshot()

    editor._on_pedal_selected("FX1")  # rebuilds the rows, as a pedal click does
    rows = {row.alg_id: row for row in editor.detail.rows}
    assert not rows[0].reset_button.isEnabled()

    rows[0].set_value(18)
    rows[0].value_changed.emit(18)
    assert rows[0].reset_button.isEnabled()


def test_reset_all_only_writes_values_that_changed():
    editor, tracker = _editor_with_snapshot()
    writes = []
    editor.parameter_changed.connect(lambda *args: writes.append(args))

    rows = {row.alg_id: row for row in editor.detail.rows}
    rows[0].set_value(18)
    rows[0].value_changed.emit(18)
    writes.clear()
    editor._reset_all()

    assert writes == [("FX1", 0, 15)]


def test_module_button_restores_every_change_in_selected_pedal():
    editor, tracker = _editor_with_snapshot()
    rows = {row.alg_id: row for row in editor.detail.rows}

    rows[0].set_value(18)
    rows[0].value_changed.emit(18)
    rows[1].set_value(80)
    rows[1].value_changed.emit(80)
    editor._on_module_toggled("FX1", False)
    assert editor.detail.reset_all_button.isEnabled()

    editor.reset_module("FX1")
    assert rows[0].current_value() == 15
    assert rows[1].current_value() == 50
    assert editor._states["FX1"] is True
    assert not editor.detail.reset_all_button.isEnabled()
    assert not tracker.dirty()


def test_top_button_restores_global_values_too():
    editor, tracker = _editor_with_snapshot()

    editor.volume_changed.emit(80)
    assert editor.reset_all_button.isEnabled()
    assert tracker.dirty()

    editor._reset_all()
    assert editor.volume.value() == 15
    assert not tracker.dirty()
    assert not editor.reset_all_button.isEnabled()


def test_toggling_another_pedal_does_not_change_right_panel_switch():
    editor, tracker = _editor_with_snapshot()
    assert editor.detail.switch.isChecked()
    editor._on_module_toggled("DLY", False)
    assert editor.detail.switch.isChecked()  # panel still shows FX1, which is on
    editor._on_module_toggled("FX1", False)
    assert not editor.detail.switch.isChecked()


def test_noise_gate_changes_can_be_restored():
    editor, tracker = _editor_with_snapshot(NR_STATE, "NR")

    assert tracker.original(("param", "NR", 0)) == 12
    rows = {row.alg_id: row for row in editor.detail.rows}
    assert 0 in rows

    rows[0].set_value(18)
    rows[0].value_changed.emit(18)
    assert rows[0].reset_button.isEnabled()
    assert editor.detail.reset_all_button.isEnabled()
    assert editor.reset_all_button.isEnabled()

    editor._reset_all()
    assert rows[0].current_value() == 12
    assert not tracker.dirty()
    assert not rows[0].reset_button.isEnabled()
    assert not editor.detail.reset_all_button.isEnabled()


def test_edits_survive_switching_to_another_pedal_and_back():
    editor, tracker = _editor_with_snapshot()
    rows = {row.alg_id: row for row in editor.detail.rows}
    rows[0].set_value(18)
    rows[0].value_changed.emit(18)

    editor._on_pedal_selected("DLY")
    editor._on_pedal_selected("FX1")
    rows = {row.alg_id: row for row in editor.detail.rows}

    assert rows[0].current_value() == 18
    assert rows[0].reset_button.isEnabled()
    assert editor.detail.reset_all_button.isEnabled()
    assert tracker.dirty()


def test_pedal_shows_unsaved_indicator_only_while_modified():
    editor, tracker = _editor_with_snapshot()
    pedal = editor.chain.pedals["FX1"]
    assert "●" not in pedal.name.text()

    rows = {row.alg_id: row for row in editor.detail.rows}
    rows[0].set_value(18)
    rows[0].value_changed.emit(18)
    assert "●" in pedal.name.text()
    assert pedal.name.property("modified") is True
    assert t("editor_pedal_modified") in pedal.toolTip()
    palette = theme_manager().palette
    assert _unsaved_marker_color(palette) != palette.css("accent")

    editor._on_pedal_selected("DLY")
    assert "●" in pedal.name.text()  # survives the panel rebuild
    assert "●" not in editor.chain.pedals["DLY"].name.text()

    editor._on_pedal_selected("FX1")
    rows = {row.alg_id: row for row in editor.detail.rows}
    rows[0].set_value(15)
    rows[0].value_changed.emit(15)
    assert "●" not in pedal.name.text()
    assert not tracker.dirty()


def test_effect_can_be_restored_from_module_button():
    editor, tracker = _editor_with_snapshot()

    other = editor.detail.effect.findData(102)
    assert other >= 0
    editor.detail.effect.setCurrentIndex(other)
    assert tracker.dirty()

    editor.reset_module("FX1")
    assert editor.detail.effect.currentData() == 101
    assert not tracker.dirty()


def test_reset_buttons_request_one_bulk_reset():
    editor, tracker = _editor_with_snapshot()
    requests = []
    editor.bulk_reset_requested.connect(requests.append)
    editor.reset_all_button.setEnabled(True)
    editor.detail.reset_all_button.setEnabled(True)

    editor.reset_all_button.click()
    editor.detail.reset_all_button.click()
    assert requests == ["", "FX1"]


def test_reset_frames_are_built_only_for_changed_values():
    editor, tracker = _editor_with_snapshot()
    rows = {row.alg_id: row for row in editor.detail.rows}
    rows[0].set_value(18)
    rows[0].value_changed.emit(18)
    editor._on_module_toggled("FX1", False)

    frames = editor.reset_frames("FX1")
    assert len(frames) == 2  # one parameter + one on/off, no effect change
    assert editor.reset_frames("DLY") == []


def test_apply_reset_updates_ui_without_emitting_writes():
    editor, tracker = _editor_with_snapshot()
    rows = {row.alg_id: row for row in editor.detail.rows}
    writes = []
    editor.parameter_changed.connect(lambda *args: writes.append(args))
    rows[0].set_value(18)
    rows[0].value_changed.emit(18)
    writes.clear()

    editor.apply_reset("FX1")
    assert writes == []
    assert rows[0].current_value() == 15
