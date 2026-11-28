"""Minimal in-app translations (English default, Portuguese optional).

Chosen over Qt Linguist so no extra tooling is needed at build time and
translations ship inside the wheel/Flatpak.  Language is persisted with
QSettings and applied on the next launch.
"""

from __future__ import annotations

import copy

_EN = {
    "app_title": "Sonicake Manager",
    "status_disconnected": "Disconnected",
    "status_connecting": "Connecting…",
    "status_connected": "Connected to {name}",
    "status_connected_slot": "Connected to {name} · {slot}",
    "status_reading": "Reading from device…",
    "status_writing": "Writing to device…",
    "status_error": "Error: {message}",
    "action_refresh": "Refresh",
    "action_connect": "Connect",
    "action_disconnect": "Disconnect",
    "action_export": "Export preset…",
    "action_import": "Import preset…",
    "action_save": "Save",
    "action_cancel": "Cancel",
    "action_settings": "Settings",
    "settings_title": "Settings",
    "settings_hint": "Changes are applied immediately — the pedalboard updates as you choose.",
    "about_logs": "Error log",
    "about_logs_empty": "No errors logged yet.",
    "about_open_log": "Open log file",
    "editor_save_hint": "Choose the slot and name, then save",
    "editor_save_invalid_name": "Invalid preset name",
    "editor_export_tip": "Export preset to JSON",
    "editor_import_tip": "Import preset from JSON",
    "editor_reset_all": "Reset all changes",
    "editor_reset_module": "Reset this pedal to its original values",
    "editor_reset_param": "Reset this setting to its original value",
    "editor_pedal_modified": "unsaved changes on this pedal",
    "status_export_saved": "Preset exported to {path}",
    "status_import_applied": "Imported {count} change(s); {skipped} skipped",
    "err_import_invalid": "Invalid preset file: {message}",
    "confirm_import": "Importing replaces the current edit buffer. Continue?",
    "status_unsaved": "● Unsaved changes",
    "status_saved": "✓ Saved",
    "tab_editor": "Current Preset",
    "tab_presets": "Presets",
    "tab_globals": "Global",
    "tab_about": "About",
    "tab_slots": "IR / Clone",
    "slots_ir": "User IR slots",
    "slots_clone": "User clone profiles",
    "slots_note": "Upload/download of IR and clone profiles is not supported yet.",
    "editor_preset_slot": "Slot",
    "editor_preset_label": "Preset",
    "editor_preset_user": "User",
    "editor_preset_factory": "Factory",
    "editor_volume": "Volume",
    "editor_bpm": "BPM",
    "editor_bpm_note": "Accepted by device but not persisted",
    "editor_amp_mode": "Amp mode",
    "editor_amp_normal": "Normal",
    "editor_amp_clone": "Clone",
    "editor_chain": "Signal chain",
    "editor_module_on": "On",
    "editor_save_buffer": "Save to slot…",
    "editor_chain_hint": "Signal chain · click a pedal to edit",
    "editor_toggle_module": "Turn {module} on/off",
    "editor_on": "ON",
    "editor_off": "OFF",
    "editor_effect": "Effect",
    "editor_parameters": "Parameters",
    "editor_no_params": "This effect has no editable parameters.",
    "editor_choose_hint": "Select a pedal on the left to edit its effect and controls.",
    "module_NR": "Noise Gate",
    "module_FX1": "Front FX",
    "module_DRV": "Drive",
    "module_AMP": "Amp",
    "module_IR": "Cabinet IR",
    "module_EQ": "EQ",
    "module_FX2": "Modulation",
    "module_DLY": "Delay",
    "module_RVB": "Reverb",
    "theme_label": "Theme",
    "theme_customize": "Custom colors…",
    "theme_dialog_title": "Custom colors",
    "theme_accent": "Accent / neon",
    "theme_led": "LED / glow",
    "theme_background": "Background",
    "theme_reset": "Reset colors",
    "theme_custom_hint": "Custom colors are saved and follow you across themes.",
    "theme_style": "Style",
    "mood_auto": "Auto (theme default)",
    "mood_balanced": "Balanced",
    "mood_aggressive": "Aggressive",
    "mood_soft": "Soft",
    "mood_retro": "Retro",
    "editor_save_dirty": "Unsaved changes — click to choose the slot and name",
    "editor_save_clean": "Saved — click to save a copy to another slot",
    "editor_preset_unsaved_title": "Unsaved changes",
    "editor_preset_unsaved_text": "The current buffer has unsaved changes. Save them before switching to {slot}?",
    "editor_preset_save_failed": "Could not save the current buffer; preset change cancelled.",
    "editor_factory_save": "Factory slots are read-only; save the buffer to a user slot first.",
    "preset_user": "User",
    "preset_factory": "Factory",
    "presets_current": "Current slot",
    "presets_empty": "(empty)",
    "presets_select": "Select this preset",
    "presets_save_here": "Save current buffer here",
    "presets_name": "Name",
    "presets_slot": "Slot (1–50)",
    "presets_saved": "Saved '{name}' to slot {slot}",
    "presets_selected": "Selected {slot}",
    "globals_title": "Global settings",
    "globals_global_volume": "Global volume (0–100)",
    "globals_input_level": "Input level (dB)",
    "globals_fx_rec": "FX record level (dB)",
    "globals_bt_rec": "Bluetooth record level (dB)",
    "globals_monitor": "Monitor level (dB)",
    "globals_backlight": "Backlight (0–100)",
    "globals_read_only": "Read-only (raw):",
    "globals_apply": "Apply",
    "globals_applied": "Global settings updated",
    "ack_generic": "Device response: {status}",
    "err_no_device": "No Sonicake device found. Connect it via USB, then press Refresh or set SONICAKE_MIDI_ADDRESS.",
    "err_device": "Device error: {message}",
    "err_read_only": "Could not read from the device.",
    "about_text": (
        "Sonicake Manager for Linux\n"
        "Version {version}\n\n"
        "An independent open-source desktop manager for Sonicake processors\n"
        "(Pocket Master / Sonic Master series), built on the documented\n"
        "device protocol — no undocumented firmware internals.\n\n"
        "Protocol knowledge comes from publicly available payload documentation\n"
        "and community notes. This project is not affiliated with Sonicake.\n\n"
        "Bundled data tables (effects, parameters) are distributed under the\n"
        "project license. See docs/ for the protocol description.\n\n"
        "Language: {language} — the change applies on next launch.\n"
    ),
    "about_language": "Language",
    "lang_en": "English",
    "lang_pt": "Português",
}

_PT = copy.deepcopy(_EN)
_PT.update(
    {
        "app_title": "Sonicake Manager",
        "status_disconnected": "Desconectado",
        "status_connecting": "Conectando…",
        "status_connected": "Conectado a {name}",
        "status_connected_slot": "Conectado a {name} · {slot}",
        "status_reading": "Lendo do aparelho…",
        "status_writing": "Gravando no aparelho…",
        "status_error": "Erro: {message}",
        "action_refresh": "Atualizar",
        "action_connect": "Conectar",
        "action_disconnect": "Desconectar",
        "action_export": "Exportar preset…",
        "action_import": "Importar preset…",
        "action_save": "Salvar",
        "action_cancel": "Cancelar",
        "action_settings": "Configurações",
        "settings_title": "Configurações",
        "settings_hint": "As alterações são aplicadas na hora — a pedaleira muda enquanto você escolhe.",
        "about_logs": "Registro de erros",
        "about_logs_empty": "Nenhum erro registrado ainda.",
        "about_open_log": "Abrir arquivo de log",
        "editor_save_hint": "Escolha a posição e o nome, depois salve",
        "editor_save_invalid_name": "Nome de preset inválido",
        "editor_export_tip": "Exportar preset para JSON",
        "editor_import_tip": "Importar preset de JSON",
        "editor_reset_all": "Restaurar todas as alterações",
        "editor_reset_module": "Restaurar este pedal aos valores originais",
        "editor_reset_param": "Restaurar esta opção ao valor original",
        "editor_pedal_modified": "alterações não salvas neste pedal",
        "status_export_saved": "Preset exportado em {path}",
        "status_import_applied": "Importadas {count} alteração(ões); {skipped} ignoradas",
        "err_import_invalid": "Arquivo de preset inválido: {message}",
        "confirm_import": "Importar substitui o buffer atual. Continuar?",
        "status_unsaved": "● Alterações não salvas",
        "status_saved": "✓ Salvo",
        "tab_editor": "Preset Atual",
        "tab_presets": "Presets",
        "tab_globals": "Globais",
        "tab_about": "Sobre",
        "tab_slots": "IR / Clone",
        "slots_ir": "Slots de IR do usuário",
        "slots_clone": "Perfis de clone do usuário",
        "slots_note": "Upload/download de perfis de IR e clone ainda não é suportado.",
        "editor_preset_slot": "Posição",
        "editor_preset_label": "Preset",
        "editor_preset_user": "Usuário",
        "editor_preset_factory": "Fábrica",
        "editor_volume": "Volume",
        "editor_bpm": "BPM",
        "editor_bpm_note": "Aceito pelo aparelho, mas não persistido",
        "editor_amp_mode": "Modo de amp",
        "editor_amp_normal": "Normal",
        "editor_amp_clone": "Clone",
        "editor_chain": "Cadeia de sinal",
        "editor_module_on": "Ligado",
        "editor_save_buffer": "Salvar na posição…",
        "editor_chain_hint": "Cadeia de sinal · clique num pedal para editar",
        "editor_toggle_module": "Ligar/desligar {module}",
        "editor_on": "LIGADO",
        "editor_off": "DESLIGADO",
        "editor_effect": "Efeito",
        "editor_parameters": "Parâmetros",
        "editor_no_params": "Este efeito não tem parâmetros editáveis.",
        "editor_choose_hint": "Selecione um pedal à esquerda para editar o efeito e os controles.",
        "module_NR": "Porta-ruído",
        "module_FX1": "FX frontal",
        "module_DRV": "Drive",
        "module_AMP": "Amplificador",
        "module_IR": "Gabinete IR",
        "module_EQ": "Equalizador",
        "module_FX2": "Modulação",
        "module_DLY": "Delay",
        "module_RVB": "Reverb",
        "theme_label": "Tema",
        "theme_customize": "Cores personalizadas…",
        "theme_dialog_title": "Cores personalizadas",
        "theme_accent": "Destaque / neon",
        "theme_led": "LED / brilho",
        "theme_background": "Fundo",
        "theme_reset": "Restaurar cores",
        "theme_custom_hint": "As cores personalizadas são salvas e acompanham todos os temas.",
        "theme_style": "Estilo",
        "mood_auto": "Automático (padrão do tema)",
        "mood_balanced": "Equilibrado",
        "mood_aggressive": "Agressivo",
        "mood_soft": "Suave",
        "mood_retro": "Retrô",
        "editor_save_dirty": "Alterações não salvas — clique para escolher posição e nome",
        "editor_save_clean": "Salvo — clique para salvar uma cópia em outra posição",
        "editor_preset_unsaved_title": "Alterações não salvas",
        "editor_preset_unsaved_text": "O buffer atual tem alterações não salvas. Salvar antes de trocar para {slot}?",
        "editor_preset_save_failed": "Não foi possível salvar o buffer; troca de preset cancelada.",
        "editor_factory_save": "Posições de fábrica são somente leitura; salve o buffer numa posição de usuário.",
        "preset_user": "Usuário",
        "preset_factory": "Fábrica",
        "presets_current": "Posição atual",
        "presets_empty": "(vazio)",
        "presets_select": "Selecionar este preset",
        "presets_save_here": "Salvar buffer atual aqui",
        "presets_name": "Nome",
        "presets_slot": "Posição (1–50)",
        "presets_saved": "'{name}' salvo na posição {slot}",
        "presets_selected": "{slot} selecionado",
        "globals_title": "Configurações globais",
        "globals_global_volume": "Volume global (0–100)",
        "globals_input_level": "Nível de entrada (dB)",
        "globals_fx_rec": "Grav. FX (dB)",
        "globals_bt_rec": "Grav. Bluetooth (dB)",
        "globals_monitor": "Monitor (dB)",
        "globals_backlight": "Retroiluminação (0–100)",
        "globals_read_only": "Somente leitura (bruto):",
        "globals_apply": "Aplicar",
        "globals_applied": "Configurações globais atualizadas",
        "ack_generic": "Resposta do aparelho: {status}",
        "err_no_device": "Nenhum aparelho Sonicake encontrado. Conecte via USB e pressione Atualizar ou defina SONICAKE_MIDI_ADDRESS.",
        "err_device": "Erro no aparelho: {message}",
        "err_read_only": "Não foi possível ler do aparelho.",
        "about_text": (
            "Sonicake Manager para Linux\n"
            "Versão {version}\n\n"
            "Gerenciador desktop de código aberto para pedais Sonicake\n"
            "(linha Pocket Master / Sonic Master), construído sobre a\n"
            "documentação pública do protocolo — sem internals não documentados.\n\n"
            "O conhecimento de protocolo vem de documentação pública de payload e\n"
            "notas da comunidade. Este projeto não é afiliado à Sonicake.\n\n"
            "Tabelas de dados (efeitos, parâmetros) são distribuídas sob a licença\n"
            "do projeto. Veja docs/ para a descrição do protocolo.\n\n"
            "Idioma: {language} — a mudança vale no próximo início.\n"
        ),
        "about_language": "Idioma",
        "lang_en": "English",
        "lang_pt": "Português",
    }
)

_TABLES = {"en": _EN, "pt": _PT}
_SUPPORTED = ("en", "pt")

_current = "en"


def set_language(lang: str) -> None:
    global _current
    _current = lang if lang in _SUPPORTED else "en"


def current_language() -> str:
    return _current


def supported_languages() -> tuple[str, ...]:
    return _SUPPORTED


def t(key: str, default: str | None = None, **kwargs) -> str:
    table = _TABLES.get(_current, _EN)
    template = table.get(key, _EN.get(key))
    if template is None:
        return default if default is not None else key
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError):
        return template
