"""Jam Session opens from the toolbar and only runs monitoring/tuner logic."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtWidgets import QApplication, QToolBar

from sonicake_manager.gui.main_window import MainWindow


def test_app_starts_with_monitor_off():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        assert window.session.monitor_button.isChecked() is False
        assert window.session.monitor_button.text() == "Monitor"
        assert window.session.engine.active is False
        assert window.views.currentWidget() is window.tabs
        assert window.presets_view_button.isChecked() is True
        assert window.jam_session_button.isChecked() is False
    finally:
        window.close()


def test_tab_bar_keeps_its_gap_below_the_toolbar():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window.show()
        app.processEvents()
        toolbar = next(
            bar for bar in window.findChildren(QToolBar) if bar.windowTitle() == "main"
        )
        tabs_top = window.tabs.mapTo(window, QPoint(0, 0)).y()
        assert tabs_top >= toolbar.geometry().bottom() + 6
    finally:
        window.close()


def test_hidden_session_view_cannot_change_presets_window_size():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window.show()
        app.processEvents()
        central = window.centralWidget()
        for index in range(window.tabs.count()):
            window.tabs.setCurrentIndex(index)
            app.processEvents()
            assert window.views.sizeHint() == window.tabs.sizeHint()
            assert window.views.minimumSizeHint() == window.tabs.minimumSizeHint()
            assert central.sizeHint() == window.tabs.sizeHint() + QSize(0, 8)
            assert central.minimumSizeHint() == window.tabs.minimumSizeHint() + QSize(0, 8)
    finally:
        window.close()


def test_jam_session_is_a_toolbar_button_with_a_live_dot():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        assert window.tabs.count() == 5
        assert window.views.indexOf(window.session) == 1

        toolbar = next(
            bar for bar in window.findChildren(QToolBar) if bar.windowTitle() == "main"
        )
        widgets = [
            action.defaultWidget() if hasattr(action, "defaultWidget") else None
            for action in toolbar.actions()
        ]
        assert widgets.index(window.presets_view_button) < widgets.index(
            window.jam_session_button
        ) < widgets.index(window.settings_button)
        assert window.jam_session_button.text() == "Jam Session"
        assert window.presets_view_button.text() == "Presets"
        assert window.jam_session_button.isCheckable() is True
        assert window.view_group.exclusive() is True
        assert window.view_group.buttons() == [
            window.presets_view_button,
            window.jam_session_button,
        ]
        reference = window.export_size_button
        assert reference.isVisible() is False
        assert window.jam_session_button.size() == reference.sizeHint()
        assert window.presets_view_button.size() == reference.sizeHint()

        window.jam_session_button.click()
        assert window.views.currentWidget() is window.session
        assert window.jam_session_button.isChecked() is True
        # Opening the view must not act like pressing Monitor.
        assert window.session.monitor_button.isChecked() is False
        assert window.session.engine.active is False
        window.presets_view_button.click()
        assert window.views.currentWidget() is window.tabs
        assert window.presets_view_button.isChecked() is True

        window._update_session_indicator(True)
        lit = window.jam_session_button.icon()
        assert lit.isNull() is False
        window._update_session_indicator(False)
        dim = window.jam_session_button.icon()
        assert dim.isNull() is False
        assert lit.availableSizes() == dim.availableSizes()
    finally:
        window.close()


def test_level_meters_sit_to_the_right_of_the_monitor_controls():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window.resize(1080, 680)
        window.show()
        app.processEvents()
        session = window.session

        def x_of(widget):
            return widget.mapTo(window, QPoint(0, 0)).x()

        for control in (session.input_combo, session.output_combo, session.gain_slider):
            assert x_of(session.meter_left) > x_of(control)
            assert x_of(session.meter_right) > x_of(control)
        assert session.meter_left.objectName() == "levelMeter"
        assert session.meter_right.objectName() == "levelMeter"
    finally:
        window.close()


def test_opening_jam_session_loads_audio_devices(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    session = window.session

    class _Device:
        def __init__(self, description, device_id):
            self._description = description
            self._device_id = device_id

        def description(self):
            return self._description

        def id(self):
            return self._device_id

    inputs = [_Device("Pocket Master Analog Stereo", 1), _Device("Built-in Mic", 2)]
    outputs = [_Device("Pocket Master Output", 3), _Device("Speakers", 4)]
    monkeypatch.setattr(
        "sonicake_manager.gui.session_tab.input_devices", lambda: list(inputs)
    )
    monkeypatch.setattr(
        "sonicake_manager.gui.session_tab.output_devices", lambda: list(outputs)
    )
    monkeypatch.setattr(
        "sonicake_manager.gui.session_tab.preferred_input", lambda: inputs[0]
    )

    try:
        assert session.input_combo.count() == 0
        assert session.output_combo.count() == 0
        window.jam_session_button.click()
        assert [session.input_combo.itemText(i) for i in range(session.input_combo.count())] == [
            "Pocket Master Analog Stereo",
            "Built-in Mic",
        ]
        assert [session.output_combo.itemText(i) for i in range(session.output_combo.count())] == [
            "Pocket Master Output",
            "Speakers",
        ]
        assert session.input_combo.currentData().id() == 1
    finally:
        window.close()


def test_refresh_button_reloads_audio_devices(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    session = window.session

    class _Device:
        def __init__(self, description, device_id):
            self._description = description
            self._device_id = device_id

        def description(self):
            return self._description

        def id(self):
            return self._device_id

    first = [_Device("Old input", 1)]
    second = [_Device("New input", 2), _Device("Pocket Master", 3)]
    monkeypatch.setattr(
        "sonicake_manager.gui.session_tab.input_devices", lambda: list(second)
    )
    monkeypatch.setattr(
        "sonicake_manager.gui.session_tab.output_devices", lambda: list(second)
    )
    monkeypatch.setattr(
        "sonicake_manager.gui.session_tab.preferred_input", lambda: second[-1]
    )

    try:
        button = session.refresh_devices_button
        assert button.icon().isNull() is False
        assert button.toolTip() == "Reload audio devices"
        window.jam_session_button.click()
        assert session.input_combo.count() == 2
        assert session.input_combo.currentData().id() == 3

        monkeypatch.setattr(
            "sonicake_manager.gui.session_tab.input_devices", lambda: list(first)
        )
        monkeypatch.setattr(
            "sonicake_manager.gui.session_tab.output_devices", lambda: list(first)
        )
        monkeypatch.setattr(
            "sonicake_manager.gui.session_tab.preferred_input", lambda: first[0]
        )
        button.click()
        assert [session.input_combo.itemText(i) for i in range(session.input_combo.count())] == [
            "Old input"
        ]
        assert session.input_combo.currentData().id() == 1
    finally:
        window.close()


def test_audio_combos_share_one_size():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window.show()
        app.processEvents()
        session = window.session
        assert session.backend_combo.size() == session.input_combo.size()
        assert session.input_combo.size() == session.output_combo.size()
    finally:
        window.close()


def test_meter_labels_hug_the_bars():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window.show()
        app.processEvents()
        session = window.session
        for meter, label in (
            (session.meter_left, session.meter_left_label),
            (session.meter_right, session.meter_right_label),
        ):
            meter_bottom = meter.mapTo(window, QPoint(0, 0)).y() + meter.height()
            label_top = label.mapTo(window, QPoint(0, 0)).y()
            assert 0 <= label_top - meter_bottom <= 3
    finally:
        window.close()


def test_monitor_button_is_the_only_audio_switch(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    session = window.session

    class _Device:
        def description(self):
            return "test device"

    def fake_reload_devices(*, notify: bool = True):
        session.input_combo.clear()
        session.output_combo.clear()
        session.input_combo.addItem("input", _Device())
        session.output_combo.addItem("output", _Device())
        session._devices_loaded = True

    def fake_start(source, sink):
        session.engine._active = True

    def fake_stop():
        session.engine._active = False

    try:
        monkeypatch.setattr(session, "reload_devices", fake_reload_devices)
        monkeypatch.setattr(session.engine, "start", fake_start)
        monkeypatch.setattr(session.engine, "stop", fake_stop)
        session.monitor_button.click()
        assert session.engine.active is True
        assert "Live:" in session.audio_status.text()
        session.monitor_button.click()
        assert session.engine.active is False
        assert session.audio_status.text() == "Audio stopped."
    finally:
        window.close()


def test_monitor_button_has_hand_cursor_and_status_wraps():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        assert window.session.monitor_button.cursor().shape() == Qt.CursorShape.PointingHandCursor
        assert window.session.audio_status.wordWrap() is True
    finally:
        window.close()


def test_changing_devices_restarts_live_monitor(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    session = window.session

    class _Device:
        def __init__(self, description, device_id):
            self._description = description
            self._device_id = device_id

        def description(self):
            return self._description

        def id(self):
            return self._device_id

    inputs = [_Device("Input A", 1), _Device("Input B", 2)]
    outputs = [_Device("Output A", 3), _Device("Output B", 4)]
    started: list[tuple[int, int]] = []
    stops: list[bool] = []

    def fake_reload_devices(*, notify: bool = True):
        session.input_combo.clear()
        session.output_combo.clear()
        for device in inputs:
            session.input_combo.addItem(device.description(), device)
        for device in outputs:
            session.output_combo.addItem(device.description(), device)
        session._devices_loaded = True

    def fake_start(source, sink):
        session._qt_engine._active = True
        started.append((source.id(), sink.id()))

    def fake_stop():
        session._qt_engine._active = False
        stops.append(True)

    try:
        monkeypatch.setattr(session, "reload_devices", fake_reload_devices)
        monkeypatch.setattr(session._qt_engine, "start", fake_start)
        monkeypatch.setattr(session._qt_engine, "stop", fake_stop)
        session.backend_combo.setCurrentIndex(1)
        session.monitor_button.click()

        assert started == [(1, 3)]
        session.input_combo.setCurrentIndex(1)
        session.output_combo.setCurrentIndex(1)
        assert started[-1] == (2, 4)
        assert stops
        assert "Input B" in session.audio_status.text()
        assert session.monitor_button.isChecked() is True
    finally:
        window.close()


def test_jack_failure_is_reported_after_qt_fallback(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    session = window.session
    try:
        if session._jack_engine is None:
            pytest.skip("JACK library is unavailable")

        class _Device:
            def description(self):
                return "test device"

            def id(self):
                return 1

        def fake_reload_devices(*, notify: bool = True):
            session.input_combo.clear()
            session.output_combo.clear()
            session.input_combo.addItem("input", _Device())
            session.output_combo.addItem("output", _Device())
            session._devices_loaded = True

        def jack_fails(*_args):
            raise RuntimeError("server down")

        def qt_starts(*_args):
            session._qt_engine._active = True

        monkeypatch.setattr(session, "reload_devices", fake_reload_devices)
        monkeypatch.setattr(session._jack_engine, "start", jack_fails)
        monkeypatch.setattr(session._qt_engine, "start", qt_starts)
        session.backend_combo.setCurrentIndex(0)
        session.monitor_button.click()

        assert session.engine is session._qt_engine
        assert "server down" in session.audio_status.text()
        assert session.backend_combo.currentData() == "qt"
    finally:
        window.close()


def test_future_tools_are_visible_but_have_no_logic():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window.show()
        app.processEvents()
        session = window.session
        placeholders = (
            session.metro_button,
            session.bpm_spin,
            session.tap_button,
            session.beats_combo,
            session.metro_volume,
            session.category_combo,
            session.rhythm_combo,
            session.drum_play_button,
            session.drum_menu_button,
            session.drum_volume,
        )
        for control in placeholders:
            assert control.isVisible() is False  # hidden until Jam Session opens
            assert control.isEnabled() is False
            assert control.toolTip() == "em desenvolvimento"
        window.jam_session_button.click()
        app.processEvents()
        assert all(control.isVisible() for control in placeholders)
        assert all(not control.isEnabled() for control in placeholders)
        assert not hasattr(session, "note_requested")
        assert not hasattr(session, "clicks")
    finally:
        window.close()


def test_hiding_the_view_keeps_monitoring_running():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    session = window.session
    try:
        session.engine._active = True
        window.jam_session_button.click()
        window.presets_view_button.click()
        assert window.views.currentWidget() is window.tabs
        assert session.engine.active is True
        session.stop_all()
        assert session.engine.active is False
    finally:
        window.close()
