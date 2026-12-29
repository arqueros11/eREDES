"""Componentes visuales reutilizables de eREDES."""
from __future__ import annotations

from collections import deque
from typing import Callable

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame,
                               QGraphicsOpacityEffect, QHBoxLayout, QHeaderView, QLabel,
                               QPlainTextEdit, QPushButton, QSizePolicy,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from app.core.tasks import Task, run_task

from . import icons, theme


def hex_alpha(color: str, alpha: int) -> str:
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def button(text: str, kind: str = "", icon_name: str | None = None, on_click: Callable | None = None,
           tooltip: str = "") -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if icon_name:
        color = "#FFFFFF" if kind == "Primary" else (theme.current().danger if kind == "Danger" else theme.current().primary)
        b.setIcon(icons.icon(icon_name, color))
        b.setIconSize(QSize(18, 18))
    if on_click:
        b.clicked.connect(on_click)
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.PointingHandCursor)
    if text:
        b.setMinimumWidth(b.sizeHint().width())   # el texto nunca se recorta
    return b


class Card(QFrame):
    def __init__(self, title: str = "", subtitle: str = "", icon_name: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(18, 16, 18, 16)
        self.root.setSpacing(10)
        self.header = None
        if title:
            self.header = QHBoxLayout()
            self.header.setSpacing(10)
            if icon_name:
                ic = QLabel()
                ic.setPixmap(icons.pixmap(icon_name, theme.current().primary, 22))
                self.header.addWidget(ic)
            tl = QVBoxLayout()
            tl.setSpacing(0)
            t = QLabel(title)
            t.setObjectName("CardTitle")
            tl.addWidget(t)
            if subtitle:
                self.setToolTip(subtitle)  # el detalle queda como ayuda emergente, no como texto
            self.header.addLayout(tl, 1)
            self.root.addLayout(self.header)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        self.root.addLayout(self.body, 1)

    def add_header_widget(self, w: QWidget) -> None:
        if self.header is not None:
            self.header.addWidget(w)

    def add(self, w, stretch: int = 0):
        if isinstance(w, QWidget):
            self.body.addWidget(w, stretch)
        else:
            self.body.addLayout(w, stretch)
        return w


class StatTile(QFrame):
    """Dato grande con icono de color: valor, nombre y detalle."""

    def __init__(self, name: str, icon_name: str, color: str):
        super().__init__()
        from .ios import ElideLabel, squircle
        self.setObjectName("Card")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 14, 14)
        v.setSpacing(4)
        h = QHBoxLayout()
        h.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(squircle(icon_name, color, 30))
        h.addWidget(ic)
        h.addWidget(ElideLabel(name, "StatLabel"), 1)
        v.addLayout(h)
        self.v = ElideLabel("—", "StatValue")
        v.addWidget(self.v)
        self.h = ElideLabel("", "StatHint")
        self.h.hide()
        v.addWidget(self.h)

    def set(self, value: str, tone: str = "", hint: str | None = None):
        from .ios import set_prop
        self.v.setText(value)
        set_prop(self.v, "tone", tone)
        if hint is not None:
            self.h.setText(hint)
            self.h.setVisible(bool(hint))


class Badge(QLabel):
    def __init__(self, text: str = "", color: str | None = None):
        super().__init__(text)
        self.setObjectName("Badge")
        self.setAlignment(Qt.AlignCenter)
        self.set(text, color or theme.current().muted)

    def set(self, text: str, color: str):
        self.setText(text)
        self.setStyleSheet(f"background:{hex_alpha(color, 40)}; color:{color}; border-radius:10px;"
                           f" padding:2px 9px; font-size:11px; font-weight:700;")


class Banner(QFrame):
    KINDS = {"info": ("mdi6.information-outline", "info"), "warning": ("mdi6.alert-circle", "warning"),
             "error": ("mdi6.close-circle", "danger"), "ok": ("mdi6.check-circle", "success")}

    def __init__(self, text: str = "", kind: str = "info"):
        super().__init__()
        self.setObjectName("Banner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(10)
        self.ic = QLabel()
        self.txt = QLabel(text)
        self.txt.setWordWrap(True)
        self.txt.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.ic, 0, Qt.AlignTop)
        lay.addWidget(self.txt, 1)
        self.set(text, kind)

    def set(self, text: str, kind: str = "info"):
        ic, attr = self.KINDS.get(kind, self.KINDS["info"])
        color = getattr(theme.current(), attr)
        self.setStyleSheet(f"#Banner {{ background:{hex_alpha(color, 26)}; border:1px solid {hex_alpha(color, 90)};"
                           f" border-radius:10px; }} QLabel {{ background: transparent; }}")
        self.ic.setPixmap(icons.pixmap(ic, color, 18))
        self.txt.setText(text)
        self.setVisible(bool(text))


def _sort_key(val):
    """Clave de orden: números e IPs por valor numérico, el resto por texto."""
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return (0, float(val), "")
    if isinstance(val, str):
        parts = val.split(".")
        if len(parts) == 4 and all(p.isdigit() and int(p) < 256 for p in parts):
            return (0, float(int.from_bytes(bytes(int(p) for p in parts), "big")), "")
        try:
            return (0, float(val.replace(",", ".").split()[0]), "")
        except (ValueError, IndexError):
            pass
        return (1, 0.0, val.lower())
    return (2, 0.0, "")


def make_table(headers: list[str], stretch_col: int | None = None, selectable_rows: bool = True) -> QTableWidget:
    """Tabla de solo lectura. La ordenación al pulsar la cabecera se hace en Python
    (la ordenación nativa con comparadores en Python provoca cierres de Qt)."""
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    if selectable_rows:
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setWordWrap(False)
    t.setSortingEnabled(False)
    h = t.horizontalHeader()
    h.setHighlightSections(False)
    h.setSectionResizeMode(QHeaderView.Interactive)
    h.setStretchLastSection(stretch_col is None)
    if stretch_col is not None:
        h.setSectionResizeMode(stretch_col, QHeaderView.Stretch)
    h.setSectionsClickable(True)
    h.setSortIndicatorShown(False)
    h.sectionClicked.connect(lambda col, tt=t: _header_clicked(tt, col))
    t.verticalHeader().setDefaultSectionSize(40)
    t._rows = []          # [(fila, dato)]
    t._colors = None
    t._sort = None        # (columna, descendente)
    return t


def _header_clicked(t: QTableWidget, col: int) -> None:
    desc = bool(t._sort and t._sort[0] == col and not t._sort[1])
    sort_table(t, col, desc)


def sort_table(t: QTableWidget, col: int, descending: bool = False) -> None:
    t._sort = (col, descending)
    h = t.horizontalHeader()
    h.setSortIndicatorShown(True)
    h.setSortIndicator(col, Qt.DescendingOrder if descending else Qt.AscendingOrder)
    _render(t)


def fill_table(t: QTableWidget, rows: list[list], colors: dict[int, Callable[[str], str | None]] | None = None,
               data: list | None = None, autosize: bool | None = None) -> None:
    data = data if data is not None else [None] * len(rows)
    t._rows = list(zip(rows, data))
    t._colors = colors
    _render(t, autosize)


def _render(t: QTableWidget, autosize: bool | None = None) -> None:
    rows = list(getattr(t, "_rows", []))
    srt = getattr(t, "_sort", None)
    if srt and rows:
        col, desc = srt
        rows.sort(key=lambda rd: _sort_key(rd[0][col] if col < len(rd[0]) else None), reverse=desc)
    colors = getattr(t, "_colors", None)
    t.setUpdatesEnabled(False)
    t.setRowCount(0)
    t.setRowCount(len(rows))
    for r, (row, datum) in enumerate(rows):
        for c, val in enumerate(row):
            it = QTableWidgetItem("" if val is None else str(val))
            if colors and c in colors:
                col = colors[c](str(val))
                if col:
                    it.setForeground(QColor(col))
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
            if c == 0 and datum is not None:
                it.setData(Qt.UserRole, datum)
            t.setItem(r, c, it)
    # ajustar columnas solo la primera vez que hay datos (o si se pide): evita tirones al refrescar
    if autosize or (autosize is None and rows and not t.property("_sized")):
        h = t.horizontalHeader()
        for c in range(t.columnCount()):
            if h.sectionResizeMode(c) == QHeaderView.Stretch:
                continue   # la columna elástica ocupa el resto: no se toca (si no, deja de estirarse)
            t.resizeColumnToContents(c)
            if t.columnWidth(c) > 380:
                t.setColumnWidth(c, 380)
        t.setProperty("_sized", True)
    t.setUpdatesEnabled(True)


def selected_data(t: QTableWidget):
    rows = t.selectionModel().selectedRows() if t.selectionModel() else []
    if not rows:
        return None
    it = t.item(rows[0].row(), 0)
    return it.data(Qt.UserRole) if it else None


def filter_table(t: QTableWidget, text: str) -> None:
    text = text.lower().strip()
    for r in range(t.rowCount()):
        show = not text or any(text in (t.item(r, c).text().lower() if t.item(r, c) else "")
                               for c in range(t.columnCount()))
        t.setRowHidden(r, not show)


class Spinner(QWidget):
    """Indicador de actividad giratorio (estilo macOS). Solo consume CPU mientras está visible."""

    def __init__(self, size: int = 22):
        super().__init__()
        self.setFixedSize(size, size)
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)

    def _tick(self):
        self.angle = (self.angle + 9) % 360
        self.update()

    def showEvent(self, e):  # noqa: N802
        self.timer.start()
        super().showEvent(e)

    def hideEvent(self, e):  # noqa: N802
        self.timer.stop()
        super().hideEvent(e)

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        m = 3
        r = QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m)
        p.setPen(QPen(QColor(pal.border), 3))
        p.drawEllipse(r)
        p.setPen(QPen(QColor(pal.primary), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, -self.angle * 16, 100 * 16)
        p.end()


class ProgressLine(QWidget):
    """Barra de progreso animada: avanza suavemente y, si no se conoce el avance,
    muestra un segmento en movimiento (nunca se queda quieta)."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(6)
        self.target = 0.0
        self.shown = 0.0
        self.phase = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)

    def setValue(self, v: int):  # noqa: N802
        self.target = max(0.0, min(100.0, float(v)))

    def reset(self):
        self.target = self.shown = 0.0

    def _tick(self):
        self.shown += (self.target - self.shown) * 0.18
        self.phase = (self.phase + 0.012) % 1.0
        self.update()

    def showEvent(self, e):  # noqa: N802
        self.timer.start()
        super().showEvent(e)

    def hideEvent(self, e):  # noqa: N802
        self.timer.stop()
        super().hideEvent(e)

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        w, h = self.width(), self.height()
        track = QPainterPath()
        track.addRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        p.fillPath(track, QColor(pal.surface2))
        p.setClipPath(track)
        if self.shown > 0.5:
            fill = QPainterPath()
            fill.addRoundedRect(QRectF(0, 0, w * self.shown / 100, h), h / 2, h / 2)
            p.fillPath(fill, QColor(pal.primary))
        # brillo/segmento en movimiento: indica actividad aunque el porcentaje no cambie
        seg = w * 0.25
        x = -seg + (w + seg) * self.phase
        g = QColor(pal.primary if self.shown <= 0.5 else "#FFFFFF")
        g.setAlpha(255 if self.shown <= 0.5 else 90)
        seg_path = QPainterPath()
        seg_path.addRoundedRect(QRectF(x, 0, seg, h), h / 2, h / 2)
        p.fillPath(seg_path, g)
        p.end()


class TaskPanel(QFrame):
    """Progreso de una tarea en segundo plano: mensaje, barra y botón Cancelar."""
    finished = Signal()

    def __init__(self):
        super().__init__()
        from .ios import ElideLabel
        self.setObjectName("Card")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 12, 14)
        v.setSpacing(10)
        lay = QHBoxLayout()
        lay.setSpacing(12)
        self.spinner = Spinner(24)
        lay.addWidget(self.spinner)
        self.msg = ElideLabel("")
        lay.addWidget(self.msg, 1)
        self.cancel_btn = button("Cancelar", "Danger", None, self._cancel)
        lay.addWidget(self.cancel_btn)
        v.addLayout(lay)
        self.bar = ProgressLine()
        v.addWidget(self.bar)
        self.task: Task | None = None
        self.hide()

    @property
    def busy(self) -> bool:
        return self.task is not None

    def run(self, fn, *args, on_result=None, on_error=None, on_partial=None, cancellable=True, **kwargs) -> Task | None:
        if self.task is not None:
            return None
        self.calm()
        self.bar.reset()
        self.msg.setText("Procesando…")
        self.cancel_btn.setVisible(cancellable)
        self.cancel_btn.setEnabled(True)
        self.show()

        def done():
            self.task = None
            self.hide()
            self.finished.emit()

        def cancelled():
            from .bus import notify
            notify("warning", "Operación cancelada", "")

        self.task = run_task(fn, *args, on_result=on_result, on_error=on_error or _default_error,
                             on_progress=self._progress, on_partial=on_partial, on_finished=done,
                             on_cancelled=cancelled, **kwargs)
        self.task.user_task = True      # una actualización automática no debe interrumpirla
        return self.task

    @staticmethod
    def calm() -> None:
        """Suelta el foco del botón pulsado: si se apaga con el foco, Qt lo pasa a la fila siguiente y la marca."""
        from PySide6.QtWidgets import QApplication
        w = QApplication.focusWidget()
        if isinstance(w, QPushButton):
            w.clearFocus()

    def _progress(self, pct: int, msg: str):
        self.bar.setValue(pct)
        if msg:
            self.msg.setText(msg)

    def _cancel(self):
        if self.task:
            self.task.cancel()
            self.cancel_btn.setEnabled(False)
            self.msg.setText("Cancelando…")


def _default_error(msg: str):
    from .bus import notify
    notify("error", "Error en la operación", msg)


def _details_box(details: str) -> QPlainTextEdit:
    box = QPlainTextEdit(details)
    box.setReadOnly(True)
    box.setObjectName("Mono")
    lines = min(9, details.count("\n") + 2 + len(details) // 60)
    box.setFixedHeight(28 + lines * 19)
    return box


def confirm(parent, title: str, text: str, details: str = "", danger: bool = False,
            ok_text: str = "Confirmar", require_check: str | None = None, cancel_text: str = "Cancelar") -> bool:
    """Pregunta en una hoja de iOS. Devuelve True solo si se pulsa el botón principal."""
    from .ios import Sheet, big_button
    s = Sheet(parent, title, 440)
    t = QLabel(text)
    t.setWordWrap(True)
    s.add(t)
    if details:
        s.add(_details_box(details))
    ok = big_button(ok_text, "Danger" if danger else "Primary", None, s.accept)
    if require_check:
        chk = QCheckBox(require_check)
        s.add(chk)
        ok.setEnabled(False)
        chk.toggled.connect(ok.setEnabled)
    s.add_button(ok)
    s.add_button(big_button(cancel_text, "", None, s.reject))
    return s.exec() == 1


def info_dialog(parent, title: str, text: str, details: str = "", kind: str = "info") -> None:
    from .ios import Notice, Sheet, big_button
    s = Sheet(parent, "", 480)
    s.add(Notice(title, text, {"ok": "ok", "error": "bad", "warning": "warn"}.get(kind, "info")))
    if details:
        s.add(_details_box(details))
    s.add_button(big_button("Entendido", "Primary", None, s.accept))
    s.exec()


def sheet_table(parent, title: str, rows: list[tuple], footer: str = "", text: str = "") -> None:
    """Hoja con una lista de datos: rows = [(título, detalle, valor, tono)]."""
    from .ios import Group, Row, Sheet, big_button, label
    s = Sheet(parent, title, 560)
    if text:
        s.add(label(text, "PageHint"))
    g = Group(footer=footer)
    for t, sub, val, tone in rows:
        g.add(Row(t, sub, value=val, tone=tone, wrap=True))
    s.add(g)
    s.add_button(big_button("Listo", "Primary", None, s.accept))
    s.exec()


class Sparkline(QWidget):
    def __init__(self, maxlen: int = 60, max_value: float | None = 100.0, color: str | None = None,
                 suffix: str = "%"):
        super().__init__()
        self.values: deque = deque(maxlen=maxlen)
        self.max_value = max_value
        self.color = color
        self.suffix = suffix
        self.setMinimumHeight(70)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def push(self, v: float):
        self.values.append(max(0.0, float(v)))
        self.update()

    def clear(self):
        self.values.clear()
        self.update()

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(pal.border), 1, Qt.DashLine))
        for i in range(1, 4):
            y = h * i / 4
            p.drawLine(0, int(y), w, int(y))
        if len(self.values) < 2:
            p.end()
            return
        mx = self.max_value or max(max(self.values) * 1.15, 1)
        n = self.values.maxlen or len(self.values)
        step = w / max(1, n - 1)
        offset = n - len(self.values)
        path = QPainterPath()
        pts = []
        for i, v in enumerate(self.values):
            x = (offset + i) * step
            y = h - 4 - (min(v, mx) / mx) * (h - 10)
            pts.append((x, y))
        path.moveTo(*pts[0])
        for x, y in pts[1:]:
            path.lineTo(x, y)
        color = QColor(self.color or pal.primary)
        fill = QPainterPath(path)
        fill.lineTo(pts[-1][0], h)
        fill.lineTo(pts[0][0], h)
        fill.closeSubpath()
        fc = QColor(color)
        fc.setAlpha(45)
        p.fillPath(fill, fc)
        p.setPen(QPen(color, 2))
        p.drawPath(path)
        p.setPen(QColor(pal.muted))
        f = p.font()
        f.setPixelSize(14)
        p.setFont(f)
        p.drawText(QRectF(0, 0, w - 4, 14), Qt.AlignRight, f"máx {mx:.0f}{self.suffix}")
        p.end()


class Gauge(QWidget):
    """Indicador circular para el speed test."""

    def __init__(self, label: str, unit: str = "Mbps", max_value: float = 100):
        super().__init__()
        self.label = label
        self.unit = unit
        self.max_value = max_value
        self.value: float | None = None
        self.color: str | None = None
        self.setMinimumSize(96, 130)

    def set(self, v: float | None, color: str | None = None):
        self.value = v
        if v is not None and v > self.max_value:
            self.max_value = max(100, ((int(v) // 100) + 1) * 100)
        self.color = color
        self.update()

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = theme.current()
        side = min(self.width(), self.height()) - 16
        r = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        pen = QPen(QColor(pal.surface2), 12, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 225 * 16, -270 * 16)
        if self.value is not None:
            frac = min(1.0, self.value / self.max_value) if self.max_value else 0
            pen.setColor(QColor(self.color or pal.primary))
            p.setPen(pen)
            p.drawArc(r, 225 * 16, int(-270 * 16 * frac))
        f = QFont(self.font())
        # valor (centro)
        p.setPen(QColor(pal.text))
        f.setPixelSize(int(side * 0.22))
        f.setBold(True)
        p.setFont(f)
        txt = "—" if self.value is None else (f"{self.value:.0f}" if self.value >= 100 else f"{self.value:.1f}")
        top = r.top()
        p.drawText(QRectF(r.left(), top + side * 0.30, side, side * 0.26), Qt.AlignCenter, txt)
        # unidad (debajo del valor)
        f.setPixelSize(max(15, int(side * 0.085)))
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(pal.muted))
        p.drawText(QRectF(r.left(), top + side * 0.56, side, 24), Qt.AlignCenter, self.unit)
        # etiqueta (en la abertura inferior del arco)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(r.left(), top + side * 0.80, side, 26), Qt.AlignCenter, self.label)
        p.end()


class Toast(QFrame):
    """Aviso breve arriba al centro, como las notificaciones del iPhone."""
    TONES = {"ok": ("mdi6.check-bold", "green"), "error": ("mdi6.close-thick", "red"),
             "warning": ("mdi6.alert", "orange"), "info": ("mdi6.information-variant", "blue")}

    def __init__(self, parent, kind: str, title: str, message: str, timeout_ms: int = 5000):
        super().__init__(parent)
        from .ios import icon_button, label, squircle
        self.setObjectName("Toast")
        self.setAccessibleName(f"{title}. {message}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 10, 12)
        lay.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(squircle(*self.TONES.get(kind, self.TONES["info"]), 36))
        lay.addWidget(ic, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.t = label(title, "RowTitle")
        self.m = label(message, "RowSub")
        self.m.setVisible(bool(message))
        col.addWidget(self.t)
        col.addWidget(self.m)
        lay.addLayout(col, 1)
        lay.addWidget(icon_button("mdi6.close", "Cerrar aviso", self.dismiss, "Ghost", 32, "#8E8E93"), 0, Qt.AlignTop)
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.anim = QPropertyAnimation(self.effect, b"opacity", self)
        self.anim.setDuration(220)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.start()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        self._timer.start(timeout_ms if kind != "error" else timeout_ms * 2)

    def fit(self, win_w: int) -> None:
        w = min(440, win_w - 24)
        self.setFixedWidth(w)
        lay = self.layout()
        lay.activate()
        self.setFixedHeight(max(60, lay.totalHeightForWidth(w)))

    def dismiss(self):
        if not self.isVisible():
            return
        self.anim.stop()
        self.anim.setStartValue(self.effect.opacity())
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self._gone)
        self.anim.start()

    def _gone(self):
        self.hide()
        self.deleteLater()
        if self.parent() and hasattr(self.parent(), "relayout_toasts"):
            QTimer.singleShot(0, self.parent().relayout_toasts)


def run_update(parent, info) -> bool:
    """Descarga e instala una actualización en una hoja con progreso. True = hay que cerrar la app."""
    from app.core import updater
    from app.core.paths import version_label

    from .ios import Sheet, label
    ok: list[bool] = []

    class _S(Sheet):
        def busy(self):
            return panel.busy
    s = _S(parent, f"Actualizando a {version_label(info.latest)}", 460, closable=False)
    s.add(label("eREDES se cerrará y se volverá a abrir solo. Tus drivers y datos no se tocan.", "PageHint"))
    panel = TaskPanel()
    s.add(panel)

    def work(ctx):
        z = updater.download(info, ctx.progress, lambda: ctx.cancelled)
        ctx.progress(100, "Instalando…")
        updater.install(z)
        return True

    def err(m):
        from .bus import notify
        notify("error", "No se pudo actualizar", m)
    panel.finished.connect(lambda: s.done(1 if ok else 0))
    panel.run(work, on_result=lambda _r: ok.append(True), on_error=err)
    s.exec()
    return bool(ok)


def countdown(parent, title: str, text: str, seconds: int = 10, ok_text: str = "Aceptar",
              cancel_text: str = "Más tarde") -> bool:
    """Hoja que se acepta sola al terminar la cuenta atrás."""
    from .ios import Sheet, big_button, label
    s = Sheet(parent, title, 440, closable=False)
    s.add(label(text))
    cnt = label("", "Muted")
    s.add(cnt)
    s.add_button(big_button(ok_text, "Primary", "mdi6.download", s.accept))
    s.add_button(big_button(cancel_text, "", None, lambda: s.done(0)))
    left = [seconds + 1]
    t = QTimer(s)

    def tick():
        left[0] -= 1
        if left[0] <= 0:
            t.stop()
            s.accept()
        else:
            cnt.setText(f"Empieza en {left[0]} s…")
    t.timeout.connect(tick)
    t.start(1000)
    tick()
    return s.exec() == 1
