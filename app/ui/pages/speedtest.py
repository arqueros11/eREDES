"""Internet: velocidad real y dónde está la falla cuando no funciona."""
from __future__ import annotations

from app.core import config
from app.database.db import get_db

from .. import theme
from ..bus import notify
from ..ios import AdaptiveBox, AutoGrid, Group, Notice, Row, hero_button
from ..widgets import Card, Gauge, Sparkline, StatTile, TaskPanel
from .base import BasePage

NAMES = {"Ping al gateway": "Conexión con el router", "Gateway": "Router", "Resolución DNS": "Nombres de páginas (DNS)",
         "Estabilidad (ICMP 1.1.1.1)": "Estabilidad"}


def _f(v, unit=""):
    return "—" if v is None else f"{v:.0f}{unit}" if v >= 100 else f"{v:.1f}{unit}"


class SpeedTestPage(BasePage):
    key = "speedtest"
    title = "Internet"
    hint = "Mide la velocidad real o averigua por qué no hay conexión."
    icon = "mdi6.speedometer"
    color = "pink"

    def __init__(self):
        super().__init__()
        pal = theme.current()
        bar = AdaptiveBox(480)
        self.start = hero_button("Medir velocidad", "mdi6.speedometer", self.run)
        self.net = hero_button("¿Por qué no hay internet?", "mdi6.help-circle", self.run_net, solid=False)
        bar.add(self.start, 1)
        bar.add(self.net, 1)
        self.hero.add(bar)
        self.task = TaskPanel()
        self.task.finished.connect(lambda: self._enable(True))
        self.add(self.task)
        self.result = Notice()
        self.result.hide()
        self.add(self.result)
        self.checks = Group("Lo que revisé")
        self.checks.hide()
        self.add(self.checks)
        g = AutoGrid(240, 14, 2)
        self.g_down, self.g_up = Gauge("Bajada"), Gauge("Subida")
        for x in (self.g_down, self.g_up):
            c = Card()
            x.setMinimumHeight(180)
            c.add(x)
            g.add(c)
        self.add(g)
        s = AutoGrid(150, 14, 3)
        self.s_ping = s.add(StatTile("Respuesta (ping)", "mdi6.pulse", "purple"))
        self.s_jit = s.add(StatTile("Variación", "mdi6.chart-areaspline", "teal"))
        self.s_loss = s.add(StatTile("Pérdida", "mdi6.alert", "orange"))
        self.add(s)
        self.live = Card("En vivo")
        self.spark = Sparkline(maxlen=80, max_value=None, color=pal.primary, suffix=" Mbps")
        self.spark.setMinimumHeight(120)
        self.live.add(self.spark)
        self.live.hide()
        self.add(self.live)
        self.hist = Group("Mediciones anteriores")
        self.add(self.hist)
        self.end()

    def first_show(self):
        self._history()

    def _enable(self, on: bool):
        self.task.calm()
        self.start.setEnabled(on)
        self.net.setEnabled(on)

    def _history(self):
        self.hist.clear()
        rows = get_db().query("SELECT * FROM speed_tests ORDER BY id DESC LIMIT 8")
        for r in rows:
            self.hist.add(Row(f"↓ {_f(r['download_mbps'])}   ↑ {_f(r['upload_mbps'])} Mbps",
                              r["ts"].replace("T", " ")[:16], "mdi6.speedometer", "pink", value=_f(r["ping_ms"], " ms")))
        self.hist.setVisible(bool(rows))

    # ------------------------------------------------------------ velocidad
    def run(self):
        from app.speed_test.engine import run_speedtest
        self.g_down.set(None)
        self.g_up.set(None)
        for s in (self.s_ping, self.s_jit, self.s_loss):
            s.set("—")
        self.spark.clear()
        self.live.show()
        self.result.hide()
        self.checks.hide()
        self._enable(False)
        self.task.run(run_speedtest, float(config.get("speedtest_duration_s") or 8), on_result=self._done, on_partial=self._partial,
                      on_error=lambda m: self._say("No se pudo medir", m, "bad"))

    def _say(self, *a):
        self.result.set(*a)
        self.result.show()

    def _partial(self, d):
        pal = theme.current()
        if "mbps" in d:
            down = d["phase"] == "Descarga"
            self.spark.color = pal.primary if down else pal.success
            self.spark.push(d["mbps"])
            (self.g_down if down else self.g_up).set(d["mbps"], self.spark.color)
        if "ping" in d:
            self.s_ping.set(_f(d["ping"], " ms"))
            self.s_jit.set(_f(d["jitter"], " ms"))

    def _done(self, r):
        pal = theme.current()
        self.g_down.set(r.download_mbps, pal.primary)
        self.g_up.set(r.upload_mbps, pal.success)
        self.s_ping.set(_f(r.ping_ms, " ms"), "ok" if (r.ping_ms or 999) < 60 else "warn")
        self.s_jit.set(_f(r.jitter_ms, " ms"), "ok" if (r.jitter_ms or 999) < 20 else "warn")
        self.s_loss.set(_f(r.loss_pct, " %"), "ok" if (r.loss_pct or 0) < 1 else "bad")
        if r.download_mbps is None and r.upload_mbps is None:
            self._say("No se pudo medir", "\n".join(r.errors) or "No hay internet.", "bad")
        else:
            self._say(f"Baja a {_f(r.download_mbps)} y sube a {_f(r.upload_mbps)} Mbps",
                      " · ".join(x for x in (r.isp, r.server) if x) + ("\n" + "\n".join(r.errors) if r.errors else ""),
                      "warn" if r.errors else "ok")
        self._history()

    # ------------------------------------------------------------ conexión
    def run_net(self):
        from app.diagnostics.advice import advise_net
        from app.diagnostics.connectivity import run_connectivity
        self.result.hide()
        self.checks.hide()
        self._enable(False)

        def done(checks):
            a = advise_net(checks)
            self._say(a.title, a.text, a.tone)
            self.checks.clear()
            for c in checks:
                icon, color = ("mdi6.check-bold", "green") if c.ok else ("mdi6.close-thick", "red") if c.ok is False else (
                    "mdi6.help", "orange")
                self.checks.add(Row(NAMES.get(c.name, c.name.replace("Conexión externa", "Salida a internet")), c.detail, icon, color,
                                    wrap=True))
            self.checks.show()
        self.task.run(run_connectivity, on_result=done, on_error=lambda m: notify("error", "No se pudo revisar", m))
