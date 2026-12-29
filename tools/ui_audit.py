"""Revisión automática de la interfaz: abre cada pantalla en varios tamaños y busca textos cortados,
controles encimados o contenido que no cabe. Uso: python tools/ui_audit.py [carpeta de capturas]"""
from __future__ import annotations

from PySide6.QtCore import QEventLoop, QRect, QTimer
from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit, QPushButton, QScrollArea, QWidget

SIZES = [(380, 640), (520, 760), (768, 900), (1024, 660), (1366, 768), (1920, 1080)]


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def audit(root: QWidget) -> list[str]:
    """Problemas visuales de los controles visibles dentro de `root`."""
    from app.ui.ios import ElideLabel, Sheet
    out = []
    for w in [root, *root.findChildren(QWidget)]:
        if not w.isVisible() or w.width() < 1:
            continue
        if isinstance(w, QPushButton) and w.text():
            need = w.fontMetrics().horizontalAdvance(w.text()) + (w.iconSize().width() if not w.icon().isNull() else 0) + 12
            if w.width() < need:
                out.append(f"botón cortado: «{w.text().strip()}» {w.width()} < {need}")
        elif isinstance(w, QLabel) and w.text() and w.wordWrap() and w.height() + 3 < w.heightForWidth(w.width()):
            out.append(f"texto cortado: «{w.text()[:40]}» alto {w.height()} < {w.heightForWidth(w.width())}")
        elif isinstance(w, ElideLabel) and w.width() < 30 and len(w.text()) > 4:
            out.append(f"texto ilegible: «{w.text()[:40]}» ancho {w.width()}")
        if isinstance(w, QScrollArea) and w.widget() and w.widget().width() > w.viewport().width() + 1:
            out.append(f"no cabe a lo ancho: {w.widget().width()} > {w.viewport().width()}")
        kids = [k for k in w.children() if isinstance(k, QWidget) and k.isVisible() and not isinstance(k, Sheet)
                and k.objectName() != "Toast" and not k.isWindow()]
        if w.layout() is None or isinstance(w, (QComboBox, QLineEdit, QAbstractButton)):
            continue
        for i, a in enumerate(kids):
            for b in kids[i + 1:]:
                r: QRect = a.geometry().intersected(b.geometry())
                if r.width() > 2 and r.height() > 2 and a.parent().layout().indexOf(a) >= 0 and a.parent().layout().indexOf(b) >= 0:
                    out.append(f"encimados: {type(a).__name__} y {type(b).__name__} en {type(w).__name__} ({r.width()}x{r.height()})")
    return sorted(set(out))


def run(win, shots: str = "", settle: int = 350, pages=None) -> list[str]:
    from app.ui.main_window import PAGES
    problems = []
    for key in pages or PAGES:
        win.navigate(key)
        for w, h in SIZES:
            win.showNormal()
            win.resize(w, h)
            wait(settle)
            page = win.pages[key]
            problems += [f"{key} {w}x{h}: {p}" for p in audit(win.centralWidget())]
            if page.content.width() > page.scroll.viewport().width() + 1:
                problems.append(f"{key} {w}x{h}: la página pide {page.content.width()} de ancho")
            if shots:
                win.grab().save(f"{shots}/{key}_{w}.png")
    return problems


if __name__ == "__main__":
    import os
    import sys
    sys.path.insert(0, os.getcwd())
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from app.core import config, paths
    paths.ensure_layout()
    app = QApplication([])
    f = QFont()
    f.setPointSize(15 if sys.platform == "darwin" else 11)
    app.setFont(f)
    config.set("auto_check_updates", False)
    from app.ui.main_window import MainWindow, apply_theme
    apply_theme(os.environ.get("EREDES_THEME", "light"))
    win = MainWindow()
    win.show()
    wait(1500)
    res = run(win, sys.argv[1] if len(sys.argv) > 1 else "")
    print("\n".join(res) or "SIN PROBLEMAS")
    win.close()
    os._exit(1 if res else 0)
