"""Large, pedal-style digital tuner display with an LED segment scale."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .theme import theme_manager


class TunerDisplay(QWidget):
    """Shows note, cents, frequency and a ±50 cent LED ladder.

    It replaces the old tiny labels plus a horizontal progress bar.  Everything
    is drawn in one widget so the display keeps its proportions when the panel
    is resized, just like a hardware tuner.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = "–"
        self._cents = 0.0
        self._frequency = 0.0
        self._confidence = 0.0
        self.setMinimumSize(220, 210)
        theme_manager().changed.connect(self.update)

    def set_reading(
        self, label: str, cents: float, frequency: float, confidence: float
    ) -> None:
        self._label = label
        self._cents = float(cents)
        self._frequency = float(frequency)
        self._confidence = float(confidence)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        palette = theme_manager().palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            outer = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            background = QLinearGradient(0, 0, 0, outer.bottom())
            background.setColorAt(0.0, QColor(palette.color("bg")).lighter(118))
            background.setColorAt(1.0, QColor(palette.color("bg")).darker(115))
            painter.setPen(QPen(QColor(palette.color("border")), 1))
            painter.setBrush(background)
            painter.drawRoundedRect(outer, 12, 12)

            width, height = outer.width(), outer.height()
            active = self._confidence > 0 and self._label not in ("", "–")
            note_color = QColor(palette.color("led")) if active else QColor(palette.color("muted"))

            note_font = QFont("DejaVu Sans Mono")
            note_font.setPixelSize(max(36, int(height * 0.30)))
            note_font.setBold(True)
            painter.setFont(note_font)
            painter.setPen(note_color)
            note_rect = QRectF(outer.left(), outer.top() + height * 0.04, width, height * 0.38)
            painter.drawText(note_rect, Qt.AlignmentFlag.AlignCenter, self._label)

            info_font = QFont("DejaVu Sans Mono")
            info_font.setPixelSize(max(11, int(height * 0.075)))
            painter.setFont(info_font)
            if active:
                sign = "+" if self._cents >= 0 else "−"
                info = f"{sign}{abs(self._cents):.0f} cents    {self._frequency:.1f} Hz"
                painter.setPen(QColor(palette.color("text")))
            else:
                info = "— waiting for a note —"
                painter.setPen(QColor(palette.color("muted")))
            info_rect = QRectF(outer.left(), outer.top() + height * 0.42, width, height * 0.12)
            painter.drawText(info_rect, Qt.AlignmentFlag.AlignCenter, info)

            self._draw_segments(painter, outer, active)
        finally:
            painter.end()

    def _draw_segments(self, painter: QPainter, rect: QRectF, active: bool) -> None:
        count = 25
        margin = max(14.0, rect.width() * 0.09)
        available = rect.width() - margin * 2
        segment_width = available / count
        height = max(10.0, rect.height() * 0.09)
        top = rect.bottom() - height - max(12.0, rect.height() * 0.10)
        step = 50.0 / ((count - 1) / 2)
        center = (count - 1) / 2
        lit_index = center + round(max(-50.0, min(50.0, self._cents)) / step)

        for index in range(count):
            x = rect.left() + margin + index * segment_width
            position = abs((index - center) * step)
            if active and index == lit_index:
                color = (
                    QColor("#7dff7d") if position < 8 else
                    QColor("#ffd166") if position < 25 else
                    QColor("#ff5555")
                )
            else:
                color = QColor(theme_manager().palette.color("surface_alt"))
                color.setAlpha(200)
            segment = QRectF(x + 1, top, max(2.0, segment_width - 2), height)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(segment, 2, 2)

        label_font = QFont("DejaVu Sans Mono")
        label_font.setPixelSize(max(9, int(rect.height() * 0.05)))
        painter.setFont(label_font)
        painter.setPen(QColor(theme_manager().palette.color("muted")))
        label_rect = QRectF(rect.left(), top - rect.height() * 0.09, rect.width(), rect.height() * 0.08)
        label = "IN TUNE" if active and abs(self._cents) < 5 else "±50 cents"
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, label)
