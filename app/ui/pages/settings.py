"""Ajustes: se guardan solos al cambiarlos, como en el iPhone."""
from __future__ import annotations

import ipaddress

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QIntValidator
from PySide6.QtWidgets import QFileDialog, QPlainTextEdit

from app.core import config, paths
from app.core.paths import version_label
from app.core.validation import ValidationError, parse_port_list
from app.database.db import get_db

from .. import theme
from ..bus import bus, notify
from ..ios import FieldRow, Group, Row, Switch, field, label, mark_invalid
from ..widgets import confirm, info_dialog
from .base import BasePage


def _open(p) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


class SettingsPage(BasePage):
    key = "settings"
    title = "Ajustes"
    hint = "Los cambios se guardan solos."
    icon = "mdi6.cog"
    color = "gray"

    def __init__(self):
        super().__init__()
        g = Group()
        self.dark = Switch(theme.current().name == "dark", self._dark, "Modo oscuro")
        g.add(Row("Modo oscuro", "", "mdi6.weather-night", "indigo", trailing=self.dark))
        self.add(g)
        bus.theme_changed.connect(self._theme_changed)

        g = Group("Actualizaciones")
        g.add(Row("Buscar actualización ahora", f"Tienes {version_label()}", "mdi6.download", "blue",
                  on_click=lambda: self.window().check_updates(manual=True)))
        g.add(Row("Avisar cuando haya una nueva", "", "mdi6.information-variant", "teal", trailing=self._switch("auto_check_updates"), wrap=True))
        g.add(Row("Instalarla sola al abrir", "Con 10 segundos para decir que no", "mdi6.auto-fix", "green",
                  trailing=self._switch("auto_install_updates"), wrap=True))
        self.add(g)

        g = Group("Tus datos")
        g.add(Row("Hacer una copia", "Guarda historial y ajustes", "mdi6.content-save", "green", on_click=self.backup))
        g.add(Row("Recuperar una copia", "", "mdi6.backup-restore", "orange", on_click=self.restore))
        g.add(Row("Carpeta de eREDES", "", "mdi6.folder-open", "blue", on_click=lambda: _open(paths.home_dir())))
        g.add(Row("Archivos de registro", "Por si algo falla", "mdi6.text-box", "gray", on_click=lambda: _open(paths.logs_dir())))
        self.add(g)

        self.more = Group()
        self.more.add(Row("Ajustes avanzados", "Puertos, tiempos y redes de fábrica", "mdi6.tune", "purple", on_click=self._toggle))
        self.add(self.more)
        self.adv = Group("Avanzado", "Si no sabes qué es, mejor no lo cambies.")
        self.adv.add(FieldRow("Puertos a escanear", self._ports("scan_ports"), 170))
        self.adv.add(FieldRow("Puertos de impresora", self._ports("printer_ports"), 170))
        self.adv.add(FieldRow("Espera de ping (ms)", self._num("ping_timeout_ms", 100, 5000), 170))
        self.adv.add(FieldRow("Espera de puerto (ms)", self._num("tcp_timeout_ms", 100, 5000), 170))
        self.adv.add(FieldRow("Test de velocidad (s)", self._num("speedtest_duration_s", 4, 30), 170))
        self.adv.add(FieldRow("Comunidad SNMP", self._text("snmp_community", "public", "public"), 170))
        self.subnets = QPlainTextEdit("\n".join(config.get("factory_subnets")))
        self.subnets.setFixedHeight(150)
        self.subnets.focusOutEvent = self._subnets_out        # guarda al salir del cuadro
        self.adv.add(FieldRow("Redes de fábrica", self.subnets, 170))
        self.adv.add(FieldRow("Repositorio", self._text("github_repo", "usuario/repositorio"), 170))
        tok = self._text("github_token", "Solo si es privado")
        tok.setEchoMode(tok.EchoMode.Password)
        self.adv.add(FieldRow("Clave de GitHub", tok, 170))
        self.adv.hide()
        self.add(self.adv)
        self.add(label("eREDES · " + version_label(), "Muted"))
        self.end()

    def _toggle(self):
        self.adv.setVisible(not self.adv.isVisible())

    # ------------------------------------------------------------ controles que guardan solos
    def _switch(self, key: str) -> Switch:
        return Switch(bool(config.get(key)), lambda on: config.set(key, on), key)

    def _text(self, key: str, ph: str, default: str = ""):
        f = field(ph, str(config.get(key) or ""))

        def save():
            v = f.text().strip()
            if key == "github_repo":
                v = v.removeprefix("https://github.com/").strip("/")
                f.setText(v)
            config.set(key, v or default)
        f.editingFinished.connect(save)
        return f

    def _num(self, key: str, lo: int, hi: int):
        f = field(str(lo), str(int(config.get(key))))
        f.setValidator(QIntValidator(0, 99999, f))

        def save():
            v = max(lo, min(hi, int(f.text() or lo)))
            f.setText(str(v))
            config.set(key, v)
        f.editingFinished.connect(save)
        return f

    def _ports(self, key: str):
        f = field("9100, 515", ", ".join(map(str, config.get(key))))

        def save():
            try:
                config.set(key, parse_port_list(f.text()))
                mark_invalid(f, False)
            except ValidationError as e:
                mark_invalid(f, True)
                notify("error", "Puertos no válidos", str(e))
        f.editingFinished.connect(save)
        return f

    def _subnets_out(self, e):
        QPlainTextEdit.focusOutEvent(self.subnets, e)
        try:
            nets = [str(ipaddress.IPv4Network(x.strip(), strict=False)) for x in self.subnets.toPlainText().splitlines() if x.strip()]
        except ValueError as err:
            notify("error", "Hay una red no válida", str(err))
            return
        config.set("factory_subnets", nets)

    # ------------------------------------------------------------ tema
    def _dark(self, on: bool):
        if on != (theme.current().name == "dark"):
            self.window().toggle_theme()

    def _theme_changed(self, name: str):
        self.dark.setChecked(name == "dark")

    # ------------------------------------------------------------ copias
    def backup(self):
        p = get_db().backup()
        notify("ok", "Copia guardada", p.name)
        _open(p.parent)

    def restore(self):
        f, _ = QFileDialog.getOpenFileName(self, "Elegir copia", str(paths.backups_dir()), "eREDES (*.db)")
        if f and confirm(self, "Recuperar copia", "Reemplaza tus datos actuales (antes se guarda otra copia).", danger=True,
                         ok_text="Recuperar"):
            try:
                get_db().restore(f)
                info_dialog(self, "Copia recuperada", "Cierra y vuelve a abrir eREDES para verla.", kind="ok")
            except ValueError as e:
                info_dialog(self, "No se pudo recuperar", str(e), kind="error")
