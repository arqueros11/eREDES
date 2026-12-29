"""Inicio: qué quieres hacer + las impresoras de esta PC. Todo a un toque."""
from __future__ import annotations

from app.core.paths import version_label
from app.core.platform_info import IS_WINDOWS, is_admin
from app.core.tasks import run_task
from app.core.validation import ValidationError, validate_ipv4

from ..bus import bus, notify
from ..devices import is_virtual_printer
from ..dialogs import ip_sheet, printer_form, printer_sheet, status_tone
from ..ios import (AdaptiveBox, AutoGrid, Group, Row, Tile, field, hero_button, icon_button, label)
from .base import BasePage

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

ACTIONS = [
    ("setup", "mdi6.printer-pos", "green", "Instalar impresoras", "Las busca y las instala"),
    ("diagnostics", "mdi6.wrench", "orange", "No imprime", "Encuentra la falla"),
    ("scanner", "mdi6.radar", "blue", "Ver la red", "Qué hay en cada IP"),
    ("recovery", "mdi6.swap-horizontal-bold", "indigo", "Cambiar IP", "De una impresora"),
    ("ping", "mdi6.pulse", "purple", "Ping", "¿Responde o no?"),
    ("speedtest", "mdi6.speedometer", "pink", "Internet", "Velocidad y fallas"),
]
MORE = [
    ("drivers", "mdi6.folder-cog", "teal", "Drivers", "Controladores y programas de cada marca"),
    ("monitor", "mdi6.laptop", "gray", "Esta PC", "Memoria, disco y procesos"),
]


def _load(_ctx):
    from app.printers.manager import PrinterManager
    m = PrinterManager()
    printers = m.system_printers()
    for p in printers:
        m.adopt(p)
    return printers


def _net(_ctx):
    from app.network.interfaces import network_summary
    return network_summary()


class HomePage(BasePage):
    key = "printers"
    max_width = 1120
    fill = 0.8

    def __init__(self):
        from ..ios import Hero
        super().__init__(hero=False)
        # ---- encabezado: esta PC + ir directo a una IP
        self.hero = self.add(Hero("mdi6.laptop", "blue", "Esta PC", "Leyendo la red…"))
        row = AdaptiveBox(430)
        self.ip = field("Escribe una IP y mira qué hay", "", self.go_ip)
        self.ip.setMinimumHeight(50)
        self.ip.setAccessibleName("IP para revisar")
        row.add(self.ip, 1)
        row.add(hero_button("Revisar IP", None, self.go_ip))
        self.hero.add(row)

        self.cols = self.add(AdaptiveBox(900, 24))
        # ---- acciones
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(20)
        self.tiles = AutoGrid(150, 12, 3)
        for key, icon, color, title, sub in ACTIONS:
            self.tiles.add(Tile(icon, color, title, sub, lambda k=key: bus.navigate.emit(k)))
        lv.addWidget(self.tiles)
        self.more = more = Group("Más")
        for key, icon, color, title, sub in MORE:
            more.add(Row(title, sub, icon, color, on_click=lambda k=key: bus.navigate.emit(k)))
        lv.addWidget(more)
        lv.addStretch(1)
        self.left = lv
        # ---- impresoras
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(20)
        self.group = Group("Impresoras de esta PC", action=icon_button("mdi6.refresh", "Actualizar la lista", self.refresh))
        rv.addWidget(self.group)
        rv.addStretch(1)
        self.right = rv
        self.cols.add(left, 11)
        self.cols.add(right, 9)
        ver = label(version_label(), "Muted")
        ver.setAlignment(Qt.AlignCenter)
        self.add(ver)
        self.end()
        self.printers: list = []
        self.show_virtual = False
        self._sig = None
        self._busy = False
        self.group.add(Row("Buscando impresoras…", icon="mdi6.printer", color="gray"))
        bus.data_changed.connect(lambda a: a == "printers" and self.refresh())

    def resizeEvent(self, e):  # noqa: N802
        """En ventanas angostas «Más» va después de las impresoras, que son lo importante."""
        super().resizeEvent(e)
        wide = self.cols.is_wide()
        if wide != getattr(self, "_wide", None):
            self._wide = wide
            (self.left if wide else self.right).insertWidget(1, self.more)

    def on_show(self):
        super().on_show()
        self.refresh()
        run_task(_net, on_result=self._net_ok, on_error=lambda m: self.hero.set("Esta PC", m))

    def _net_ok(self, ns):
        p = ns.primary
        if p and p.ipv4:
            self.hero.set(p.ipv4, f"IP de esta PC · {p.kind} · Router {ns.gateway or 'no encontrado'}")
        else:
            self.hero.set("Sin red", "Esta PC no está conectada. Revisa el cable o el Wi-Fi.")

    def go_ip(self):
        try:
            ip = validate_ipv4(self.ip.text())
        except ValidationError:
            notify("warning", "Escribe una IP completa", "Por ejemplo: 192.168.1.240")
            self.ip.setFocus()
            return
        ip_sheet(self, ip)

    # ------------------------------------------------------------ impresoras
    def refresh(self):
        if self._busy:
            self._again = True
            return
        self._busy, self._again = True, False

        def end():
            self._busy = False
            if self._again:
                self.refresh()
        run_task(_load, on_result=self._fill, on_finished=end,
                 on_error=lambda m: notify("error", "No se pudieron leer las impresoras", m))

    def _fill(self, printers, force: bool = False):
        sig = [(p.name, p.driver, p.ip, p.port, p.status, p.jobs) for p in printers]
        if sig == self._sig and not force:
            return
        self._sig, self.printers = sig, printers
        real = [p for p in printers if not is_virtual_printer(p.name, p.driver)]
        virt = [p for p in printers if is_virtual_printer(p.name, p.driver)]
        g = self.group
        g.clear()
        if IS_WINDOWS and not is_admin():
            g.add(Row("Abrir como administrador", "Hace falta para instalar impresoras", "mdi6.shield-check", "red",
                      on_click=lambda: self.window()._elevate()))
        if not real:
            g.add(Row("Todavía no hay ticketeras", "Pulsa aquí para buscarlas en la red", "mdi6.magnify", "green",
                      on_click=lambda: bus.navigate.emit("setup")))
        for p in sorted(real, key=lambda x: x.name.lower()):
            self._row(p)
        if self.show_virtual:
            for p in virt:
                self._row(p, "gray")
        elif virt:
            g.add(Row(f"Ver {len(virt)} más", ", ".join(p.name for p in virt), "mdi6.dots-horizontal", "gray",
                      on_click=self._more))
        g.add(Row("Agregar a mano", "Si ya sabes la IP", "mdi6.plus", "blue", on_click=self.add_printer))

    def _more(self):
        self.show_virtual = True
        self._fill(self.printers, True)

    def _row(self, p, color: str = ""):
        tone = status_tone(p.status)
        where = p.ip + (f":{p.port}" if p.port and p.port != 9100 else "") if p.ip else "Sin IP (USB o virtual)"
        jobs = f" · {p.jobs} en espera" if p.jobs else ""
        st = {"ok": "Lista"}.get(tone, p.status or "")
        if "imprim" in (p.status or "").lower():
            st = "Imprimiendo"
        self.group.add(Row(p.name, where + jobs, "mdi6.printer",
                           color or {"ok": "green", "warn": "orange", "bad": "red"}.get(tone, "gray"),
                           value=st, tone=tone, on_click=lambda: printer_sheet(self, p)))

    def add_printer(self):
        printer_form(self)
