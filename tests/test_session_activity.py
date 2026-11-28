"""Jam Session opens from the toolbar and only runs monitoring/tuner logic."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QPoint, QSize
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
        export_button = toolbar.widgetForAction(window.export_action)
        assert export_button is not None
        assert window.jam_session_button.size() == export_button.sizeHint()
        assert window.presets_view_button.size() == export_button.sizeHint()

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


def test_monitor_button_is_the_only_audio_switch(monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    session = window.session

    class _Device:
        def description(self):
            return "test device"

    def fake_load_devices():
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
        monkeypatch.setattr(session, "_load_devices", fake_load_devices)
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
