from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ..ios import Hero


class BasePage(QWidget):
    """Pantalla con desplazamiento vertical y contenido centrado.

    El contenido ocupa todo el ancho en ventanas chicas y se detiene en `max_width` en las grandes, para que
    las filas no se estiren sin sentido. Nunca hay que desplazarse hacia los lados.
    """
    key = ""
    title = ""
    hint = ""
    icon = "mdi6.printer"
    color = "blue"
    max_width = 900
    fill = 0.68                 # en pantallas grandes, parte del ancho que ocupa el contenido

    def __init__(self, hero: bool = True):
        super().__init__()
        self.setObjectName("PageRoot")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.content = QWidget()
        self.content.setObjectName("PageRoot")
        h = QHBoxLayout(self.content)
        h.setContentsMargins(16, 4, 16, 28)
        h.setSpacing(0)
        self.column = QWidget()
        self.column.setMaximumWidth(self.max_width)
        self.root = QVBoxLayout(self.column)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(20)
        h.addStretch(1)
        h.addWidget(self.column, 1000)
        h.addStretch(1)
        self.scroll.setWidget(self.content)
        outer.addWidget(self.scroll)
        self._shown_once = False
        self.hero = None
        if hero:
            self.hero = Hero(self.icon, self.color, self.title, self.hint)
            self.root.addWidget(self.hero)

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self.column.setMaximumWidth(max(self.max_width, int(self.width() * self.fill)))

    def add(self, w, stretch: int = 0):
        if isinstance(w, QWidget):
            self.root.addWidget(w, stretch)
        else:
            self.root.addLayout(w, stretch)
        return w

    def end(self):
        """Empuja el contenido hacia arriba cuando sobra alto."""
        self.root.addStretch(1)

    def on_show(self) -> None:
        """Se llama cada vez que la página se hace visible."""
        if not self._shown_once:
            self._shown_once = True
            self.first_show()

    def first_show(self) -> None:
        pass

    def on_hide(self) -> None:
        pass
