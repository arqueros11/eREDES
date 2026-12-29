"""Ver la red: qué equipo hay en cada IP y cuáles están libres."""
from __future__ import annotations

import ipaddress

from app.core import config
from app.core.tasks import run_task
from app.core.validation import ValidationError, parse_target_range, validate_ipv4

from ..bus import notify
from ..devices import is_printer, look
from ..dialogs import ip_sheet
from ..ios import AdaptiveBox, Group, IpMap, Notice, Row, Segmented, field, hero_button
from ..widgets import TaskPanel, sheet_table
from .base import BasePage

MAX_ROWS = 120


def _load_net(_ctx):
    from app.network.interfaces import network_summary
    return network_summary()


class ScannerPage(BasePage):
    key = "scanner"
    title = "Ver la red"
    hint = "Qué equipo hay en cada IP y cuáles están libres."
    icon = "mdi6.radar"
    color = "blue"
    max_width = 1000

    def __init__(self):
        super().__init__()
        bar = AdaptiveBox(560)
        self.ip_from = field("Desde: 192.168.1.1", "", self.start_scan)
        self.ip_to = field("Hasta: 192.168.1.254", "", self.start_scan)
        for w, n in ((self.ip_from, "Desde"), (self.ip_to, "Hasta")):
            w.setMinimumHeight(50)
            w.setAccessibleName(n)
            w.setToolTip(n)
            bar.add(w, 1)
        self.scan_btn = hero_button("Escanear", "mdi6.radar", self.start_scan)
        bar.add(self.scan_btn)
        self.hero.add(bar)
        self.task = TaskPanel()
        self.task.finished.connect(lambda: self.scan_btn.setEnabled(True))
        self.add(self.task)
        self.seg = Segmented(["Todo", "Impresoras", "Cámaras", "Otros", "Libres"])
        self.seg.changed.connect(lambda _i: self._render())
        self.add(self.seg)
        self.note = Notice()
        self.note.hide()
        self.add(self.note)
        self.group = Group()
        self.add(self.group)
        self.map_g = Group("Mapa de IPs", "Verde claro: libre. Con color: ocupada. Toca una para ver qué puedes hacer.")
        self.map = IpMap()
        self.map.picked.connect(self.open_ip)
        from PySide6.QtWidgets import QVBoxLayout, QWidget
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(14, 14, 14, 10)
        hv.addWidget(self.map)
        self.map_g.add(holder)
        self.add(self.map_g)
        more = Group("Más")
        more.add(Row("Tarjetas de red de esta PC", "IP, máscara, MAC y DNS", "mdi6.ethernet", "gray", on_click=self.interfaces))
        self.add(more)
        self.end()
        self.hosts: list = []
        self.ns = None
        self._all = False
        self.group.hide()
        self.map_g.hide()

    # ------------------------------------------------------------ red local
    def first_show(self):
        def ready(ns):
            self.ns = ns
            p = ns.primary
            if not (p and p.network):
                self.note.set("Esta PC no tiene red", "Conecta el cable o el Wi-Fi.", "warn")
                self.note.show()
                return
            if not self.ip_from.text().strip():
                net = ipaddress.IPv4Network(p.network)
                if net.num_addresses > 1024:
                    net = ipaddress.IPv4Network(f"{p.ipv4}/24", strict=False)
                hs = list(net.hosts())
                self.ip_from.setText(str(hs[0]))
                self.ip_to.setText(str(hs[-1]))
            self.start_scan()
        run_task(_load_net, on_result=ready, on_error=lambda m: notify("error", "No se pudo leer la red", m))

    def interfaces(self):
        if not self.ns:
            notify("info", "Todavía estoy leyendo la red")
            return
        rows = []
        for i in self.ns.interfaces:
            if i.ipv4 or i.is_up:
                rows.append((i.display, " · ".join(x for x in (i.ipv4, i.netmask, i.mac) if x) or "Sin IP",
                             "Activa" if i.is_up else "Apagada", "ok" if i.is_up else "muted"))
        sheet_table(self, "Tarjetas de red", rows, f"Router: {self.ns.gateway or '—'} · DNS: {', '.join(self.ns.dns) or '—'}")

    # ------------------------------------------------------------ escaneo
    def start_scan(self):
        if self.task.busy:
            return
        a, b = self.ip_from.text().strip(), self.ip_to.text().strip()
        try:
            validate_ipv4(a, allow_network=True)
            targets = parse_target_range(f"{a}-{b}" if b else a)
        except ValidationError as e:
            notify("error", "Revisa el rango", str(e))
            return
        from app.network.scanner import scan
        self.task.calm()
        self.scan_btn.setEnabled(False)
        self.note.hide()
        self.task.run(scan, targets, list(config.get("scan_ports")), True, on_result=self._done)

    def _done(self, res):
        self.hosts = res["all"]
        self._all = False
        self._render()
        notify("ok", "Listo", f"{len(res['hosts'])} equipos · {res['free']} IPs libres")

    def _sets(self):
        used = [h for h in self.hosts if h.status in ("En uso", "Reservada")]
        pr = [h for h in used if is_printer(h.dev_type)]
        cam = [h for h in used if h.dev_type.startswith("Cámara")]
        rest = [h for h in used if h not in pr and h not in cam]
        free = [h for h in self.hosts if h.status == "Libre"]
        return used, pr, cam, rest, free

    def _render(self):
        sets = self._sets()
        if self.hosts:
            self.seg.set_options([f"{n} {len(s)}" for n, s in zip(("Todo", "Impresoras", "Cámaras", "Otros", "Libres"), sets)])
        i = self.seg.index
        rows = sets[i] if i < 4 else []
        self.note.hide()
        self.map_g.setVisible(bool(self.hosts) and i in (0, 4))
        self.group.setVisible(bool(rows))
        self.group.clear()
        shown = rows if self._all else rows[:MAX_ROWS]
        for h in shown:
            icon, color, name = look(h.dev_type)
            if h.status == "Reservada":
                color = "gray"
            t = f"{h.installed_as} · {name}" if h.installed_as else name
            vend = h.vendor.strip("()").split(",")[0] if h.vendor and "aleatoria" not in h.vendor else ""
            sub = " · ".join(x for x in (t, vend or h.hostname) if x)
            val = "Apagada" if h.status == "Reservada" else (f"{h.rtt_ms:.0f} ms" if h.rtt_ms is not None else "")
            self.group.add(Row(h.ip, sub, icon, color, value=val, tone="warn" if h.status == "Reservada" else "",
                               on_click=lambda x=h: self.open_ip(x.ip)))
        if len(rows) > len(shown):
            self.group.add(Row(f"Ver los {len(rows)}", icon="mdi6.dots-horizontal", color="gray", on_click=self._show_all))
        if self.hosts and not rows and i < 4:
            self.note.set("No hay ninguno", "Ningún equipo de este tipo respondió en la red.", "info")
            self.note.show()
        if i == 4 and self.hosts and not sets[4]:
            self.note.set("No puedo confirmar IPs libres", "Ese rango está fuera de la red de esta PC, o está todo ocupado.", "warn")
            self.note.show()
        cells = []
        for h in self.hosts:
            if h.status == "Libre":
                cells.append((h.ip, "free", "Libre"))
            elif h.status in ("En uso", "Reservada"):
                _ic, color, name = look(h.dev_type)
                cells.append((h.ip, color if h.status == "En uso" else "gray", name))
            else:
                cells.append((h.ip, "none", "Sin respuesta"))
        self.map.set_cells(cells)

    def _show_all(self):
        self._all = True
        self._render()

    def open_ip(self, ip: str):
        ip_sheet(self, ip, next((h for h in self.hosts if h.ip == ip), None))
