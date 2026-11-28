"""Preset import/export buttons live in the editor and validate before writing."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QToolBar

from sonicake_manager.gui import main_window as mw
from sonicake_manager.gui.main_window import MainWindow
from sonicake_manager.preset_file import build_export, dumps_export

STATE = {
    "presetVolume": 72,
    "presetBpm": 100,
    "cloneMode": True,
    "moduleStates": {"NR": True, "DRV": False, "AMP": True},
    "selectedEffects": {"DRV": "Scream", "AMP": "Flyman B1+"},
    "parameters": {"DRV": {"Gain": 18}, "AMP": {"Bass": 46}},
    "signalChain": ["NR", "FX1", "DRV", "AMP", "IR", "EQ", "FX2", "DLY", "RVB"],
}


class StubDevice:
    """Only the read-back used after an import."""

    def __init__(self, state: dict) -> None:
        self.state_data = state

    def state(self) -> dict:
        return dict(self.state_data)

    def close(self) -> None:
        pass


def _export_file(tmp_path: Path) -> Path:
    path = tmp_path / "preset.json"
    path.write_text(
        dumps_export(build_export(STATE, slot_index=4, name="Test")), encoding="utf-8"
    )
    return path


def _window():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    app.processEvents()
    return window


def test_editor_has_icon_only_import_export_beside_bpm():
    window = _window()
    try:
        editor = window.editor
        pair = (editor.import_button, editor.export_button)
        assert [button.text() for button in pair] == ["", ""]
        assert all(
            button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
            for button in pair
        )
        assert all(not button.icon().isNull() for button in pair)
        assert editor.bpm.x() < editor.import_button.x() < editor.export_button.x()
        assert editor.export_button.x() < editor.save_button.x()
        for button in pair:
            assert button.width() < editor.save_button.width()
            assert button.height() < editor.save_button.height()
        assert not any(button.isEnabled() for button in pair)

        editor.setEnabled(True)  # the editor is greyed out until a device connects
        editor.set_preset_file_enabled(True)
        assert all(button.isEnabled() for button in pair)
        toolbar = next(
            bar
            for bar in window.findChildren(QToolBar)
            if bar.windowTitle() == "main"
        )
        toolbar_labels = [action.text() for action in toolbar.actions()]
        assert not any("Export preset" in label for label in toolbar_labels)
    finally:
        window.close()


def test_import_applies_valid_file_and_marks_edit_buffer_dirty(tmp_path, monkeypatch):
    window = _window()
    window.dev = StubDevice(STATE)
    applied: list[dict] = []

    def fake_apply(dev, data):
        applied.append(data)
        return {"applied": ["amp mode", "chain"], "skipped": ["BPM"]}

    path = _export_file(tmp_path)
    monkeypatch.setattr(mw, "apply_export", fake_apply)
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(path), "")
    )
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    try:
        window._on_import_preset()
        assert len(applied) == 1
        assert applied[0]["state"]["presetVolume"] == 72
        assert window.editor.volume.value() == 72
        assert window._changes.dirty()
        assert "2" in window.status.currentMessage()
    finally:
        window.close()


def test_import_cancel_writes_nothing(tmp_path, monkeypatch):
    window = _window()
    window.dev = StubDevice(STATE)
    path = _export_file(tmp_path)
    calls: list[dict] = []
    monkeypatch.setattr(
        mw, "apply_export", lambda dev, data: calls.append(data) or {"applied": [], "skipped": []}
    )
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(path), "")
    )
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.No,
    )
    try:
        window._on_import_preset()
        assert calls == []
        assert not window._changes.dirty()
    finally:
        window.close()


def test_import_rejects_invalid_file_before_confirming(tmp_path, monkeypatch):
    window = _window()
    window.dev = StubDevice(STATE)
    path = tmp_path / "bad.json"
    path.write_text('{"format": "not-a-preset", "version": 1, "state": {}}', encoding="utf-8")
    warnings: list[str] = []

    def record_warning(*args, **kwargs):
        warnings.append(str(args[2]))
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    monkeypatch.setattr(QMessageBox, "warning", record_warning)
    def unexpected_confirmation(*args, **kwargs):
        raise AssertionError("invalid file must not ask for confirmation")

    monkeypatch.setattr(QMessageBox, "question", unexpected_confirmation)
    calls: list[dict] = []
    monkeypatch.setattr(
        mw, "apply_export", lambda dev, data: calls.append(data) or {"applied": [], "skipped": []}
    )
    try:
        window._on_import_preset()
        assert calls == []
        assert "invalid" in warnings[0].lower()
    finally:
        window.close()
