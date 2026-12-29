"""Hojas de impresoras: alta, edición, opciones y prueba de impresión."""
from __future__ import annotations

import webbrowser

from PySide6.QtGui import QGuiApplication, QIntValidator

from app.core.platform_info import IS_WINDOWS, is_admin
from app.core.tasks import run_task
from app.core.validation import ValidationError, suggest_cups_name, validate_ipv4, validate_port, validate_printer_name
from app.platform.base import DriverRef

from .bus import bus, notify
from .devices import is_printer, is_virtual_printer, look
from .ios import Combo, FieldRow, Group, Notice, Row, Sheet, big_button, field, guard, mark_invalid
from .widgets import TaskPanel, confirm, info_dialog


def need_admin(parent) -> bool:
    """True si falta ser administrador en Windows (y ofrece reiniciar como tal)."""
    if not IS_WINDOWS or is_admin():
        return False
    win = parent.window()
    if hasattr(win, "_elevate"):
        win._elevate()
    else:
        info_dialog(parent, "Hace falta ser administrador", "Abre eREDES con clic derecho → Ejecutar como administrador.",
                    kind="warning")
    return True


# ---------------------------------------------------------------- controladores
def load_drivers(_ctx=None) -> list[tuple[str, str, DriverRef]]:
    """[(nombre, detalle, DriverRef)]: los de tu biblioteca primero, luego los del sistema."""
    from app.drivers.library import DriverLibrary
    from app.platform import printer_backend
    from app.printers.batch import driver_ref
    from app.printers.manager import package_driver_choices
    out, seen = [], set()
    lib = DriverLibrary()
    for m in lib.manufacturers():
        for mo in lib.models(m["id"]):
            if not mo["n_packages"]:
                continue
            for ref, _lbl, ok, _why in package_driver_choices(lib, mo["id"]):
                if ok and ref is not None:
                    name = ref.label or ref.ref
                    seen.add(name.lower())
                    out.append((name, f"Tu biblioteca · {m['name']} {mo['name']}", ref))
    for d in printer_backend().list_drivers():
        if d.name.lower() not in seen:
            out.append((d.name, "Instalado en esta PC" if d.kind != "inbox" else "Incluido en Windows", driver_ref(d)))
    return out


def auto_driver(vendor: str = "", model: str = "") -> DriverRef | None:
    """El controlador más seguro para una ticketera (lo elige eREDES)."""
    from app.platform import printer_backend
    from app.printers.batch import default_driver, driver_ref
    d = default_driver(printer_backend().list_drivers(), vendor, model)
    return driver_ref(d) if d else None


def pick_driver(parent) -> tuple[str, DriverRef | None] | None:
    """Lista de controladores con buscador. Devuelve (nombre, ref); ref None = automático. None = cancelado."""
    s = Sheet(parent, "Elegir controlador", 560)
    out: list = []

    def take(name, ref):
        out.append((name, ref))
        s.accept()
    g0 = Group()
    g0.add(Row("Automático", "Recomendado: eREDES elige el que funciona", "mdi6.check-bold", "green",
               on_click=lambda: take("Automático", None)))
    s.add(g0)
    q = field("Buscar controlador")
    s.add(q)
    g = Group(footer="Cargando controladores…")
    s.add(g)
    data: list = []

    def render():
        g.clear()
        words = q.text().lower().split()
        hits = [d for d in data if all(w in (d[0] + d[1]).lower() for w in words)]
        for name, sub, ref in hits[:40]:
            g.add(Row(name, sub, on_click=lambda n=name, r=ref: take(n, r)))
        g.set_footer("No hay ninguno con ese nombre. Puedes agregarlo en Drivers." if not hits else
                     f"Hay {len(hits)}. Escribe para encontrarlo más rápido." if len(hits) > 40 else
                     "¿No está? Agrégalo en la pantalla Drivers.")

    def loaded(d):
        data.extend(d)
        render()
    q.textChanged.connect(lambda _t: data and render())
    run_task(load_drivers, on_result=guard(s, loaded),
             on_error=guard(s, lambda m: g.set_footer(f"No se pudieron leer: {m}")))
    s.exec()
    return out[0] if out else None


# ---------------------------------------------------------------- alta y edición
class PrinterForm(Sheet):
    def __init__(self, parent, printer=None, ip: str = "", port: int = 9100, name: str = ""):
        super().__init__(parent, "Editar impresora" if printer else "Agregar impresora", 540)
        from app.printers.batch import COMMON_NAMES
        self.printer = printer
        self.driver: DriverRef | None = None
        self.created = ""
        g = Group()
        self.name = Combo(editable=True)
        self.name.addItems(["", *COMMON_NAMES])
        self.name.setEditText(printer.name if printer else name)
        self.name.lineEdit().setPlaceholderText("COCINA")
        self.name.lineEdit().textChanged.connect(lambda _t: mark_invalid(self.name, False))
        self.ip = field("192.168.1.240", printer.ip if printer else ip, self.submit)
        self.ip.textChanged.connect(lambda _t: mark_invalid(self.ip, False))
        self.port = field("9100", str((printer.port if printer else port) or 9100), self.submit)
        self.port.setValidator(QIntValidator(1, 65535, self.port))
        g.add(FieldRow("Nombre", self.name))
        g.add(FieldRow("IP", self.ip))
        g.add(FieldRow("Puerto", self.port))
        self.drv_row = g.add(Row("Controlador", (printer.driver or "Sin cambios") if printer else
                                 "Automático (recomendado)", on_click=self._driver))
        self.add(g)
        self.notice = Notice()
        self.notice.hide()
        self.add(self.notice)
        self.task = TaskPanel()
        self.add(self.task)
        self.ok = self.add_button(big_button("Guardar" if printer else "Agregar impresora", "Primary", None, self.submit))

    def busy(self):
        return self.task.busy

    def _driver(self):
        if self.task.busy:
            return
        r = pick_driver(self)
        if r:
            self.driver = r[1]
            self.auto = r[1] is None
            self.drv_row.set(subtitle="Automático (recomendado)" if r[1] is None else r[0])

    def say(self, title, text="", tone="bad"):
        self.notice.set(title, text, tone)
        self.notice.show()

    def submit(self):
        if self.task.busy:
            return
        if self.created:
            self.accept()
            return
        self.notice.hide()
        raw = self.name.currentText().strip()
        name = raw if IS_WINDOWS else suggest_cups_name(raw)
        for w, check, val in ((self.name, validate_printer_name, name), (self.ip, validate_ipv4, self.ip.text()),
                              (self.port, validate_port, self.port.text() or 0)):
            try:
                check(val)
            except ValidationError as e:
                mark_invalid(w, True)
                w.setFocus()
                self.say("Revisa este dato", str(e), "warn")
                return
        if need_admin(self):
            return
        ip, port = validate_ipv4(self.ip.text()), validate_port(self.port.text())
        self.name.setEditText(name)
        self.ok.setEnabled(False)
        if self.printer:
            self._edit(name, ip, port)
        else:
            self._create(name, ip, port, False, False)

    def _fail(self, m: str):
        self.ok.setEnabled(True)
        self.say("No se pudo", m)

    def _create(self, name, ip, port, skip, confirmed):
        from app.printers.manager import PrinterManager

        def work(ctx):
            drv = self.driver or auto_driver()
            if drv is None:
                raise RuntimeError("No hay ningún controlador disponible. Agrega uno en Drivers.")
            return PrinterManager().create(ctx, name, drv, ip, port, skip, confirmed)

        def done(r):
            if r.ok:
                self.created = name
                self.ok.setEnabled(True)
                self.ok.setText("Listo")
                self.say(f"{name} quedó instalada", "Imprime una prueba para confirmar que sale papel.", "ok")
                self.foot.insertWidget(0, big_button("Imprimir prueba", "Primary", "mdi6.printer-check",
                                                     lambda: run_test_print(self, name)))
                self.ok.setObjectName("")
                self.ok.style().polish(self.ok)
                for w in (self.name, self.ip, self.port, self.drv_row):
                    w.setEnabled(False)
                bus.data_changed.emit("printers")
                return
            bad = next((s for s in r.steps if s.status == "error"), None)
            if bad and bad.name == "Comprobar conexión" and not skip:
                if confirm(self, "La impresora no responde", f"No hay conexión con {ip}. ¿Está prendida y con cable?<br>"
                           "Puedes agregarla igual y probarla después.", ok_text="Agregar igual"):
                    self._create(name, ip, port, True, confirmed)
                    return
            elif "confirmación del técnico" in r.message and not confirmed:
                if confirm(self, "Driver sin firma", "Este driver no tiene firma digital verificada.", r.message,
                           danger=True, ok_text="Instalar igual", require_check="Confío en el origen de este driver"):
                    self._create(name, ip, port, skip, True)
                    return
            self._fail(r.message)
        # la tarea anterior debe terminar antes de lanzar el reintento
        self._launch(work, done)

    def _launch(self, work, done):
        def later(res):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(30, guard(self, lambda: done(res)))
        self.task.run(work, on_result=guard(self, later), on_error=guard(self, self._fail), cancellable=False)

    def _edit(self, name, ip, port, confirmed=False):
        from app.printers.manager import PrinterManager
        p = self.printer
        want_driver = self.driver is not None or getattr(self, "auto", False)

        def work(ctx):
            m, out = PrinterManager(), []
            if want_driver:
                ctx.progress(20, "Cambiando controlador…")
                drv = self.driver or auto_driver()
                if drv and drv.ref != p.driver and (drv.label or drv.ref) != p.driver:
                    out.append(m.change_driver(p.name, drv, confirmed))
            if ip != p.ip or port != (p.port or 9100):
                ctx.progress(50, "Cambiando la IP…")
                out.append(m.change_address(p.name, ip, port))
            if name != p.name:
                ctx.progress(80, "Cambiando el nombre…")
                out.append(m.rename(p.name, name))
            return out

        def done(res):
            self.ok.setEnabled(True)
            bus.data_changed.emit("printers")
            bad = [r for r in res if not r.ok]
            if bad:
                if any(r.data.get("needs_confirmation") for r in bad) and not confirmed:
                    if confirm(self, "Driver sin firma", "Este driver no tiene firma digital verificada.", bad[0].detail,
                               danger=True, ok_text="Instalar igual", require_check="Confío en el origen de este driver"):
                        self.ok.setEnabled(False)
                        self._edit(name, ip, port, True)
                        return
                self.say("No se pudo cambiar todo", "\n".join(f"{r.message} {r.detail}".strip() for r in bad))
                return
            notify("ok" if res else "info", "Cambios guardados" if res else "No había nada que cambiar", name)
            self.accept()
        self._launch(work, done)


def printer_form(parent, printer=None, ip: str = "", port: int = 9100, name: str = "") -> str:
    """Abre el formulario. Devuelve el nombre de la impresora creada o editada ('' si se canceló)."""
    f = PrinterForm(parent, printer, ip, port, name)
    r = f.exec()
    return f.created or (f.name.currentText() if r else "")


# ---------------------------------------------------------------- prueba de impresión
def run_test_print(parent, name: str, mode: str = "escpos", ip: str = "", port: int = 9100) -> None:
    """Imprime una prueba y pregunta si salió el papel. mode: escpos | system | direct."""
    from app.printers.manager import PrinterManager

    class _S(Sheet):
        def busy(self):
            return panel.busy
    s = _S(parent, f"Prueba en {name}", 460)
    n = Notice("Enviando…", "Mira la impresora: debe salir el papel.", "info")
    s.add(n)
    panel = TaskPanel()
    s.add(panel)

    def work(ctx):
        ctx.progress(30, "Enviando a la impresora…")
        m = PrinterManager()
        return m.test_print_direct(name, ip, port) if mode == "direct" else m.test_print_os(name, mode == "escpos")

    def answer(ok: bool):
        PrinterManager().record_physical_result(name, ok)
        s.accept()
        if ok:
            notify("ok", f"{name} funciona")
        else:
            bus.diagnose_printer.emit(ip, port, name)

    def done(r):
        if r.ok:
            n.set("¿Salió el papel?", "El trabajo se envió bien a la impresora.", "info")
            s.add_button(big_button("Sí, salió", "Primary", "mdi6.check-bold", lambda: answer(True)))
            s.add_button(big_button("No salió nada", "", None, lambda: answer(False)))
        else:
            n.set("No se pudo imprimir", f"{r.message} {r.detail}".strip(), "bad")
            s.add_button(big_button("Revisar qué le pasa", "Primary", "mdi6.wrench", lambda: answer(False)))
        s.place()
    panel.run(work, on_result=guard(s, done), on_error=guard(s, lambda m: n.set("No se pudo imprimir", m, "bad")),
              cancellable=False)
    s.exec()


# ---------------------------------------------------------------- opciones de una impresora
def fix_queue(name: str):
    """Quita los trabajos atascados y deja la cola activa."""
    from app.printers.manager import PrinterManager
    m = PrinterManager()
    r = m.clear_queue(name)
    r2 = m.restart_queue(name)
    return r if not r.ok else r2


def run_action(parent, title: str, fn, *args, on_ok=None) -> None:
    """Ejecuta una acción corta con progreso y avisa el resultado."""
    class _S(Sheet):
        def busy(self):
            return panel.busy
    s = _S(parent, title, 420, closable=False)
    panel = TaskPanel()
    s.add(panel)
    res: list = []
    panel.finished.connect(lambda: s.done(1))
    panel.run(lambda _c: fn(*args), on_result=res.append, cancellable=False)
    s.exec()
    if not res:
        return
    r = res[0]
    if r.ok:
        notify("ok", title, r.message)
        if on_ok:
            on_ok()
    else:
        info_dialog(parent, "No se pudo", r.message, r.detail, "error")


def printer_sheet(parent, p) -> None:
    """Todo lo que se puede hacer con una impresora instalada."""
    from app.printers.manager import PrinterManager
    virtual = is_virtual_printer(p.name, p.driver)
    s = Sheet(parent, p.name, 500)
    act: list = []

    def go(k):
        act.append(k)
        s.accept()
    info = Group()
    if p.ip:
        info.add(Row("IP", value=f"{p.ip}" + (f" : {p.port}" if p.port and p.port != 9100 else "")))
    info.add(Row("Estado", value=p.status or "—", tone=status_tone(p.status)))
    if p.jobs:
        info.add(Row("Trabajos esperando", value=str(p.jobs), tone="warn"))
    info.add(Row("Controlador", p.driver or "No informado"))
    s.add(info)
    if not virtual:
        s.add(big_button("Imprimir ticket de prueba", "Primary", "mdi6.printer-check", lambda: go("test")))
    g = Group()
    if p.ip:
        g.add(Row("No imprime", "Buscar la falla y arreglarla", "mdi6.wrench", "orange", on_click=lambda: go("diag")))
    g.add(Row("Quitar trabajos atascados", "Vacía la cola y la reactiva", "mdi6.broom", "teal", on_click=lambda: go("queue")))
    g.add(Row("Cambiar nombre, IP o driver", "", "mdi6.pencil", "blue", on_click=lambda: go("edit")))
    g.add(Row("Imprimir página normal", "Para impresoras láser o de tinta", "mdi6.file-document", "indigo",
              on_click=lambda: go("page")))
    if p.ip:
        g.add(Row("Ping", "Ver si responde", "mdi6.pulse", "purple", on_click=lambda: go("ping")))
    g.add(Row("Eliminar de esta PC", "", "mdi6.delete", "red", on_click=lambda: go("del"), title_tone="bad"))
    s.add(g)
    s.exec()
    k = act[0] if act else ""
    changed = lambda: bus.data_changed.emit("printers")  # noqa: E731
    if k == "test":
        run_test_print(parent, p.name, "escpos", p.ip or "", p.port or 9100)
    elif k == "page":
        run_test_print(parent, p.name, "system", p.ip or "", p.port or 9100)
    elif k == "diag":
        bus.diagnose_printer.emit(p.ip, p.port or 9100, p.name)
    elif k == "ping":
        bus.ping_ips.emit([p.ip])
    elif k == "edit":
        printer_form(parent, p)
    elif k == "queue" and not need_admin(parent):
        if confirm(parent, "Quitar trabajos atascados", f"Se cancela lo que esté esperando en {p.name}.",
                   ok_text="Quitar trabajos"):
            run_action(parent, "Trabajos quitados", fix_queue, p.name, on_ok=changed)
    elif k == "del" and not need_admin(parent):
        if confirm(parent, f"¿Eliminar {p.name}?", "Se quita de esta PC. La impresora sigue en la red y puedes volver a "
                   "instalarla.", danger=True, ok_text="Eliminar"):
            run_action(parent, "Impresora eliminada", PrinterManager().remove, p.name, on_ok=changed)


def status_tone(status: str) -> str:
    t = (status or "").lower()
    if "lista" in t or "imprimiendo" in t:
        return "ok"
    if any(w in t for w in ("paus", "sin papel", "papel", "advert", "calent")):
        return "warn"
    return "bad" if t else "muted"


# ---------------------------------------------------------------- una IP cualquiera
class IpSheet(Sheet):
    """Qué hay en una IP y qué se puede hacer con ella."""

    def __init__(self, parent, ip: str, host=None):
        super().__init__(parent, ip, 500)
        self.ip = ip
        self.act = ""
        self.port_ = 9100
        self.n = Notice("Mirando qué hay ahí…", "", "info")
        self.add(self.n)
        self.slot = Group()
        self.slot.hide()
        self.add(self.slot)
        self.g = Group()
        self.add(self.g)
        self._actions(None)
        if host is not None:
            self._fill(host)
        else:
            from app.network.scanner import scan
            run_task(scan, [ip], on_result=guard(self, lambda r: self._fill(r["all"][0])),
                     on_error=guard(self, lambda m: self.n.set("No se pudo consultar", m, "bad")))

    def go(self, k):
        self.act = k
        self.accept()

    def _fill(self, h):
        icon, color, name = look(h.dev_type)
        self.port_ = next((p for p in (9100, 9101, 9102, 515, 631) if p in h.open_ports), 9100)
        if h.status == "En uso":
            t = f"{name}" + (f" · {h.installed_as}" if h.installed_as else "")
            self.n.set(t, h.reason or "", "ok" if is_printer(h.dev_type) else "info")
            self.slot.clear()
            for k, v in (("Fabricante", h.vendor), ("Nombre en la red", h.hostname), ("MAC", h.mac),
                         ("Puertos abiertos", h.ports_text),
                         ("Responde en", f"{h.rtt_ms:.0f} ms" if h.rtt_ms is not None else "")):
                if v:
                    self.slot.add(Row(k, value=v))
            self.slot.setVisible(bool(self.slot.rows))
        elif h.status == "Libre":
            self.n.set("Parece libre", "Nadie respondió en esta IP.", "ok")
        elif h.status == "Reservada":
            self.n.set("Impresora apagada o sin red", f"En esta PC la usa {h.installed_as or 'una impresora'}, pero no responde.",
                       "warn")
        else:
            self.n.set("Sin respuesta", "Está fuera de tu red: no se puede saber si está libre.", "warn")
        self._actions(h)

    def _actions(self, h):
        g = self.g
        g.clear()
        used = h is None or h.status in ("En uso", "Reservada")
        if h is not None and not used:
            g.add(Row("Ponérsela a una impresora", "Cambiar la IP de una impresora a esta", "mdi6.swap-horizontal-bold", "indigo",
                      on_click=lambda: self.go("assign")))
            g.add(Row("Confirmar que está libre", "Comprobación a fondo", "mdi6.shield-check", "green",
                      on_click=self._check))
        if used and (h is None or not h.installed_as):
            g.add(Row("Instalar como impresora", "", "mdi6.printer", "green", on_click=lambda: self.go("install")))
        if used:
            g.add(Row("Revisar por qué no imprime", "", "mdi6.wrench", "orange", on_click=lambda: self.go("diag")))
        if h is not None and any(p in h.open_ports for p in (80, 443, 8080)):
            self.web = ("https" if 443 in h.open_ports and 80 not in h.open_ports else "http") + f"://{h.ip}" + (
                ":8080" if not {80, 443} & set(h.open_ports) else "") + "/"
            g.add(Row("Abrir su página web", "", "mdi6.web", "blue", on_click=lambda: self.go("web")))
        g.add(Row("Ping continuo", "Avisa cuando responde", "mdi6.pulse", "purple", on_click=lambda: self.go("ping")))
        g.add(Row("Copiar la IP", "", "mdi6.content-copy", "gray", on_click=lambda: self.go("copy"), chevron=False))

    def _check(self):
        from app.network.scanner import check_ip_availability
        self.n.set("Comprobando a fondo…", "", "info")

        def done(r):
            tone, t = {"EN_USO": ("bad", "Está en uso"), "NO_CONFIRMADA": ("ok", "Se puede usar"),
                       "INDETERMINADA": ("warn", "No se puede confirmar")}[r.verdict]
            self.n.set(t, (r.evidence[-1] + " " if r.evidence else "") + (r.warnings[0] if r.warnings else ""), tone)
        run_task(lambda _c: check_ip_availability(self.ip), on_result=guard(self, done),
                 on_error=guard(self, lambda m: self.n.set("No se pudo comprobar", m, "bad")))


def ip_sheet(parent, ip: str, host=None) -> None:
    s = IpSheet(parent, ip, host)
    s.exec()
    port = s.port_
    if s.act == "assign":
        bus.assign_free_ip.emit(ip)
    elif s.act == "install":
        bus.new_printer.emit(ip, port)
    elif s.act == "diag":
        bus.diagnose_printer.emit(ip, port, "")
    elif s.act == "web":
        webbrowser.open(s.web)
    elif s.act == "ping":
        bus.ping_ips.emit([ip])
    elif s.act == "copy":
        QGuiApplication.clipboard().setText(ip)
        notify("ok", "IP copiada", ip)

