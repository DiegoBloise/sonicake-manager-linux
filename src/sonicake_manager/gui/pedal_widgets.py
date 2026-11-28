"""Hand-painted pedals, cables and icons for the signal-chain panel."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from ..i18n import t
from .common import MODULE_ORDER, effect_catalog, reapply_style
from .theme import theme_manager

# Human-readable name and glyph for each slot of the signal chain.
MODULE_META: dict[str, tuple[str, str]] = {
    "NR": ("Noise Gate", "gate"),
    "FX1": ("Front FX", "wah"),
    "DRV": ("Drive", "drive"),
    "AMP": ("Amp", "amp"),
    "IR": ("Cabinet IR", "cab"),
    "EQ": ("EQ", "eq"),
    "FX2": ("Modulation", "modulation"),
    "DLY": ("Delay", "delay"),
    "RVB": ("Reverb", "reverb"),
}


def module_label(module: str) -> str:
    """Translated module name, falling back to the built-in English label."""
    return t(f"module_{module}", default=MODULE_META.get(module, (module, ""))[0])


def _rect_path(x: float, y: float, width: float, height: float) -> QPainterPath:
    """QPainterPath has no QRectF constructor in some PySide6 builds."""
    path = QPainterPath()
    path.addRect(QRectF(x, y, width, height))
    return path


def _glyph_paths(kind: str) -> list[QPainterPath]:
    """Vector glyphs in a 0..100 coordinate space."""
    paths: list[QPainterPath] = []
    path = QPainterPath()

    if kind == "gate":
        path.moveTo(4, 72)
        path.lineTo(22, 72)
        path.lineTo(36, 30)
        path.lineTo(50, 72)
        path.lineTo(96, 72)
        paths.append(path)
        threshold = QPainterPath()
        threshold.addRect(QRectF(6, 24, 88, 3))
        paths.append(threshold)
    elif kind == "wah":
        path.moveTo(4, 50)
        path.cubicTo(22, 4, 38, 96, 56, 50)
        path.cubicTo(72, 12, 86, 88, 96, 50)
        paths.append(path)
    elif kind == "drive":
        path.moveTo(4, 78)
        path.lineTo(24, 78)
        path.lineTo(34, 26)
        path.lineTo(48, 78)
        path.lineTo(60, 38)
        path.lineTo(70, 78)
        path.lineTo(96, 78)
        paths.append(path)
    elif kind == "amp":
        paths.append(_rect_path(12, 30, 76, 56))
        for x in (28, 50, 72):
            paths.append(_rect_path(x - 6, 12, 12, 12))
        for y in (48, 62, 76):
            grille = QPainterPath()
            grille.moveTo(18, y)
            grille.lineTo(82, y)
            paths.append(grille)
    elif kind == "cab":
        paths.append(_rect_path(8, 12, 84, 78))
        for center in ((36, 51), (66, 51)):
            circle = QPainterPath()
            circle.addEllipse(QRectF(center[0] - 12, center[1] - 18, 24, 36))
            paths.append(circle)
    elif kind == "eq":
        for x, y in ((24, 36), (50, 66), (76, 24)):
            bar = QPainterPath()
            bar.moveTo(x, 14)
            bar.lineTo(x, 86)
            paths.append(bar)
            knob = QPainterPath()
            knob.addRect(QRectF(x - 8, y - 5, 16, 10))
            paths.append(knob)
    elif kind == "modulation":
        path.moveTo(4, 58)
        path.cubicTo(24, 8, 40, 92, 60, 58)
        path.cubicTo(74, 32, 86, 78, 96, 58)
        paths.append(path)
        dot = QPainterPath()
        dot.addEllipse(QRectF(44, 44, 12, 12))
        paths.append(dot)
    elif kind == "delay":
        echo = QPainterPath()
        echo.addEllipse(QRectF(10, 22, 48, 56))
        paths.append(echo)
        echo2 = QPainterPath()
        echo2.addEllipse(QRectF(36, 22, 48, 56))
        paths.append(echo2)
    elif kind == "reverb":
        for left, right in ((20, 80), (34, 66), (46, 54)):
            wave = QPainterPath()
            wave.moveTo(left, 28)
            wave.cubicTo(left - 16, 50, left - 16, 58, left, 76)
            paths.append(wave)
            wave2 = QPainterPath()
            wave2.moveTo(right, 28)
            wave2.cubicTo(right + 16, 50, right + 16, 58, right, 76)
            paths.append(wave2)
    elif kind == "boost":
        path.moveTo(50, 10)
        path.lineTo(82, 48)
        path.lineTo(62, 48)
        path.lineTo(62, 90)
        path.lineTo(38, 90)
        path.lineTo(38, 48)
        path.lineTo(18, 48)
        path.closeSubpath()
        paths.append(path)
    else:
        path.addEllipse(QRectF(24, 24, 52, 52))
        paths.append(path)
        line = QPainterPath()
        line.moveTo(50, 12)
        line.lineTo(50, 48)
        paths.append(line)
    return paths


class GlyphWidget(QWidget):
    """Small vector icon that follows the active theme's pedal color."""

    def __init__(self, kind: str, module: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.module = module
        self._dim = False
        self.setFixedSize(28, 28)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def set_dim(self, dim: bool) -> None:
        """Fade the icon when the pedal is bypassed."""
        dim = bool(dim)
        if self._dim != dim:
            self._dim = dim
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        painter = QPainter(self)
        palette = theme_manager().palette
        color = palette.module_color(self.module)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.scale(self.width() / 100, self.height() / 100)
        painter.setOpacity(0.45 if self._dim else 1.0)

        # Soft neon halo, then the crisp icon.
        for width, alpha in ((11, 55), (5, 255)):
            pen = QPen(QColor(color.red(), color.green(), color.blue(), alpha))
            pen.setWidth(width)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            for path in _glyph_paths(self.kind):
                painter.drawPath(path)


class LedWidget(QLabel):
    """Small filled indicator lamp with a soft specular highlight."""

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        palette = theme_manager().palette
        lit = bool(self.property("lit"))
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        center = rect.center()
        gradient = QRadialGradient(center.x() - rect.width() * 0.12, center.y() - rect.height() * 0.14,
                                   rect.width() * 0.75)
        if lit:
            gradient.setColorAt(0, QColor("#ffffff"))
            gradient.setColorAt(0.3, palette.color("led"))
            gradient.setColorAt(1, palette.color("glow"))
            border = palette.color("glow")
        else:
            gradient.setColorAt(0, palette.color("surface_alt"))
            gradient.setColorAt(1, palette.color("bg"))
            border = palette.color("border")

        radius = min(
            rect.width() / 2,
            rect.height() / 2,
            max(1.0, float(palette.style.rounding) / 2),
        )
        width = max(1, min(2, palette.style.border + (1 if lit else 0)))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(border, width))
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, radius, radius)
        painter.end()


class FlowLayout(QLayout):
    """Row-wrapping layout: pedals flow left-to-right, then onto new rows."""

    def __init__(
        self,
        parent: QWidget | None = None,
        margin: int = 0,
        spacing: int = -1,
        vertical_spacing: int = -1,
    ) -> None:
        super().__init__(parent)
        self._items: list = []
        self.setContentsMargins(margin, margin, margin, margin)
        self.setSpacing(spacing)
        self._vertical_spacing = vertical_spacing

    def addItem(self, item) -> None:  # noqa: N802 (Qt API)
        self._items.append(item)

    def itemAt(self, index: int):  # noqa: N802 (Qt API)
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # noqa: N802 (Qt API)
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def count(self) -> int:  # noqa: N802 (Qt API)
        return len(self._items)

    def expandingDirections(self):  # noqa: N802 (Qt API)
        return Qt.Orientations()

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt API)
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt API)
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802 (Qt API)
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802 (Qt API)
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        spacing = self.spacing() if self.spacing() >= 0 else 6
        vertical = self._vertical_spacing if self._vertical_spacing >= 0 else spacing
        x, y, line_height = area.x(), area.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + spacing
            if next_x - spacing > area.right() and line_height > 0:
                x = area.x()
                y += line_height + vertical
                next_x = x + hint.width() + spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - area.y() + margins.top() + margins.bottom()


class PedalWidget(QFrame):
    """One clickable pedal in the signal chain."""

    selected_requested = Signal(str)
    toggle_requested = Signal(str, bool)

    def __init__(self, module: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.module = module
        self._on = False
        self._selected = False
        self._modified = False
        self._base_tooltip = ""
        self.setObjectName("pedal")
        self.setProperty("module", module)
        self.setProperty("on", False)
        self.setProperty("selected", False)
        self.setFixedWidth(168)
        self.setFixedHeight(84)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

        kind = MODULE_META.get(module, (module, "amp"))[1]
        self.glyph = GlyphWidget(kind, module, self)

        self.name = QLabel(f"{module} · {module_label(module)}")
        self.name.setObjectName("pedalName")
        self.effect_name = QLabel("–")
        self.effect_name.setObjectName("pedalEffect")

        self.led = LedWidget(self)
        self.led.setObjectName("led")
        self.led.setFixedSize(14, 14)
        self.led.setProperty("lit", False)
        glow = QGraphicsDropShadowEffect(self.led)
        glow.setBlurRadius(9)
        glow.setOffset(0, 0)
        led_glow = theme_manager().palette.color("glow")
        led_glow.setAlpha(170)
        glow.setColor(led_glow)
        self.led.setGraphicsEffect(glow)
        glow.setEnabled(False)

        self.switch = QPushButton("OFF")
        self.switch.setObjectName("pedalSwitch")
        self.switch.setProperty("on", False)
        self.switch.setCheckable(True)
        self.switch.setToolTip(t("editor_toggle_module", module=module))
        self.switch.clicked.connect(self._on_switch)
        self.switch.setFixedWidth(40)

        self._content = QWidget(self)
        # The global QWidget stylesheet would paint an opaque square here,
        # covering the rounded frame corners and the hand-painted depth.
        self._content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._content.setStyleSheet("background: transparent;")
        content_layout = QHBoxLayout(self._content)
        content_layout.setContentsMargins(8, 6, 10, 6)
        content_layout.setSpacing(6)
        content_layout.addWidget(self.glyph)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addWidget(self.name)
        texts.addWidget(self.effect_name)
        content_layout.addLayout(texts, stretch=1)
        content_layout.addWidget(self.led)
        content_layout.addWidget(self.switch)

        # A graphics effect on the whole container would re-render the custom
        # GlyphWidget through a second painter. Keep the effects on plain
        # widgets and fade the glyph inside its own paintEvent instead.
        self._opacity_effects: list[QGraphicsOpacityEffect] = []
        for widget in (self.name, self.effect_name, self.switch):
            effect = QGraphicsOpacityEffect(widget)
            effect.setOpacity(0.45)
            widget.setGraphicsEffect(effect)
            self._opacity_effects.append(effect)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._content)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)
        palette = theme_manager().palette
        rect = QRectF(self.rect())
        radius = max(2.0, float(palette.style.rounding) - 1)
        inner = QPainterPath()
        inner.addRoundedRect(rect.adjusted(1, 1, -1, -1), radius, radius)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipPath(inner)

        module_color = palette.module_color(self.module)
        tint = QColor(module_color.red(), module_color.green(), module_color.blue(), 32)
        painter.fillRect(inner.boundingRect(), tint)

        if self._selected:
            glow = palette.color("glow")
            halo = QColor(glow.red(), glow.green(), glow.blue(), 45)
            painter.setPen(QPen(halo, 4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), radius, radius)

        # Module identity strip, painted inside the rounded frame instead of
        # using an asymmetric CSS border (which breaks rounded corners).
        bar = QColor(module_color.red(), module_color.green(), module_color.blue(), 225)
        painter.fillRect(QRectF(rect.left() + 1, rect.top() + 1, 7, rect.height() - 2), bar)

        # Same module color around the whole frame; selection uses the main
        # accent/glow color instead.
        edge = palette.color("glow") if self._selected else module_color
        edge.setAlpha(215)
        painter.setPen(QPen(edge, max(1, palette.style.border)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius + 0.5, radius + 0.5)

        # Very soft inner shadow on the bottom/right edges for depth.
        bottom = QLinearGradient(0, rect.bottom() - 12, 0, rect.bottom())
        bottom.setColorAt(0, QColor(0, 0, 0, 0))
        bottom.setColorAt(1, QColor(0, 0, 0, 34))
        painter.fillRect(QRectF(rect.left(), rect.bottom() - 12, rect.width(), 12), bottom)
        right = QLinearGradient(rect.right() - 8, 0, rect.right(), 0)
        right.setColorAt(0, QColor(0, 0, 0, 0))
        right.setColorAt(1, QColor(0, 0, 0, 26))
        painter.fillRect(QRectF(rect.right() - 8, rect.top(), 8, rect.height()), right)
        painter.end()

    @property
    def on(self) -> bool:
        return self._on

    def set_modified(self, modified: bool) -> None:
        """Mark this pedal as having unsaved edits."""
        modified = bool(modified)
        if self._modified == modified:
            return
        self._modified = modified
        self._apply_modified()

    def _apply_modified(self) -> None:
        text = f"{self.module} · {module_label(self.module)}"
        self.name.setText(text + (" ●" if self._modified else ""))
        self.name.setProperty("modified", self._modified)
        reapply_style(self.name)
        suffix = f" — {t('editor_pedal_modified')}" if self._modified else ""
        self.setToolTip(self._base_tooltip + suffix)
        self._content.layout().invalidate()

    def _on_switch(self, checked: bool) -> None:
        self.toggle_requested.emit(self.module, checked)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.button() == Qt.LeftButton:
            self.selected_requested.emit(self.module)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.button() == Qt.LeftButton:
            self.toggle_requested.emit(self.module, not self._on)
        super().mouseDoubleClickEvent(event)

    def set_state(self, on: bool, effect_name: str | None, selected: bool) -> None:
        self._on = bool(on)
        self._selected = bool(selected)
        self.effect_name.setText(effect_name or "–")
        self.setProperty("on", self._on)
        self.setProperty("selected", self._selected)
        self.led.setProperty("lit", self._on)
        self.switch.setProperty("on", self._on)
        self.switch.blockSignals(True)
        self.switch.setChecked(self._on)
        self.switch.blockSignals(False)
        self.switch.setText("ON" if self._on else "OFF")
        for opacity in self._opacity_effects:
            opacity.setOpacity(1.0 if self._on else 0.45)
        self.glyph.set_dim(not self._on)
        effect = self.led.graphicsEffect()
        if isinstance(effect, QGraphicsDropShadowEffect):
            effect.setEnabled(self._on)
        self._base_tooltip = (
            f"{module_label(self.module)} — {effect_name or '–'} "
            f"({t('editor_on') if self._on else t('editor_off')})"
        )
        self._apply_modified()
        reapply_style(self)
        for widget in (self.led, self.switch):
            reapply_style(widget)

    def refresh_theme(self) -> None:
        """Repaint custom art and refresh the LED glow color."""
        effect = self.led.graphicsEffect()
        if isinstance(effect, QGraphicsDropShadowEffect):
            led_glow = theme_manager().palette.color("glow")
            led_glow.setAlpha(170)
            effect.setColor(led_glow)
        self.glyph.update()
        reapply_style(self)
        reapply_style(self.name)
        reapply_style(self.led)
        reapply_style(self.switch)


def _cable_path(a: QRect, b: QRect, board_width: int) -> tuple[QPainterPath, QPointF, QPointF]:
    """Route a cable from the right of one pedal to the left of the next.

    When the next pedal is on a lower row, the cable leaves to the right,
    curves down, runs back to the left edge of the next row, curves down again
    and finally plugs into the next pedal from the left.
    """
    start = QPointF(a.right(), a.center().y())
    end = QPointF(b.left(), b.center().y())
    path = QPainterPath()
    path.moveTo(start)

    if b.top() >= a.bottom() - 8 or b.left() < a.left():
        radius = 10
        gap = 14
        # The same clearance from the pedal on both sides, with a small
        # safeguard so the vertical run never touches the inner panel edge.
        right = min(board_width - 8, a.right() + gap)
        left = max(8, b.left() - gap)
        # Run the horizontal stretch through the empty gap between rows.
        mid_y = (a.bottom() + b.top()) / 2
        if end.y() - mid_y < radius * 2 + 8:
            mid_y = end.y() - radius * 2 - 8

        path.lineTo(right - radius, start.y())
        path.quadTo(QPointF(right, start.y()), QPointF(right, start.y() + radius))
        path.lineTo(right, mid_y - radius)
        path.quadTo(QPointF(right, mid_y), QPointF(right - radius, mid_y))
        path.lineTo(left + radius, mid_y)
        path.quadTo(QPointF(left, mid_y), QPointF(left, mid_y + radius))
        path.lineTo(left, end.y() - radius)
        path.quadTo(QPointF(left, end.y()), QPointF(left + radius, end.y()))
        path.lineTo(end)
    else:
        gap = max(0.0, end.x() - start.x())
        span = max(10.0, gap)
        sag = min(9.0, max(2.0, gap * 0.18))
        path.cubicTo(
            start.x() + span * 0.35,
            start.y() + sag,
            end.x() - span * 0.35,
            end.y() + sag,
            end.x(),
            end.y(),
        )
    return path, start, end


class CableOverlay(QWidget):
    """Transparent layer that draws cables only in the gaps between pedals."""

    def __init__(self, board: "PedalBoard") -> None:
        super().__init__(board)
        self.board = board
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        order = [name for name in MODULE_ORDER if name in self.board.pedals]
        if len(order) < 2:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Clip away the pedal bodies: the wire is visible between them, never
        # painted over their labels or switches.
        visible = QPainterPath()
        visible.addRect(QRectF(self.rect()))
        for pedal in self.board.pedals.values():
            hole = QPainterPath()
            hole.addRect(QRectF(pedal.geometry()).adjusted(-1, -1, 1, 1))
            visible = visible.subtracted(hole)

        painter.save()
        painter.setClipPath(visible)
        palette = theme_manager().palette
        base = palette.color("cable")
        color = QColor(base.red(), base.green(), base.blue(), 150)
        halo = QPen(QColor(base.red(), base.green(), base.blue(), 12))
        halo.setWidth(4)
        plugs: list[QPointF] = []
        for current, following in zip(order, order[1:]):
            a = self.board.pedals[current]
            b = self.board.pedals[following]
            if a.geometry().isEmpty() or b.geometry().isEmpty():
                continue
            path, start, end = _cable_path(a.geometry(), b.geometry(), self.width())
            painter.strokePath(path, halo)
            painter.strokePath(path, QPen(color, 1.3))
            plugs.extend((start, end))
        painter.restore()

        # Small jacks sit on the pedal edges and stay visible.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for point in plugs:
            painter.drawEllipse(point, 2.6, 2.6)


class PedalBoard(QFrame):
    """Board background with a raised, clipped cable layer."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pedals: dict[str, PedalWidget] = {}
        self.overlay = CableOverlay(self)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self.overlay.setGeometry(self.rect())
        self.overlay.raise_()


class ChainPanel(QScrollArea):
    """Scrollable left-hand pedalboard; only this area consumes the wheel."""

    pedal_selected = Signal(str)
    module_toggled = Signal(str, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("chainPanel")
        self.setMinimumWidth(340)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self.board = PedalBoard()
        self.board.setObjectName("board")
        self.board.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        board_layout = FlowLayout(self.board, margin=20, spacing=22, vertical_spacing=32)

        self.pedals: dict[str, PedalWidget] = {}
        for module in MODULE_ORDER:
            pedal = PedalWidget(module)
            pedal.selected_requested.connect(self._select)
            pedal.toggle_requested.connect(self.module_toggled)
            self.pedals[module] = pedal
            board_layout.addWidget(pedal)

        self._apply_uniform_width()

        self.board.pedals = self.pedals
        self.board.overlay.raise_()
        self.setWidget(self.board)

    def _apply_uniform_width(self) -> None:
        """Size every pedal for the longest visible label.

        The stylesheet is polished only when the widget is shown, so font
        metrics at construction time are smaller than the final ones. This is
        called again on show and on theme changes to avoid clipped names.
        """
        sample = next(iter(self.pedals.values()))
        layout = sample._content.layout()
        margins = layout.contentsMargins()
        # GlyphWidget has no sizeHint (it is a custom-painted fixed-size widget),
        # so use the actual widths of the fixed-size chrome instead.
        chrome = (
            sample.glyph.width()
            + sample.led.width()
            + sample.switch.width()
            + margins.left()
            + margins.right()
            + layout.spacing() * 3
        )

        label_width = 0
        for module, pedal in self.pedals.items():
            metrics = pedal.name.fontMetrics()
            candidates = [
                metrics.horizontalAdvance(pedal.name.text()),
                # Reserve space for the unsaved dot so pedals never resize
                # when an edit is made or undone.
                metrics.horizontalAdvance(pedal.name.text() + " ●"),
                metrics.horizontalAdvance(pedal.effect_name.text()),
            ]
            names = [name for _, name in effect_catalog(module)]
            if names:
                candidates.append(max(metrics.horizontalAdvance(name) for name in names))
            label_width = max(label_width, *candidates)

        width = max(168, label_width + chrome + 6)
        for pedal in self.pedals.values():
            if pedal.width() != width:
                pedal.setFixedWidth(width)

    def two_column_width(self) -> int:
        """Width needed for two pedals side by side at their current size."""
        pedal = next(iter(self.pedals.values()))
        layout = self.board.layout()
        margins = layout.contentsMargins()
        scrollbar = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        return (
            2 * pedal.width()
            + layout.spacing()
            + margins.left()
            + margins.right()
            + self.frameWidth() * 2
            + scrollbar
            + 4  # small safety margin, like nudging the splitter by hand
        )

    def showEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().showEvent(event)
        self._apply_uniform_width()

    def _select(self, module: str) -> None:
        self.set_selected(module, emit=True)

    def set_selected(self, module: str, emit: bool = False) -> None:
        for name, pedal in self.pedals.items():
            pedal.set_state(pedal.on, pedal.effect_name.text(), name == module)
        if emit and module in self.pedals:
            self.pedal_selected.emit(module)

    def set_states(
        self,
        states: dict[str, object],
        effects: dict[str, object],
        selected: str | None = None,
    ) -> None:
        for module, pedal in self.pedals.items():
            effect_name = effects.get(module)
            pedal.set_state(
                bool(states.get(module, True)),
                str(effect_name) if effect_name is not None else None,
                module == selected,
            )
        self.board.overlay.update()

    def set_module_state(self, module: str, on: bool) -> None:
        pedal = self.pedals.get(module)
        if pedal is None:
            return
        pedal.set_state(on, pedal.effect_name.text(), pedal.property("selected"))
        self.board.overlay.update()

    def set_effect_name(self, module: str, effect_name: str) -> None:
        pedal = self.pedals.get(module)
        if pedal is not None:
            pedal.set_state(pedal.on, effect_name, pedal.property("selected"))

    def refresh_theme(self) -> None:
        for pedal in self.pedals.values():
            pedal.refresh_theme()
        self._apply_uniform_width()
        self.board.overlay.update()
