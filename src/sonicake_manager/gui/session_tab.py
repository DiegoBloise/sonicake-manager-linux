"""Jam Session view: hear the guitar, tune it, and see future tools."""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSlider,
    QSpinBox,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..audio.engine import SessionAudioEngine, input_devices, output_devices, preferred_input
from ..audio.jack_backend import JackAudioEngine
from ..i18n import t
from .common import WheelComboBox, WheelSlider
from .tuner_widget import TunerDisplay

PLACEHOLDER_TIP = "em desenvolvimento"


class SessionTab(QWidget):
    """Toolbar view for local audio monitoring and pitch detection."""

    cc_requested = Signal(int, int)
    status_message = Signal(str)
    active_changed = Signal(bool)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        # The hidden page must not inflate the presets window's size hint.
        return QSize(0, 0)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return QSize(0, 0)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._jack_available = JackAudioEngine.is_available()
        self._qt_engine: SessionAudioEngine = SessionAudioEngine(self)
        self._jack_engine = JackAudioEngine(self) if self._jack_available else None
        for engine in filter(None, (self._qt_engine, self._jack_engine)):
            engine.pitch_detected.connect(self._on_pitch)
            engine.levels_changed.connect(self._on_levels)
            engine.error_occurred.connect(self._on_audio_error)
        self.engine = self._create_engine("jack" if self._jack_available else "qt")
        self._devices_loaded = False
        self._device_connected = False

        self.backend_combo = WheelComboBox()
        self.backend_combo.addItem(t("session_backend_jack"), "jack")
        self.backend_combo.addItem(t("session_backend_qt"), "qt")
        self.backend_combo.setCurrentIndex(0 if self._jack_available else 1)
        self.backend_combo.setEnabled(self._jack_available)
        self.input_combo = WheelComboBox()
        self.output_combo = WheelComboBox()
        # Device names vary wildly in length; pin all three combos to the same
        # size so the form never grows one field when a long name is loaded.
        combo_size = QSize(260, 30)
        for combo in (self.backend_combo, self.input_combo, self.output_combo):
            combo.setFixedSize(combo_size)

        self.refresh_devices_button = QToolButton()
        self.refresh_devices_button.setObjectName("sessionRefreshButton")
        self.refresh_devices_button.setIcon(
            QApplication.style().standardIcon(QStyle.StandardPixmap.SP_BrowserReload)
        )
        self.refresh_devices_button.setToolTip(t("session_refresh_devices"))
        self.refresh_devices_button.setCursor(Qt.PointingHandCursor)
        self.refresh_devices_button.setFixedSize(30, 30)
        self.refresh_devices_button.clicked.connect(self.reload_devices)

        self.monitor_button = QPushButton(t("session_monitor"))
        self.monitor_button.setCheckable(True)
        # One control: checking it opens the device and starts monitoring.
        self.monitor_button.setChecked(False)
        self.monitor_button.setCursor(Qt.PointingHandCursor)
        self.monitor_button.setToolTip(t("session_monitor"))
        self.gain_slider = WheelSlider(Qt.Horizontal)
        self.gain_slider.setRange(0, 100)
        self.gain_slider.setValue(70)
        self.gain_label = QLabel("70%")
        self.meter_left = QProgressBar()
        self.meter_right = QProgressBar()
        for meter in (self.meter_left, self.meter_right):
            meter.setOrientation(Qt.Orientation.Vertical)
            meter.setObjectName("levelMeter")
            meter.setRange(0, 100)
            meter.setTextVisible(False)
            meter.setFixedSize(18, 110)
        self.audio_status = QLabel(t("session_audio_idle"))
        # A live status mentions both device names; wrap it so a long chain
        # cannot widen the audio group and squeeze the tuner.
        self.audio_status.setWordWrap(True)
        self.latency_label = QLabel(t("session_latency", ms=0))
        self.latency_timer = QTimer(self)
        self.latency_timer.setInterval(500)
        self.latency_timer.timeout.connect(self._update_latency)

        output_row = QHBoxLayout()
        output_row.addWidget(self.output_combo)
        output_row.addWidget(self.refresh_devices_button)

        audio_form = QFormLayout()
        audio_form.addRow(t("session_backend"), self.backend_combo)
        audio_form.addRow(t("session_input"), self.input_combo)
        audio_form.addRow(t("session_output"), output_row)

        audio_group = QGroupBox(t("session_audio_group"))
        audio_layout = QVBoxLayout(audio_group)
        # Meters sit to the right of the backend/input/output combos.
        panes = QHBoxLayout()
        panes.addLayout(audio_form, stretch=1)
        panes.addLayout(self._meter_layout())
        audio_layout.addLayout(panes)

        # Monitor and gain share one row below the meters so the switch stays
        # high in the panel; latency/status readouts come last.
        controls = QHBoxLayout()
        controls.addWidget(self.monitor_button)
        controls.addSpacing(10)
        controls.addWidget(QLabel(t("session_gain")))
        controls.addWidget(self.gain_slider, stretch=1)
        controls.addWidget(self.gain_label)
        audio_layout.addLayout(controls)
        audio_layout.addWidget(self.audio_status)
        audio_layout.addWidget(self.latency_label)

        self.tuner_display = TunerDisplay(self)
        self.tuner_display.set_reading("–", 0.0, 0.0, 0.0)
        self.pedal_tuner_button = QPushButton(t("session_pedal_tuner"))
        self.pedal_tuner_button.setCheckable(True)
        tuner_group = QGroupBox(t("session_tuner_group"))
        tuner_layout = QVBoxLayout(tuner_group)
        tuner_layout.addWidget(self.tuner_display, stretch=1)
        tuner_layout.addWidget(self.pedal_tuner_button)

        # Future tools stay on screen as inert placeholders.  They have no
        # timers, players, signals or pattern data behind them.
        self.metro_button = QPushButton(t("session_metronome"))
        self.metro_button.setCheckable(True)
        self.bpm_spin = QSpinBox()
        self.bpm_spin.setRange(40, 240)
        self.bpm_spin.setValue(120)
        self.tap_button = QPushButton(t("session_tap"))
        self.metro_volume = QSlider(Qt.Horizontal)
        self.metro_volume.setRange(0, 100)
        self.metro_volume.setValue(60)
        self.beats_combo = WheelComboBox()
        for beats in (2, 3, 4, 6):
            self.beats_combo.addItem(f"{beats}/4", beats)
        self.beats_combo.setCurrentIndex(2)
        metro_group = QGroupBox(t("session_metronome_group"))
        metro_form = QFormLayout(metro_group)
        metro_form.addRow(self.metro_button, self.bpm_spin)
        metro_form.addRow(self.tap_button, self.beats_combo)
        metro_form.addRow(t("session_volume"), self.metro_volume)

        self.category_combo = WheelComboBox()
        self.category_combo.addItem(t("session_all_styles"), "*")
        for category in ("Blues", "Electronic", "Funk", "Jazz", "Pop", "Rock", "World"):
            self.category_combo.addItem(category, category)
        self.rhythm_combo = WheelComboBox()
        self.rhythm_combo.addItem("1")
        self.drum_play_button = QPushButton(t("session_drum_play"))
        self.drum_play_button.setCheckable(True)
        self.drum_menu_button = QPushButton(t("session_drum_menu"))
        self.drum_menu_button.setCheckable(True)
        self.drum_volume = QSlider(Qt.Horizontal)
        self.drum_volume.setRange(0, 100)
        self.drum_volume.setValue(80)
        self.rhythm_info = QLabel(t("session_rhythm_info").format(
            signature="4/4", category="Rock", tempo=120
        ))
        drum_group = QGroupBox(t("session_drum_group"))
        drum_form = QFormLayout(drum_group)
        drum_form.addRow(t("session_style"), self.category_combo)
        drum_form.addRow(t("session_rhythm"), self.rhythm_combo)
        drum_form.addRow(self.rhythm_info)
        drum_form.addRow(t("session_volume"), self.drum_volume)
        drum_buttons = QHBoxLayout()
        drum_buttons.addWidget(self.drum_play_button)
        drum_buttons.addWidget(self.drum_menu_button)
        drum_form.addRow(drum_buttons)

        self.status = QLabel(t("session_hint"))
        self.status.setWordWrap(True)

        top = QHBoxLayout()
        top.addWidget(audio_group, stretch=2)
        top.addWidget(tuner_group, stretch=1)
        bottom = QHBoxLayout()
        bottom.addWidget(metro_group, stretch=1)
        bottom.addWidget(drum_group, stretch=2)
        layout = QVBoxLayout(self)
        layout.addLayout(top, stretch=3)
        layout.addLayout(bottom, stretch=2)
        layout.addWidget(self.status)

        self._disable_placeholder(
            metro_group,
            self.metro_button,
            self.bpm_spin,
            self.tap_button,
            self.beats_combo,
            self.metro_volume,
            drum_group,
            self.category_combo,
            self.rhythm_combo,
            self.drum_play_button,
            self.drum_menu_button,
            self.drum_volume,
            self.rhythm_info,
        )

        self.monitor_button.toggled.connect(self._on_monitor_toggled)
        self.gain_slider.valueChanged.connect(self._on_gain_changed)
        self.backend_combo.currentIndexChanged.connect(self._on_backend_changed)
        self.input_combo.currentIndexChanged.connect(self._on_device_selection_changed)
        self.output_combo.currentIndexChanged.connect(self._on_device_selection_changed)
        self.pedal_tuner_button.toggled.connect(self._on_pedal_tuner)
        self.set_device_connected(False)

    # -- construction helpers --------------------------------------------------

    def _disable_placeholder(self, *widgets: QWidget) -> None:
        """Leave controls visible, but inert and hoverable for their tooltip."""
        for widget in widgets:
            if isinstance(widget, QGroupBox):
                widget.setToolTip(PLACEHOLDER_TIP)
                widget.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
                continue
            widget.setEnabled(False)
            widget.setToolTip(PLACEHOLDER_TIP)
            widget.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)

    def _create_engine(self, backend: str):
        if backend == "qt" or self._jack_engine is None:
            return self._qt_engine
        return self._jack_engine

    def _meter_layout(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        for meter, name, attribute in (
            (self.meter_left, "L", "meter_left_label"),
            (self.meter_right, "R", "meter_right_label"),
        ):
            column = QVBoxLayout()
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(0)
            column.addWidget(meter, alignment=Qt.AlignmentFlag.AlignHCenter)
            label = QLabel(name)
            label.setObjectName("meterChannel")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setFixedHeight(12)
            setattr(self, attribute, label)
            column.addWidget(label)
            row.addLayout(column)
        return row

    # -- device connection -----------------------------------------------------

    def set_device_connected(self, connected: bool) -> None:
        self._device_connected = bool(connected)
        self.pedal_tuner_button.setEnabled(self._device_connected)

    def is_active(self) -> bool:
        """True while audio is open, even after the view is hidden."""
        return bool(self.engine.active)

    def _notify_active(self) -> None:
        self.active_changed.emit(self.is_active())

    def _uncheck_monitor(self) -> None:
        self.monitor_button.blockSignals(True)
        self.monitor_button.setChecked(False)
        self.monitor_button.blockSignals(False)

    def stop_all(self) -> None:
        self._uncheck_monitor()
        self._stop_audio()

    def reload_devices(self, *, notify: bool = True) -> None:
        """(Re)fill Input/Output from the audio server, keeping the selection."""
        previous_input = self.input_combo.currentData()
        previous_output = self.output_combo.currentData()
        # Rebuilding the lists must not look like a user device change.
        with QSignalBlocker(self.input_combo), QSignalBlocker(self.output_combo):
            self.input_combo.clear()
            self.output_combo.clear()
            for device in input_devices():
                self.input_combo.addItem(device.description(), device)
            for device in output_devices():
                self.output_combo.addItem(device.description(), device)

            def select(combo, previous) -> bool:
                if previous is None:
                    return False
                for index in range(combo.count()):
                    if combo.itemData(index).id() == previous.id():
                        combo.setCurrentIndex(index)
                        return True
                return False

            if not select(self.input_combo, previous_input):
                preferred = preferred_input()
                if preferred is not None:
                    select(self.input_combo, preferred)
            select(self.output_combo, previous_output)
        self._devices_loaded = True
        if notify:
            self.status_message.emit(t("session_devices_reloaded"))

    def _ensure_devices_loaded(self) -> None:
        if not self._devices_loaded:
            self.reload_devices(notify=False)

    # -- audio -----------------------------------------------------------------

    def _on_monitor_toggled(self, checked: bool) -> None:
        if checked:
            self._start_audio()
        else:
            self._stop_audio()

    def _start_audio(self) -> None:
        self._ensure_devices_loaded()
        source = self.input_combo.currentData()
        sink = self.output_combo.currentData()
        if source is None or sink is None:
            self.audio_status.setText(t("session_no_devices"))
            self._uncheck_monitor()
            return
        fallback_reason: str | None = None
        try:
            self.engine.start(source, sink)
        except RuntimeError as exc:
            if self.backend_combo.currentData() == "jack":
                fallback_reason = t("session_backend_jack_error", message=exc)
                self.backend_combo.blockSignals(True)
                self.backend_combo.setCurrentIndex(1)
                self.backend_combo.blockSignals(False)
                self.engine = self._create_engine("qt")
                try:
                    self.engine.start(source, sink)
                except RuntimeError:
                    self.audio_status.setText(str(exc))
                    self._uncheck_monitor()
                    self._notify_active()
                    return
            else:
                self.audio_status.setText(str(exc))
                self._uncheck_monitor()
                self._notify_active()
                return
        self._apply_audio_settings()
        self._set_live_status(source, sink, fallback_reason)
        self.latency_timer.start()
        self._update_latency()
        self._notify_active()

    def _set_live_status(self, source, sink, fallback_reason: str | None = None) -> None:
        status = (
            f"{t('session_audio_live', source=source.description(), sink=sink.description())}"
            f" · {self.backend_combo.currentText()}"
        )
        if fallback_reason is not None:
            status = f"{status} · {fallback_reason}"
        self.audio_status.setText(status)

    def _on_device_selection_changed(self, *_args) -> None:
        """Switch the live stream as soon as Input or Output is changed."""
        if not self.engine.active:
            return
        source = self.input_combo.currentData()
        sink = self.output_combo.currentData()
        if source is None or sink is None:
            return
        self.engine.stop()
        try:
            self.engine.start(source, sink)
        except RuntimeError as exc:
            self.audio_status.setText(str(exc))
            self._uncheck_monitor()
            self._notify_active()
            return
        self._apply_audio_settings()
        self._set_live_status(source, sink)
        self._update_latency()
        self._notify_active()

    def _stop_audio(self) -> None:
        if self.engine.active:
            self.engine.stop()
        self.latency_timer.stop()
        self.latency_label.setText(t("session_latency", ms=0))
        self.audio_status.setText(t("session_audio_idle"))
        self._notify_active()

    def _on_backend_changed(self) -> None:
        if self.engine.active:
            self._uncheck_monitor()
            self._stop_audio()
        self.engine = self._create_engine(self.backend_combo.currentData())
        self._apply_audio_settings()
        self._notify_active()

    def _update_latency(self) -> None:
        self.latency_label.setText(t("session_latency", ms=round(self.engine.latency_ms)))

    def _on_gain_changed(self, value: int) -> None:
        self.gain_label.setText(f"{value}%")
        self._apply_audio_settings()

    def _apply_audio_settings(self) -> None:
        self.engine.set_monitor(self.monitor_button.isChecked(), self.gain_slider.value() / 100.0)

    def _on_levels(self, left: float, right: float) -> None:
        self.meter_left.setValue(round(left * 100))
        self.meter_right.setValue(round(right * 100))

    def _on_pitch(self, label: str, cents: float, frequency: float, confidence: float) -> None:
        self.tuner_display.set_reading(label, cents, frequency, confidence)

    def _on_audio_error(self, message: str) -> None:
        self._uncheck_monitor()
        self._stop_audio()
        self.audio_status.setText(t("session_audio_error", message=message))
        self.status_message.emit(self.audio_status.text())

    # -- device controls -------------------------------------------------------

    def _on_pedal_tuner(self, checked: bool) -> None:
        self.cc_requested.emit(58, 127 if checked else 0)
