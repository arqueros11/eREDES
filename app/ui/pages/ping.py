"""Ping continuo: ver en vivo qué IPs responden y avisar cuando una empieza (o deja) de responder."""
from __future__ import annotations

import time

from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from app.core.tasks import run_task
from app.core.validation import ValidationError, parse_target_range

from .. import icons
from ..bus import notify
from ..ios import AdaptiveBox, Group, IpMap, Notice, Row, field, hero_button
from .base import BasePage

LIST_MAX = 40      # con más IPs se muestra el mapa


def _printers(_ctx):
    from app.platform import printer_backend
    return [(p.name, p.ip) for p in printer_backend().list_printers() if p.ip]


def _ago(ts: float) -> str:
    s = int(time.time() - ts)
    return f"{s} s" if s < 60 else f"{s // 60} min" if s < 3600 else f"{s // 3600} h {s % 3600 // 60} min"


class PingPage(BasePage):
    key = "ping"
    title = "Ping"
    hint = "Déjalo corriendo: suena cuando la IP empieza o deja de responder."
    icon = "mdi6.pulse"
    color = "purple"

    def __init__(self):
        super().__init__()
        bar = AdaptiveBox(520)
        self.target = field("192.168.1.250", "", self.start)
        self.target.setMinimumHeight(50)
        self.target.setAccessibleName("IP o rango")
        self.target.setToolTip("Una IP, un rango (192.168.1.200-210) o varias separadas por coma")
        bar.add(self.target, 1)
        self.go_btn = hero_button("Empezar", "mdi6.play", self.toggle)
        bar.add(self.go_btn)
        self.hero.add(bar)
        self.hero.add(hero_button("Probar todas mis impresoras", "mdi6.printer", self.load_printers, solid=False))
        self.big = Notice("Escribe una IP y pulsa Empezar",
                          "También puedes poner un rango, como 192.168.1.200-210.", "info")
        self.add(self.big)
        self.group = Group()
        self.group.hide()
        self.add(self.group)
        self.map = IpMap()
        self.map.picked.connect(lambda ip: self.preset([ip]))
        holder = QWidget()
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(14, 14, 14, 10)
        hv.addWidget(self.map)
        self.map_g = Group(footer="Verde: responde. Gris: no responde. Toca una para seguir solo esa.")
        self.map_g.add(holder)
        self.map_g.hide()
        self.add(self.map_g)
        self.log_g = Group("Cambios")
        self.log_g.hide()
        self.add(self.log_g)
        self.end()
        self.states: dict = {}
        self.rows: dict[str, Row] = {}
        self.names: dict[str, str] = {}
        self.events: list[tuple[str, str, str]] = []
        self.task = None
        self._next: list | None = None

    # ------------------------------------------------------------ control
    def preset(self, ips: list):
        self.target.setText(", ".join(ips))
        if self.task:                      # espera a que pare el anterior y arranca el nuevo
            self._next = ips
            self.task.cancel()
        else:
            self.start()

    def load_printers(self):
        def done(items):
            if not items:
                notify("info", "No hay impresoras de red instaladas")
                return
            self.names.update({ip: n for n, ip in items})
            self.preset(list(dict.fromkeys(ip for _n, ip in items)))
        run_task(_printers, on_result=done, on_error=lambda m: notify("error", "No se pudieron leer las impresoras", m))

    def toggle(self):
        self.task.cancel() if self.task else self.start()

    def _btn(self, text: str, icon: str):
        self.go_btn.setText(" " + text)
        self.go_btn.setIcon(icons.icon(icon, "#FFFFFF"))

    def start(self):
        if self.task:
            return
        from app.network.live_ping import MAX_IPS, PingState, ping_loop
        try:
            ips = parse_target_range(self.target.text(), max_hosts=MAX_IPS)
        except ValidationError as e:
            notify("warning", "Revisa la IP", str(e))
            self.target.setFocus()
            return
        self.states = {ip: PingState(ip, self.names.get(ip, "")) for ip in ips}
        self.events = []
        self.log_g.hide()
        self.group.clear()
        self.rows = {}
        many = len(ips) > LIST_MAX
        self.group.setVisible(not many)
        self.map_g.setVisible(many)
        if not many:
            for ip, st in self.states.items():
                self.rows[ip] = self.group.add(Row(st.name or ip, "Esperando…", "mdi6.pulse", "gray"))
        self.big.set("Probando…", f"{len(ips)} IP" + "s" * (len(ips) != 1), "info")
        self.task = run_task(ping_loop, ips, on_partial=self._round, on_finished=self._stopped,
                             on_error=lambda m: notify("error", "Ping", m))
        self._btn("Detener", "mdi6.stop")

    def _stopped(self):
        self.task = None
        self._btn("Empezar", "mdi6.play")
        nxt, self._next = self._next, None
        if nxt:
            self.start()

    # ------------------------------------------------------------ datos
    def _round(self, data):
        rep = data["replies"]
        beep = False
        for ip, st in self.states.items():
            ev = st.update(rep.get(ip))
            if ev:
                beep = True
                who = f"{st.name} ({ip})" if st.name else ip
                self._event(who, ev == "up")
                notify("ok" if ev == "up" else "warning", f"{who} {'ya responde' if ev == 'up' else 'dejó de responder'}")
        if beep:
            QApplication.beep()
        self._render()

    def _event(self, who: str, up: bool):
        self.events = [(time.strftime("%H:%M:%S"), who, "up" if up else "down"), *self.events][:12]
        self.log_g.clear()
        for t, w, k in self.events:
            self.log_g.add(Row(w, "Empezó a responder" if k == "up" else "Dejó de responder",
                               "mdi6.check-bold" if k == "up" else "mdi6.close-thick", "green" if k == "up" else "red", value=t))
        self.log_g.show()

    def _render(self):
        sts = list(self.states.values())
        for ip, row in self.rows.items():
            s = self.states[ip]
            stat = f"{s.received} de {s.sent} respuestas" + (f" · {s.loss_pct:.0f}% perdido" if s.lost else "")
            row.set(subtitle=(f"{ip} · " if s.name else "") + stat, icon="mdi6.pulse", color="green" if s.up else "red",
                    value=f"{s.last_rtt:.0f} ms" if s.up else f"No · {_ago(s.since)}", tone="ok" if s.up else "bad")
        if not self.rows:
            self.map.set_cells([(s.ip, "green" if s.up else "none", "Responde" if s.up else "No responde") for s in sts])
        up = sum(1 for s in sts if s.up)
        if len(sts) == 1:
            s = sts[0]
            if s.up:
                avg = f" · promedio {s.avg_rtt:.0f} ms" if s.avg_rtt is not None else ""
                self.big.set(f"Sí responde · {s.last_rtt:.0f} ms", f"{s.name or s.ip}{avg}", "ok")
            else:
                self.big.set("No responde", f"{s.name or s.ip} · desde hace {_ago(s.since)}", "bad")
        else:
            self.big.set(f"Responden {up} de {len(sts)}", "", "ok" if up == len(sts) else "bad" if not up else "warn")
