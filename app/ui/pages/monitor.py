"""Esta PC: procesador, memoria, disco, procesos y datos del equipo en tiempo real."""
from __future__ import annotations

from PySide6.QtCore import QTimer

from app.core.tasks import run_task

from ..ios import AutoGrid, Group, Row, Segmented
from ..widgets import Card, Sparkline, StatTile
from .base import BasePage


def _snap(_ctx):
    from app.system_monitor import monitor
    return monitor.snapshot()


def _static(_ctx):
    from app.system_monitor import monitor
    return {"info": monitor.system_info(), "smart": monitor.smart_status(), "services": monitor.services_summary()}


class MonitorPage(BasePage):
    key = "monitor"
    title = "Esta PC"
    hint = "Cómo está el equipo ahora mismo."
    icon = "mdi6.laptop"
    color = "gray"

    def __init__(self):
        super().__init__()
        g = AutoGrid(165, 14, 4)
        self.c_cpu = g.add(StatTile("Procesador", "mdi6.cpu-64-bit", "blue"))
        self.c_ram = g.add(StatTile("Memoria", "mdi6.memory", "purple"))
        self.c_disk = g.add(StatTile("Disco", "mdi6.harddisk", "orange"))
        self.c_tmp = g.add(StatTile("Temperatura", "mdi6.thermometer", "red"))
        self.add(g)
        ch = AutoGrid(300, 14, 2)
        cc, rc = Card("Procesador"), Card("Memoria")
        self.sp_cpu, self.sp_ram = Sparkline(60, 100, "#4A84BD"), Sparkline(60, 100, "#8B79B3")
        cc.add(self.sp_cpu)
        rc.add(self.sp_ram)
        ch.add(cc)
        ch.add(rc)
        self.add(ch)
        self.seg = Segmented(["Usan más procesador", "Usan más memoria"])
        self.seg.changed.connect(lambda _i: self._procs())
        self.add(self.seg)
        self.procs = Group()
        self.rows = [self.procs.add(Row("—", value="")) for _ in range(8)]
        self.add(self.procs)
        self.disks = Group("Discos")
        self.add(self.disks)
        self.info = Group("Datos del equipo")
        self.info.add(Row("Leyendo…"))
        self.add(self.info)
        self.end()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self._busy = False
        self.s = None
        self._dsig = None

    def first_show(self):
        run_task(_static, on_result=self._static)

    def on_show(self):
        super().on_show()
        self._tick()
        self.timer.start(2000)

    def on_hide(self):
        self.timer.stop()

    def _tick(self):
        if not self._busy:
            self._busy = True
            run_task(_snap, on_result=self._apply, on_finished=lambda: setattr(self, "_busy", False))

    def _apply(self, s):
        from app.system_monitor.monitor import fmt_bytes
        self.s = s
        self.c_cpu.set(f"{s.cpu_percent:.0f}%", "bad" if s.cpu_percent > 85 else "", f"{s.cores_logical} núcleos")
        self.c_ram.set(f"{s.mem_percent:.0f}%", "bad" if s.mem_percent > 90 else "", f"{fmt_bytes(s.mem_available)} libres")
        d = s.disks[0] if s.disks else None
        if d:
            self.c_disk.set(f"{d['percent']:.0f}%", "bad" if d["percent"] > 92 else "", f"{fmt_bytes(d['free'])} libres")
        deg = "°" in s.temperature
        self.c_tmp.set(s.temperature if deg else "—", "", "" if deg else "No la informa")
        self.sp_cpu.push(s.cpu_percent)
        self.sp_ram.push(s.mem_percent)
        self._procs()
        sig = [(x["mount"], round(x["percent"])) for x in s.disks]
        if sig != self._dsig:
            self._dsig = sig
            self.disks.clear()
            for x in s.disks:
                self.disks.add(Row(x["mount"], f"{fmt_bytes(x['free'])} libres de {fmt_bytes(x['total'])}", "mdi6.harddisk", "orange",
                                   value=f"{x['percent']:.0f}%", tone="bad" if x["percent"] > 92 else ""))

    def _procs(self):
        from app.system_monitor.monitor import fmt_bytes
        if not self.s:
            return
        cpu = self.seg.index == 0
        top = self.s.top_cpu if cpu else self.s.top_mem
        for i, r in enumerate(self.rows):
            p = top[i] if i < len(top) else None
            r.set(title=p["name"] if p else "—", value="" if not p else f"{p['cpu']:.0f}%" if cpu else fmt_bytes(p["mem"]))

    def _static(self, d):
        self.info.clear()
        for k, v in {**d["info"], **d["services"]}.items():
            self.info.add(Row(str(k), str(v) if v not in (None, "") else "—", wrap=True))
        for x in d["smart"]:
            ok = x["status"].lower().startswith(("verified", "healthy", "ok"))
            self.info.add(Row(f"Salud del disco {x['disk']}", f"{x['name']} · {x['status']}", wrap=True, value="Bien" if ok else "Revisar",
                              tone="ok" if ok else "warn"))
