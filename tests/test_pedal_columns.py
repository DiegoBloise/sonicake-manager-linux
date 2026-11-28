"""The editor must open with two pedal columns without resizing the pedals."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtWidgets import QApplication

from sonicake_manager.gui.main_window import MainWindow
from sonicake_manager.transport import TransportError


def test_opens_with_two_columns_at_the_minimum_window_size():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        width_before = window.editor.chain.pedals["NR"].width()
        window.resize(1080, 680)
        window.show()
        app.processEvents()

        chain = window.editor.chain
        columns = sorted({pedal.x() for pedal in chain.pedals.values()})
        assert len(columns) == 2, columns
        assert chain.width() >= chain.two_column_width()
        assert {pedal.width() for pedal in chain.pedals.values()} == {width_before}
    finally:
        window.close()


def test_window_opens_without_an_alsa_sequencer(monkeypatch):
    def unavailable():
        raise TransportError("could not open ALSA sequencer (default)")

    monkeypatch.setattr("sonicake_manager.gui.main_window.list_devices", unavailable)
    monkeypatch.setattr("sonicake_manager.gui.main_window.find_devices", unavailable)

    window = MainWindow()
    try:
        assert window.port_combo.count() == 0
    finally:
        window.close()
