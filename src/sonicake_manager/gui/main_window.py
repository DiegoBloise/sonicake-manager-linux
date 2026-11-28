"""Main window and application entry point."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QSettings, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSizePolicy,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..device import SonicakeDevice, DeviceError
from ..i18n import set_language, t
from ..logging_setup import LOGGER, setup_logging
from ..preset_file import (
    apply_export,
    build_export,
    dumps_export,
    loads_export,
    preset_index_from_raw,
)
from ..transport import AlsaSequencerTransport, TransportError, find_devices, list_devices
from ..validation import is_valid_name
from .about_tab import AboutTab
from .change_tracker import ChangeTracker
from .common import WheelComboBox, preset_label
from .editor_tab import EditorTab
from .globals_tab import GlobalsTab
from .presets_tab import PresetsTab
from .slots_tab import SlotsTab
from .settings_dialog import SettingsDialog
from .theme import theme_manager

# The device can answer a write with a notification instead of a bare ACK.
_SUCCESS_STATUSES = {"ack", "preset-saved", "preset-modified"}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(t("app_title"))
        self.setMinimumSize(1080, 680)

        self.dev: SonicakeDevice | None = None
        self.current_index: int | None = None
        self._preset_names: list[str] = []
        self._pending_preset_selection: tuple[int, bool] | None = None
        # Last preset visited in each group; used when switching User/Factory.
        self._last_preset_index: dict[bool, int] = {False: 0, True: 50}
        self._changes = ChangeTracker()
        self.theme = theme_manager()

        # -- toolbar -----------------------------------------------------------
        toolbar = QToolBar("main")
        toolbar.setMovable(False)
        self.port_combo = WheelComboBox()
        self.port_combo.setMinimumWidth(260)
        self._refresh_ports()
        self.refresh_ports_action = QAction(t("action_refresh"), self)
        self.refresh_ports_action.triggered.connect(self._on_refresh_ports)
        self.connect_action = QAction(t("action_connect"), self)
        self.connect_action.triggered.connect(self._on_toggle_connect)
        toolbar.addWidget(self.port_combo)
        toolbar.addAction(self.refresh_ports_action)
        toolbar.addAction(self.connect_action)

        # Push the gear to the far right of the toolbar.
        spacer = QWidget()
        spacer.setObjectName("toolbarSpacer")
        spacer.setStyleSheet("background: transparent;")
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        self.settings_button = QToolButton()
        self.settings_button.setObjectName("settingsButton")
        self.settings_button.setText("⚙")
        self.settings_button.setToolTip(t("action_settings"))
        self.settings_button.setCursor(Qt.PointingHandCursor)
        self.settings_button.clicked.connect(self._open_settings)
        toolbar.addWidget(self.settings_button)
        self.addToolBar(toolbar)
        self._settings_dialog: SettingsDialog | None = None

        quit_action = QAction("Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        self.addAction(quit_action)

        # -- tabs ---------------------------------------------------------------
        self.tabs = QTabWidget()
        self.editor = EditorTab()
        self.presets = PresetsTab()
        self.slots = SlotsTab()
        self.globals_tab = GlobalsTab()
        self.about = AboutTab()

        self.tabs.addTab(self.editor, t("tab_editor"))
        self.tabs.addTab(self.presets, t("tab_presets"))
        self.tabs.addTab(self.slots, t("tab_slots"))
        self.tabs.addTab(self.globals_tab, t("tab_globals"))
        self.tabs.addTab(self.about, t("tab_about"))
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 8, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self.tabs)
        self.setCentralWidget(central)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.unsaved_label = QLabel("")
        self.unsaved_label.setObjectName("unsavedLabel")
        self.status.addPermanentWidget(self.unsaved_label)
        self._set_status(t("status_disconnected"))

        # -- wiring --------------------------------------------------------------
        self.editor.module_toggled.connect(self._on_module_toggled)
        self.editor.effect_changed.connect(self._on_effect_changed)
        self.editor.parameter_changed.connect(self._on_parameter_changed)
        self.editor.volume_changed.connect(self._on_volume_changed)
        self.editor.bpm_changed.connect(self._on_bpm_changed)
        self.editor.amp_mode_changed.connect(self._on_amp_mode_changed)
        self.editor.save_requested.connect(self._on_save_from_editor)
        self.editor.save_target_cancelled.connect(self._on_save_target_cancelled)
        self.editor.import_requested.connect(self._on_import_preset)
        self.editor.export_requested.connect(self._on_export_preset)
        self.editor.preset_selection_requested.connect(self._on_editor_preset_selected)
        self.editor.preset_group_requested.connect(self._on_editor_preset_group_requested)
        self.editor.bulk_reset_requested.connect(self._on_bulk_reset)
        self.editor.set_change_tracker(self._changes)

        self.presets.select_requested.connect(self._on_select_preset)
        self.presets.save_requested.connect(self._on_save_preset)
        self.presets.refresh_requested.connect(self._on_refresh_names)
        self.slots.refresh_requested.connect(self._on_refresh_slots)

        self.globals_tab.apply_requested.connect(self._on_globals_apply)
        self.globals_tab.refresh_requested.connect(self._on_refresh_globals)

        self.about.language_changed.connect(lambda _code: self._set_status(t("app_title")))
        self.theme.changed.connect(self._on_theme_changed)

    # -- theme ---------------------------------------------------------------

    def _open_settings(self) -> None:
        """Show the gear menu; keeping it open lets themes be previewed live."""
        if self._settings_dialog is None:
            self._settings_dialog = SettingsDialog(self.theme, self)
        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    def _on_theme_changed(self) -> None:
        self.editor.refresh_theme()

    # -- plumbing ---------------------------------------------------------------

    def _set_status(self, text: str) -> None:
        self.status.showMessage(text)

    def _set_unsaved(self, unsaved: bool) -> None:
        unsaved = bool(unsaved)
        self.unsaved_label.setText(t("status_unsaved") if unsaved else "")
        self.editor.set_dirty(unsaved)
        # set_dirty() short-circuits when the flag did not change, but the
        # individual reset buttons still need to follow the edited values.
        self.editor.refresh_reset_states()

    def _mark_change(self, key: tuple, value: object) -> None:
        """Record one manual edit and refresh the unsaved indicator."""
        self._set_unsaved(self._changes.set(key, value))

    def _sync_unsaved(self) -> None:
        # The hardware flag is sticky (it stays set even when the value is
        # restored), so the local snapshot is the source of truth here.
        self._set_unsaved(self._changes.dirty())

    def _remember_preset(self, index: int | None) -> None:
        """Track the last preset used in each group for group switches."""
        if index is not None and 0 <= index < 100:
            self._last_preset_index[index >= 50] = index

    def _busy(self, text: str):
        from .common import busy_cursor

        self._set_status(text)
        QApplication.processEvents()
        return busy_cursor()

    def _refresh_ports(self) -> None:
        current = self.port_combo.currentData() if self.port_combo.count() else None
        self.port_combo.clear()
        try:
            ports = list_devices()
            matches = find_devices()
        except TransportError as exc:
            # The GUI must still open on machines without an ALSA sequencer
            # (e.g. CI); the user can retry after connecting the device.
            LOGGER.warning("could not list MIDI ports: %s", exc)
            return
        for port in ports:
            self.port_combo.addItem(f"{port.client}:{port.port}  {port.name}", port)
        preferred = matches[0] if matches else None
        index = -1
        for i in range(self.port_combo.count()):
            item = self.port_combo.itemData(i)
            if current is not None and (item.client, item.port) == (current.client, current.port):
                index = i
            elif preferred is not None and (item.client, item.port) == (preferred.client, preferred.port):
                index = index if index >= 0 else i
        if index >= 0:
            self.port_combo.setCurrentIndex(index)

    def _on_refresh_ports(self) -> None:
        self._refresh_ports()
        message = t("action_refresh") if self.port_combo.count() else t("err_no_device")
        self._set_status(message)

    def _selected_port(self):
        return self.port_combo.currentData()

    def _require_device(self) -> SonicakeDevice | None:
        if self.dev is None:
            QMessageBox.warning(self, t("app_title"), t("err_no_device"))
        return self.dev

    def _ack(self, status: str) -> None:
        if status not in _SUCCESS_STATUSES:
            LOGGER.warning("device command returned %s", status)
        self._set_status(t("ack_generic", status=status))

    # -- connect / disconnect ----------------------------------------------------

    def _on_toggle_connect(self) -> None:
        if self.dev is not None:
            self._disconnect()
            return
        self._set_status(t("status_connecting"))
        try:
            with self._busy(t("status_connecting")):
                self.dev = SonicakeDevice(AlsaSequencerTransport(self._selected_port()))
                self._reload_all()
        except (TransportError, DeviceError, ValueError) as exc:
            LOGGER.error("connect failed: %s", exc)
            self.dev = None
            self._set_status(t("status_error", message=str(exc)))
            QMessageBox.critical(self, t("app_title"), t("err_device", message=str(exc)))
            return
        self.connect_action.setText(t("action_disconnect"))
        self.editor.set_preset_file_enabled(True)
        self.editor.setEnabled(True)
        self.presets.setEnabled(True)
        self.slots.setEnabled(True)
        self.globals_tab.setEnabled(True)

    def _disconnect(self) -> None:
        try:
            if self.dev is not None:
                self.dev.close()
        finally:
            self.dev = None
            self.editor.set_preset_file_enabled(False)
            self.editor.setEnabled(False)
            self.presets.setEnabled(False)
            self.slots.setEnabled(False)
            self.globals_tab.setEnabled(False)
            self.connect_action.setText(t("action_connect"))
            self._changes.reset()
            self._set_unsaved(False)
            self._set_status(t("status_disconnected"))

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        self._disconnect()
        super().closeEvent(event)

    # -- reads -------------------------------------------------------------------

    def _reload_all(self) -> None:
        assert self.dev is not None
        state = self.dev.state()
        try:
            raw = self.dev.preset_number_raw()
        except DeviceError as exc:
            LOGGER.warning("could not read current preset number: %s", exc)
            raw = b""
        index = preset_index_from_raw(raw)
        if index is not None and not 0 <= index <= 99:
            LOGGER.warning("device reported out-of-range preset index %s", index)
            index = None
        # Reflect the slot already selected on the pedal in both browsers.
        self.current_index = index
        self._remember_preset(index)
        self.editor.load_state(state, preset_label(index) if index is not None else None)
        self._changes.capture(state)
        names = self.dev.preset_names()
        self._preset_names = list(names)
        self.editor.set_presets(names, index)
        self.presets.set_names(names, index)
        self.slots.load(self.dev.ir_name_list(), self.dev.clone_name_list())
        glob = self.dev.globals()
        self.globals_tab.load_globals(glob)
        self._sync_unsaved()
        if index is not None:
            slot = preset_label(index) or str(index + 1)
            name = str(self._preset_names[index]).strip() if index < len(self._preset_names) else ""
            self._set_status(
                t(
                    "status_connected_slot",
                    name=self.port_combo.currentText(),
                    slot=f"{slot}{f' · {name}' if name else ''}",
                )
            )
        else:
            self._set_status(t("status_connected", name=self.port_combo.currentText()))

    def _on_refresh_names(self) -> None:
        dev = self._require_device()
        if dev is None:
            return
        try:
            with self._busy(t("status_reading")):
                names = dev.preset_names()
        except (DeviceError, ValueError) as exc:
            LOGGER.error("preset-name refresh failed: %s", exc)
            self._set_status(t("status_error", message=str(exc)))
            return
        self._preset_names = list(names)
        self.editor.set_presets(names, self.current_index)
        self.presets.set_names(names, self.current_index)

    def _on_refresh_slots(self) -> None:
        dev = self._require_device()
        if dev is None:
            return
        try:
            with self._busy(t("status_reading")):
                ir_names = dev.ir_name_list()
                clone_names = dev.clone_name_list()
        except (DeviceError, ValueError) as exc:
            LOGGER.error("slot-name refresh failed: %s", exc)
            self._set_status(t("status_error", message=str(exc)))
            return
        self.slots.load(ir_names, clone_names)

    def _on_refresh_globals(self) -> None:
        dev = self._require_device()
        if dev is None:
            return
        try:
            with self._busy(t("status_reading")):
                glob = dev.globals()
        except (DeviceError, ValueError) as exc:
            LOGGER.error("globals refresh failed: %s", exc)
            self._set_status(t("status_error", message=str(exc)))
            return
        self.globals_tab.load_globals(glob)

    def _on_export_preset(self) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_reading")):
            state = dev.state()
            index = preset_index_from_raw(dev.preset_number_raw())
            try:
                names = dev.preset_names()
            except DeviceError:
                names = []
        name = names[index] if index is not None and 0 <= index < len(names) else None
        data = build_export(state, slot_index=index, name=name)
        slot = (data.get("slot") or {}).get("label") or "preset"
        filename = f"sonicake-{slot.lower()}.json"
        path, _selected = QFileDialog.getSaveFileName(self, t("action_export"), filename, "JSON (*.json)")
        if not path:
            return
        Path(path).write_text(dumps_export(data), encoding="utf-8")
        self._set_status(t("status_export_saved", path=path))

    def _on_import_preset(self) -> None:
        dev = self._require_device()
        if dev is None:
            return
        path, _selected = QFileDialog.getOpenFileName(
            self, t("action_import"), "", "JSON (*.json)"
        )
        if not path:
            return
        try:
            data = loads_export(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # PresetFileError is a ValueError
            LOGGER.warning("preset import rejected: %s", exc)
            message = t("err_import_invalid", message=str(exc))
            self._set_status(message)
            QMessageBox.warning(self, t("action_import"), message)
            return
        answer = QMessageBox.question(self, t("action_import"), t("confirm_import"))
        if answer is not QMessageBox.StandardButton.Yes:
            return
        try:
            with self._busy(t("status_writing")):
                report = apply_export(dev, data)
                state = dev.state()
        except (DeviceError, ValueError) as exc:
            LOGGER.error("preset import failed: %s", exc)
            self._set_status(t("status_error", message=str(exc)))
            QMessageBox.critical(self, t("app_title"), t("status_error", message=str(exc)))
            return
        # Re-read the edit buffer so the UI shows what the pedal actually
        # accepted; keep the pre-import state as the reset reference.
        self.editor.load_state(
            state, preset_label(self.current_index) if self.current_index is not None else None
        )
        self._changes.set_current_from_state(state)
        self._sync_unsaved()
        for detail in report.get("skipped", []):
            LOGGER.info("preset import skipped: %s", detail)
        self._set_status(
            t(
                "status_import_applied",
                count=len(report.get("applied", [])),
                skipped=len(report.get("skipped", [])),
            )
        )

    # -- editor writes ----------------------------------------------------------

    def _device_or_return(self):
        return self._require_device()

    def _on_module_toggled(self, module: str, on: bool) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_writing")):
            self._ack(dev.set_module_state(module, on))
        self._mark_change(("module", module), on)

    def _on_effect_changed(self, module: str, effect_id: int) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_writing")):
            self._ack(dev.set_effect_type(module, effect_id))
        # Params belong to the previous effect; forget them so switching back
        # to it restores the clean baseline.
        self._changes.drop_parameters(module)
        self._mark_change(("effect", module), effect_id)
        QTimer.singleShot(250, self._reload_state_after_effect)

    def _reload_state_after_effect(self) -> None:
        if self.dev is None:
            return
        with self._busy(t("status_reading")):
            try:
                state = self.dev.state()
            except (DeviceError, ValueError) as exc:
                LOGGER.warning("state refresh after effect failed: %s", exc)
                self._set_status(t("status_error", message=str(exc)))
                return
        raw = self.dev.preset_number_raw() if self.dev else b""
        index = None
        if len(raw) >= 2:
            index = raw[0] | (raw[1] << 8)
            self.current_index = index
        self.editor.load_state(state, preset_label(index) if index is not None else None)
        self.editor.set_current(index)
        self.editor.refresh_reset_states()

    def _on_parameter_changed(self, module: str, alg_id: int, value) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_writing")):
            self._ack(dev.set_parameter(module, alg_id, value))
        self._mark_change(("param", module, alg_id), value)

    def _on_volume_changed(self, value: int) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_writing")):
            self._ack(dev.set_preset_volume(value))
        self._mark_change(("volume",), value)

    def _on_bpm_changed(self, value: int) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_writing")):
            self._ack(dev.set_bpm(value))
        self._mark_change(("bpm",), value)

    def _on_amp_mode_changed(self, clone: bool) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_writing")):
            self._ack(dev.set_amp_mode(clone))
        self._mark_change(("clone",), clone)

    # -- presets -----------------------------------------------------------------

    def _on_select_preset(self, index: int, factory: bool) -> None:
        dev = self._require_device()
        if dev is None:
            return
        number = index - 50 + 1 if factory else index + 1
        with self._busy(t("status_writing")):
            ack = dev.select_preset(number, factory=factory)
        self._ack(ack)
        self._on_refresh_after_select(index)

    def _on_refresh_after_select(self, index: int) -> None:
        if self.dev is None:
            return
        with self._busy(t("status_reading")):
            try:
                state = self.dev.state()
            except (DeviceError, ValueError) as exc:
                LOGGER.warning("state read failed after selecting slot %s: %s", index, exc)
                self.current_index = index
                self._remember_preset(index)
                self.editor.set_current(index)
                self.presets.set_current(index)
                self._set_status(t("status_error", message=str(exc)))
                return
        self.current_index = index
        self._remember_preset(index)
        self.editor.load_state(state, preset_label(index))
        self._changes.capture(state)
        self.editor.set_current(index)
        self.presets.set_current(index)
        self._sync_unsaved()

    def _save_editor_buffer(self, index: int | None = None, name: str | None = None) -> bool:
        """Persist the edit buffer; default target is the slot currently edited."""
        dev = self._require_device()
        if dev is None:
            return False
        if index is None:
            index = self.current_index
        if index is None or not 0 <= index <= 49:
            QMessageBox.warning(self, t("app_title"), t("editor_factory_save"))
            return False
        name = (str(name) if name else "") or (
            str(self._preset_names[index])
            if index < len(self._preset_names)
            else ""
        ) or (preset_label(index) or f"P{index + 1:02d}")
        if not name.strip() or not is_valid_name(name):
            LOGGER.error("invalid preset name rejected: %r", name)
            self._set_status(t("editor_save_invalid_name"))
            return False
        with self._busy(t("status_writing")):
            ack = dev.save_preset(name, index + 1)
        if ack not in {"ack", "preset-saved"}:
            LOGGER.error("save to slot %d failed: %s", index + 1, ack)
            self._set_status(t("status_error", message=str(ack)))
            return False
        self._preset_names[index] = name
        self.current_index = index
        self._remember_preset(index)
        self.editor.set_presets(self._preset_names, index)
        self.presets.set_names(self._preset_names, index)
        self._set_status(t("presets_saved", name=name, slot=index + 1))
        self._changes.accept()
        self._set_unsaved(False)
        return True

    def _on_save_from_editor(self) -> None:
        index, name = self.editor.save_target()
        previous = self.current_index
        if not self._save_editor_buffer(index, name):
            return
        pending = self._pending_preset_selection
        self._pending_preset_selection = None
        if pending is not None or previous != index:
            # The slot just written wins over the group switch / save-as target:
            # after saving a factory edit, select the newly saved user preset.
            self._apply_preset_selection(index, False)
        self._set_unsaved(False)

    def _on_save_target_cancelled(self) -> None:
        self._pending_preset_selection = None

    def _apply_preset_selection(self, index: int, factory: bool) -> None:
        """Select a preset on the device without another save prompt."""
        dev = self._require_device()
        if dev is None:
            return
        number = index - 50 + 1 if factory else index + 1
        with self._busy(t("status_writing")):
            ack = dev.select_preset(number, factory=factory)
        self._ack(ack)
        self._on_refresh_after_select(index)

    def _on_editor_preset_group_requested(self, factory: bool) -> None:
        """Switch back to the last preset used in the chosen group."""
        index = self._last_preset_index.get(bool(factory), 50 if factory else 0)
        self._on_editor_preset_selected(index, bool(factory))

    def _on_editor_preset_selected(self, index: int, factory: bool) -> None:
        """Switch presets from the editor, offering to save pending edits."""
        dev = self._require_device()
        if dev is None:
            self.editor.set_current(self.current_index)
            return
        if index == self.current_index:
            return
        # Use the local comparison: the hardware flag stays set even after
        # the user restores the original value.
        modified = self._changes.dirty()
        if modified:
            slot = preset_label(index) or str(index + 1)
            answer = QMessageBox.question(
                self,
                t("editor_preset_unsaved_title"),
                t("editor_preset_unsaved_text", slot=slot),
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Cancel:
                self._pending_preset_selection = None
                self.editor.set_current(self.current_index)
                return
            if answer == QMessageBox.StandardButton.Yes:
                if self.current_index is None or self.current_index >= 50:
                    # Factory slots are read-only: let the user pick a user slot
                    # before continuing with the requested preset change.
                    self._pending_preset_selection = (index, factory)
                    self.editor.set_current(self.current_index)
                    self.editor.show_save_target()
                    return
                if not self._save_editor_buffer():
                    self._pending_preset_selection = None
                    self.editor.set_current(self.current_index)
                    return
        self._pending_preset_selection = None
        self._apply_preset_selection(index, factory)

    def _on_bulk_reset(self, module: str) -> None:
        """Restore changes without a separate device write per control."""
        dev = self._require_device()
        if dev is None:
            return
        self.editor.setEnabled(False)  # grey out until the whole batch finishes
        try:
            if not module:
                # Global reset: reselecting the preset reloads the saved state
                # in a single command and also clears the device's dirty flag.
                index = self.current_index
                if index is None:
                    return
                self._apply_preset_selection(index, index >= 50)
                return

            frames = self.editor.reset_frames(module)
            if not frames:
                return
            with self._busy(t("status_writing")):
                ack = dev.write_batch(frames)
            self._ack(ack)
            self.editor.apply_reset(module)
            self._changes.drop_module(module)
            self._sync_unsaved()
        finally:
            self.editor.setEnabled(True)

    def _on_save_preset(self, name: str, slot: int) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_writing")):
            ack = dev.save_preset(name, slot)
        self._ack(ack)
        if ack in {"ack", "preset-saved"}:
            self._set_status(t("presets_saved", name=name, slot=slot))
            self._changes.accept()
        self._sync_unsaved()

    # -- globals -------------------------------------------------------------------

    def _on_globals_apply(self, changes: dict) -> None:
        dev = self._require_device()
        if dev is None:
            return
        with self._busy(t("status_writing")):
            for key, value in changes.items():
                try:
                    dev.set_global(key, value)
                except (KeyError, DeviceError) as exc:
                    LOGGER.error("global setting %s failed: %s", key, exc)
                    self._set_status(t("status_error", message=str(exc)))
                    return
        self._on_refresh_globals()


def main() -> int:
    setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("sonicake-manager")
    app.setOrganizationName("sonicake-manager")
    settings = QSettings("sonicake-manager", "sonicake-manager")
    set_language(str(settings.value("language", "en")))
    theme_manager().apply(app)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
