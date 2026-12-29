"""Instalar impresoras: las busca en la red, dice cuál es cuál y las instala con su nombre."""
from __future__ import annotations

import ipaddress

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from app.core.tasks import run_task
from app.core.validation import ValidationError, parse_target_range
from app.platform.base import DriverRef

from ..bus import bus, notify
from ..dialogs import auto_driver, need_admin, pick_driver, printer_form, run_test_print
from ..ios import (AdaptiveBox, Combo, ElideLabel, Group, Notice, Row, big_button, choose, field, hero_button,
                   mark_invalid, set_prop, squircle)
from ..widgets import TaskPanel, confirm, info_dialog
from .base import BasePage


def local_network(_ctx=None) -> tuple[str, list[str]]:
    """(red de esta PC en formato CIDR, nombres de impresoras ya instaladas)."""
    from app.network.interfaces import network_summary
    from app.platform import printer_backend
    p = network_summary().primary
    net = ""
    if p and p.ipv4:
        n = ipaddress.IPv4Network(f"{p.ipv4}/24", strict=False)
        if p.network and ipaddress.IPv4Network(p.network).num_addresses <= 1024:
            n = ipaddress.IPv4Network(p.network)
        net = str(n)
    try:
        names = [x.name for x in printer_backend().list_printers()]
    except Exception:  # noqa: BLE001 — sin servicio de impresión se puede buscar igual
        names = []
    return net, names


class PrinterCard(QFrame):
    """Una impresora encontrada: IP, nombre, controlador e Instalar."""

    def __init__(self, page: "SetupPage", c):
        super().__init__()
        from app.printers.batch import COMMON_NAMES
        self.setObjectName("Card")
        self.page, self.c = page, c
        self.driver: DriverRef | None = None
        self.done = bool(c.installed_as)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(12)
        h = QHBoxLayout()
        h.setSpacing(14)
        self.ic = QLabel()
        self.ic.setFixedSize(46, 46)
        self.ic.setPixmap(squircle("mdi6.printer", "gray" if self.done else "green", 46))
        h.addWidget(self.ic)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(ElideLabel(c.ip, "SectionTitle"))
        self.sub = ElideLabel(c.label + (f" · puerto {c.port}" if c.port != 9100 else ""), "RowSub")
        col.addWidget(self.sub)
        self.status = ElideLabel("")
        col.addWidget(self.status)
        h.addLayout(col, 1)
        v.addLayout(h)

        self.name = Combo(editable=True)
        self.name.addItems(["", *COMMON_NAMES])
        self.name.setEditText("")
        self.name.lineEdit().setPlaceholderText("Nombre: COCINA, BARRA…")
        self.name.setAccessibleName(f"Nombre para {c.ip}")
        self.name.lineEdit().textChanged.connect(lambda _t: (mark_invalid(self.name, False), page.update_all()))
        self.name.lineEdit().returnPressed.connect(self.install)
        self.drv = big_button("Driver automático", "", None, self._driver, "Cambiar el controlador", 44)
        self.fields = AdaptiveBox(520)
        self.fields.add(self.name, 3)
        self.fields.add(self.drv, 2)
        v.addWidget(self.fields)
        self.btns = AdaptiveBox(420)
        self.which = big_button("¿Cuál es?", "", "mdi6.numeric", self.identify,
                                "Imprime su número de IP en grande para saber cuál es", 48)
        self.btns.add(self.which, 1)
        self.go = big_button("Instalar", "Primary", "mdi6.check-bold", self.install, height=48)
        self.btns.add(self.go, 1)
        v.addWidget(self.btns)
        if self.done:
            self.lock(c.installed_as, f"Ya instalada como {c.installed_as}")
        else:
            self.say("Sin instalar en esta PC", "info")

    def say(self, text: str, tone: str = "muted"):
        self.status.setText(text)
        set_prop(self.status, "tone", tone)

    def lock(self, name: str, text: str, tone: str = "ok"):
        self.done, self.installed = True, name
        self.fields.hide()
        self.go.setText(" Imprimir prueba")
        self.go.setObjectName("")
        self.go.setIcon(self.which.icon())
        self.go.style().polish(self.go)
        self.ic.setPixmap(squircle("mdi6.printer-check", "blue", 46))
        self.say(text, tone)

    def _driver(self):
        r = pick_driver(self)
        if r:
            self.driver = r[1]
            self.drv.setText(self.drv.fontMetrics().elidedText(r[0], self.page.ELIDE, 220)
                             if r[1] else "Driver automático")
            self.drv.setToolTip(r[0])

    def identify(self):
        k = choose(self, f"¿Cuál es {self.c.ip}?", [
            ("Imprimir su número", "id", "mdi6.numeric", "green", f"Sale un papel con el {self.c.last_octet} en grande"),
            ("Imprimir su configuración", "self", "mdi6.file-document", "indigo",
             "El autotest de la propia ticketera: IP, Wi-Fi y MAC")])
        if k == "id":
            self.page.identify([self])
        elif k == "self":
            self.page.self_test(self)

    def install(self):
        if self.done:
            run_test_print(self, self.installed, "escpos", self.c.ip, self.c.port)
        else:
            self.page.install([self])

    def text(self) -> str:
        return self.name.currentText().strip()


class SetupPage(BasePage):
    from PySide6.QtCore import Qt as _Qt
    ELIDE = _Qt.ElideRight
    key = "setup"
    title = "Instalar impresoras"
    hint = "Ponles nombre y listo. Cada una saca un papel de prueba."
    icon = "mdi6.printer-pos"
    color = "green"

    def __init__(self):
        super().__init__()
        row = AdaptiveBox(480)
        self.net = field("192.168.1.0/24", "", self.find)
        self.net.setMinimumHeight(50)
        self.net.setAccessibleName("Red donde buscar")
        self.net.setToolTip("Red o rango donde buscar. Por ejemplo 192.168.1.0/24 o 192.168.1.200-250")
        row.add(self.net, 1)
        self.find_btn = hero_button("Buscar impresoras", "mdi6.magnify", self.find)
        row.add(self.find_btn)
        self.hero.add(row)
        self.task = TaskPanel()
        self.task.finished.connect(self.update_all)
        self.add(self.task)
        self.note = Notice()
        self.note.hide()
        self.add(self.note)
        self.all_box = AdaptiveBox(520)
        self.id_all = big_button("Imprimir número en todas", "", "mdi6.numeric", lambda: self.identify(self.pending()),
                                 "Cada impresora saca un papel con su IP para saber cuál es cuál")
        self.in_all = big_button("Instalar todas", "Primary", "mdi6.check-bold", lambda: self.install(self.named()))
        self.all_box.add(self.id_all, 1)
        self.all_box.add(self.in_all, 1)
        self.all_box.hide()
        self.add(self.all_box)
        self.list = QVBoxLayout()
        self.list.setSpacing(14)
        self.add(self.list)
        g = Group("¿No aparece?")
        g.add(Row("Tiene otra IP", "Viene de fábrica o de otro local", "mdi6.swap-horizontal-bold", "indigo",
                  on_click=lambda: bus.navigate.emit("recovery")))
        g.add(Row("Agregar a mano", "Escribir la IP yo mismo", "mdi6.plus", "blue", on_click=lambda: printer_form(self)))
        self.add(g)
        self.end()
        self.cards: list[PrinterCard] = []
        self.existing: list[str] = []
        self.update_all()

    def first_show(self):
        """Empieza a buscar apenas se abre: es lo que siempre se quiere hacer aquí."""
        def ready(r):
            net, self.existing = r
            if net and not self.net.text().strip():
                self.net.setText(net)
                self.find()
            elif not net:
                self._note("Esta PC no tiene red", "Conecta el cable o el Wi-Fi y vuelve a buscar.", "warn")
        run_task(local_network, on_result=ready, on_error=lambda m: self._note("No se pudo leer la red", m, "bad"))

    def _note(self, t, d="", tone="info"):
        self.note.set(t, d, tone)
        self.note.show()

    # ------------------------------------------------------------ estado
    def pending(self) -> list[PrinterCard]:
        return [c for c in self.cards if not c.done]

    def named(self) -> list[PrinterCard]:
        return [c for c in self.pending() if c.text()]

    def update_all(self):
        busy, pend, named = self.task.busy, self.pending(), self.named()
        self.find_btn.setEnabled(not busy)
        self.all_box.setVisible(len(pend) > 1)
        self.id_all.setEnabled(not busy)
        self.in_all.setEnabled(not busy and bool(named))
        self.in_all.setText(f" Instalar {len(named)}" if len(named) > 1 else " Instalar las que tengan nombre")
        for c in self.cards:
            for b in (c.which, c.go):
                b.setEnabled(not busy)

    # ------------------------------------------------------------ 1. buscar
    def find(self):
        if self.task.busy:
            return
        try:
            targets = parse_target_range(self.net.text().strip() or self.net.placeholderText())
        except ValidationError as e:
            notify("error", "Esa red no es válida", str(e))
            return
        from app.printers.batch import find_printers
        self.note.hide()
        self.task.run(find_printers, targets, on_result=self._found,
                      on_error=lambda m: self._note("No se pudo buscar", m, "bad"))
        self.update_all()

    def _found(self, res):
        for c in self.cards:
            self.list.removeWidget(c)
            c.hide()
            c.deleteLater()
        self.cards = [PrinterCard(self, c) for c in res["printers"]]
        self.cards.sort(key=lambda c: c.done)          # primero las que faltan instalar
        for c in self.cards:
            self.list.addWidget(c)
        n, new = len(self.cards), len(self.pending())
        if not n:
            self._note("No encontré impresoras", f"Hay {res['alive']} equipos en la red, pero ninguno es impresora. "
                       "Revisa que estén prendidas y con cable.", "warn")
        elif not new:
            self._note("Todo listo", "Todas las impresoras de la red ya están en esta PC.", "ok")
        else:
            self._note(f"Encontré {n} impresora{'s' * (n > 1)}",
                       "¿No sabes cuál es cuál? Pulsa «¿Cuál es?» y pregunta qué número salió en cada una.", "info")
        self.update_all()

    # ------------------------------------------------------------ 2. identificar
    def identify(self, cards):
        if not cards or self.task.busy:
            return
        from app.printers.batch import identify
        by = {c.c.ip: c for c in cards}

        def done(results):
            ok = 0
            for ip, good, msg in results:
                ok += good
                by[ip].say(f"Salió el número {by[ip].c.last_octet}" if good else f"No imprimió: {msg}", "ok" if good else "bad")
            if ok:
                notify("ok", "Pregunta qué número salió", "Escribe el nombre en la impresora de ese número")
            else:
                notify("error", "No imprimió", results[0][2])
        self.task.run(identify, [(c.c.ip, c.c.port) for c in cards], on_result=done)
        self.update_all()

    def self_test(self, card):
        if self.task.busy:
            return
        from app.printers.batch import self_test

        def done(r):
            if r[0]:
                card.say("Autotest enviado", "ok")
                notify("info", "Debe salir su hoja de configuración",
                       "Si no sale: apágala y préndela manteniendo el botón FEED")
            else:
                card.say(r[1], "bad")
        self.task.run(self_test, card.c.ip, card.c.port, on_result=done, cancellable=False)
        self.update_all()

    # ------------------------------------------------------------ 3. instalar
    def install(self, cards, confirmed: bool = False):
        if not cards or self.task.busy:
            return
        from app.printers.batch import InstallJob, check_names, clean_name, install_batch
        for c in cards:
            if not c.text():
                mark_invalid(c.name, True)
                c.name.setFocus()
                notify("warning", "Ponle un nombre primero", f"A la impresora {c.c.ip}")
                return
        names = [clean_name(c.text()) for c in cards]
        errs = check_names(names, self.existing)
        if errs:
            info_dialog(self, "Revisa los nombres", "\n".join(errs), kind="warning")
            return
        if need_admin(self):
            return
        if len(cards) > 1 and not confirmed and not confirm(
                self, f"Instalar {len(cards)} impresoras", "<br>".join(f"<b>{n}</b> · {c.c.ip}" for n, c in zip(names, cards)),
                ok_text="Instalar"):
            return
        by = {c.c.ip: c for c in cards}
        for c in cards:
            c.say("Instalando…", "info")
        info = [(n, c.driver, c.c) for n, c in zip(names, cards)]

        def work(ctx):
            jobs = []
            for n, drv, cand in info:
                d = drv or auto_driver(cand.vendor, cand.model)
                if d is None:
                    raise RuntimeError("No hay ningún controlador disponible. Agrega uno en Drivers.")
                jobs.append(InstallJob(n, d, cand.ip, cand.port))
            return install_batch(ctx, jobs, confirmed=confirmed)

        def partial(item):
            o = item[1]
            c = by.get(o.ip)
            if c and o.created:
                c.lock(o.name, f"{o.name} instalada" + (" · prueba enviada" if o.printed else " · la prueba no salió"),
                       "ok" if o.printed else "warn")
            elif c:
                c.say(o.message, "bad")

        def done(results):
            made = [o for o in results if o.created]
            bad = [o for o in results if not o.created]
            self.existing += [o.name for o in made]
            if made:
                bus.data_changed.emit("printers")
            unsigned = [by[o.ip] for o in bad if "confirmación del técnico" in o.message]
            if unsigned and not confirmed:
                from PySide6.QtCore import QTimer
                QTimer.singleShot(40, lambda: confirm(
                    self, "Driver sin firma", "Este driver no tiene firma digital verificada.", unsigned and bad[0].message,
                    danger=True, ok_text="Instalar igual", require_check="Confío en el origen de este driver")
                    and self.install(unsigned, True))
                return
            if bad:
                info_dialog(self, "No se pudo instalar", "\n".join(f"{o.name}: {o.message}" for o in bad), kind="error")
            elif made:
                notify("ok", ", ".join(o.name for o in made) + (" instalada" if len(made) == 1 else " instaladas"),
                       "Confirma que salió el papel de prueba")

        def err(m):
            for c in cards:
                c.say("No se instaló", "bad")
            info_dialog(self, "No se pudo instalar", m, kind="error")
        self.task.run(work, on_partial=partial, on_result=done, on_error=err)
        self.update_all()
