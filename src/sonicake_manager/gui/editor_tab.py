"""Current-preset editor: a pedalboard chain and a per-pedal control panel."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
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

from .. import writes
from ..i18n import t
from ..logging_setup import LOGGER
from ..validation import is_valid_name, name_filter_hint
from .common import (
    MODULE_ORDER,
    WheelComboBox,
    WheelDoubleSpinBox,
    WheelSlider,
    WheelSpinBox,
    effect_catalog,
    effect_id_from_name,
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
    reset_requested = Signal()      # restore this setting to its loaded value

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

        self.reset_button = QToolButton()
        self.reset_button.setObjectName("paramReset")
        self.reset_button.setText("↺")
        self.reset_button.setCursor(Qt.PointingHandCursor)
        self.reset_button.setEnabled(False)
        self.reset_button.setToolTip(t("editor_reset_param"))
        self.reset_button.clicked.connect(self.reset_requested)
        self._original: float | int | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(8)
        layout.addWidget(self.label)
        layout.addWidget(self.slider, stretch=1)
        layout.addWidget(self.value)
        layout.addWidget(self.spin)
        layout.addWidget(self.reset_button)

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

    def current_value(self) -> float | int:
        """Current value shown by the widgets."""
        return self._current_value()

    def set_original(self, value) -> None:
        """Remember the loaded value used by the per-setting reset button."""
        self._original = None if value is None else round(float(value), 3)
        self.refresh_reset()

    def refresh_reset(self) -> None:
        current = round(float(self._current_value()), 3)
        self.reset_button.setEnabled(self._original is not None and current != self._original)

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
        self.refresh_reset()

    def _on_spin_edited(self) -> None:
        value = self._current_value()
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(value * self._scale)))
        self.slider.blockSignals(False)
        self._update_readout()
        self.value_changed.emit(value)
        self.refresh_reset()


class DetailPanel(QWidget):
    """Right-hand panel with the selected pedal's effect and parameters."""

    effect_changed = Signal(str, int)
    parameter_changed = Signal(str, int, object)
    module_toggled = Signal(str, bool)
    reset_all_requested = Signal()
    param_reset_requested = Signal(int)  # algId of the selected module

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

        # Keep the descriptor on the same row as the reset button instead of
        # letting it drop onto its own line above the footer.
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addWidget(self.hint, stretch=1)
        self.reset_all_button = QToolButton()
        self.reset_all_button.setObjectName("moduleResetButton")
        self.reset_all_button.setText("↺")
        self.reset_all_button.setCursor(Qt.PointingHandCursor)
        self.reset_all_button.setEnabled(False)
        self.reset_all_button.setToolTip(t("editor_reset_module"))
        self.reset_all_button.clicked.connect(self.reset_all_requested)
        footer.addWidget(self.reset_all_button, alignment=Qt.AlignRight)
        layout.addLayout(footer)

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
            row.reset_requested.connect(lambda alg=row.alg_id: self.param_reset_requested.emit(alg))
            self.params_box.addWidget(row)
            self._rows.append(row)
        self.params_box.addStretch(1)

    @property
    def rows(self) -> list[ParameterRow]:
        return list(self._rows)

    def set_originals(self, values: dict[int, object]) -> None:
        """Feed loaded values to the per-setting reset buttons."""
        for row in self._rows:
            row.set_original(values.get(row.alg_id))

    def set_reset_all_enabled(self, enabled: bool) -> None:
        self.reset_all_button.setEnabled(bool(enabled))

    def restore_value(self, alg_id: int, value) -> None:
        """Set a row back to its loaded value and emit a normal edit signal."""
        for row in self._rows:
            if row.alg_id == alg_id:
                row.set_value(value)
                self.parameter_changed.emit(self.module, alg_id, value)
                return

    def refresh_theme(self) -> None:
        for widget in (self.title, self.led, self.switch, self.hint, self.reset_all_button):
            reapply_style(widget)
        for row in self._rows:
            reapply_style(row.label)
            reapply_style(row.value)
            reapply_style(row.reset_button)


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


def _transfer_icon(importing: bool) -> QIcon:
    """Draw an arrow into (import) or out of (export) a tray."""
    palette = theme_manager().palette
    color = palette.color("muted")  # match the clean save button
    size = 28
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(color, 2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if importing:
        painter.drawLine(QPointF(14, 5), QPointF(14, 19))
        painter.drawLine(QPointF(9, 14), QPointF(14, 19))
        painter.drawLine(QPointF(19, 14), QPointF(14, 19))
    else:
        painter.drawLine(QPointF(14, 20), QPointF(14, 6))
        painter.drawLine(QPointF(9, 11), QPointF(14, 6))
        painter.drawLine(QPointF(19, 11), QPointF(14, 6))
    painter.drawLine(QPointF(5, 23), QPointF(23, 23))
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
    import_requested = Signal()
    export_requested = Signal()
    reset_all_requested = Signal()
    # "" = whole preset; otherwise the module to restore. One request per click.
    bulk_reset_requested = Signal(str)
    preset_selection_requested = Signal(int, bool)  # index (0-99), factory
    preset_group_requested = Signal(bool)           # True = factory group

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
        self._quiet = False  # restoring a batch: update UI without extra writes

        self.preset_combo = WheelComboBox()
        self.preset_combo.setObjectName("presetSelect")
        self.preset_combo.setMinimumWidth(130)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_index)

        self.user_preset_button = QToolButton()
        self.user_preset_button.setObjectName("userPresetButton")
        self.factory_preset_button = QToolButton()
        self.factory_preset_button.setObjectName("factoryPresetButton")
        for button in (self.user_preset_button, self.factory_preset_button):
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
        self.preset_group = QButtonGroup(self)
        self.preset_group.setExclusive(True)
        self.preset_group.addButton(self.user_preset_button, 0)
        self.preset_group.addButton(self.factory_preset_button, 1)
        self.preset_group.idClicked.connect(self._on_preset_group_clicked)
        self._preset_factory = False
        self._current_preset_index: int | None = None
        self._update_preset_group_buttons()

        preset_row = QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(6)
        preset_row.addWidget(self.preset_combo, stretch=1)
        group_row = QHBoxLayout()
        group_row.setContentsMargins(0, 0, 0, 0)
        group_row.setSpacing(0)
        group_row.addWidget(self.user_preset_button)
        group_row.addWidget(self.factory_preset_button)
        preset_row.addLayout(group_row)
        preset_host = QWidget()
        preset_host.setLayout(preset_row)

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
        # The pedal ACKs BPM writes but never applies or persists them, so the
        # readout stays visible while the control itself is read-only.
        self.bpm.setEnabled(False)
        self.bpm.setToolTip(t("editor_bpm_note"))
        self.bpm.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)

        self.import_button = QToolButton()
        self.import_button.setObjectName("importPresetButton")
        self.import_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.import_button.setCursor(Qt.PointingHandCursor)
        self.import_button.setFixedSize(40, 38)
        self.import_button.setIconSize(QSize(24, 24))
        self.import_button.setToolTip(t("editor_import_tip"))
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.import_requested.emit)

        self.export_button = QToolButton()
        self.export_button.setObjectName("exportPresetButton")
        self.export_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.export_button.setCursor(Qt.PointingHandCursor)
        self.export_button.setFixedSize(40, 38)
        self.export_button.setIconSize(QSize(24, 24))
        self.export_button.setToolTip(t("editor_export_tip"))
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_requested.emit)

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
        self.reset_all_button.clicked.connect(lambda: self.bulk_reset_requested.emit(""))
        self.reset_all_button.setEnabled(False)

        self._update_save_button()
        self._update_transfer_icons()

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
        header.addWidget(_field(t("editor_preset_label"), preset_host))
        header.addSpacing(10)
        header.addWidget(_field(t("editor_amp_mode"), self.amp_mode))
        header.addWidget(_field(t("editor_volume"), self.volume))
        header.addWidget(self.volume_label, alignment=Qt.AlignBottom)
        header.addWidget(_field(t("editor_bpm"), self.bpm))
        header.addSpacing(6)
        header.addWidget(self.import_button, alignment=Qt.AlignBottom)
        header.addWidget(self.export_button, alignment=Qt.AlignBottom)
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
        self.splitter = splitter

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        layout.addLayout(header)
        layout.addWidget(splitter, stretch=1)

        self.chain.pedal_selected.connect(self._on_pedal_selected)
        self.chain.module_toggled.connect(self._on_module_toggled)
        self.detail.module_toggled.connect(self._on_module_toggled)
        self.detail.effect_changed.connect(self._on_effect_changed)
        self.detail.parameter_changed.connect(self._on_parameter_from_detail)
        self.detail.reset_all_requested.connect(
            lambda: self.bulk_reset_requested.emit(self._selected or "")
        )
        self.detail.param_reset_requested.connect(
            lambda alg_id: self._restore_parameter(self._selected, alg_id)
        )
        self.setEnabled(False)

    def showEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().showEvent(event)
        # The layout has not applied the window size yet; do it on the next
        # event-loop turn, exactly like nudging the splitter by hand.
        QTimer.singleShot(0, self._ensure_two_columns)

    def _ensure_two_columns(self) -> None:
        self.chain._apply_uniform_width()
        sizes = self.splitter.sizes()
        needed = self.chain.two_column_width()
        if sizes[0] < needed:
            taken = needed - sizes[0]
            if sizes[1] - taken >= self.detail.minimumWidth():
                self.splitter.setSizes([needed, sizes[1] - taken])

    # -- selection / edits ---------------------------------------------------

    def _on_preset_index(self, _index: int) -> None:
        if self._loading_presets:
            return
        data = self.preset_combo.currentData()
        if data is None:
            return
        index = int(data)
        self.preset_selection_requested.emit(index, index >= 50)

    def _update_preset_group_buttons(self) -> None:
        factory = self._preset_factory
        self.user_preset_button.setText(t("editor_preset_user"))
        self.factory_preset_button.setText(t("editor_preset_factory"))
        self.preset_group.blockSignals(True)
        try:
            self.user_preset_button.setChecked(not factory)
            self.factory_preset_button.setChecked(factory)
        finally:
            self.preset_group.blockSignals(False)

    def _fill_preset_combo(self, current_index: int | None) -> None:
        """Show one group of 50 presets; item data stays the absolute index."""
        self._loading_presets = True
        try:
            self.preset_combo.blockSignals(True)
            self.preset_combo.clear()
            start = 50 if self._preset_factory else 0
            for index in range(start, start + 50):
                name = (
                    str(self._preset_names[index])
                    if index < len(self._preset_names)
                    else ""
                )
                self.preset_combo.addItem(preset_entry_label(index, name), index)
            if current_index is not None and start <= current_index < start + 50:
                self.preset_combo.setCurrentIndex(current_index - start)
            else:
                self.preset_combo.setCurrentIndex(-1)
        finally:
            self.preset_combo.blockSignals(False)
            self._loading_presets = False
        self._update_preset_group_buttons()

    def _on_preset_group_clicked(self, group_id: int) -> None:
        factory = bool(group_id)
        if factory == self._preset_factory:
            return
        # The group only changes after the preset switch is accepted; keep
        # the current button checked while the save prompt is open.
        self._update_preset_group_buttons()
        self.preset_group_requested.emit(factory)

    def set_presets(self, names: list[str], current_index: int | None = None) -> None:
        """Populate the preset dropdowns with names from the device."""
        self._preset_names = list(names)
        self._current_preset_index = current_index
        if current_index is not None and 0 <= current_index < 100:
            self._preset_factory = current_index >= 50
        self.save_slot.blockSignals(True)
        try:
            for index in range(50):
                name = str(names[index]) if index < len(names) else ""
                self.save_slot.setItemText(index, preset_entry_label(index, name))
        finally:
            self.save_slot.blockSignals(False)
        self._fill_preset_combo(current_index)

    def set_current(self, index: int | None) -> None:
        """Update the highlighted preset without emitting a selection request."""
        if index is None or not 0 <= index < 100:
            return
        self._current_preset_index = index
        factory = index >= 50
        if factory != self._preset_factory:
            self._preset_factory = factory
            self._fill_preset_combo(index)
            return
        self._loading_presets = True
        try:
            self.preset_combo.blockSignals(True)
            self.preset_combo.setCurrentIndex(index - (50 if factory else 0))
        finally:
            self.preset_combo.blockSignals(False)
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
        self.reset_all_button.setProperty("dirty", self._dirty)
        self.reset_all_button.setEnabled(self._dirty and self._tracker is not None)
        reapply_style(self.save_button)
        reapply_style(self.reset_all_button)

    def _update_transfer_icons(self) -> None:
        self.import_button.setIcon(_transfer_icon(True))
        self.export_button.setIcon(_transfer_icon(False))

    def set_preset_file_enabled(self, enabled: bool) -> None:
        """Enable the JSON import/export buttons once a device is connected."""
        enabled = bool(enabled)
        self.import_button.setEnabled(enabled)
        self.export_button.setEnabled(enabled)

    # -- restore -------------------------------------------------------------

    def set_change_tracker(self, tracker) -> None:
        """Give the editor access to the loaded-value snapshot."""
        self._tracker = tracker
        self._update_save_button()
        self.refresh_reset_states()

    def _pedal_parameters(self, module: str) -> dict[str, object]:
        """Values shown for a pedal, including edits not yet saved."""
        values = dict(self._parameters.get(module, {}))
        tracker = self._tracker
        if tracker is None:
            return values
        effect_id = tracker.effects.get(module)
        if effect_id is None and self._effects.get(module) is not None:
            effect_id = effect_id_from_name(str(self._effects[module]))
        if effect_id is None:
            return values
        for descriptor in effect_params(int(effect_id)):
            key = ("param", module, int(descriptor.get("algId", 0)))
            if key in tracker.current or key in tracker.baseline:
                name = descriptor.get("name")
                if name is not None:
                    values[str(name)] = tracker.value(key)
        return values

    def _module_has_changes(self, module: str) -> bool:
        """Whether this pedal has any value differing from the snapshot."""
        tracker = self._tracker
        if tracker is None:
            return False
        if module in {"AMP", "CLONE"} and tracker.is_modified(("clone",)):
            return True
        for key in set(tracker.baseline) | set(tracker.current):
            if len(key) > 1 and key[0] in {"module", "effect", "param"} and key[1] == module:
                if tracker.is_modified(key):
                    return True
        return False

    def refresh_reset_states(self) -> None:
        """Light up reset buttons only for values that differ from the snapshot."""
        self._update_save_button()
        tracker = self._tracker
        if tracker is None:
            self.detail.set_reset_all_enabled(False)
            for pedal in self.chain.pedals.values():
                pedal.set_modified(False)
            return
        for module, pedal in self.chain.pedals.items():
            pedal.set_modified(self._module_has_changes(module))
        module = self._selected
        if module is None:
            self.detail.set_reset_all_enabled(False)
            return

        originals: dict[int, object] = {}
        module_changed = False
        for row in self.detail.rows:
            key = ("param", module, row.alg_id)
            originals[row.alg_id] = tracker.original(key)
        keys = [("module", module), ("effect", module)]
        if module in {"AMP", "CLONE"}:
            keys.append(("clone",))
        for key in keys:
            if key in tracker.baseline and tracker.is_modified(key):
                module_changed = True
        if any(
            ("param", module, alg) in tracker.baseline
            and tracker.is_modified(("param", module, alg))
            for alg in originals
        ):
            module_changed = True
        self.detail.set_originals(originals)
        self.detail.set_reset_all_enabled(module_changed)

    def _on_parameter_from_detail(self, module: str, alg_id: int, value) -> None:
        self.parameter_changed.emit(module, alg_id, value)
        self.refresh_reset_states()

    def _restore_parameter(self, module: str, alg_id: int) -> None:
        tracker = self._tracker
        if tracker is None or not module:
            return
        key = ("param", module, alg_id)
        if key not in tracker.baseline:
            return
        value = tracker.original(key)
        row = next(
            (r for r in self.detail.rows if self.detail.module == module and r.alg_id == alg_id),
            None,
        )
        if row is not None:
            row.set_value(value)
        # Only write to the device when the value actually changed; resetting
        # a whole preset must not flood it with identical commands.
        if not self._quiet and tracker.is_modified(key):
            self.parameter_changed.emit(module, alg_id, value)
        self.refresh_reset_states()

    def _reset_selected_module(self) -> None:
        if self._selected:
            self.reset_module(self._selected)

    def reset_module(self, module: str) -> None:
        """Restore one pedal (effect, on/off and parameters) to its snapshot."""
        tracker = self._tracker
        if tracker is None:
            return
        baseline = tracker.baseline

        effect_key = ("effect", module)
        if effect_key in baseline and tracker.is_modified(effect_key):
            effect_id = int(baseline[effect_key])
            index = self.detail.effect.findData(effect_id) if self.detail.module == module else -1
            if index >= 0:
                self.detail.effect.blockSignals(True)
                self.detail.effect.setCurrentIndex(index)
                self.detail.effect.blockSignals(False)
                self._on_effect_changed(module, effect_id)

        state_key = ("module", module)
        if state_key in baseline and tracker.is_modified(state_key):
            self._on_module_toggled(module, bool(baseline[state_key]))

        for alg_id in [
            key[2] for key in baseline if key[0] == "param" and key[1] == module
        ]:
            self._restore_parameter(module, alg_id)

        if module in {"AMP", "CLONE"} and tracker.is_modified(("clone",)):
            clone = bool(baseline[("clone",)])
            self.amp_mode.blockSignals(True)
            self.amp_mode.setCurrentIndex(1 if clone else 0)
            self.amp_mode.blockSignals(False)
            if not self._quiet:
                self.amp_mode_changed.emit(clone)

        self.refresh_reset_states()

    def _reset_all(self) -> None:
        tracker = self._tracker
        if tracker is None:
            return
        baseline = tracker.baseline
        modules = sorted(
            {
                key[1]
                for key in baseline
                if key[0] in {"module", "effect", "param"} and len(key) >= 2
            }
        )
        for module in modules:
            self.reset_module(module)

        if ("volume",) in baseline and tracker.is_modified(("volume",)):
            value = baseline[("volume",)]
            self.volume.blockSignals(True)
            self.volume.setValue(int(value))
            self.volume.blockSignals(False)
            self.volume_label.setText(str(int(value)))
            if not self._quiet:
                self.volume_changed.emit(int(value))
        if ("bpm",) in baseline and tracker.is_modified(("bpm",)):
            value = int(baseline[("bpm",)])
            self.bpm.blockSignals(True)
            self.bpm.setValue(value)
            self.bpm.blockSignals(False)
            if not self._quiet:
                self.bpm_changed.emit(value)
        self.refresh_reset_states()
        if not self._quiet:
            self.reset_all_requested.emit()

    def reset_frames(self, module: str) -> list[bytes]:
        """Build one batch of writes that restores a pedal to its snapshot."""
        tracker = self._tracker
        if tracker is None:
            return []
        baseline = tracker.baseline
        frames: list[bytes] = []

        effect_key = ("effect", module)
        if module != "NR" and tracker.is_modified(effect_key):
            frames.append(writes.effect_type_frame(module, int(baseline[effect_key])))

        state_key = ("module", module)
        if tracker.is_modified(state_key):
            frames.append(writes.module_state_frame(module, bool(baseline[state_key])))

        for key, value in baseline.items():
            if (
                len(key) == 3
                and key[0] == "param"
                and key[1] == module
                and tracker.is_modified(key)
            ):
                try:
                    frames.append(writes.parameter_frame(module, int(key[2]), value))
                except KeyError:
                    LOGGER.warning("no write frame for %s", key)

        if module in {"AMP", "CLONE"} and tracker.is_modified(("clone",)):
            frames.append(writes.amp_mode_frame(bool(baseline[("clone",)])))
        return frames

    def apply_reset(self, module: str) -> None:
        """Refresh one pedal's controls without re-sending the writes."""
        self._quiet = True
        try:
            self.reset_module(module)
        finally:
            self._quiet = False

    # -- save target ---------------------------------------------------------

    def show_save_target(self) -> None:
        """Open the inline slot/name editor without toggling it closed."""
        if self.save_target_panel.isHidden():
            self._toggle_save_target()

    def _toggle_save_target(self) -> None:
        """Replace the floppy with the inline slot/name editor, or hide it."""
        if not self.save_target_panel.isHidden():
            self._hide_save_target()
            return

        self._save_target_pending = False
        loaded = self.preset_combo.currentData()
        loaded = int(loaded) if loaded is not None else None
        index = loaded
        if index is None or index > 49:
            # Factory slots cannot receive writes: start at the first empty user slot.
            index = next(
                (i for i, name in enumerate(self._preset_names[:50]) if not str(name).strip()),
                0,
            )
        # The name belongs to the preset being edited, not to the destination
        # slot (which may already hold an unrelated name, e.g. "METAL").
        name = (
            str(self._preset_names[loaded])
            if loaded is not None and loaded < len(self._preset_names)
            else ""
        )
        if not name.strip() and index < len(self._preset_names):
            name = str(self._preset_names[index])

        self._save_target_index = index
        self.save_slot.blockSignals(True)
        self.save_slot.setCurrentIndex(index)
        self.save_slot.blockSignals(False)
        self.save_name.setText(name)
        self.save_name.setToolTip(t("editor_save_hint"))
        self._set_save_target_visible(True)
        self.save_name.setFocus()
        self.save_name.selectAll()

    def _set_save_target_visible(self, visible: bool) -> None:
        """Swap the header buttons for the inline save panel and back."""
        self.save_target_panel.setVisible(visible)
        # Both header actions belong to the normal editing mode.
        self.save_button.setVisible(not visible)
        self.reset_all_button.setVisible(not visible)

    def _hide_save_target(self) -> None:
        was_open = not self.save_target_panel.isHidden()
        self._set_save_target_visible(False)
        self._save_target_pending = False
        if was_open:
            self.save_target_cancelled.emit()

    def _on_save_slot_changed(self, index: int) -> None:
        # Only the destination changes. The name being edited belongs to the
        # preset currently loaded, so keep what the user typed/fill-in.
        self._save_target_index = index

    def _confirm_save_target(self) -> None:
        name = self.save_name.text()
        if not name.strip() or not is_valid_name(name):
            self.save_name.setToolTip(
                f"{t('editor_save_invalid_name')} — {name_filter_hint()}"
            )
            self.save_name.setFocus()
            self.save_name.selectAll()
            return
        self.save_name.setToolTip(t("editor_save_hint"))
        self._save_target_name = name
        self._save_target_pending = True
        self._set_save_target_visible(False)
        self.save_requested.emit()

    def save_target(self) -> tuple[int | None, str]:
        """Return the confirmed (0-based slot, name), or the current slot as fallback."""
        if self._save_target_pending and self._save_target_index is not None:
            return self._save_target_index, self._save_target_name
        index = self.preset_combo.currentData()
        if index is None or not 0 <= int(index) <= 49:
            return None, ""
        slot = int(index)
        name = (
            str(self._preset_names[slot])
            if slot < len(self._preset_names)
            else ""
        )
        return slot, name

    def _on_pedal_selected(self, module: str) -> None:
        self._selected = module
        self.detail.set_module(
            module,
            bool(self._states.get(module, True)),
            str(self._effects[module]) if self._effects.get(module) is not None else None,
            self._pedal_parameters(module),
        )
        # set_module() rebuilds the rows; feed the snapshot back so the
        # per-setting reset buttons know their original values again.
        self.refresh_reset_states()

    def _on_module_toggled(self, module: str, on: bool) -> None:
        self._states[module] = bool(on)
        self.chain.set_module_state(module, on)
        # The right panel always shows the selected pedal. A switch on the
        # board belongs to another pedal, so do not change its on/off state.
        if module == self._selected:
            self.detail.set_enabled(on)
        if not self._quiet:
            self.module_toggled.emit(module, bool(on))

    def _on_effect_changed(self, module: str, effect_id: int) -> None:
        self.chain.set_effect_name(module, self.detail.effect.currentText())
        if not self._quiet:
            self.effect_changed.emit(module, effect_id)

    def refresh_theme(self) -> None:
        self.chain.refresh_theme()
        self.detail.refresh_theme()
        reapply_style(self.preset_combo)
        reapply_style(self.user_preset_button)
        reapply_style(self.factory_preset_button)
        self._update_save_button()
        self._update_transfer_icons()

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
