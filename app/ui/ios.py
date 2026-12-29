"""Componentes estilo iOS de eREDES.

Reglas que cumplen todos:
  * Se adaptan al ancho: nada tiene un ancho fijo mayor que un teléfono (360 px).
  * Los colores salen de la hoja de estilos (o se leen al pintar): el modo oscuro funciona sin rehacer nada.
  * Los textos largos se recortan con «…» y se ven completos al pasar el ratón, o saltan de línea.
"""
from __future__ import annotations

from typing import Any, Callable

import shiboken6
from PySide6.QtCore import (QEasingCurve, QEvent, QEventLoop, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt,
                            QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QBoxLayout, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from . import icons, theme

# Tonos suaves para iconos. El fondo es el mismo tono casi transparente: sirve en claro y en oscuro.
COLORS = {
    "blue": "#4A84BD", "green": "#4C9A6E", "orange": "#C48A3F", "red": "#C7665F", "purple": "#8B79B3",
    "indigo": "#6B7BB8", "teal": "#4E969F", "pink": "#B0788F", "gray": "#828A93",
}


def soft(color: str, alpha: int = 40) -> QColor:
    c = QColor(COLORS.get(color, COLORS["gray"]))
    c.setAlpha(alpha)
    return c


def guard(owner: QWidget, fn: Callable) -> Callable:
    """Evita llamar a una ventana que ya se cerró cuando termina una tarea en segundo plano."""
    def call(*a):
        if shiboken6.isValid(owner):
            fn(*a)
    return call


def set_prop(w: QWidget, name: str, value: Any) -> None:
    """Cambia una propiedad usada por la hoja de estilos y repinta."""
    if w.property(name) != value:
        w.setProperty(name, value)
        w.style().unpolish(w)
        w.style().polish(w)
        w.update()


def squircle(icon_name: str, color: str = "blue", size: int = 38) -> QPixmap:
    """Icono de color suave sobre un cuadrado redondeado del mismo tono, muy claro."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size * 2, size * 2), size * 0.5, size * 0.5)
    p.fillPath(path, soft(color))
    k = int(size * 1.2)
    glyph = icons.icon(icon_name, COLORS.get(color, COLORS["gray"])).pixmap(QSize(k, k), 1.0)
    p.drawPixmap(QRect((size * 2 - k) // 2, (size * 2 - k) // 2, k, k), glyph)
    p.end()
    pm.setDevicePixelRatio(2.0)
    return pm


# ---------------------------------------------------------------- textos
class ElideLabel(QLabel):
    """Etiqueta de una línea que se recorta con «…» si no cabe (nunca empuja ni se encima)."""

    def __init__(self, text: str = "", name: str = ""):
        super().__init__(text)
        if name:
            self.setObjectName(name)
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    def minimumSizeHint(self):  # noqa: N802
        return QSize(min(24, super().sizeHint().width()), super().sizeHint().height())

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        fm = self.fontMetrics()
        r = self.contentsRect()
        txt = fm.elidedText(self.text(), Qt.ElideRight, r.width())
        self.setToolTip(self.text() if txt != self.text() else "")
        self.style().drawItemText(p, r, int(self.alignment() | Qt.AlignVCenter), self.palette(), self.isEnabled(),
                                  txt, self.foregroundRole())
        p.end()


def label(text: str = "", name: str = "", wrap: bool = True) -> QLabel:
    lb = QLabel(text)
    lb.setTextFormat(Qt.PlainText)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    if wrap:
        sp = lb.sizePolicy()
        sp.setHorizontalPolicy(QSizePolicy.Preferred)
        sp.setHeightForWidth(True)
        lb.setSizePolicy(sp)
        lb.setMinimumWidth(40)
    return lb


# ---------------------------------------------------------------- botones y campos
def big_button(text: str, kind: str = "Primary", icon_name: str | None = None, on_click: Callable | None = None,
               tooltip: str = "", height: int = 52) -> QPushButton:
    b = QPushButton((" " if icon_name else "") + text)
    if kind:
        b.setObjectName(kind)
    if icon_name:
        pal = theme.current()
        color = "#FFFFFF" if kind == "Primary" else (pal.danger if kind == "Danger" else pal.primary)
        b.setIcon(icons.icon(icon_name, color))
        b.setIconSize(QSize(22, 22))
    b.setMinimumHeight(height)
    b.setCursor(Qt.PointingHandCursor)
    b.setAccessibleName(text)
    if tooltip:
        b.setToolTip(tooltip)
    if on_click:
        b.clicked.connect(lambda _=False: on_click())
    return b


def hero_button(text: str, icon_name: str | None = None, on_click: Callable | None = None, tooltip: str = "",
                solid: bool = True) -> QPushButton:
    """Botón de los encabezados: azul (principal) o gris claro (secundario)."""
    return big_button(text, "Primary" if solid else "", icon_name, on_click, tooltip, 50)


def icon_button(icon_name: str, tooltip: str, on_click: Callable, name: str = "RoundButton", size: int = 40,
                color: str | None = None) -> QPushButton:
    b = QPushButton()
    b.setObjectName(name)
    b.setFixedSize(size, size)
    b.setIcon(icons.icon(icon_name, color or theme.current().primary))
    b.setIconSize(QSize(int(size * 0.55), int(size * 0.55)))
    b.setToolTip(tooltip)
    b.setAccessibleName(tooltip)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda _=False: on_click())
    return b


class Combo(QComboBox):
    """Desplegable que no cambia de valor sin querer al desplazar la página con la rueda."""

    def __init__(self, editable: bool = False):
        super().__init__()
        self.setEditable(editable)
        self.setMinimumHeight(44)
        self.setMinimumWidth(80)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(6)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMaxVisibleItems(12)

    def wheelEvent(self, e):  # noqa: N802
        e.ignore()


def field(placeholder: str = "", text: str = "", on_enter: Callable | None = None) -> QLineEdit:
    f = QLineEdit(text)
    f.setPlaceholderText(placeholder)
    f.setMinimumHeight(44)
    f.setMinimumWidth(80)
    if on_enter:
        f.returnPressed.connect(on_enter)
    return f


def mark_invalid(w: QWidget, bad: bool) -> None:
    set_prop(w, "invalid", bad)


class Switch(QAbstractButton):
    """Interruptor de iOS."""

    def __init__(self, on: bool = False, on_change: Callable[[bool], None] | None = None, name: str = ""):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(54, 32)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(name)
        self._x = 1.0 if on else 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(160)
        self.anim.valueChanged.connect(self._move)
        self.toggled.connect(self._slide)
        if on_change:
            self.toggled.connect(on_change)

    def _slide(self, on: bool):
        self.anim.stop()
        self.anim.setStartValue(self._x)
        self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()

    def _move(self, v):
        self._x = float(v)
        self.update()

    def paintEvent(self, _e):  # noqa: N802
        pal = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        off, on = QColor(pal.selection), QColor("#4C9A6E")
        c = QColor(*(int(a + (b - a) * self._x) for a, b in
                     ((off.red(), on.red()), (off.green(), on.green()), (off.blue(), on.blue()))))
        p.setBrush(c)
        p.setPen(QColor(pal.primary) if self.hasFocus() else Qt.NoPen)
        p.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 15, 15)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        d = self.height() - 6
        p.drawEllipse(QRectF(3 + (self.width() - 6 - d) * self._x, 3, d, d))
        p.end()


class Segmented(QWidget):
    """Control segmentado de iOS. Si no cabe, reparte las opciones en varias líneas."""
    changed = Signal(int)

    def __init__(self, options: list[str]):
        super().__init__()
        self.options = list(options)
        self.index = 0
        self._hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        sp = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setPixelSize(16)
        f.setWeight(QFont.DemiBold)
        return f

    def _cols(self, w: int) -> int:
        need = max((QFontMetrics(self._font()).horizontalAdvance(o) for o in self.options), default=40) + 26
        return max(1, min(len(self.options), int((w - 6) // need)))

    def _rects(self, w: int) -> list[QRectF]:
        cols = self._cols(w)
        cw = (w - 6) / cols
        return [QRectF(3 + (i % cols) * cw, 3 + (i // cols) * 38, cw, 38) for i in range(len(self.options))]

    def heightForWidth(self, w):  # noqa: N802
        rows = -(-len(self.options) // self._cols(w))
        return rows * 38 + 6

    def sizeHint(self):  # noqa: N802
        return QSize(420, 44)

    def minimumSizeHint(self):  # noqa: N802
        return QSize(160, 44)

    def set_options(self, options: list[str]):
        self.options = list(options)
        self.updateGeometry()
        self.update()

    def set_index(self, i: int, emit: bool = False):
        if 0 <= i < len(self.options):
            moved = i != self.index
            self.index = i
            self.update()
            if emit and moved:
                self.changed.emit(i)

    def _at(self, pos) -> int:
        return next((i for i, r in enumerate(self._rects(self.width())) if r.contains(pos)), -1)

    def mousePressEvent(self, e):  # noqa: N802
        i = self._at(e.position())
        if i >= 0:
            self.set_index(i, True)

    def mouseMoveEvent(self, e):  # noqa: N802
        self._hover = self._at(e.position())
        self.update()

    def leaveEvent(self, _e):  # noqa: N802
        self._hover = -1
        self.update()

    def keyPressEvent(self, e):  # noqa: N802
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            self.set_index(self.index + (1 if e.key() == Qt.Key_Right else -1), True)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _e):  # noqa: N802
        pal = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E6E9EE" if pal.name == "light" else pal.surface2))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 13, 13)
        p.setFont(self._font())
        for i, r in enumerate(self._rects(self.width())):
            if i == self.index:
                p.setPen(QColor(pal.primary) if self.hasFocus() else Qt.NoPen)
                p.setBrush(QColor("#FFFFFF" if pal.name == "light" else "#636366"))
                p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 10, 10)
            p.setPen(QColor(pal.text if i == self.index or i == self._hover else pal.muted))
            p.drawText(r, Qt.AlignCenter, self.options[i])
        p.end()


class Tile(QAbstractButton):
    """Botón grande de acción: tarjeta con icono suave, título y una frase."""

    def __init__(self, icon_name: str, color: str, title: str, subtitle: str, on_click: Callable):
        super().__init__()
        self.subtitle = subtitle
        self.pm = squircle(icon_name, color, 42)
        self.setText(title)
        self.setAccessibleName(title)
        self.setAccessibleDescription(subtitle)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(130)
        self.setFixedHeight(124)
        self.clicked.connect(lambda _=False: on_click())

    def sizeHint(self):  # noqa: N802
        return QSize(220, 124)

    def enterEvent(self, e):  # noqa: N802
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):  # noqa: N802
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):  # noqa: N802
        pal = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        on = self.isDown() or self.underMouse() or self.hasFocus()
        p.setBrush(QColor(pal.selection if self.isDown() else pal.surface))
        pen = p.pen()
        pen.setColor(QColor(pal.primary if on else pal.border))
        pen.setWidthF(1.6 if on else 1)
        p.setPen(pen)
        p.drawRoundedRect(r, 18, 18)
        x, w = r.x() + 16, r.width() - 28
        p.drawPixmap(int(x), 14, self.pm)
        f = QFont(self.font())
        f.setPixelSize(17)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(pal.text))
        if QFontMetrics(f).horizontalAdvance(self.text()) > w:
            p.drawText(QRectF(x, 62, w, 52), Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignVCenter, self.text())
        else:
            p.drawText(QRectF(x, 64, w, 24), Qt.AlignLeft | Qt.AlignVCenter, self.text())
            f2 = QFont(self.font())
            f2.setPixelSize(15)
            p.setFont(f2)
            p.setPen(QColor(pal.muted))
            if QFontMetrics(f2).horizontalAdvance(self.subtitle) <= w:      # si no cabe entero, solo el título
                p.drawText(QRectF(x, 88, w, 22), Qt.AlignLeft | Qt.AlignVCenter, self.subtitle)
        p.end()


# ---------------------------------------------------------------- distribución adaptable
class AutoGrid(QWidget):
    """Cuadrícula que cambia de columnas según el ancho disponible."""

    def __init__(self, min_col: int = 160, spacing: int = 12, max_cols: int = 6):
        super().__init__()
        self.min_col, self.max_cols = min_col, max_cols
        self.items: list[QWidget] = []
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(spacing)
        self._cols = 0

    def add(self, w: QWidget):
        self.items.append(w)
        self._place(True)
        return w

    def minimumSizeHint(self):  # noqa: N802
        return QSize(min(self.min_col, 160), super().minimumSizeHint().height())

    def _place(self, force: bool = False):
        sp = self.grid.spacing()
        cols = max(1, min(self.max_cols, len(self.items) or 1, (self.width() + sp) // (self.min_col + sp)))
        if cols == self._cols and not force:
            return
        self._cols = cols
        for w in self.items:
            self.grid.removeWidget(w)
        for i, w in enumerate(self.items):
            self.grid.addWidget(w, i // cols, i % cols)
        for c in range(self.max_cols):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self._place()


class AdaptiveBox(QWidget):
    """Fila que pasa a columna cuando el ancho es menor que `breakpoint`."""

    def __init__(self, breakpoint: int = 560, spacing: int = 10):
        super().__init__()
        self.breakpoint = breakpoint
        self.box = QBoxLayout(QBoxLayout.TopToBottom, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(spacing)

    def add(self, w, stretch: int = 0):
        if isinstance(w, QWidget):
            self.box.addWidget(w, stretch)
        else:
            self.box.addLayout(w, stretch)
        return w

    def is_wide(self) -> bool:
        return self.box.direction() == QBoxLayout.LeftToRight

    def minimumSizeHint(self):  # noqa: N802
        # el mínimo es siempre el del modo columna: así la ventana puede achicarse y la fila se parte
        w = max((self.box.itemAt(i).minimumSize().width() for i in range(self.box.count())), default=0)
        return QSize(w, super().minimumSizeHint().height())

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        d = QBoxLayout.LeftToRight if self.width() >= self.breakpoint else QBoxLayout.TopToBottom
        if d != self.box.direction():
            self.box.setDirection(d)
            self.updateGeometry()


class Flow(QWidget):
    """Fichas (chips) que saltan de línea."""

    def __init__(self, spacing: int = 8):
        super().__init__()
        self.items: list[QWidget] = []
        self.sp = spacing
        p = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        p.setHeightForWidth(True)
        self.setSizePolicy(p)

    def add(self, w: QWidget):
        w.setParent(self)
        w.show()
        self.items.append(w)
        self._apply(self.width())
        self.updateGeometry()
        return w

    def _apply(self, width: int, move: bool = True) -> int:
        x = y = line = 0
        for w in self.items:
            s = w.sizeHint().expandedTo(w.minimumSize())
            sw = min(s.width(), max(width, 60))
            if x and x + sw > width:
                x, y, line = 0, y + line + self.sp, 0
            if move:
                w.setGeometry(x, y, sw, s.height())
            x += sw + self.sp
            line = max(line, s.height())
        return y + line

    def heightForWidth(self, w):  # noqa: N802
        return self._apply(w, False)

    def sizeHint(self):  # noqa: N802
        return QSize(300, self._apply(max(self.width(), 200), False))

    def minimumSizeHint(self):  # noqa: N802
        return QSize(80, 36)

    def resizeEvent(self, _e):  # noqa: N802
        self._apply(self.width())


# ---------------------------------------------------------------- listas agrupadas
class Row(QFrame):
    """Fila de lista: icono, título, detalle, valor y flecha. Toda la fila se puede pulsar."""
    clicked = Signal()

    def __init__(self, title: str, subtitle: str = "", icon: str = "", color: str = "blue", value: str = "",
                 tone: str = "", on_click: Callable | None = None, trailing: QWidget | None = None,
                 chevron: bool | None = None, wrap: bool = False, title_tone: str = ""):
        super().__init__()
        self.setObjectName("Row")
        self._down = False
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(16, 10, 14, 10)
        self.lay.setSpacing(12)
        self.icon_lbl = None
        self._icon = (icon, color)
        if icon:
            self.icon_lbl = QLabel()
            self.icon_lbl.setFixedSize(38, 38)
            self.icon_lbl.setPixmap(squircle(icon, color))
            self.lay.addWidget(self.icon_lbl, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.title = label(title, "RowTitle") if wrap else ElideLabel(title, "RowTitle")
        self.sub = label(subtitle, "RowSub") if wrap else ElideLabel(subtitle, "RowSub")
        self.sub.setVisible(bool(subtitle))
        if title_tone:
            self.title.setProperty("tone", title_tone)
        col.addStretch(1)
        col.addWidget(self.title)
        col.addWidget(self.sub)
        col.addStretch(1)
        self.lay.addLayout(col, 1)
        self.value = ElideLabel(value, "RowValue")
        self.value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.value.setProperty("tone", tone)
        self.value.setVisible(bool(value))
        self.lay.addWidget(self.value, 0, Qt.AlignVCenter)
        if trailing is not None:
            self.lay.addWidget(trailing, 0, Qt.AlignVCenter)
        self.trailing = trailing
        self.setMinimumHeight(60)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        if on_click:
            self.setProperty("tap", True)
            self.setCursor(Qt.PointingHandCursor)
            self.setFocusPolicy(Qt.TabFocus)
            self.setAccessibleName(title)
            self.clicked.connect(lambda: on_click())
        if chevron if chevron is not None else bool(on_click):
            ch = QLabel()
            ch.setPixmap(icons.pixmap("mdi6.chevron-right", "#8E8E93", 22))
            ch.setFixedWidth(22)
            self.lay.addWidget(ch, 0, Qt.AlignVCenter)

    def set(self, title: str | None = None, subtitle: str | None = None, value: str | None = None,
            tone: str | None = None, icon: str | None = None, color: str | None = None):
        if title is not None and title != self.title.text():
            self.title.setText(title)
        if subtitle is not None and subtitle != self.sub.text():
            self.sub.setText(subtitle)
            self.sub.setVisible(bool(subtitle))
        if value is not None and value != self.value.text():
            self.value.setText(value)
            self.value.setVisible(bool(value))
        if tone is not None:
            set_prop(self.value, "tone", tone)
        if self.icon_lbl and (icon or color):
            new = (icon or self._icon[0], color or self._icon[1])
            if new != self._icon:
                self._icon = new
                self.icon_lbl.setPixmap(squircle(*new))

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        # el valor nunca le quita más de la mitad al título
        self.value.setMaximumWidth(max(60, int(self.width() * (0.42 if self.icon_lbl else 0.55))))

    def mousePressEvent(self, e):  # noqa: N802
        self._down = e.button() == Qt.LeftButton

    def mouseReleaseEvent(self, e):  # noqa: N802
        if self._down and self.rect().contains(e.position().toPoint()) and self.property("tap"):
            self._down = False
            self.clicked.emit()

    def keyPressEvent(self, e):  # noqa: N802
        if self.property("tap") and e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


class FieldRow(QFrame):
    """Etiqueta + campo. En pantallas angostas el campo pasa debajo."""

    def __init__(self, text: str, w: QWidget, label_width: int = 130):
        super().__init__()
        self.setObjectName("Row")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 8, 12, 8)
        box = AdaptiveBox(380, 6)
        lb = label(text, "FieldLabel")
        lb.setFixedWidth(label_width)
        lb.setBuddy(w)
        if not w.accessibleName():
            w.setAccessibleName(text)
        box.add(lb)
        box.add(w, 1)
        lay.addWidget(box)


class Group(QWidget):
    """Grupo de filas con esquinas redondeadas, título arriba y nota abajo (lista agrupada de iOS)."""

    def __init__(self, title: str = "", footer: str = "", action: QWidget | None = None):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.head = None
        if title or action:
            h = QHBoxLayout()
            h.setContentsMargins(6, 0, 2, 0)
            self.head = label(title, "SectionTitle")
            h.addWidget(self.head, 1)
            if action:
                h.addWidget(action)
            v.addLayout(h)
        self.card = QFrame()
        self.card.setObjectName("Group")
        self.box = QVBoxLayout(self.card)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(0)
        v.addWidget(self.card)
        self.foot = label(footer, "SectionFooter")
        self.foot.setContentsMargins(6, 0, 6, 0)
        self.foot.setVisible(bool(footer))
        v.addWidget(self.foot)
        self.rows: list[QWidget] = []

    def set_title(self, t: str):
        if self.head:
            self.head.setText(t)

    def set_footer(self, t: str):
        self.foot.setText(t)
        self.foot.setVisible(bool(t))

    def add(self, w: QWidget) -> QWidget:
        if self.rows:
            wrap = QWidget()
            wl = QHBoxLayout(wrap)
            wl.setContentsMargins(66 if getattr(w, "icon_lbl", None) else 16, 0, 0, 0)
            line = QFrame()
            line.setObjectName("Line")
            line.setFixedHeight(1)
            wl.addWidget(line)
            self.box.addWidget(wrap)
        self.box.addWidget(w)
        self.rows.append(w)
        n = len(self.rows)
        for i in range(max(0, n - 2), n):
            set_prop(self.rows[i], "pos", "only" if n == 1 else "first" if i == 0 else "last" if i == n - 1 else "mid")
        return w

    def clear(self):
        while self.box.count():
            w = self.box.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.rows = []


class Hero(QFrame):
    """Encabezado de cada pantalla: icono, título, una frase y los controles principales."""

    def __init__(self, icon_name: str, color: str, title: str, hint: str = ""):
        super().__init__()
        self.setObjectName("Card")
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 18)
        v.setSpacing(14)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.t = label(title, "LargeTitle")
        self.d = label(hint, "PageHint")
        self.d.setVisible(bool(hint))
        col.addWidget(self.t)
        col.addWidget(self.d)
        h = QHBoxLayout()
        h.setSpacing(14)
        ic = QLabel()
        ic.setFixedSize(52, 52)
        ic.setPixmap(squircle(icon_name, color, 52))
        h.addWidget(ic, 0, Qt.AlignTop)
        h.addLayout(col, 1)
        v.addLayout(h)
        self.lay = v
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

    def add(self, w):
        self.lay.addWidget(w) if isinstance(w, QWidget) else self.lay.addLayout(w)
        return w

    def set(self, title: str, hint: str = ""):
        self.t.setText(title)
        self.d.setText(hint)
        self.d.setVisible(bool(hint))


class Notice(QFrame):
    """Aviso de color con texto claro: ok | bad | warn | info."""
    ICONS = {"ok": ("mdi6.check-bold", "green"), "bad": ("mdi6.close-thick", "red"), "warn": ("mdi6.alert", "orange"),
             "info": ("mdi6.information-variant", "blue")}

    def __init__(self, title: str = "", text: str = "", tone: str = "info"):
        super().__init__()
        self.setObjectName("Notice")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)
        h = QHBoxLayout()
        h.setSpacing(14)
        self.ic = QLabel()
        self.ic.setFixedSize(44, 44)
        h.addWidget(self.ic, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        self.t = label(title, "BigStatus")
        self.d = label(text)
        col.addWidget(self.t)
        col.addWidget(self.d)
        h.addLayout(col, 1)
        lay.addLayout(h)
        self.lay = lay
        self.set(title, text, tone)

    def set(self, title: str, text: str = "", tone: str = "info"):
        self.t.setText(title)
        self.d.setText(text)
        self.d.setVisible(bool(text))
        ic, color = self.ICONS[tone]
        self.ic.setPixmap(squircle(ic, color, 44))
        set_prop(self, "tone", tone)


class IpMap(QWidget):
    """Mapa de IPs: una casilla por dirección, con color según lo que hay en ella."""
    picked = Signal(str)
    CW, CH, GAP = 50, 40, 6

    def __init__(self):
        super().__init__()
        self.cells: list[tuple[str, str, str]] = []      # (ip, color, descripción)
        self._hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        p = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        p.setHeightForWidth(True)
        self.setSizePolicy(p)

    def set_cells(self, cells: list[tuple[str, str, str]]):
        self.cells = cells
        self.updateGeometry()
        self.update()

    def _cols(self, w: int) -> int:
        return max(1, (w + self.GAP) // (self.CW + self.GAP))

    def heightForWidth(self, w):  # noqa: N802
        return max(1, -(-len(self.cells) // self._cols(w))) * (self.CH + self.GAP)

    def sizeHint(self):  # noqa: N802
        return QSize(400, self.heightForWidth(max(self.width(), 300)))

    def minimumSizeHint(self):  # noqa: N802
        return QSize(160, 40)

    def _rect(self, i: int) -> QRectF:
        cols = self._cols(self.width())
        cw = (self.width() - self.GAP * (cols - 1)) / cols
        return QRectF((i % cols) * (cw + self.GAP), (i // cols) * (self.CH + self.GAP), cw, self.CH)

    def _at(self, pos) -> int:
        cols = self._cols(self.width())
        cw = (self.width() - self.GAP * (cols - 1)) / cols
        c, r = int(pos.x() // (cw + self.GAP)), int(pos.y() // (self.CH + self.GAP))
        i = r * cols + c
        return i if 0 <= c < cols and 0 <= i < len(self.cells) and self._rect(i).contains(pos) else -1

    def mouseMoveEvent(self, e):  # noqa: N802
        i = self._at(e.position())
        if i != self._hover:
            self._hover = i
            self.setToolTip(f"{self.cells[i][0]}\n{self.cells[i][2]}" if i >= 0 else "")
            self.update()

    def leaveEvent(self, _e):  # noqa: N802
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):  # noqa: N802
        i = self._at(e.position())
        if i >= 0:
            self.picked.emit(self.cells[i][0])

    def paintEvent(self, e):  # noqa: N802
        pal = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(self.font())
        f.setPixelSize(15)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        clip = QRectF(e.rect())
        for i, (ip, color, _d) in enumerate(self.cells):
            r = self._rect(i)
            if not r.intersects(clip):
                continue
            p.setPen(Qt.NoPen)
            if color == "free":
                p.setBrush(QColor(pal.surface))
                p.setPen(QColor(pal.primary if i == self._hover else pal.border))
                r = r.adjusted(0.5, 0.5, -0.5, -0.5)
                fg = pal.success
            elif color == "none":
                p.setBrush(QColor(pal.selection if i == self._hover else pal.surface2))
                fg = pal.muted
            else:
                p.setBrush(soft(color, 130 if i == self._hover else 85))
                fg = pal.text
            p.drawRoundedRect(r, 11, 11)
            p.setPen(QColor(fg))
            p.drawText(r, Qt.AlignCenter, "." + ip.rsplit(".", 1)[1])
        p.end()


# ---------------------------------------------------------------- hojas (sheets)
_open: list["Sheet"] = []


def close_all_sheets() -> None:
    for s in list(reversed(_open)):
        s.done(0)


class Sheet(QWidget):
    """Hoja de iOS dentro de la propia ventana: sube desde abajo en pantallas angostas y va centrada en las
    anchas. Sigue a la ventana si se mueve o cambia de tamaño. `exec()` espera a que se cierre."""

    def __init__(self, parent: QWidget | None, title: str = "", width: int = 500, closable: bool = True):
        from PySide6.QtWidgets import QApplication
        win = parent.window() if parent else QApplication.activeWindow()
        if win is None:
            win = next((x for x in QApplication.topLevelWidgets() if x.isVisible()), None)
        super().__init__(win)
        self.win, self.max_w, self.closable = win, width, closable
        self.result = 0
        self.loop: QEventLoop | None = None
        self._dim = 0.0
        self._slide = 40
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.card = QFrame(self)
        self.card.setObjectName("Sheet")
        v = QVBoxLayout(self.card)
        v.setContentsMargins(20, 16, 20, 20)
        v.setSpacing(12)
        self.head = QHBoxLayout()
        self.title_lbl = label(title, "SheetTitle")
        self.head.addWidget(self.title_lbl, 1, Qt.AlignVCenter)
        if closable:
            self.head.addWidget(icon_button("mdi6.close", "Cerrar", self.reject, "CloseButton", 32, "#8E8E93"), 0,
                                Qt.AlignTop)
        v.addLayout(self.head)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("SheetScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        self.body_w = QWidget()
        self.body_w.setObjectName("SheetBody")
        self.body = QVBoxLayout(self.body_w)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(14)
        self.scroll.setWidget(self.body_w)
        v.addWidget(self.scroll, 1)
        self.foot = QVBoxLayout()
        self.foot.setSpacing(10)
        v.addLayout(self.foot)
        self.body_w.installEventFilter(self)
        if win:
            win.installEventFilter(self)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.place)
        self.hide()

    # ---- contenido
    def add(self, w):
        if isinstance(w, QWidget):
            self.body.addWidget(w)
        else:
            self.body.addLayout(w)
        return w

    def add_button(self, b: QPushButton) -> QPushButton:
        self.foot.addWidget(b)
        return b

    # ---- posición
    def place(self):
        if not self.win:
            return
        W, H = self.win.width(), self.win.height()
        self.setGeometry(0, 0, W, H)
        w = min(self.max_w, W - 20)
        inner = w - 40
        self.body_w.ensurePolished()
        lay = self.body
        lay.activate()
        h = lay.totalHeightForWidth(inner) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        h = max(h, lay.totalMinimumSize().height())
        cl = self.card.layout()
        extra = 36
        t = max(self.title_lbl.heightForWidth(inner - 44) if self.title_lbl.text() else 0, 32 if self.closable else 0)
        extra += t + (12 if t else 0)
        fh = self.foot.totalHeightForWidth(inner) if self.foot.hasHeightForWidth() else self.foot.totalSizeHint().height()
        extra += (fh + 12) if self.foot.count() else 0
        total = min(h + extra + (cl.spacing() if h else 0), H - 24)
        x = (W - w) // 2
        y = (H - total) // 2 if W >= 680 else H - total - 10
        self.card.setGeometry(x, int(y + self._slide), w, int(total))

    def eventFilter(self, o, e):  # noqa: N802
        t = e.type()
        if o is self.win and t == QEvent.Resize:
            self.place()
        elif o is self.body_w and t == QEvent.LayoutRequest:
            self._timer.start(0)
        return False

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, int(120 * self._dim)))
        p.end()

    # ---- abrir / cerrar
    def _step(self, v):
        self._dim = float(v)
        self._slide = int(40 * (1 - float(v)))
        self.place()
        self.update()

    def open(self):
        _open.append(self)
        self.show()
        self.raise_()
        self._step(0.0)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(190)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.start()
        first = next((w for w in self._focusables() if isinstance(w, (QLineEdit, QComboBox))), None)
        (first or self).setFocus()

    def exec(self) -> int:
        self.open()
        self.loop = QEventLoop()
        self.loop.exec()
        if shiboken6.isValid(self) and self in _open:      # la app se está cerrando
            self.done(0)
        return self.result

    def busy(self) -> bool:
        """Las hojas con una tarea en marcha no se cierran a medias."""
        return False

    def accept(self):
        self.done(1)

    def reject(self):
        if self.closable and not self.busy():
            self.done(0)

    def done(self, r: int):
        if self not in _open:
            return
        self.result = r
        _open.remove(self)
        if self.win:
            self.win.removeEventFilter(self)
        self.hide()
        if self.loop:
            self.loop.quit()
        self.deleteLater()
        if _open:
            _open[-1].setFocus()

    # ---- teclado y ratón
    def _focusables(self) -> list[QWidget]:
        return [w for w in self.card.findChildren(QWidget)
                if w.isVisibleTo(self.card) and w.isEnabled() and w.focusPolicy() & Qt.TabFocus
                and not isinstance(w, QScrollArea)]

    def focusNextPrevChild(self, nxt: bool) -> bool:  # noqa: N802
        """El tabulador no sale de la hoja."""
        ws = self._focusables()
        if not ws:
            return True
        cur = self.window().focusWidget()
        i = ws.index(cur) if cur in ws else (-1 if nxt else 0)
        w = ws[(i + (1 if nxt else -1)) % len(ws)]
        w.setFocus(Qt.TabFocusReason)
        self.scroll.ensureWidgetVisible(w) if self.body_w.isAncestorOf(w) else None
        return True

    def keyPressEvent(self, e):  # noqa: N802
        if e.key() == Qt.Key_Escape:
            self.reject()
        e.accept()

    def mousePressEvent(self, e):  # noqa: N802
        if not self.card.geometry().contains(e.position().toPoint()):
            self.reject()
        e.accept()

    def wheelEvent(self, e):  # noqa: N802
        e.accept()


def choose(parent: QWidget, title: str, options: list[tuple], text: str = "") -> Any:
    """Hoja de opciones. options = [(texto, valor, icono, color[, detalle])]. Devuelve el valor o None."""
    s = Sheet(parent, title, 460)
    picked: list = []

    def pick(v):
        picked.append(v)
        s.accept()
    if text:
        s.add(label(text, "PageHint"))
    g = Group()
    for o in options:
        txt, val, ic, color = o[:4]
        g.add(Row(txt, o[4] if len(o) > 4 else "", ic, color, on_click=lambda v=val: pick(v),
                  title_tone="bad" if color == "red" else ""))
    s.add(g)
    s.exec()
    return picked[0] if picked else None


def ask_text(parent: QWidget, title: str, lbl: str, text: str = "", ok: str = "Guardar") -> str | None:
    s = Sheet(parent, title, 440)
    f = field(lbl, text, s.accept)
    s.add(f)
    s.add_button(big_button(ok, on_click=s.accept))
    f.selectAll()
    r = s.exec()
    val = f.text().strip()
    return val if r and val else None


def slide_in(w: QWidget, back: bool = False) -> None:
    """Transición de navegación de iOS (empuja la pantalla nueva)."""
    a = QPropertyAnimation(w, b"pos", w)
    a.setDuration(190)
    a.setStartValue(QPoint(-50 if back else 50, 0))
    a.setEndValue(QPoint(0, 0))
    a.setEasingCurve(QEasingCurve.OutCubic)
    a.start(QPropertyAnimation.DeleteWhenStopped)
