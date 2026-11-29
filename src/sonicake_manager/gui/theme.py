"""Pedalboard-inspired themes and custom accent colors.

Themes are plain color dictionaries: a base palette plus the identity color of
each module in the signal chain.  A single stylesheet is generated from the
active palette, so changing theme (or a custom color) repaints the whole app
without restarting.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ..i18n import t

_SETTINGS_ORG = "sonicake-manager"
_SETTINGS_APP = "sonicake-manager"
_KEY_THEME = "ui/theme"
_KEY_MOOD = "ui/themeMood"
_KEY_CUSTOM = "ui/themeCustom"

# Hue of each pedal's identity color (0-360).  The active theme controls
# saturation/brightness, so pedals stay recognizable but still match the theme.
MODULE_HUES: dict[str, int] = {
    "NR": 190,
    "FX1": 165,
    "DRV": 20,
    "AMP": 38,
    "IR": 105,
    "EQ": 78,
    "FX2": 285,
    "DLY": 210,
    "RVB": 250,
}

# Base palettes. `mood` selects the default interface style; it can be
# overridden in the toolbar without changing the colors.
_THEMES: dict[str, dict[str, Any]] = {
    "classic": {
        "label": "Sonicake Classic",
        "mood": "retro",
        "colors": {
            "bg": "#17171b", "surface": "#24242b", "surface_alt": "#2e2e37",
            "border": "#454550", "text": "#f3f3f5", "muted": "#a0a0ad",
            "accent": "#e63946", "accent_soft": "#7a1f28", "led": "#ff4040",
            "glow": "#ff7a80", "cable": "#c9c9d2",
        },
    },
    "blackface": {
        "label": "Blackface Blue",
        "mood": "balanced",
        "colors": {
            "bg": "#0e1720", "surface": "#172736", "surface_alt": "#1e3446",
            "border": "#30516a", "text": "#ebf5ff", "muted": "#98b2c6",
            "accent": "#4aa8ff", "accent_soft": "#1d507c", "led": "#66e0ff",
            "glow": "#9ce6ff", "cable": "#a9c6da",
        },
    },
    "tweed": {
        "label": "Vintage Tweed",
        "mood": "retro",
        "colors": {
            "bg": "#2b2016", "surface": "#3c2d1e", "surface_alt": "#4a3927",
            "border": "#6b5538", "text": "#f8ecda", "muted": "#c9b08e",
            "accent": "#d99a2b", "accent_soft": "#7d5717", "led": "#ffd166",
            "glow": "#ffdd8a", "cable": "#e6ccab",
        },
    },
    "orange": {
        "label": "Orange Rock",
        "mood": "retro",
        "colors": {
            "bg": "#141313", "surface": "#212020", "surface_alt": "#2b2928",
            "border": "#4a3a2b", "text": "#f7f1e7", "muted": "#b9ab9c",
            "accent": "#ff7a1a", "accent_soft": "#8c4210", "led": "#ffb347",
            "glow": "#ffa552", "cable": "#e3d9cb",
        },
    },
    "british": {
        "label": "British Cream",
        "mood": "soft",
        "colors": {
            "bg": "#191a15", "surface": "#26281f", "surface_alt": "#323527",
            "border": "#4a4e38", "text": "#f5f2e0", "muted": "#bbb9a2",
            "accent": "#d8b23a", "accent_soft": "#7d6a20", "led": "#9cf36b",
            "glow": "#c8ff9c", "cable": "#e6e1cc",
        },
    },
    "neon": {
        "label": "Midnight Neon",
        "mood": "aggressive",
        "colors": {
            "bg": "#0b0b14", "surface": "#161629", "surface_alt": "#1e1e37",
            "border": "#37375e", "text": "#ececff", "muted": "#a9a9d8",
            "accent": "#b26bff", "accent_soft": "#5c2f92", "led": "#31ffe1",
            "glow": "#6cffe6", "cable": "#9b9bd6",
        },
    },
    "cyber": {
        "label": "Cyber PM (purple/green)",
        "mood": "aggressive",
        "colors": {
            "bg": "#180b2e", "surface": "#241140", "surface_alt": "#2e1852",
            "border": "#4d2b86", "text": "#f2eaff", "muted": "#b39ad6",
            "accent": "#4dff88", "accent_soft": "#196b3a", "led": "#9dff4d",
            "glow": "#6dffcf", "cable": "#a45cff",
        },
    },
    "metal": {
        "label": "Metal Riff (black/red)",
        "mood": "aggressive",
        "colors": {
            "bg": "#07080a", "surface": "#121418", "surface_alt": "#1b1e23",
            "border": "#3a3f47", "text": "#eceef0", "muted": "#9ba3ad",
            "accent": "#e0413f", "accent_soft": "#7d1f1e", "led": "#ff2b2b",
            "glow": "#ff6b5e", "cable": "#9aa0a6",
        },
    },
    "doom": {
        "label": "Doom Sludge",
        "mood": "retro",
        "colors": {
            "bg": "#0d0f0c", "surface": "#191c14", "surface_alt": "#24271c",
            "border": "#3c402d", "text": "#e8e6d8", "muted": "#a4a391",
            "accent": "#8ba13b", "accent_soft": "#414d1c", "led": "#c9ff4a",
            "glow": "#a6c94a", "cable": "#777f5e",
        },
    },
    "jazz": {
        "label": "Jazz Lounge (blue/gold)",
        "mood": "soft",
        "colors": {
            "bg": "#0d1424", "surface": "#16223a", "surface_alt": "#1d2e4a",
            "border": "#35506f", "text": "#f7f0e0", "muted": "#b9c4d6",
            "accent": "#e0b254", "accent_soft": "#7a5c1d", "led": "#ffd97a",
            "glow": "#fff0b3", "cable": "#c9b78f",
        },
    },
    "blues": {
        "label": "Delta Blues",
        "mood": "soft",
        "colors": {
            "bg": "#0a1220", "surface": "#132239", "surface_alt": "#1a2d49",
            "border": "#334866", "text": "#f2ead9", "muted": "#a9b7c9",
            "accent": "#6aa9d6", "accent_soft": "#2b587a", "led": "#ffc98a",
            "glow": "#ffdaa8", "cable": "#d4c0a3",
        },
    },
    "punk": {
        "label": "Punk Magenta",
        "mood": "aggressive",
        "colors": {
            "bg": "#0b070d", "surface": "#17101c", "surface_alt": "#241529",
            "border": "#501e5c", "text": "#fff4fb", "muted": "#c69ac4",
            "accent": "#ff2fa0", "accent_soft": "#8c0f52", "led": "#ffe94a",
            "glow": "#ff7bd5", "cable": "#f2e8f0",
        },
    },
    "reggae": {
        "label": "Reggae Sun",
        "mood": "retro",
        "colors": {
            "bg": "#0c170f", "surface": "#14291b", "surface_alt": "#1b3524",
            "border": "#3a6543", "text": "#f6f1d8", "muted": "#b9c9a2",
            "accent": "#f2c230", "accent_soft": "#856a13", "led": "#ff6b3d",
            "glow": "#ffe08a", "cable": "#e8d98f",
        },
    },
    "surf": {
        "label": "Surf Turquoise",
        "mood": "soft",
        "colors": {
            "bg": "#101d20", "surface": "#1a3034", "surface_alt": "#244146",
            "border": "#3f6b70", "text": "#f2fbf7", "muted": "#adc9c4",
            "accent": "#4fd6c1", "accent_soft": "#1f7166", "led": "#ffe08a",
            "glow": "#a8fff0", "cable": "#d9e6df",
        },
    },
    "grunge": {
        "label": "Grunge 90s",
        "mood": "retro",
        "colors": {
            "bg": "#15130f", "surface": "#232018", "surface_alt": "#2e2a20",
            "border": "#4d4532", "text": "#ece5d5", "muted": "#b7ab92",
            "accent": "#c45c3a", "accent_soft": "#6d301d", "led": "#e8a760",
            "glow": "#ff9f68", "cable": "#c9b89a",
        },
    },
    "funk": {
        "label": "Funk Disco",
        "mood": "balanced",
        "colors": {
            "bg": "#1a1024", "surface": "#291838", "surface_alt": "#362047",
            "border": "#613b72", "text": "#fff2dc", "muted": "#cbb0b8",
            "accent": "#ff9f1c", "accent_soft": "#8f5710", "led": "#ff5fa2",
            "glow": "#ffca6b", "cable": "#d8b3d8",
        },
    },
    "techno": {
        "label": "Techno Warehouse",
        "mood": "aggressive",
        "colors": {
            "bg": "#05080c", "surface": "#0d151c", "surface_alt": "#14222d",
            "border": "#28516b", "text": "#eafcff", "muted": "#9fc4cf",
            "accent": "#24e0ff", "accent_soft": "#0e6c80", "led": "#d6ff4a",
            "glow": "#6ff5ff", "cable": "#8fb6c2",
        },
    },
    "ambient": {
        "label": "Ambient Drone",
        "mood": "soft",
        "colors": {
            "bg": "#12171a", "surface": "#1b2327", "surface_alt": "#243036",
            "border": "#3d5259", "text": "#e6eff0", "muted": "#a9bec1",
            "accent": "#8fc9c2", "accent_soft": "#3f6f69", "led": "#d6f0e6",
            "glow": "#c8fff0", "cable": "#9db7b7",
        },
    },
    "hiphop": {
        "label": "Boom Bap Gold",
        "mood": "balanced",
        "colors": {
            "bg": "#14120d", "surface": "#221e13", "surface_alt": "#2d2719",
            "border": "#51452a", "text": "#f7edd7", "muted": "#c3b393",
            "accent": "#e8b84b", "accent_soft": "#7a5f22", "led": "#ffd36b",
            "glow": "#ffe3a0", "cable": "#d8c9a1",
        },
    },
    "classical": {
        "label": "Concert Hall",
        "mood": "soft",
        "colors": {
            "bg": "#17100f", "surface": "#251b19", "surface_alt": "#322420",
            "border": "#5c4039", "text": "#fbf2e7", "muted": "#c9b6a6",
            "accent": "#c9a227", "accent_soft": "#6d5618", "led": "#ffe9a8",
            "glow": "#ffd979", "cable": "#e6d3a8",
        },
    },
    "ska": {
        "label": "Ska Revival",
        "mood": "aggressive",
        "colors": {
            "bg": "#0a0a0a", "surface": "#171717", "surface_alt": "#222222",
            "border": "#555555", "text": "#ffffff", "muted": "#c9c9c9",
            "accent": "#ffd400", "accent_soft": "#8a7300", "led": "#ff3b3b",
            "glow": "#fff07a", "cable": "#e0e0e0",
        },
    },
    "flamenco": {
        "label": "Flamenco Night",
        "mood": "balanced",
        "colors": {
            "bg": "#180b0d", "surface": "#281417", "surface_alt": "#371c20",
            "border": "#6d3138", "text": "#fdf0e6", "muted": "#d3aaa2",
            "accent": "#e03b48", "accent_soft": "#7d1f27", "led": "#ffd07a",
            "glow": "#ff9a94", "cable": "#e6c0b4",
        },
    },
    "lofi": {
        "label": "Lo-Fi Study",
        "mood": "soft",
        "colors": {
            "bg": "#1b1a22", "surface": "#262531", "surface_alt": "#302f3d",
            "border": "#4b495c", "text": "#eae6f2", "muted": "#b3adc3",
            "accent": "#a38cff", "accent_soft": "#51427f", "led": "#ffc7d9",
            "glow": "#d9c9ff", "cable": "#b9b2cc",
        },
    },
}

_CUSTOM_ROLES = ("accent", "led", "bg")
_COLOR_KEYS = (
    "bg",
    "surface",
    "surface_alt",
    "border",
    "text",
    "muted",
    "accent",
    "accent_soft",
    "led",
    "glow",
    "cable",
)


@dataclass(frozen=True)
class StyleSpec:
    """Shape/loudness of the chrome, independent of the color palette."""

    rounding: int
    border: int
    glow: float
    weight: int


_MOODS: dict[str, StyleSpec] = {
    "balanced": StyleSpec(rounding=10, border=1, glow=0.9, weight=600),
    "aggressive": StyleSpec(rounding=2, border=2, glow=1.35, weight=800),
    "soft": StyleSpec(rounding=16, border=1, glow=0.55, weight=500),
    "retro": StyleSpec(rounding=6, border=2, glow=0.7, weight=600),
}


def theme_keys() -> list[str]:
    """Built-in theme identifiers, in menu order."""
    return list(_THEMES)


def theme_label(key: str) -> str:
    return str(_THEMES.get(key, _THEMES["classic"])["label"])


def mood_keys() -> list[str]:
    """Interface style overrides, in menu order."""
    return ["auto", *_MOODS]


def mood_label(key: str) -> str:
    return t(f"mood_{key}", default=key.title())


def _resolve_mood(theme_key: str, override: str) -> str:
    if override == "auto":
        return str(_THEMES.get(theme_key, _THEMES["classic"]).get("mood", "balanced"))
    return override if override in _MOODS else "balanced"


@dataclass(frozen=True)
class ThemePalette:
    """Resolved colors and style for one theme, including custom overrides."""

    key: str
    label: str
    colors: dict[str, str]
    mood: str = "balanced"
    style: StyleSpec = _MOODS["balanced"]

    def color(self, role: str) -> QColor:
        return QColor(self.colors[role])

    def css(self, role: str, alpha: float = 1.0) -> str:
        color = self.color(role)
        if alpha >= 1.0:
            return color.name()
        return f"rgba({color.red()}, {color.green()}, {color.blue()}, {alpha:.3f})"

    def module_color(self, module: str) -> QColor:
        """Identity color of a pedal in the signal chain."""
        hue = MODULE_HUES.get(module, 0)
        accent = self.color("accent")
        saturation = max(accent.saturation(), 165)
        value = max(accent.value(), 185)
        tint = QColor.fromHsv(hue, saturation, value)
        return QColor.fromRgb(
            round(tint.red() * 0.8 + accent.red() * 0.2),
            round(tint.green() * 0.8 + accent.green() * 0.2),
            round(tint.blue() * 0.8 + accent.blue() * 0.2),
        )

    def module_css(self, module: str) -> str:
        color = self.module_color(module)
        return f"#{color.red():02x}{color.green():02x}{color.blue():02x}"


def build_palette(
    key: str, custom: dict[str, str] | None = None, mood: str = "auto"
) -> ThemePalette:
    """Build a palette from a theme, custom colors and a style override."""
    theme = _THEMES.get(key, _THEMES["classic"])
    colors = dict(theme["colors"])
    if custom:
        for role in _CUSTOM_ROLES:
            value = custom.get(role)
            if isinstance(value, str) and QColor.isValidColor(value):
                colors[role] = QColor(value).name()
        accent = colors["accent"]
        # Keep the supporting colors coherent when the accent is customized.
        if custom and custom.get("accent"):
            base = QColor(accent)
            colors["accent_soft"] = QColor.fromHsv(
                base.hue(), min(base.saturation(), 220), max(55, base.value() // 3 + 30)
            ).name()
            colors["glow"] = QColor.fromHsv(
                base.hue(), max(70, base.saturation() - 60), min(255, base.value() + 45)
            ).name()
    resolved = _resolve_mood(str(key), mood)
    return ThemePalette(
        key=str(key),
        label=str(theme["label"]),
        colors=colors,
        mood=resolved,
        style=_MOODS[resolved],
    )


def _unsaved_marker_color(palette: ThemePalette) -> str:
    """Bright complement of the accent, so pedal markers stand out."""
    hue = palette.color("accent").hue()
    if hue < 0:  # grayscale accent
        return "#ffd166"
    return QColor.fromHsv((hue + 180) % 360, 220, 255).name()


def stylesheet(palette: ThemePalette) -> str:
    """Generate the application stylesheet for a palette."""
    c = palette.css
    marker_color = _unsaved_marker_color(palette)
    style = palette.style
    radius = style.rounding
    small = max(2, radius - 4)
    tab_radius = max(2, radius - 2)
    line = f"{style.border}px solid {c('border')}"
    selected_line = f"{min(style.border + 1, 3)}px solid {c('glow')}"
    fill_radius = max(2, min(4, radius // 2))
    weight = style.weight
    return f"""
        QWidget {{
            background: {c('bg')};
            color: {c('text')};
            font-family: "DejaVu Sans", "Noto Sans", sans-serif;
            font-size: 12px;
        }}
        QMainWindow::separator {{ background: {c('border')}; width: 1px; height: 1px; }}
        QToolBar {{
            background: {c('surface')};
            border: 0;
            border-bottom: 1px solid {c('border')};
            padding: 6px 8px;
            spacing: 6px;
        }}
        QToolBar QLabel {{
            color: {c('muted')};
            background: transparent;
            font-weight: {weight};
        }}
        QToolBar QToolButton, QPushButton {{
            background: {c('surface_alt')};
            color: {c('text')};
            border: {line};
            border-radius: {small}px;
            padding: 5px 10px;
        }}
        QToolBar QToolButton:hover, QPushButton:hover {{ border-color: {c('accent')}; }}
        QToolButton#settingsButton {{
            background: transparent;
            color: {c('muted')};
            border: none;
            border-radius: {small}px;
            padding: 0 4px;
            font-size: 22px;
        }}
        QToolButton#settingsButton:hover {{
            color: {c('glow')};
            background: {c('accent_soft')};
        }}
        QPushButton:checked {{ background: {c('accent_soft')}; border-color: {c('accent')}; }}
        QPushButton:disabled, QToolButton:disabled {{ color: {c('muted')}; background: {c('surface')}; }}
        QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
            background: {c('surface_alt')};
            color: {c('text')};
            border: {line};
            border-radius: {small}px;
            padding: 4px 7px;
            selection-background-color: {c('accent_soft')};
        }}
        QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled,
        QLineEdit:disabled {{ color: {c('muted')}; background: {c('surface')}; }}
        QSpinBox, QDoubleSpinBox {{ text-align: center; }}
        QComboBox::drop-down {{
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 26px;
            background: {c('surface')};
            border: none;
            border-left: 1px solid {c('border')};
            border-top-right-radius: {small}px;
            border-bottom-right-radius: {small}px;
        }}
        QComboBox::drop-down:hover {{
            background: {c('accent_soft')};
            border-left-color: {c('accent')};
        }}
        QComboBox::down-arrow {{
            image: none;
            width: 0;
            height: 0;
            border: none;
        }}
        QComboBox QAbstractItemView {{
            background: {c('surface')};
            border: 1px solid {c('accent')};
            border-radius: {small}px;
            selection-background-color: {c('accent_soft')};
        }}
        QSpinBox::up-button, QDoubleSpinBox::up-button,
        QSpinBox::down-button, QDoubleSpinBox::down-button {{
            subcontrol-origin: border;
            width: 22px;
            background: {c('surface')};
            border: none;
        }}
        QSpinBox::up-button, QDoubleSpinBox::up-button {{
            subcontrol-position: top right;
            border-left: 1px solid {c('border')};
            border-bottom: 1px solid {c('border')};
            border-top-right-radius: {small}px;
        }}
        QSpinBox::down-button, QDoubleSpinBox::down-button {{
            subcontrol-position: bottom right;
            border-left: 1px solid {c('border')};
            border-top: 1px solid {c('border')};
            border-bottom-right-radius: {small}px;
        }}
        QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
        QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
            background: {c('accent_soft')};
        }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow,
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
            image: none;
            width: 0;
            height: 0;
            border: none;
        }}
        QTabWidget::pane {{
            background: {c('bg')};
            border: 1px solid #4a4a55;
            border-radius: 0px;
            margin: 0px;
        }}
        QTabBar::tab {{
            background: {c('surface')};
            color: {c('muted')};
            border: {line};
            border-bottom: none;
            border-top-left-radius: {tab_radius}px;
            border-top-right-radius: {tab_radius}px;
            padding: 7px 14px;
            margin-right: 2px;
        }}
        QTabBar::tab:selected {{
            background: {c('surface_alt')};
            color: {c('accent')};
            border-bottom: 1px solid #4a4a55;
            margin-bottom: -1px;
        }}
        QTabBar::tab:hover:!selected {{ color: {c('text')}; }}
        QLabel#sectionTitle {{
            color: {c('accent')};
            font-size: 15px;
            font-weight: {weight};
        }}
        QLabel#hint {{ color: {c('muted')}; font-size: 11px; }}
        QLabel#paramName {{ color: {c('text')}; font-weight: {weight}; }}
        QLabel#paramValue {{
            color: {c('led')};
            font-family: "DejaVu Sans Mono", monospace;
            font-size: 12px;
            min-width: 42px;
        }}
        QLabel#pedalName {{ color: {c('text')}; font-weight: {weight}; font-size: 12px; }}
        QLabel#pedalName[modified="true"] {{ color: {marker_color}; }}
        QLabel#pedalEffect {{ color: {c('muted')}; font-size: 11px; }}
        QLabel#led {{
            background: transparent;
            border: none;
        }}
        QProgressBar#levelMeter {{
            background: {c('bg')};
            border: 1px solid {c('border')};
            border-radius: 4px;
        }}
        QProgressBar#levelMeter::chunk {{
            background: {c('led')};
            border-radius: 3px;
        }}
        QLabel#meterChannel {{
            color: {c('muted')};
            font-size: 10px;
            font-weight: {weight};
        }}
        QFrame#board {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                       stop:0 {c('surface')}, stop:1 {c('bg')});
            border: {line};
            border-radius: {radius}px;
        }}
        QFrame#pedal {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                       stop:0 {c('surface_alt')}, stop:1 {c('surface')});
            border: {line};
            border-radius: {radius}px;
        }}
        QFrame#pedal[on="true"] {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                       stop:0 {c('surface_alt')}, stop:1 {c('surface')});
            border-color: {c('accent', 0.5)};
        }}
        QFrame#pedal[selected="true"] {{
            border: {selected_line};
            background: {c('surface_alt')};
        }}
        QPushButton#pedalSwitch {{
            font-size: 10px;
            font-weight: {weight};
            padding: 2px 6px;
            border-radius: {max(2, small - 2)}px;
        }}
        QPushButton#pedalSwitch[on="true"] {{
            color: {c('glow')};
            background: {c('accent_soft')};
            border-color: {c('accent')};
        }}
        QScrollArea {{ background: transparent; border: none; }}
        QScrollBar:vertical {{
            background: {c('bg')};
            width: 10px;
            margin: 0;
        }}
        QScrollBar::handle:vertical {{
            background: {c('border')};
            border-radius: {small}px;
            min-height: 28px;
        }}
        QScrollBar::handle:vertical:hover {{ background: {c('accent')}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar:horizontal {{ background: {c('bg')}; height: 10px; }}
        QScrollBar::handle:horizontal {{ background: {c('border')}; border-radius: {small}px; }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
        QSlider {{
            min-height: 26px;
        }}
        QSlider::groove:horizontal {{
            height: 8px;
            margin: 8px 0;
            background: {c('surface_alt')};
            border: {line};
            border-radius: {fill_radius}px;
        }}
        QSlider::sub-page:horizontal {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                       stop:0 {c('accent_soft')}, stop:1 {c('accent')});
            border-radius: {fill_radius}px;
        }}
        QSlider::handle:horizontal {{
            width: 16px;
            height: 16px;
            margin: -5px 0;
            border: {line};
            border-color: {c('accent')};
            border-radius: 8px;
            background: {c('text')};
        }}
        QSlider::handle:horizontal:hover {{ border-color: {c('glow')}; background: {c('led')}; }}
        QSplitter::handle {{ background: {c('border')}; width: 3px; }}
        QStatusBar {{
            background: {c('surface')};
            color: {c('muted')};
            border: none;
            border-radius: 0;
            margin: 0;
            padding: 0;
        }}
        QLabel#unsavedLabel {{
            color: {c('accent')};
            font-weight: {weight};
            padding: 0 6px;
        }}
        QComboBox#presetSelect {{ min-width: 130px; }}
        QToolButton#userPresetButton,
        QToolButton#factoryPresetButton {{
            background: {c('surface')};
            color: {c('muted')};
            border: {line};
            padding: 3px 5px;
            min-width: 42px;
            font-size: 11px;
        }}
        QToolButton#userPresetButton {{
            border-radius: {small}px 0 0 {small}px;
        }}
        QToolButton#factoryPresetButton {{
            border-left: none;
            border-radius: 0 {small}px {small}px 0;
        }}
        QToolButton#userPresetButton:checked,
        QToolButton#factoryPresetButton:checked {{
            color: {c('glow')};
            background: {c('accent_soft')};
            border-color: {c('accent')};
        }}
        /* Toolbar-only pair: same visual language as User/Factory, but kept in
           its own rules so the preset editor stylesheet stays untouched. */
        QToolBar QToolButton#presetsViewButton,
        QToolBar QToolButton#jamSessionButton {{
            background: {c('surface')};
            color: {c('muted')};
            border: {line};
            padding: 3px 5px;
            min-width: 42px;
            font-size: 11px;
        }}
        QToolBar QToolButton#presetsViewButton {{
            border-radius: {small}px 0 0 {small}px;
        }}
        QToolBar QToolButton#jamSessionButton {{
            /* "Jam Session" + the LED still fits the paired button's size. */
            padding: 1px 4px;
            border-left: 1px solid {c('border')};
            border-radius: 0 {small}px {small}px 0;
        }}
        QToolBar QToolButton#presetsViewButton:checked,
        QToolBar QToolButton#jamSessionButton:checked {{
            color: {c('glow')};
            background: {c('accent_soft')};
            border-color: {c('accent')};
        }}
        QToolButton#savePresetButton,
        QToolButton#importPresetButton,
        QToolButton#exportPresetButton {{
            background: {c('surface')};
            color: {c('muted')};
            border: {line};
            border-radius: {small}px;
            padding: 3px;
        }}
        QToolButton#savePresetButton[dirty="true"] {{
            background: {c('accent', 0.28)};
            color: {c('accent')};
            border-color: {c('accent')};
        }}
        QToolButton#savePresetButton[dirty="false"] {{
            background: {c('surface')};
            color: {c('muted')};
            border-color: {c('border')};
        }}
        QToolButton#resetPresetButton {{
            background: {c('surface')};
            color: {c('muted')};
            border: {line};
            border-radius: {small}px;
            padding: 3px;
            font-size: 20px;
        }}
        QToolButton#resetPresetButton[dirty="true"] {{
            background: {c('accent', 0.28)};
            color: {c('accent')};
            border-color: {c('accent')};
        }}
        QToolButton#resetPresetButton:disabled {{
            color: {c('border')};
            border-color: {c('border')};
        }}
        QToolButton#moduleResetButton,
        QToolButton#paramReset {{
            background: transparent;
            color: {c('border')};
            border: 1px solid {c('border')};
            border-radius: {small}px;
            min-width: 24px;
            min-height: 22px;
            font-size: 14px;
        }}
        QToolButton#moduleResetButton:enabled,
        QToolButton#paramReset:enabled {{
            background: {c('accent', 0.12)};
            color: {c('accent')};
            border-color: {c('accent')};
        }}
        QPlainTextEdit#logView {{
            background: {c('surface')};
            color: {c('muted')};
            border: {line};
            border-radius: {small}px;
            font-family: "DejaVu Sans Mono", monospace;
            font-size: 11px;
        }}
        QToolTip {{
            background: {c('surface_alt')};
            color: {c('text')};
            border: {line};
            border-color: {c('accent')};
            border-radius: {small}px;
        }}
    """


class ThemeManager(QObject):
    """Owns the active theme, persists choices and applies the stylesheet."""

    changed = Signal()

    def __init__(self, settings: QSettings | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings or QSettings(_SETTINGS_ORG, _SETTINGS_APP)
        key = str(self._settings.value(_KEY_THEME, "classic"))
        self._key = key if key in _THEMES else "classic"
        saved_mood = str(self._settings.value(_KEY_MOOD, "auto"))
        self._mood = saved_mood if saved_mood in mood_keys() else "auto"
        raw_custom = self._settings.value(_KEY_CUSTOM, "{}")
        self._custom: dict[str, str] = {}
        try:
            loaded = json.loads(str(raw_custom))
            if isinstance(loaded, dict):
                self._custom = {
                    role: str(loaded[role])
                    for role in _CUSTOM_ROLES
                    if isinstance(loaded.get(role), str) and QColor.isValidColor(loaded[role])
                }
        except (TypeError, ValueError):
            self._custom = {}
        self._app: QApplication | None = None

    @property
    def key(self) -> str:
        return self._key

    @property
    def mood(self) -> str:
        return self._mood

    @property
    def custom(self) -> dict[str, str]:
        return dict(self._custom)

    @property
    def palette(self) -> ThemePalette:
        return build_palette(self._key, self._custom, self._mood)

    def apply(self, app: QApplication | None = None) -> None:
        """Apply palette + stylesheet to the application."""
        app = app or self._app or QApplication.instance()
        if app is None:
            return
        self._app = app
        palette = self.palette
        app.setStyleSheet(stylesheet(palette))
        qpalette = QPalette()
        qpalette.setColor(QPalette.Window, palette.color("bg"))
        qpalette.setColor(QPalette.WindowText, palette.color("text"))
        qpalette.setColor(QPalette.Base, palette.color("surface_alt"))
        qpalette.setColor(QPalette.Text, palette.color("text"))
        qpalette.setColor(QPalette.Button, palette.color("surface"))
        qpalette.setColor(QPalette.ButtonText, palette.color("text"))
        qpalette.setColor(QPalette.Highlight, palette.color("accent_soft"))
        qpalette.setColor(QPalette.HighlightedText, palette.color("text"))
        qpalette.setColor(QPalette.Disabled, QPalette.Text, palette.color("muted"))
        qpalette.setColor(QPalette.Disabled, QPalette.ButtonText, palette.color("muted"))
        app.setPalette(qpalette)
        self.changed.emit()

    def set_key(self, key: str) -> None:
        if key not in _THEMES or key == self._key:
            return
        self._key = key
        self._settings.setValue(_KEY_THEME, key)
        self.apply()

    def set_mood(self, mood: str) -> None:
        if mood not in mood_keys() or mood == self._mood:
            return
        self._mood = mood
        self._settings.setValue(_KEY_MOOD, mood)
        self.apply()

    def set_custom(self, role: str, color: str | QColor) -> None:
        if role not in _CUSTOM_ROLES:
            raise KeyError(f"unknown customizable color: {role}")
        value = color.name() if isinstance(color, QColor) else str(color)
        if not QColor.isValidColor(value):
            raise ValueError(f"invalid color: {value}")
        self._custom[role] = QColor(value).name()
        self._settings.setValue(_KEY_CUSTOM, json.dumps(self._custom))
        self.apply()

    def clear_custom(self) -> None:
        if not self._custom:
            return
        self._custom = {}
        self._settings.remove(_KEY_CUSTOM)
        self.apply()

    def custom_roles(self) -> tuple[str, ...]:
        return _CUSTOM_ROLES


class ThemeCustomDialog(QDialog):
    """Pick custom accent, LED and background colors for the pedalboard."""

    def __init__(self, manager: ThemeManager, parent=None) -> None:
        super().__init__(parent)
        self._manager = manager
        self._pending: dict[str, str] = dict(manager.custom)
        self._reset = False
        self.setWindowTitle(t("theme_dialog_title"))

        form = QFormLayout()
        self._swatches: dict[str, QPushButton] = {}
        rows = (
            ("accent", "theme_accent"),
            ("led", "theme_led"),
            ("bg", "theme_background"),
        )
        for role, label_key in rows:
            button = QPushButton()
            button.clicked.connect(lambda _checked=False, role=role: self._pick(role))
            self._swatches[role] = button
            form.addRow(t(label_key), button)
            self._paint_swatch(role)

        reset = QPushButton(t("theme_reset"))
        reset.clicked.connect(self._on_reset)
        hint = QLabel(t("theme_custom_hint"))
        hint.setObjectName("hint")
        hint.setWordWrap(True)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(reset)
        layout.addWidget(hint)
        layout.addWidget(buttons)

    def _color_for(self, role: str) -> QColor:
        value = self._pending.get(role) or self._manager.palette.colors[role]
        return QColor(value)

    def _paint_swatch(self, role: str) -> None:
        color = self._color_for(role)
        self._swatches[role].setText(color.name().upper())
        self._swatches[role].setStyleSheet(
            f"background: {color.name()}; color: {'#000' if color.lightness() > 150 else '#fff'};"
            "border: 1px solid #777; border-radius: 4px; padding: 6px;"
        )

    def _pick(self, role: str) -> None:
        color = QColorDialog.getColor(self._color_for(role), self, t("theme_dialog_title"))
        if color.isValid():
            self._pending[role] = color.name()
            self._reset = False
            self._paint_swatch(role)

    def _on_reset(self) -> None:
        self._pending = {}
        self._reset = True
        for role in self._swatches:
            self._paint_swatch(role)

    def accept(self) -> None:  # noqa: N802 (Qt API)
        if self._reset:
            self._manager.clear_custom()
        else:
            for role, value in self._pending.items():
                if value != self._manager.custom.get(role):
                    self._manager.set_custom(role, value)
        super().accept()


_MANAGER: ThemeManager | None = None


def theme_manager() -> ThemeManager:
    """Process-wide theme manager used by widgets that paint their own art."""
    global _MANAGER
    if _MANAGER is None:
        _MANAGER = ThemeManager()
    return _MANAGER


def set_theme_manager(manager: ThemeManager) -> None:
    """Replace the shared manager (mainly useful for tests)."""
    global _MANAGER
    _MANAGER = manager
