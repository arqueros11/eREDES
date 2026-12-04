from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QFrame, QScrollArea, QVBoxLayout, QWidget


def form_layout() -> QFormLayout:
    """Formulario cuyos campos crecen con la ventana (en macOS Qt los deja en su tamaño mínimo)."""
    f = QFormLayout()
    f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    f.setVerticalSpacing(10)
    f.setHorizontalSpacing(14)
    return f


class BasePage(QWidget):
    """Página con desplazamiento: si la ventana es más chica que el contenido aparece una barra de
    desplazamiento en lugar de aplastar o encimar los controles; si es más grande, todo se estira."""
    key = ""
    title = ""
    subtitle = ""

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("PageScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.content = QWidget()
        self.content.setObjectName("PageRoot")
        self.root = QVBoxLayout(self.content)
        self.root.setContentsMargins(24, 18, 24, 18)
        self.root.setSpacing(14)
        self.scroll.setWidget(self.content)
        outer.addWidget(self.scroll)
        self.setObjectName("PageRoot")
        self._shown_once = False

    def on_show(self) -> None:
        """Se llama cada vez que la página se hace visible."""
        if not self._shown_once:
            self._shown_once = True
            self.first_show()

    def first_show(self) -> None:
        pass

    def on_hide(self) -> None:
        pass
