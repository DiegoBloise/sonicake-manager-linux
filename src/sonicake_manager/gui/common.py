"""Shared GUI helpers: busy cursor, module ordering, effect catalogs."""

from __future__ import annotations

import contextlib

from PySide6.QtCore import QPoint, QPointF, QRect, QTimer, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QSlider,
    QSpinBox,
    QWidget,
)

from ..data import command_library, effect_library
from ..decode import MODULE_IDS

MODULE_ORDER = ["NR", "FX1", "DRV", "AMP", "IR", "EQ", "FX2", "DLY", "RVB"]


@contextlib.contextmanager
def busy_cursor(status_text: str | None = None):
    """Show a wait cursor (and optional status text) while a call runs."""
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


class WheelPassthrough:
    """Only consume the mouse wheel once the control has been clicked.

    Without this, scrolling the editor silently changes sliders, spinboxes and
    effect combos instead of scrolling the panel underneath the cursor.
    """

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt API)
        if self.hasFocus():
            super().wheelEvent(event)  # type: ignore[misc]
        else:
            event.ignore()


def _arrow_color(widget: QWidget):
    from .theme import theme_manager

    palette = theme_manager().palette
    return palette.color("muted" if not widget.isEnabled() else "accent")


def _draw_triangle(painter: QPainter, rect: QRect, up: bool, color) -> None:
    if rect.isEmpty():
        return
    center = rect.center()
    size = min(rect.width(), rect.height()) / 3.4
    tip_y = center.y() - size if up else center.y() + size
    base_y = center.y() + size * 0.7 if up else center.y() - size * 0.7

    path = QPainterPath()
    path.moveTo(QPointF(center.x(), tip_y))
    path.lineTo(QPointF(center.x() + size, base_y))
    path.lineTo(QPointF(center.x() - size, base_y))
    path.closeSubpath()
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPath(path)
    painter.restore()


class _ComboArrow:
    """Paints the dropdown chevron so it matches rounded stylesheet corners."""

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)  # type: ignore[misc]
        widget: QWidget = self  # type: ignore[assignment]
        if not isinstance(widget, QComboBox):
            return
        rect = QRect(widget.width() - 26, 0, 26, widget.height())
        painter = QPainter(widget)
        try:
            color = _arrow_color(widget)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(color, 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            center = rect.center()
            half = min(rect.width(), rect.height()) / 7
            painter.drawLine(
                QPointF(center.x() - half, center.y() - half / 2),
                QPointF(center.x(), center.y() + half / 2),
            )
            painter.drawLine(
                QPointF(center.x(), center.y() + half / 2),
                QPointF(center.x() + half, center.y() - half / 2),
            )
            painter.restore()
        finally:
            painter.end()


class _SpinArrows:
    """Paints accent-colored up/down triangles inside the spinbox buttons."""

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)  # type: ignore[misc]
        widget: QWidget = self  # type: ignore[assignment]
        if not isinstance(widget, (QSpinBox, QDoubleSpinBox)) or not widget.isEnabled():
            return
        width = 22
        half = widget.height() // 2
        up = QRect(widget.width() - width, 0, width, half)
        down = QRect(widget.width() - width, half, width, widget.height() - half)
        painter = QPainter(widget)
        try:
            color = _arrow_color(widget)
            _draw_triangle(painter, up, True, color)
            _draw_triangle(painter, down, False, color)
        finally:
            painter.end()


class WheelSlider(WheelPassthrough, QSlider):
    def __init__(self, orientation: Qt.Orientation = Qt.Horizontal, parent: QWidget | None = None):
        super().__init__(orientation, parent)
        self.setMinimumHeight(26)


class WheelSpinBox(WheelPassthrough, _SpinArrows, QSpinBox):
    pass


class WheelDoubleSpinBox(WheelPassthrough, _SpinArrows, QDoubleSpinBox):
    pass


class WheelComboBox(WheelPassthrough, _ComboArrow, QComboBox):
    """Dropdown that opens downward with a browser-like, scrollable list."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMaxVisibleItems(20)
        self.view().setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    def showPopup(self) -> None:  # noqa: N802 (Qt API)
        super().showPopup()
        QTimer.singleShot(0, self._place_popup)

    def _place_popup(self) -> None:
        view = self.view()
        popup = view.parentWidget()
        if popup is None or not popup.isVisible():
            return
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        origin = self.mapToGlobal(QPoint(0, self.height()))

        row_height = max(18, view.sizeHintForRow(0))
        list_height = row_height * self.maxVisibleItems() + 8
        width = min(max(popup.width(), self.width()), area.width())
        available = max(80, area.bottom() - origin.y() - 8)
        height = min(popup.height(), list_height, available)
        x = min(origin.x(), area.right() - width)
        popup.setGeometry(x, origin.y(), width, height)


def reapply_style(widget: QWidget) -> None:
    """Make Qt re-evaluate stylesheet rules after a dynamic property change."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def effect_catalog(module_name: str) -> list[tuple[int, str]]:
    """Effect ids + display names available for a module."""
    mid = MODULE_IDS[module_name]
    table = command_library().get("effectTypes", {}).get(str(mid))
    if not table:
        return []
    library = effect_library()
    out = []
    for key in table:
        spec = library.get(key)
        out.append((int(key), spec["name"] if spec else key))
    return out


def effect_id_from_name(effect_name: str) -> int | None:
    """Resolve an effect name from the library (also used by fixed NR/Gate)."""
    for key, spec in effect_library().items():
        if str(spec.get("name", "")) == str(effect_name):
            return int(key)
    return None


def effect_params(effect_id: int) -> list[dict]:
    """Alg descriptors (name, algId, min, max, step…) for an effect id."""
    spec = effect_library().get(str(effect_id), {})
    return spec.get("alg", [])


def preset_label(index: int) -> str | None:
    """'P01'..'P50' for 0..49, 'F01'..'F50' for 50..99."""
    if 0 <= index <= 49:
        return f"P{index + 1:02d}"
    if 50 <= index <= 99:
        return f"F{index - 49:02d}"
    return None


def preset_entry_label(index: int, name: str = "") -> str:
    """List/dropdown label: ``P33 - nome do preset`` (or just ``P33``)."""
    label = preset_label(index) or str(index + 1)
    name = str(name).strip()
    return f"{label} - {name}" if name else label
