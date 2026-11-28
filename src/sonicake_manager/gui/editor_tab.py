"""Current-preset editor: a pedalboard chain and a per-pedal control panel."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..i18n import t
from ..validation import is_valid_name, name_filter_hint
from .common import (
    MODULE_ORDER,
    WheelComboBox,
    WheelDoubleSpinBox,
    WheelSlider,
    WheelSpinBox,
    effect_catalog,
    effect_params,
    preset_entry_label,
    preset_label,
    reapply_style,
)
from .pedal_widgets import ChainPanel, LedWidget, module_label
from .theme import theme_manager


class ParameterRow(QWidget):
    """Label + neon slider + readout for one algId; syncs both ways."""

    value_changed = Signal(object)  # emitted on explicit user edits

    def __init__(self, descriptor: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.descriptor = descriptor
        self.name = descriptor.get("name", "?")
        self.alg_id = int(descriptor.get("algId", 0))
        self.minimum = float(descriptor.get("min", 0))
        self.maximum = float(descriptor.get("max", 100))
        self.step = float(descriptor.get("step", 1))
        self._scale = 10 if self.step < 1 else 1

        self.label = QLabel(self.name)
        self.label.setObjectName("paramName")
        self.label.setMinimumWidth(90)

        self.slider = WheelSlider(Qt.Horizontal)
        self.slider.setRange(int(self.minimum * self._scale), int(self.maximum * self._scale))
        self.slider.valueChanged.connect(self._on_slider_value)
        self.slider.sliderReleased.connect(self._on_slider_released)

        self.value = QLabel()
        self.value.setObjectName("paramValue")

        if self._scale == 1:
            self.spin: WheelSpinBox | WheelDoubleSpinBox = WheelSpinBox()
            self.spin.setRange(int(self.minimum), int(self.maximum))
        else:
            self.spin = WheelDoubleSpinBox()
            self.spin.setRange(self.minimum, self.maximum)
            self.spin.setSingleStep(self.step)
            self.spin.setDecimals(1)
        self.spin.editingFinished.connect(self._on_spin_edited)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(8)
        layout.addWidget(self.label)
        layout.addWidget(self.slider, stretch=1)
        layout.addWidget(self.value)
        layout.addWidget(self.spin)

    # -- programmatic set (signals blocked) ----------------------------------

    def set_value(self, value) -> None:
        for widget in (self.slider, self.spin):
            widget.blockSignals(True)
        try:
            self.slider.setValue(int(round(float(value) * self._scale)))
            self.spin.setValue(float(value) if self._scale > 1 else int(round(float(value))))
        finally:
            for widget in (self.slider, self.spin):
                widget.blockSignals(False)
        self._update_readout()

    def _current_value(self) -> float | int:
        value = float(self.spin.value())
        return round(value, 1) if self._scale > 1 else int(round(value))

    def _update_readout(self) -> None:
        value = self.slider.value() / self._scale if self._scale > 1 else self.slider.value()
        self.value.setText(f"{value:.1f}" if self._scale > 1 else str(value))

    def _on_slider_value(self, _value: int) -> None:
        self._update_readout()

    def _on_slider_released(self) -> None:
        value = self.slider.value() / self._scale
        self.spin.blockSignals(True)
        self.spin.setValue(int(round(value)) if self._scale == 1 else value)
        self.spin.blockSignals(False)
        self.value_changed.emit(self._current_value())

    def _on_spin_edited(self) -> None:
        value = self._current_value()
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(value * self._scale)))
        self.slider.blockSignals(False)
        self._update_readout()
        self.value_changed.emit(value)


class DetailPanel(QWidget):
    """Right-hand panel with the selected pedal's effect and parameters."""

    effect_changed = Signal(str, int)
    parameter_changed = Signal(str, int, object)
    module_toggled = Signal(str, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(400)
        self.module: str | None = None
        self._loading = False

        self.title = QLabel(t("editor_choose_hint"))
        self.title.setObjectName("sectionTitle")
        self.title.setWordWrap(True)
        self.led = LedWidget()
        self.led.setObjectName("led")
        self.led.setFixedSize(14, 14)
        self.led.setProperty("lit", False)
        self.switch = QPushButton(t("editor_off"))
        self.switch.setObjectName("pedalSwitch")
        self.switch.setCheckable(True)
        self.switch.clicked.connect(self._on_switch)
        self.switch.setEnabled(False)

        header = QHBoxLayout()
        header.addWidget(self.title, stretch=1)
        header.addWidget(self.led)
        header.addWidget(self.switch)

        self.effect = WheelComboBox()
        self.effect.currentIndexChanged.connect(self._on_effect_index)
        effect_row = QHBoxLayout()
        effect_row.addWidget(QLabel(t("editor_effect")))
        effect_row.addWidget(self.effect, stretch=1)

        self.params_host = QWidget()
        self.params_box = QVBoxLayout(self.params_host)
        self.params_box.setContentsMargins(6, 4, 6, 4)
        self.params_box.setSpacing(3)
        self.params_box.addStretch(1)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.params_host)

        self.hint = QLabel(t("editor_choose_hint"))
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        layout.addLayout(header)
        layout.addLayout(effect_row)
        layout.addWidget(QLabel(t("editor_parameters")))
        layout.addWidget(self.scroll, stretch=1)
        layout.addWidget(self.hint)

        self._rows: list[ParameterRow] = []

    def _on_switch(self, checked: bool) -> None:
        if self.module is not None:
            self.module_toggled.emit(self.module, checked)

    def _on_effect_index(self, _index: int) -> None:
        if self._loading or self.module is None or self.effect.currentIndex() < 0:
            return
        effect_id = self.effect.currentData()
        if effect_id is not None:
            self.effect_changed.emit(self.module, int(effect_id))

    def set_module(
        self,
        module: str | None,
        enabled: bool,
        effect_name: str | None,
        parameters: dict[str, object],
    ) -> None:
        self.module = module
        self._loading = True
        try:
            if module is None:
                self.title.setText(t("editor_choose_hint"))
                self.effect.clear()
                self._rebuild_params([])
                self.switch.setEnabled(False)
                self.led.setProperty("lit", False)
                reapply_style(self.led)
                return

            self.title.setText(f"{module} · {module_label(module)}")
            options = effect_catalog(module)
            self.effect.clear()
            for effect_id, name in options:
                self.effect.addItem(name, effect_id)
            if not options:
                self.effect.addItem("Gate", 1)
                self.effect.setEnabled(False)
            else:
                self.effect.setEnabled(True)
            if effect_name is not None:
                index = self.effect.findText(str(effect_name))
                if index >= 0:
                    self.effect.setCurrentIndex(index)

            self.switch.setEnabled(True)
            self.switch.blockSignals(True)
            self.switch.setChecked(bool(enabled))
            self.switch.blockSignals(False)
            self.switch.setProperty("on", bool(enabled))
            self.switch.setText(t("editor_on") if enabled else t("editor_off"))
            self.led.setProperty("lit", bool(enabled))
            reapply_style(self.switch)
            reapply_style(self.led)

            effect_id = self.effect.currentData()
            effect_text = self.effect.currentText()
            descriptors = effect_params(int(effect_id)) if effect_id is not None else []
            self._rebuild_params(descriptors, parameters)
            self.hint.setText(
                f"{effect_text} · {len(descriptors)} {t('editor_parameters').lower()}"
                if descriptors
                else t("editor_no_params")
            )
        finally:
            self._loading = False

    def set_enabled(self, enabled: bool) -> None:
        """Reflect on/off state without emitting a toggle signal."""
        self.switch.blockSignals(True)
        self.switch.setChecked(bool(enabled))
        self.switch.blockSignals(False)
        self.switch.setProperty("on", bool(enabled))
        self.switch.setText(t("editor_on") if enabled else t("editor_off"))
        self.led.setProperty("lit", bool(enabled))
        reapply_style(self.switch)
        reapply_style(self.led)

    def _rebuild_params(self, descriptors: list[dict], parameters: dict[str, object] | None = None) -> None:
        while self.params_box.count():
            item = self.params_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._rows = []
        parameters = parameters or {}
        for descriptor in descriptors:
            row = ParameterRow(descriptor)
            name = descriptor.get("name", "")
            if name in parameters:
                row.set_value(parameters[name])
            row.value_changed.connect(
                lambda value, module=self.module, alg=row.alg_id: self.parameter_changed.emit(module, alg, value)
            )
            self.params_box.addWidget(row)
            self._rows.append(row)
        self.params_box.addStretch(1)

    def refresh_theme(self) -> None:
        for widget in (self.title, self.led, self.switch, self.hint):
            reapply_style(widget)
        for row in self._rows:
            reapply_style(row.label)
            reapply_style(row.value)


def _field(label: str, widget: QWidget) -> QWidget:
    host = QWidget()
    layout = QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    caption = QLabel(label)
    caption.setObjectName("hint")
    layout.addWidget(caption)
    layout.addWidget(widget)
    return host


def _floppy_icon(dirty: bool) -> QIcon:
    """Draw a floppy disk; a neon dot marks unsaved edits."""
    palette = theme_manager().palette
    color = palette.color("accent") if dirty else palette.color("muted")
    size = 32
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(color, 2)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(QRectF(4, 4, 24, 24), 2, 2)
    painter.drawRect(QRectF(9, 5, 14, 9))
    painter.drawRect(QRectF(9, 18, 14, 9))
    painter.drawRect(QRectF(13, 19, 6, 5))
    if dirty:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QRectF(23, 1, 8, 8))
    painter.end()
    return QIcon(pixmap)


class EditorTab(QWidget):
    """The current-preset editor."""

    module_toggled = Signal(str, bool)
    effect_changed = Signal(str, int)
    parameter_changed = Signal(str, int, object)
    volume_changed = Signal(int)
    bpm_changed = Signal(int)
    amp_mode_changed = Signal(bool)  # clone?
    save_requested = Signal()
    save_target_cancelled = Signal()
    reset_all_requested = Signal()
    preset_selection_requested = Signal(int, bool)  # index (0-99), factory

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._states: dict[str, object] = {}
        self._effects: dict[str, object] = {}
        self._parameters: dict[str, object] = {}
        self._selected: str | None = None
        self._preset_names: list[str] = []
        self._loading_presets = False
        self._dirty = False
        self._save_target_index: int | None = None
        self._save_target_name = ""
        self._save_target_pending = False
        self._tracker = None

        self.preset_combo = WheelComboBox()
        self.preset_combo.setObjectName("presetSelect")
        self.preset_combo.setMinimumWidth(150)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_index)
        self.amp_mode = WheelComboBox()
        self.amp_mode.addItem(t("editor_amp_normal"), False)
        self.amp_mode.addItem(t("editor_amp_clone"), True)
        self.amp_mode.currentIndexChanged.connect(
            lambda _: self.amp_mode_changed.emit(bool(self.amp_mode.currentData()))
        )

        self.volume = WheelSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(75)
        self.volume.setMinimumWidth(130)
        self.volume.sliderReleased.connect(lambda: self.volume_changed.emit(self.volume.value()))
        self.volume_label = QLabel("75")
        self.volume_label.setObjectName("paramValue")
        self.volume.valueChanged.connect(lambda v: self.volume_label.setText(str(v)))

        self.bpm = WheelSpinBox()
        self.bpm.setRange(40, 300)
        self.bpm.setValue(120)
        self.bpm.editingFinished.connect(lambda: self.bpm_changed.emit(self.bpm.value()))

        self.save_button = QToolButton()
        self.save_button.setObjectName("savePresetButton")
        self.save_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.save_button.setCursor(Qt.PointingHandCursor)
        self.save_button.setFixedSize(46, 44)
        self.save_button.setIconSize(QSize(30, 30))
        self.save_button.setToolTip(t("editor_save_clean"))
        self.save_button.clicked.connect(self._toggle_save_target)

        self.reset_all_button = QToolButton()
        self.reset_all_button.setObjectName("resetPresetButton")
        self.reset_all_button.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.reset_all_button.setText("↺")
        self.reset_all_button.setCursor(Qt.PointingHandCursor)
        self.reset_all_button.setFixedSize(46, 44)
        self.reset_all_button.setToolTip(t("editor_reset_all"))
        self.reset_all_button.clicked.connect(self._reset_all)
        self.reset_all_button.setEnabled(False)

        self._update_save_button()

        # Inline save target: replaces the floppy icon while choosing a slot.
        self.save_target_panel = QFrame()
        self.save_target_panel.setObjectName("saveTargetPanel")
        self.save_target_panel.setVisible(False)
        target_layout = QHBoxLayout(self.save_target_panel)
        target_layout.setContentsMargins(0, 0, 0, 0)
        target_layout.setSpacing(8)

        self.save_slot = WheelComboBox()
        for slot in range(1, 51):
            self.save_slot.addItem(preset_entry_label(slot - 1), slot - 1)
        self.save_slot.currentIndexChanged.connect(self._on_save_slot_changed)
        self.save_name = QLineEdit()
        self.save_name.setMaxLength(10)
        self.save_name.setPlaceholderText(t("presets_name"))
        self.save_name.setFixedWidth(120)
        self.save_name.setToolTip(t("editor_save_hint"))
        self.save_name.returnPressed.connect(self._confirm_save_target)

        self.save_confirm = QPushButton(t("action_save"))
        self.save_confirm.setCursor(Qt.PointingHandCursor)
        self.save_confirm.clicked.connect(self._confirm_save_target)
        self.save_cancel = QPushButton(t("action_cancel"))
        self.save_cancel.setCursor(Qt.PointingHandCursor)
        self.save_cancel.clicked.connect(self._hide_save_target)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(6)
        buttons.addWidget(self.save_confirm)
        buttons.addWidget(self.save_cancel)
        button_host = QWidget()
        button_host.setLayout(buttons)

        target_layout.addWidget(_field(t("editor_preset_slot"), self.save_slot))
        target_layout.addWidget(_field(t("presets_name"), self.save_name))
        target_layout.addWidget(button_host, alignment=Qt.AlignBottom)

        self._save_escape = QShortcut(QKeySequence(Qt.Key_Escape), self.save_target_panel)
        self._save_escape.activated.connect(self._hide_save_target)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.addWidget(_field(t("editor_preset_slot"), self.preset_combo))
        header.addSpacing(10)
        header.addWidget(_field(t("editor_amp_mode"), self.amp_mode))
        header.addWidget(_field(t("editor_volume"), self.volume))
        header.addWidget(self.volume_label, alignment=Qt.AlignBottom)
        header.addWidget(_field(t("editor_bpm"), self.bpm))
        header.addStretch(1)
        header.addWidget(self.save_target_panel, alignment=Qt.AlignBottom)
        header.addWidget(self.reset_all_button, alignment=Qt.AlignBottom)
        header.addWidget(self.save_button, alignment=Qt.AlignBottom)

        self.chain = ChainPanel()
        self.detail = DetailPanel()
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.chain)
        splitter.addWidget(self.detail)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([560, 520])
        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        layout.addLayout(header)
        layout.addWidget(splitter, stretch=1)

        self.chain.pedal_selected.connect(self._on_pedal_selected)
        self.chain.module_toggled.connect(self._on_module_toggled)
        self.detail.module_toggled.connect(self._on_module_toggled)
        self.detail.effect_changed.connect(self._on_effect_changed)
        self.detail.parameter_changed.connect(self.parameter_changed)
        self.setEnabled(False)

    # -- selection / edits ---------------------------------------------------

    def _on_preset_index(self, _index: int) -> None:
        if self._loading_presets:
            return
        data = self.preset_combo.currentData()
        if data is None:
            return
        index = int(data)
        self.preset_selection_requested.emit(index, index >= 50)

    def set_presets(self, names: list[str], current_index: int | None = None) -> None:
        """Populate the slot dropdown with the device's preset names."""
        self._preset_names = list(names)
        self._loading_presets = True
        try:
            self.preset_combo.blockSignals(True)
            self.preset_combo.clear()
            self.save_slot.blockSignals(True)
            for index in range(100):
                name = str(names[index]) if index < len(names) else ""
                self.preset_combo.addItem(preset_entry_label(index, name), index)
                if index < 50:
                    self.save_slot.setItemText(index, preset_entry_label(index, name))
            if current_index is not None and 0 <= current_index < self.preset_combo.count():
                self.preset_combo.setCurrentIndex(current_index)
            else:
                self.preset_combo.setCurrentIndex(-1)
        finally:
            self.preset_combo.blockSignals(False)
            self.save_slot.blockSignals(False)
            self._loading_presets = False

    def set_current(self, index: int | None) -> None:
        """Update the highlighted slot without emitting a selection request."""
        if index is None or not 0 <= index < self.preset_combo.count():
            return
        self._loading_presets = True
        try:
            self.preset_combo.setCurrentIndex(index)
        finally:
            self._loading_presets = False

    def set_dirty(self, dirty: bool) -> None:
        """Reflect unsaved edits on the floppy icon and its tooltip."""
        dirty = bool(dirty)
        if dirty == self._dirty:
            return
        self._dirty = dirty
        self._update_save_button()

    def _update_save_button(self) -> None:
        self.save_button.setProperty("dirty", self._dirty)
        self.save_button.setIcon(_floppy_icon(self._dirty))
        self.save_button.setToolTip(t("editor_save_dirty" if self._dirty else "editor_save_clean"))
        reapply_style(self.save_button)

    def _on_pedal_selected(self, module: str) -> None:
        self._selected = module
        self.detail.set_module(
            module,
            bool(self._states.get(module, True)),
            str(self._effects[module]) if self._effects.get(module) is not None else None,
            dict(self._parameters.get(module, {})),
        )

    def _on_module_toggled(self, module: str, on: bool) -> None:
        self._states[module] = bool(on)
        self.chain.set_module_state(module, on)
        self.detail.set_enabled(on)
        self.module_toggled.emit(module, bool(on))

    def _on_effect_changed(self, module: str, effect_id: int) -> None:
        self.chain.set_effect_name(module, self.detail.effect.currentText())
        self.effect_changed.emit(module, effect_id)

    def refresh_theme(self) -> None:
        self.chain.refresh_theme()
        self.detail.refresh_theme()
        reapply_style(self.preset_combo)
        self._update_save_button()

    # -- populate / clear ----------------------------------------------------

    def load_state(self, state: dict, slot_label: str | None) -> None:
        # The slot is now a dropdown; MainWindow keeps it in sync via
        # set_presets()/set_current().  The label is only a fallback hint.
        if slot_label and self.preset_combo.count() == 0:
            self.preset_combo.addItem(slot_label)
        for widget in (self.amp_mode, self.volume, self.bpm):
            widget.blockSignals(True)
        try:
            self.amp_mode.setCurrentIndex(1 if state.get("cloneMode") else 0)
            if state.get("presetVolume") is not None:
                self.volume.setValue(int(state["presetVolume"]))
            if state.get("presetBpm") is not None:
                self.bpm.setValue(int(state["presetBpm"]))
        finally:
            for widget in (self.amp_mode, self.volume, self.bpm):
                widget.blockSignals(False)

        self._states = dict(state.get("moduleStates", {}))
        self._effects = dict(state.get("selectedEffects", {}))
        self._parameters = dict(state.get("parameters", {}))

        if self._selected not in self.chain.pedals:
            self._selected = next(
                (name for name in MODULE_ORDER if bool(self._states.get(name, True))),
                MODULE_ORDER[0],
            )
        self.chain.set_states(self._states, self._effects, self._selected)
        self.detail.set_module(
            self._selected,
            bool(self._states.get(self._selected, True)),
            str(self._effects[self._selected]) if self._effects.get(self._selected) is not None else None,
            dict(self._parameters.get(self._selected, {})),
        )
        self.setEnabled(True)
