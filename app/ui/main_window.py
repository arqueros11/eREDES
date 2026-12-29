"""Ventana principal: una pantalla de inicio con acciones y navegación con botón Atrás, como en el iPhone."""
from __future__ import annotations

import importlib
import logging

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from app.core import config
from app.core.paths import APP_NAME, APP_SUBTITLE, version_label
from app.core.platform_info import relaunch_as_admin_windows
from app.core.tasks import cancel_all

from . import icons, theme
from .bus import bus, notify
from .ios import close_all_sheets, icon_button, set_prop, slide_in
from .widgets import Toast, confirm

log = logging.getLogger("eredes.ui")

# clave -> módulo:clase. «printers» es la pantalla de inicio.
PAGES = {
    "printers": "app.ui.pages.home:HomePage",
    "setup": "app.ui.pages.setup:SetupPage",
    "diagnostics": "app.ui.pages.diagnostics:DiagnosticsPage",
    "scanner": "app.ui.pages.scanner:ScannerPage",
    "recovery": "app.ui.pages.ip_recovery:IpRecoveryPage",
    "ping": "app.ui.pages.ping:PingPage",
    "speedtest": "app.ui.pages.speedtest:SpeedTestPage",
    "drivers": "app.ui.pages.drivers:DriversPage",
    "monitor": "app.ui.pages.monitor:MonitorPage",
    "settings": "app.ui.pages.settings:SettingsPage",
}
HOME = "printers"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — {APP_SUBTITLE}")
        self.setWindowIcon(icons.app_icon())
        self.setMinimumSize(380, 520)
        scr = QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr else None
        self.resize(min(1180, avail.width() - 40) if avail else 1180, min(840, avail.height() - 60) if avail else 840)
        self.pages: dict[str, QWidget] = {}
        self.toasts: list[Toast] = []
        self.current_key = ""
        self.history: list[str] = []

        central = QWidget()
        central.setObjectName("PageRoot")
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._build_navbar())
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(0)
        v.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        for keys in (QKeySequence(Qt.Key_Escape), QKeySequence(QKeySequence.Back)):
            sc = QShortcut(keys, self)
            sc.activated.connect(self.back)

        bus.notify.connect(self.show_toast)
        bus.navigate.connect(self.navigate)
        bus.new_printer.connect(self._open_new_printer)
        bus.diagnose_printer.connect(lambda ip, port, q: self._open("diagnostics").preset(ip, port, q))
        bus.recovery_target.connect(lambda ip: self._open("recovery").preset_target(ip))
        bus.assign_free_ip.connect(lambda ip: self._open("recovery").preset_new_ip(ip))
        bus.ping_ips.connect(lambda ips: self._open("ping").preset(ips))
        self.navigate(HOME)
        QTimer.singleShot(800, self._startup_checks)
        if config.get("auto_check_updates"):
            QTimer.singleShot(4000, lambda: self.check_updates(manual=False))

    # ------------------------------------------------------------ barra superior
    def _build_navbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("NavBar")
        bar.setFixedHeight(64)
        h = QHBoxLayout(bar)
        h.setContentsMargins(16, 8, 16, 8)
        h.setSpacing(10)
        self.brand = QWidget()
        bl = QHBoxLayout(self.brand)
        bl.setContentsMargins(4, 0, 0, 0)
        bl.setSpacing(10)
        self.logo_lbl = QLabel()
        self.logo_lbl.setPixmap(icons.logo_mark(30))
        bl.addWidget(self.logo_lbl)
        name = QLabel("eREDES")
        name.setObjectName("BrandName")
        bl.addWidget(name)
        h.addWidget(self.brand)
        self.back_btn = QPushButton("Inicio")
        self.back_btn.setObjectName("BackButton")
        self.back_btn.setIcon(icons.icon("mdi6.chevron-left", theme.current().primary))
        self.back_btn.setIconSize(QSize(32, 32))
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(lambda _=False: self.back())
        h.addWidget(self.back_btn)
        h.addStretch(1)
        self.update_btn = QPushButton(" Actualizar")
        self.update_btn.setObjectName("Pill")
        self.update_btn.setMinimumHeight(40)
        self.update_btn.setIcon(icons.icon("mdi6.download", theme.current().primary))
        self.update_btn.setIconSize(QSize(20, 20))
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.setToolTip(f"Tienes {version_label()}. Buscar una versión más nueva")
        self.update_btn.setAccessibleName("Actualizar eREDES")
        self.update_btn.clicked.connect(lambda _=False: self._update_clicked())
        h.addWidget(self.update_btn)
        self.theme_btn = icon_button("mdi6.weather-night", "Cambiar entre claro y oscuro", self.toggle_theme)
        h.addWidget(self.theme_btn)
        self.gear = icon_button("mdi6.cog", "Ajustes", lambda: self.navigate("settings"))
        h.addWidget(self.gear)
        self._pending_update = None
        self._update_theme_icon()
        return bar

    # ------------------------------------------------------------ navegación
    def _page(self, key: str) -> QWidget:
        if key not in self.pages:
            mod, cls = PAGES[key].split(":")
            page = getattr(importlib.import_module(mod), cls)()
            self.pages[key] = page
            self.stack.addWidget(page)
        return self.pages[key]

    def _open(self, key: str) -> QWidget:
        self.navigate(key)
        return self._page(key)

    def navigate(self, key: str, back: bool = False) -> None:
        if key not in PAGES:
            return
        if key == self.current_key:
            return
        if self.current_key:
            self.pages[self.current_key].on_hide()
            if not back:
                self.history.append(self.current_key)
        if key == HOME:
            self.history.clear()
        page = self._page(key)
        first = not self.current_key
        self.stack.setCurrentWidget(page)
        if not first:
            slide_in(page, back)
        self.current_key = key
        home = key == HOME
        self.brand.setVisible(home)
        self.back_btn.setVisible(not home)
        prev = self.history[-1] if self.history else HOME
        self.back_btn.setText("Inicio" if prev == HOME else "Atrás")
        self.gear.setVisible(home)
        page.on_show()

    def back(self) -> None:
        from .ios import _open as open_sheets
        if open_sheets:
            open_sheets[-1].reject()
            return
        if self.current_key != HOME:
            self.navigate(self.history.pop() if self.history else HOME, back=True)

    def _open_new_printer(self, ip: str, port: int):
        from .dialogs import printer_form
        if printer_form(self, ip=ip, port=port):
            bus.data_changed.emit("printers")

    # ------------------------------------------------------------ tema
    def toggle_theme(self):
        new = "light" if theme.current().name == "dark" else "dark"
        apply_theme(new)
        config.set("theme", new)
        self._update_theme_icon()
        self.logo_lbl.setPixmap(icons.logo_mark(30))
        bus.theme_changed.emit(new)

    def _update_theme_icon(self):
        pal = theme.current()
        self.theme_btn.setIcon(icons.icon("mdi6.white-balance-sunny" if pal.name == "dark" else "mdi6.weather-night",
                                          pal.primary))

    # ------------------------------------------------------------ avisos
    def show_toast(self, kind: str, title: str, message: str):
        for old in self.toasts[:-2]:          # como mucho 3 a la vez
            old.dismiss()
        t = Toast(self, kind, title, message)
        t.show()
        self.toasts.append(t)
        t.destroyed.connect(lambda *_: self._forget_toast(t))
        self.relayout_toasts()
        if kind == "error":
            log.warning("UI error: %s — %s", title, message)

    def _forget_toast(self, t):
        if t in self.toasts:
            self.toasts.remove(t)

    def relayout_toasts(self):
        y = 12
        for t in [t for t in self.toasts if t.isVisible()]:
            t.fit(self.width())
            t.move((self.width() - t.width()) // 2, y)
            t.raise_()
            y += t.height() + 8

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self._fit_update_btn()
        self.relayout_toasts()

    def _fit_update_btn(self):
        """En ventanas angostas el botón queda solo con el icono."""
        full = " " + (version_label(self._pending_update.latest) if self._pending_update else
                      getattr(self, "_upd_text", "Actualizar"))
        self.update_btn.setText(full if self.width() >= 520 else "")

    # ------------------------------------------------------------ admin / inicio / cierre
    def _elevate(self):
        if confirm(self, "Reiniciar como administrador",
                   "eREDES se cerrará y se abrirá de nuevo con permisos de administrador (UAC)."):
            if relaunch_as_admin_windows():
                QApplication.quit()
            else:
                notify("error", "No se pudo elevar", "Windows rechazó la solicitud de administrador.")

    # ------------------------------------------------------------ actualizaciones
    def check_updates(self, manual: bool = False):
        from app.core import updater
        from app.core.tasks import run_task
        if getattr(self, "_upd_busy", False):
            return
        self._upd_busy = True
        if manual:
            self._upd_text = "Buscando…"
            self._fit_update_btn()

        def work(_c):
            try:
                return updater.check()
            except updater.UpdateError as e:   # sin internet / sin versiones: no es un fallo de la app
                return str(e)

        def done(info):
            if isinstance(info, str):
                fail(info)
                return
            self._upd_busy = False
            self._upd_text = "Actualizar"
            self._fit_update_btn()
            log.info("Actualización: última versión %s (instalada %s)", info.latest, info.current)
            if info.available:
                self._mark_update(info)
                if manual:
                    self._offer_update(info)
                elif config.get("auto_install_updates") and updater.can_self_update():
                    self._auto_update(info)
                else:
                    notify("info", f"Nueva versión {version_label(info.latest)} disponible",
                           "Pulsa el botón azul de arriba.")
            elif manual:
                notify("ok", "eREDES está actualizado", version_label(info.current))

        def fail(msg):
            self._upd_busy = False
            log.info("Actualización: %s", msg)
            self._upd_text = "Actualizar"
            self._fit_update_btn()
            if manual:
                notify("warning", "No se pudo buscar actualizaciones", msg)

        run_task(work, on_result=done, on_error=fail)

    def _update_clicked(self):
        if self._pending_update:
            self._offer_update(self._pending_update)
        else:
            self.check_updates(manual=True)

    def _mark_update(self, info):
        self._pending_update = info
        self.update_btn.setToolTip(f"Actualizar a {version_label(info.latest)}")
        self.update_btn.setIcon(icons.icon("mdi6.download", "#FFFFFF"))
        set_prop(self.update_btn, "hot", True)
        self._fit_update_btn()

    def _auto_update(self, info):
        """Actualización automática al abrir: cuenta atrás de 10 s con opción «Más tarde»."""
        from app.core.tasks import _active
        from app.network import ip_recovery

        from .ios import _open as open_sheets
        from .widgets import countdown, run_update
        if ip_recovery.active_sessions() or open_sheets or any(getattr(t, "user_task", False) for t in _active):
            notify("info", f"Nueva versión {version_label(info.latest)}", "Pulsa el botón azul de arriba para instalarla.")
            return  # nunca interrumpir una red temporal, una hoja abierta o una tarea en marcha
        if not countdown(self, f"Actualizando a {version_label(info.latest)}",
                         "eREDES se actualizará y se abrirá de nuevo.", 10, "Actualizar ahora", "Más tarde"):
            notify("info", "Actualización pospuesta", "Pulsa el botón azul de arriba cuando quieras.")
            return
        if run_update(self, info):
            QApplication.quit()

    def _offer_update(self, info):
        from app.core import updater

        from .widgets import info_dialog, run_update
        if not updater.can_self_update():
            info_dialog(self, f"{version_label(info.latest)} disponible",
                        "Esta copia se ejecuta desde el código fuente. Descarga la app desde GitHub.",
                        info.notes or info.page_url)
            return
        if not confirm(self, f"Actualizar a {version_label(info.latest)}",
                       f"Tienes {version_label(info.current)}. Se descargarán {info.asset_size / 1e6:.0f} MB y eREDES "
                       "se reiniciará.<br>Tus drivers y datos no se tocan.", info.notes,
                       ok_text="Actualizar ahora"):
            return
        if run_update(self, info):
            QApplication.quit()

    def _startup_checks(self):
        from app.network import ip_recovery
        pending = ip_recovery.pending_from_previous_run()
        if pending:
            txt = "\n".join(f"{s.interface}: {s.ip}/{s.mask}" for s in pending)
            if confirm(self, "Configuración de red pendiente de restaurar",
                       "En una sesión anterior se añadió una IP temporal que no se restauró. "
                       "¿Quitarla ahora y verificar la configuración original?", txt, ok_text="Restaurar"):
                for s in pending:
                    r = ip_recovery.remove_temporary_ip(s)
                    notify("ok" if r.ok else "error", r.message, r.detail)

    def closeEvent(self, e):  # noqa: N802
        from app.network import ip_recovery
        sessions = ip_recovery.active_sessions()
        if sessions:
            txt = "\n".join(f"{s.interface}: {s.ip}" for s in sessions)
            if not confirm(self, "Restaurar configuración de red",
                           "Hay IPs temporales activas. Se quitarán antes de salir para dejar la red como estaba.",
                           txt, ok_text="Restaurar y salir"):
                e.ignore()
                return
            for r in ip_recovery.restore_all():
                if not r.ok:
                    confirm(self, "Atención", r.message, r.detail, danger=True, ok_text="Entendido")
        cancel_all()
        close_all_sheets()
        super().closeEvent(e)


def apply_theme(name: str) -> None:
    pal = theme.set_current(name)
    app = QApplication.instance()
    app.setStyleSheet(theme.qss(pal, icons.ensure_check_image(), icons.ensure_arrow_image()))
