"""Cambiar la IP de una impresora en 3 pasos: cuál, qué IP y cambiarla. También encuentra las de otra red."""
from __future__ import annotations

import ipaddress

from PySide6.QtGui import QGuiApplication

from app.core import config
from app.core.tasks import run_task
from app.core.validation import ValidationError, parse_target_range, validate_ipv4, validate_netmask

from ..bus import bus, notify
from ..dialogs import need_admin, printer_form, run_action
from ..ios import AdaptiveBox, Combo, FieldRow, Group, Notice, Row, Sheet, big_button, choose, field, hero_button, label, mark_invalid
from ..widgets import TaskPanel, confirm, info_dialog
from .base import BasePage
from .setup import local_network

FACTORY = {"192.168.192.0/24": "Epson de fábrica", "192.168.123.0/24": "Xprinter y parecidas de fábrica",
           "192.168.1.0/24": "Red muy común", "192.168.0.0/24": "Red muy común"}


def _find(ctx, targets):
    """Impresoras visibles: las que se anuncian solas (Bonjour) + las que responden en la red."""
    from app.network import mdns
    from app.printers.batch import find_printers
    ctx.progress(3, "Escuchando a las impresoras…")
    out: dict[str, tuple[str, str]] = {}
    try:
        for d in mdns.discover(3):
            out[d.ip] = (d.txt.get("ty") or d.txt.get("product", "").strip("()") or ", ".join(sorted(d.names))[:50],
                         "") if (set(d.ports) & {9100, 515, 631}) else None
    except OSError:
        pass
    out = {k: v for k, v in out.items() if v}
    if targets:
        for c in find_printers(ctx, targets)["printers"]:
            out[c.ip] = (c.label, c.installed_as)
    return sorted(((ip, *v) for ip, v in out.items()), key=lambda x: ipaddress.IPv4Address(x[0]))


class IpRecoveryPage(BasePage):
    key = "recovery"
    title = "Cambiar IP"
    hint = "Encuentra la impresora, aunque sea de otra red, y ponle la IP que quieras."
    icon = "mdi6.swap-horizontal-bold"
    color = "indigo"

    def __init__(self):
        super().__init__()
        bar = AdaptiveBox(560)
        self.b_find = hero_button("Buscar en mi red", "mdi6.magnify", self.find)
        self.b_lost = hero_button("No aparece, buscar en otra red", "mdi6.radar", self.lost, solid=False)
        bar.add(self.b_find, 1)
        bar.add(self.b_lost, 1)
        self.hero.add(bar)
        self.task = TaskPanel()
        self.task.finished.connect(self._idle)
        self.add(self.task)
        # ---- red temporal activa
        self.temp = Notice("", "", "warn")
        self.temp.lay.addWidget(big_button("Dejar la red como estaba", "Primary", "mdi6.restore", self.restore))
        self.temp.hide()
        self.add(self.temp)
        # ---- 1
        self.g1 = Group("1. ¿Qué impresora?")
        self.cur_ip = field("IP que tiene ahora")
        self.cur_ip.textChanged.connect(lambda _t: mark_invalid(self.cur_ip, False))
        self.add(self.g1)
        self.found: list = []
        # ---- 2
        g2 = Group("2. ¿Qué IP le pongo?")
        self.new_ip = field("192.168.1.240")
        self.new_ip.textChanged.connect(lambda _t: mark_invalid(self.new_ip, False))
        self.mask = field("255.255.255.0", "255.255.255.0")
        self.gw = field("192.168.1.1")
        g2.add(FieldRow("IP nueva", self.new_ip))
        g2.add(Row("Buscar una IP libre", "eREDES elige una que nadie use", "mdi6.auto-fix", "green", on_click=self.suggest,
                   chevron=False))
        g2.add(FieldRow("Máscara", self.mask))
        g2.add(FieldRow("Router", self.gw))
        self.add(g2)
        # ---- 3
        g3 = Group("3. Cambiarla")
        self.profile = Combo()
        g3.add(FieldRow("Marca", self.profile))
        g3.add(Row("Abrir la página de la impresora", "Ahí se escribe la IP nueva", "mdi6.web", "blue", on_click=self.apply))
        g3.add(Row("Usar el programa del fabricante", "Por ejemplo, el de BIENEX", "mdi6.tools", "teal", on_click=self.tools))
        g3.add(Row("Es por Wi-Fi o USB, sin cable de red", "Pasos para conectarla", "mdi6.wifi", "purple", on_click=self.wifi))
        self.add(g3)
        self.banner = Notice()
        self.banner.hide()
        self.add(self.banner)
        self.add(big_button("Ya la cambié: comprobar", "Primary", "mdi6.check-bold", self.verify))
        self.end()
        self._render()

    # ------------------------------------------------------------ ciclo de vida
    def first_show(self):
        from app.network.interfaces import network_summary
        from app.network.ip_recovery import load_profiles
        for p in sorted(load_profiles(), key=lambda x: x.get("manufacturer") != "*"):
            if p.get("enabled") is not False:
                self.profile.addItem("Cualquier marca" if p.get("manufacturer") == "*" else p.get("name", p.get("id")), p)

        def net(ns):
            if ns.primary and ns.primary.netmask:
                self.mask.setText(ns.primary.netmask)
            if ns.gateway and not self.gw.text():
                self.gw.setText(ns.gateway)
        run_task(lambda _c: network_summary(), on_result=net)

    def on_show(self):
        super().on_show()
        self._state()

    def preset_target(self, ip: str):
        self.cur_ip.setText(ip)

    def preset_new_ip(self, ip: str):
        self.new_ip.setText(ip)
        notify("info", f"IP nueva: {ip}", "Ahora elige a qué impresora se la pones")
        if not self.found:
            self.find()

    def _idle(self):
        for b in (self.b_find, self.b_lost):
            b.setEnabled(True)

    def _run(self, *a, **k):
        self.task.calm()
        for b in (self.b_find, self.b_lost):
            b.setEnabled(False)
        if self.task.run(*a, **k) is None:
            notify("info", "Espera a que termine lo anterior")

    def _state(self):
        from app.network.ip_recovery import active_sessions
        ss = active_sessions()
        self.temp.setVisible(bool(ss))
        if ss:
            self.temp.set("Red temporal activa", f"Esta PC también está usando {ss[-1].ip}. Tu red normal sigue funcionando. "
                          "Se quita con este botón o al cerrar eREDES.", "warn")

    # ------------------------------------------------------------ 1. encontrarla
    def _render(self):
        self.cur_ip.setParent(None)
        self.g1.clear()
        for ip, name, inst in self.found:
            self.g1.add(Row(ip, inst and f"{inst} · {name}" or name or "Impresora", "mdi6.printer",
                            "green" if ip != self.cur_ip.text() else "blue", value="Elegida" if ip == self.cur_ip.text() else "",
                            tone="info", on_click=lambda x=ip: self.pick(x), chevron=False))
        self.g1.add(FieldRow("IP actual", self.cur_ip))
        self.cur_ip.show()

    def pick(self, ip: str):
        self.cur_ip.setText(ip)
        self._render()
        if not self.new_ip.text().strip():
            self.new_ip.setFocus()

    def find(self):
        def work(ctx):
            net, _n = local_network()
            return _find(ctx, parse_target_range(net) if net else [])
        self._run(work, on_result=self._found)

    def _found(self, items):
        self.found = items
        if len(items) == 1:
            self.cur_ip.setText(items[0][0])
        self._render()
        if items:
            notify("ok", f"Encontré {len(items)} impresora" + "s" * (len(items) != 1), "Toca la que quieres cambiar")
        else:
            notify("warning", "No encontré ninguna", "Prueba con «No aparece, buscar en otra red»")

    def lost(self):
        """La impresora está en otra red: se le da a esta PC una IP temporal ahí y se busca."""
        nets = list(config.get("factory_subnets"))
        k = choose(self, "¿De qué red viene?", [
            *[(n.replace(".0/24", ".x"), n, "mdi6.ip-network", "indigo", FACTORY.get(n, "")) for n in nets],
            ("Otra red", "", "mdi6.pencil", "gray", "Escribir la IP que sale en el papel de prueba")],
            "Si tienes el papel de autotest, usa la red que sale ahí.")
        if k is None:
            return
        if not k:
            from ..ios import ask_text
            t = ask_text(self, "Red de la impresora", "Su IP, por ejemplo 192.168.123.100", ok="Buscar")
            if not t:
                return
            try:
                k = str(ipaddress.IPv4Network(t if "/" in t else f"{validate_ipv4(t)}/24", strict=False))
            except (ValueError, ValidationError) as e:
                notify("error", "Esa IP no es válida", str(e))
                return
        self._search_other(k)

    def _search_other(self, subnet: str):
        from app.network.interfaces import get_interfaces
        from app.network.ip_recovery import active_sessions, add_temporary_ip, suggest_temp_ip
        net = ipaddress.IPv4Network(subnet, strict=False)
        ifs = [i for i in get_interfaces() if i.kind in ("Ethernet", "Wi-Fi") and i.is_up]
        inside = any(i.ipv4 and ipaddress.IPv4Address(i.ipv4) in net for i in ifs) or any(
            ipaddress.IPv4Address(s.ip) in net for s in active_sessions())
        targets = parse_target_range(str(net))
        if inside:
            self._run(_find, targets, on_result=self._found)
            return
        if not ifs:
            notify("error", "Esta PC no tiene red", "Conecta el cable o el Wi-Fi")
            return
        iface = ifs[0]
        if len(ifs) > 1:
            ifs.sort(key=lambda i: i.kind != "Ethernet")
            iface = choose(self, "¿Por dónde está conectada?", [
                (i.display, i, "mdi6.ethernet" if i.kind == "Ethernet" else "mdi6.wifi", "blue", i.ipv4 or "Sin IP") for i in ifs])
            if iface is None:
                return
        try:
            ip = suggest_temp_ip(str(net))
        except ValidationError as e:
            notify("error", "Red no válida", str(e))
            return
        if need_admin(self):
            return
        if not confirm(self, "Buscar en otra red", f"Esta PC usará también la IP {ip} por un momento. "
                       "Tu IP normal y tu internet no cambian. Se quita al terminar.", ok_text="Buscar"):
            return

        def work(ctx):
            ctx.progress(2, "Entrando a esa red…")
            r, _s = add_temporary_ip(iface.name, ip, str(net.netmask))
            if not r.ok:
                raise RuntimeError(f"{r.message} {r.detail}".strip())
            return _find(ctx, targets)

        def done(items):
            self._state()
            self._found(items)
        self._run(work, on_result=done, on_error=lambda m: (self._state(), info_dialog(self, "No se pudo buscar", m, kind="error")))

    def restore(self):
        from app.network.ip_recovery import restore_all

        def done(results):
            self._state()
            bad = [r for r in results if not r.ok]
            if bad:
                info_dialog(self, "No se pudo restaurar", bad[0].message, bad[0].detail, "error")
            else:
                notify("ok", "La red quedó como estaba")
        self._run(lambda _c: restore_all(), on_result=done, cancellable=False)

    # ------------------------------------------------------------ 2. IP nueva
    def suggest(self):
        from app.network.ip_recovery import suggest_free_ip

        def done(ip):
            self.new_ip.setText(ip)
            notify("ok", f"{ip} parece libre", "Nadie respondió en esa IP")
        self._run(suggest_free_ip, on_result=done, on_error=lambda m: notify("warning", "Sin sugerencia", m))

    # ------------------------------------------------------------ 3. cambiarla
    def _values(self) -> tuple[str, str, str, str] | None:
        out = []
        for w, chk in ((self.cur_ip, validate_ipv4), (self.new_ip, validate_ipv4), (self.mask, validate_netmask)):
            try:
                out.append(chk(w.text().strip()))
            except ValidationError as e:
                mark_invalid(w, True)
                w.setFocus()
                self.scroll.ensureWidgetVisible(w)
                notify("warning", "Falta un dato", str(e))
                return None
        return out[0], out[1], out[2], self.gw.text().strip()

    def _say(self, t, d="", tone="info"):
        self.banner.set(t, d, tone)
        self.banner.show()

    def apply(self):
        from app.network.ip_recovery import apply_profile
        v, p = self._values(), self.profile.currentData()
        if not v or not p:
            return
        cur, new, mask, gw = v
        web = p.get("method") == "web"
        if web:
            QGuiApplication.clipboard().setText(new)
            self._say("Haz esto en la página que se abrió",
                      f"1. Entra a Red, Network o TCP/IP.\n2. Apaga DHCP y escribe:\n     IP: {new} (ya está copiada)\n"
                      f"     Máscara: {mask}\n     Router: {gw or '—'}\n3. Guarda. Apaga y prende la impresora.\n"
                      "4. Vuelve aquí y pulsa «Ya la cambié: comprobar».", "info")
        elif not confirm(self, "Cambiar la IP", f"De {cur} a {new}", "\n".join(p.get("instructions", [])), ok_text="Cambiar"):
            return

        def done(r):
            if not r.ok:
                self._say("No se pudo cambiar", f"{r.message} {r.detail}", "bad")
            elif not web:
                self._say("Cambio enviado", r.message, "ok")
        run_task(lambda _c: apply_profile(p, cur, new, mask, gw), on_result=done, on_error=lambda m: self._say("No se pudo cambiar", m, "bad"))

    def verify(self):
        from app.network.ip_recovery import verify_new_ip
        from app.platform import printer_backend
        try:
            new = validate_ipv4(self.new_ip.text())
        except ValidationError as e:
            mark_invalid(self.new_ip, True)
            self.new_ip.setFocus()
            notify("warning", "Escribe la IP nueva", str(e))
            return
        old = self.cur_ip.text().strip()
        self._say(f"Comprobando {new}…")

        def work(ctx):
            ctx.progress(20, f"Comprobando {new}…")
            r = verify_new_ip(new)
            ps = printer_backend().list_printers() if r.ok else []
            return r, [p for p in ps if p.ip == old and old != new], [p for p in ps if p.ip == new]

        def done(res):
            r, using_old, using_new = res
            if not r.ok:
                self._say("Todavía no responde", f"No hay impresora en {new}. Apágala y préndela, espera un minuto y prueba otra vez.", "bad")
                return
            self._say("Listo, responde en la IP nueva", new, "ok")
            if using_old:
                names = ", ".join(p.name for p in using_old)
                if confirm(self, "Actualizar en esta PC", f"{names} todavía apunta a {old}. ¿La paso a {new}?", ok_text="Sí, actualizar"):
                    self._move(using_old, new)
            elif not using_new and confirm(self, "¿Instalarla en esta PC?", f"La impresora de {new} no está instalada aquí.",
                                           ok_text="Instalar", cancel_text="Ahora no"):
                if printer_form(self, ip=new):
                    bus.data_changed.emit("printers")
        self._run(work, on_result=lambda x: self._later(lambda: done(x)), on_error=lambda m: self._say("No se pudo comprobar", m, "bad"))

    @staticmethod
    def _later(fn):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(40, fn)          # la tarea debe terminar antes de abrir otra hoja

    def _move(self, printers, new):
        if need_admin(self):
            return
        from app.platform.base import OpResult
        from app.printers.manager import PrinterManager

        def work():
            m = PrinterManager()
            rs = [m.change_address(p.name, new, p.port or 9100) for p in printers]
            return next((r for r in rs if not r.ok), OpResult(True, ", ".join(p.name for p in printers) + f" ahora usa {new}"))
        run_action(self, "IP actualizada", work, on_ok=lambda: bus.data_changed.emit("printers"))

    # ------------------------------------------------------------ ayudas
    def tools(self):
        from app.drivers.installers import open_tool
        from app.drivers.library import DriverLibrary
        lib = DriverLibrary()
        ts = lib.tools()
        if not ts:
            info_dialog(self, "No hay programas", "Agrega el programa del fabricante en Drivers.", kind="info")
            return
        pid = choose(self, "Programa del fabricante", [
            (t["filename"].rsplit(".", 1)[0], t["id"], "mdi6.tools", "teal", f"{t['manufacturer']} {t['model']}") for t in ts])
        if pid:
            r = open_tool(lib, pid)
            if r.ok:
                notify("ok", r.message)
            else:
                info_dialog(self, "No se pudo abrir", r.message, r.detail, "warning")

    def wifi(self):
        s = Sheet(self, "Impresora por Wi-Fi", 540)
        s.add(label("Mientras no esté conectada a un Wi-Fi, nadie puede entrar a cambiarle la IP. Primero hay que conectarla.",
                    "PageHint"))
        g = Group("Si ya tuvo un Wi-Fi")
        for i, (t, d) in enumerate((
                ("Saca su papel de prueba", "Apágala, mantén FEED apretado y préndela. Mira «Wifi SSID» (nombre) y «PWD» (clave)."),
                ("Crea ese mismo Wi-Fi con tu celular", "Pon en el punto de acceso el mismo nombre y clave, en 2.4 GHz."),
                ("Apaga y prende la impresora", "En el papel de prueba debe decir «Connect»."),
                ("Entra a su página", "Con la PC en ese mismo Wi-Fi, abre la IP o el QR del papel y ponle el Wi-Fi del local.")), 1):
            g.add(Row(f"{i}. {t}", d, wrap=True))
        s.add(g)
        g = Group("Si nunca tuvo Wi-Fi")
        g.add(Row("Conéctala por USB", "Usa el programa de su marca para escribirle el Wi-Fi y la IP.", wrap=True))
        g.add(Row("O búscala en tu lista de Wi-Fi", "Algunas crean su propia red: conéctate a ella y abre la IP del papel.", wrap=True))
        s.add(g)
        s.add_button(big_button("Entendido", "Primary", None, s.accept))
        s.exec()
