"""No imprime: revisa la impresora, dice qué pasa en palabras simples y ofrece el arreglo."""
from __future__ import annotations

from app.core import config
from app.core.tasks import run_task
from app.core.validation import ValidationError, validate_ipv4

from ..bus import bus, notify
from ..devices import is_virtual_printer
from ..dialogs import fix_queue, need_admin, printer_form, run_action, run_test_print, status_tone
from ..ios import AdaptiveBox, Group, Notice, Row, big_button, field, hero_button
from ..widgets import TaskPanel, confirm
from .base import BasePage

TONE = {"OK": ("mdi6.check-bold", "green"), "ERROR": ("mdi6.close-thick", "red"),
        "DESCONECTADO": ("mdi6.close-thick", "red"), "NO_DISPONIBLE": ("mdi6.information-variant", "gray"),
        "NO_COMPATIBLE": ("mdi6.information-variant", "gray"), "INDETERMINADO": ("mdi6.help", "orange")}


def _queues(_ctx):
    from app.platform import printer_backend
    return printer_backend().list_printers()


class DiagnosticsPage(BasePage):
    key = "diagnostics"
    title = "No imprime"
    hint = "Elige la impresora: te digo qué tiene y cómo se arregla."
    icon = "mdi6.wrench"
    color = "orange"

    def __init__(self):
        super().__init__()
        bar = AdaptiveBox(480)
        self.ip = field("O escribe su IP: 192.168.1.240", "", self.run_ip)
        self.ip.setMinimumHeight(50)
        self.ip.setAccessibleName("IP de la impresora")
        bar.add(self.ip, 1)
        self.go = hero_button("Revisar", "mdi6.magnify", self.run_ip)
        bar.add(self.go)
        self.hero.add(bar)
        self.task = TaskPanel()
        self.task.finished.connect(lambda: self.go.setEnabled(True))
        self.add(self.task)
        self.result = Notice()
        self.result.hide()
        self.add(self.result)
        self.fixes = Group("Cómo arreglarlo")
        self.fixes.hide()
        self.add(self.fixes)
        self.btns = AdaptiveBox(480)
        self.b_test = big_button("Imprimir prueba", "Primary", "mdi6.printer-check", self.test)
        self.b_again = big_button("Revisar otra vez", "", "mdi6.refresh", lambda: self.run())
        self.btns.add(self.b_test, 1)
        self.btns.add(self.b_again, 1)
        self.btns.hide()
        self.add(self.btns)
        self.pick = Group("¿Cuál no imprime?")
        self.add(self.pick)
        self.checks = Group("Lo que revisé")
        self.checks.hide()
        self.add(self.checks)
        other = Group("Otras soluciones")
        other.add(Row("Reiniciar servicio de impresión", "Arregla cuando ninguna imprime", "mdi6.restart", "teal",
                      on_click=self.spooler))
        other.add(Row("Revisar internet", "Router, DNS y velocidad", "mdi6.web", "pink",
                      on_click=lambda: bus.navigate.emit("speedtest")))
        self.add(other)
        self.end()
        self.cur: tuple[str, int, str] | None = None        # ip, puerto, nombre
        self.queues: list = []

    def on_show(self):
        super().on_show()
        run_task(_queues, on_result=self._fill, on_error=lambda m: notify("error", "No se pudieron leer las impresoras", m))

    def _fill(self, printers):
        self.queues = printers
        self.pick.clear()
        real = [p for p in printers if not is_virtual_printer(p.name, p.driver)]
        for p in sorted(real, key=lambda x: (status_tone(x.status) == "ok", x.name.lower())):
            tone = status_tone(p.status)
            self.pick.add(Row(p.name, p.ip or "Sin IP (USB)", "mdi6.printer",
                              {"ok": "green", "warn": "orange", "bad": "red"}.get(tone, "gray"),
                              value="" if tone == "ok" else p.status, tone=tone,
                              on_click=lambda x=p: self.choose(x)))
        if not real:
            self.pick.add(Row("No hay ticketeras en esta PC", "Pulsa para buscarlas e instalarlas", "mdi6.magnify", "green",
                              on_click=lambda: bus.navigate.emit("setup")))

    # ------------------------------------------------------------ revisar
    def choose(self, p):
        self.preset(p.ip or "", p.port or 9100, p.name)

    def preset(self, ip: str, port: int, queue: str):
        self.cur = (ip, port or 9100, queue or "")
        self.ip.setText(ip)
        self.run()

    def run_ip(self):
        try:
            ip = validate_ipv4(self.ip.text())
        except ValidationError:
            notify("warning", "Escribe una IP completa", "O toca una impresora de la lista")
            self.ip.setFocus()
            return
        q = next((p for p in self.queues if p.ip == ip), None)
        self.preset(ip, (q.port if q else 9100) or 9100, q.name if q else "")

    def run(self):
        if not self.cur or self.task.busy:
            return
        ip, port, name = self.cur
        for w in (self.fixes, self.checks, self.btns):
            w.hide()
        self.task.calm()
        self.go.setEnabled(False)
        self.result.set(f"Revisando {name or ip}…", "Tarda unos segundos.", "info")
        self.result.show()
        self.scroll.verticalScrollBar().setValue(0)
        if ip:
            from app.diagnostics.printer_diag import diagnose
            self.task.run(diagnose, ip, port, name or None, bool(config.get("escpos_status_enabled")), True,
                          on_result=self._show, on_error=self._err)
        else:
            self.task.run(self._usb, name, on_result=self._show, on_error=self._err)

    @staticmethod
    def _usb(ctx, name):
        """Impresoras sin IP (USB): solo se puede revisar lo que sabe Windows / macOS."""
        from app.diagnostics.printer_diag import ERROR, INDETERMINADO, OK, Check
        from app.platform import printer_backend
        b = printer_backend()
        ctx.progress(30, "Leyendo la impresora…")
        sp = b.spooler_status()
        out = [Check("Sistema", "Servicio de impresión", OK if sp.ok else ERROR, sp.message)]
        p = b.get_printer(name)
        if not p:
            out.append(Check("Sistema", "Cola de impresión", ERROR, f"'{name}' no existe en el sistema"))
        else:
            out.append(Check("Sistema", "Cola de impresión", OK if p.enabled else ERROR, p.status))
            if p.jobs:
                out.append(Check("Sistema", "Trabajos en cola", INDETERMINADO, f"{p.jobs} en cola"))
        return {"checks": out, "overall": ""}

    def _err(self, m):
        self.result.set("No pude terminar la revisión", m, "bad")
        self.btns.show()

    def _show(self, res):
        from app.diagnostics.advice import FIXES, advise
        from app.diagnostics.printer_diag import LABELS
        ip, _port, name = self.cur
        a = advise(res["checks"], name)
        self.result.set(a.title, (f"{name or ip}: " if a.tone == "ok" else "") + a.text, a.tone)
        self.fixes.clear()
        for p in a.problems:
            icon, color = ("mdi6.close-thick", "red") if p.tone == "bad" else ("mdi6.alert", "orange")
            if len(a.problems) > 1:
                self.fixes.add(Row(p.title, p.text, icon, color, wrap=True))
            if p.fix:
                self.fixes.add(Row(FIXES[p.fix], "", "mdi6.auto-fix", "blue", title_tone="info",
                                   on_click=lambda k=p.fix: self.fix(k)))
        self.fixes.setVisible(bool(self.fixes.rows))
        self.b_test.setVisible(bool(name or ip))
        self.btns.show()
        self.checks.clear()
        order = {"ERROR": 0, "DESCONECTADO": 0, "INDETERMINADO": 1, "OK": 2}
        for c in sorted(res["checks"], key=lambda c: order.get(c.status, 3)):
            icon, color = TONE[c.status]
            self.checks.add(Row(c.name, c.detail or LABELS[c.status], icon, color, wrap=True))
        self.checks.show()

    # ------------------------------------------------------------ arreglar
    def fix(self, k: str):
        ip, port, name = self.cur
        if k == "find":
            bus.navigate.emit("setup")
        elif k == "install":
            printer_form(self, ip=ip, port=port, name=name)
        elif k == "edit":
            q = next((p for p in self.queues if p.name == name), None)
            if q and printer_form(self, q):
                self.run_again()
        elif k == "restart_spooler":
            self.spooler(again=True)
        elif not need_admin(self):
            from app.printers.manager import PrinterManager
            if k == "clear_queue":
                if confirm(self, "Quitar trabajos atascados", f"Se cancela lo que esté esperando en {name}.",
                           ok_text="Quitar trabajos"):
                    run_action(self, "Trabajos quitados", fix_queue, name, on_ok=self.run_again)
            elif k == "resume_queue":
                run_action(self, "Impresora reactivada", PrinterManager().restart_queue, name, on_ok=self.run_again)

    def run_again(self):
        bus.data_changed.emit("printers")
        self.run()

    def spooler(self, again: bool = False):
        if need_admin(self):
            return
        if again or confirm(self, "Reiniciar servicio de impresión", "Las impresoras de esta PC paran unos segundos.",
                            ok_text="Reiniciar"):
            from app.printers.manager import PrinterManager
            run_action(self, "Servicio reiniciado", PrinterManager().restart_spooler,
                       on_ok=self.run_again if self.cur else None)

    def test(self):
        ip, port, name = self.cur
        run_test_print(self, name or ip, "escpos" if name else "direct", ip, port)
