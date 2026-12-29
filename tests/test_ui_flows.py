"""Pruebas de la interfaz completa: cada pantalla en cada tamaño, cada botón y los flujos de trabajo.

El sistema de impresión y la red se sustituyen por dobles en memoria: no se toca nada del equipo.
"""
import os
import sys
import time

import pytest

if sys.platform != "win32":          # en Windows se prueba con la ventana y las letras reales
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget  # noqa: E402

from app.platform.base import OpResult, PrintJob, SystemDriver, SystemPrinter  # noqa: E402


class FakeBackend:
    """Sistema de impresión en memoria."""
    os_name = "windows"

    def __init__(self):
        self.p = {n: SystemPrinter(name=n, driver="Generic / Text Only", ip=ip, port=9100, status=st, jobs=j, os="Windows",
                                   enabled=st != "En pausa")
                  for n, ip, st, j in (("COCINA", "192.168.1.250", "Lista", 0), ("BARRA", "192.168.1.200", "En pausa", 2),
                                       ("Microsoft Print to PDF", "", "Lista", 0))}
        self.calls = []

    def list_printers(self):
        return list(self.p.values())

    def get_printer(self, name):
        return next((x for x in self.p.values() if x.name.lower() == name.lower()), None)

    def list_drivers(self):
        return [SystemDriver("Generic / Text Only", "Generic / Text Only", kind="installed"),
                SystemDriver("EPSON TM-T20II Receipt", "EPSON TM-T20II Receipt", kind="installed"),
                *[SystemDriver(f"Otro driver {i}", f"Otro driver {i}", kind="installed") for i in range(60)]]

    def create_printer(self, name, driver, ip, port):
        self.calls.append(("create", name, driver.ref, ip, port))
        self.p[name] = SystemPrinter(name=name, driver=driver.ref, ip=ip, port=port, status="Lista", os="Windows")
        return OpResult(True, "Creada")

    def remove_printer(self, name):
        self.p.pop(name)
        return OpResult(True, "Eliminada")

    def set_address(self, name, ip, port):
        self.p[name].ip, self.p[name].port = ip, port
        return OpResult(True, "IP cambiada")

    def set_driver(self, name, driver):
        self.p[name].driver = driver.ref
        return OpResult(True, "Driver cambiado")

    def rename_printer(self, old, new):
        x = self.p.pop(old)
        x.name = new
        self.p[new] = x
        return OpResult(True, "Renombrada")

    def list_jobs(self, name=None):
        return [PrintJob("1", "BARRA", "Error")] * (self.p.get(name).jobs if name in self.p else 0)

    def clear_queue(self, name):
        self.p[name].jobs = 0
        return OpResult(True, "Cola vacía")

    def restart_queue(self, name):
        self.p[name].status, self.p[name].enabled = "Lista", True
        return OpResult(True, "Reactivada")

    def print_test_page(self, name):
        return OpResult(True, "Enviada", data={"job_id": "1"})

    def print_raw(self, name, data, title=""):
        self.calls.append(("raw", name, data))
        return OpResult(True, "Enviado", data={"job_id": "1"})

    def wait_job(self, name, job, timeout=30):
        return OpResult(True, "Impreso")

    def spooler_status(self):
        return OpResult(True, "En marcha")

    def restart_spooler(self):
        return OpResult(True, "Reiniciado")

    def install_driver_package(self, path, kind, names):
        return OpResult(True, "Instalado", data={"installed": ["POS-80"]})


class FakeNet:
    def snapshot(self, i):
        return {}

    def add_secondary_ip(self, i, ip, mask):
        return OpResult(True, "Añadida")

    def remove_secondary_ip(self, i, ip, snap):
        return OpResult(True, "Quitada")

    def verify_restored(self, i, snap):
        return OpResult(True, "Restaurada")


def fake_hosts():
    from app.network.scanner import HostResult
    H = HostResult
    return [
        H("192.168.1.1", True, rtt_ms=2, open_ports=[53, 80], dev_type="Router / Gateway", status="En uso", vendor="TP-LINK", reason="Puerta de enlace"),
        H("192.168.1.60", True, rtt_ms=9, open_ports=[554], dev_type="Cámara / DVR", status="En uso", vendor="Hikvision Digital Technology Co", reason="Puerto 554"),
        H("192.168.1.70", True, rtt_ms=4, open_ports=[445], dev_type="Computadora (Windows)", status="En uso", hostname="CAJA-PC-CON-UN-NOMBRE-MUY-LARGO"),
        H("192.168.1.240", True, rtt_ms=3, open_ports=[9100, 80], dev_type="Impresora (red RAW)", status="En uso", vendor="Seiko Epson Corporation", mac="00:26:AB:00:00:01"),
        H("192.168.1.241", True, rtt_ms=3, open_ports=[9100], dev_type="Impresora (red RAW)", status="En uso", vendor="Xprinter"),
        H("192.168.1.250", True, rtt_ms=3, open_ports=[9100], dev_type="Impresora (red RAW)", status="En uso", vendor="BIENEX", installed_as="COCINA"),
        *[H(f"192.168.1.{i}", status="Libre") for i in range(100, 160)],
    ]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


# Los guiones son generadores: cada `yield` devuelve el control a la interfaz. Así el guion sigue avanzando
# aunque haya una hoja abierta esperando respuesta.
def spin(ms=60):
    t = time.time() + ms / 1000
    while time.time() < t:
        yield


def until(cond, ms=8000):
    t = time.time() + ms / 1000
    while not cond():
        assert time.time() < t, "no terminó a tiempo"
        yield
    yield from spin(60)


def flow(fn):
    """Ejecuta el guion con la interfaz viva. Límite: 150 s."""
    import functools

    @functools.wraps(fn)
    def run(env, *a, **k):
        drive(fn(env, *a, **k))
    return run


def drive(gen, limit=150):
    from PySide6.QtCore import QEventLoop

    from app.ui.ios import close_all_sheets
    loop, timer, err, end = QEventLoop(), QTimer(), [], time.time() + limit

    def step():
        if gen.gi_running:
            return
        try:
            assert time.time() < end, "la prueba tardó demasiado"
            next(gen)
        except StopIteration:
            pass
        except BaseException as e:  # noqa: BLE001
            err.append(e)
        else:
            return
        timer.stop()
        close_all_sheets()
        loop.quit()
    timer.timeout.connect(step)
    timer.start(12)
    loop.exec()
    if err:
        raise err[0]


@pytest.fixture
def env(qapp, tmp_path, monkeypatch):
    """Ventana real con dobles de impresión y red. Cualquier excepción en un botón hace fallar la prueba."""
    from app.core import config
    from app.database.db import Database, set_db
    from app.network import interfaces, ip_recovery, mdns, probes, scanner
    from app.network.interfaces import NetworkSummary
    from app.printers import batch, escpos
    set_db(Database(tmp_path / "ui.db"))
    config.set("auto_check_updates", False)
    be = FakeBackend()
    opened = []
    import app.platform as plat
    import app.printers.manager as mgr
    monkeypatch.setattr(plat, "printer_backend", lambda: be)
    monkeypatch.setattr(mgr, "printer_backend", lambda: be)
    import app.diagnostics.printer_diag as diag
    import app.drivers.installers as inst
    monkeypatch.setattr(diag, "printer_backend", lambda: be)
    monkeypatch.setattr(inst, "printer_backend", lambda: be)
    monkeypatch.setattr(ip_recovery, "network_config_backend", lambda: FakeNet())
    monkeypatch.setattr(ip_recovery, "_main_connectivity_ok", lambda s: True)
    monkeypatch.setattr(ip_recovery, "_sessions", [])
    monkeypatch.setattr("webbrowser.open", lambda u: opened.append(u))
    monkeypatch.setattr("PySide6.QtGui.QDesktopServices.openUrl", lambda u: opened.append(u.toString()))
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *a, **k: ("", ""))
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getExistingDirectory", lambda *a, **k: "")
    iface = interfaces.NetInterface(name="eth0", display="Ethernet", kind="Ethernet", ipv4="192.168.1.50",
                                                               netmask="255.255.255.0", mac="AA:BB:CC:00:11:22", is_up=True)
    ns = NetworkSummary(interfaces=[iface], primary=iface, gateway="192.168.1.1", dns=["8.8.8.8"], hostname="PC")
    monkeypatch.setattr(interfaces, "network_summary", lambda *a, **k: ns)
    monkeypatch.setattr(interfaces, "get_interfaces", lambda *a, **k: [iface])
    monkeypatch.setattr(ip_recovery, "get_interfaces", lambda *a, **k: [iface])
    monkeypatch.setattr(interfaces, "default_gateway", lambda: ("192.168.1.1", "eth0"))
    hosts = fake_hosts()

    def scan(ctx, targets, ports=None, identify=True):
        ctx.progress(50, "Buscando…")
        hs = [h for h in hosts if h.ip in set(targets)]
        return {"hosts": [h for h in hs if h.alive], "all": hs or [scanner.HostResult(targets[0], status="Sin respuesta")],
                "scanned": len(targets), "cancelled": False, "free": sum(h.status == "Libre" for h in hs), "duration": 1, "scan_id": 1}
    monkeypatch.setattr(scanner, "scan", scan)
    monkeypatch.setattr(mdns, "discover", lambda t=3: [])
    up = {h.ip for h in hosts if h.alive}
    monkeypatch.setattr(probes, "ping", lambda ip, t=800: (ip in up, 2.0 if ip in up else None))
    monkeypatch.setattr(probes, "ping_sweep", lambda ips, *a, **k: {i: 2.0 for i in ips if i in up})
    monkeypatch.setattr(probes, "tcp_probe", lambda ip, port, t=1: ("open", 2.0) if ip in up and port in (9100, 443, 53) else ("filtered", None))
    monkeypatch.setattr(probes, "arp_table", lambda: {})
    monkeypatch.setattr(probes, "ping_stats", lambda *a, **k: probes.PingStats(sent=5, received=5, rtts=[2.0] * 5))
    raw = []
    monkeypatch.setattr(escpos, "send_raw", lambda ip, port, data, timeout=5: (raw.append((ip, data)), (True, "Enviado"))[1])
    monkeypatch.setattr(escpos, "query_status", lambda *a, **k: escpos.EscPosStatus(message="Sin respuesta"))
    from app.network import snmp
    monkeypatch.setattr(snmp, "snmp_get", lambda *a, **k: (_ for _ in ()).throw(snmp.SnmpError("x")))
    import app.core.validation as val
    import app.ui.dialogs as dlg
    for mod in (batch, val, dlg):                      # reglas de nombres de Windows
        monkeypatch.setattr(mod, "IS_WINDOWS", True)
    monkeypatch.setattr(dlg, "is_admin", lambda: True)
    import app.printers.manager as m2
    monkeypatch.setattr(m2, "os_key", lambda: "windows")
    from app.core import updater
    monkeypatch.setattr(updater, "check", lambda *a, **k: updater.UpdateInfo("1.0.0", "1.0.0", False))
    import app.speed_test.engine as eng
    monkeypatch.setattr(eng, "run_speedtest", lambda ctx, s: eng.SpeedResult(download_mbps=93.2, upload_mbps=41.0, ping_ms=8, jitter_ms=1,
                                                                             loss_pct=0, server="Lima", isp="ISP", duration_s=8, errors=[]))
    errs = []
    monkeypatch.setattr(sys, "excepthook", lambda t, e, tb: errs.append("".join(__import__("traceback").format_exception(t, e, tb))))
    from app.ui.main_window import MainWindow, apply_theme
    apply_theme("light")
    w = MainWindow()
    w.show()
    drive(spin(200))

    class E:
        win, backend, errors = w, be, errs
        urls, sent = opened, raw
    yield E
    from app.core.tasks import cancel_all
    from app.ui.ios import close_all_sheets
    close_all_sheets()
    cancel_all()
    drive(spin(150))
    w.close()
    from app.ui.bus import bus
    for sig in ("notify", "navigate", "new_printer", "diagnose_printer", "recovery_target", "assign_free_ip",
                "ping_ips", "data_changed"):
        try:
            getattr(bus, sig).disconnect()             # la ventana siguiente empieza de cero
        except (RuntimeError, TypeError):
            pass
    w.deleteLater()
    drive(spin(50))
    assert not errs, errs[0]


def sheet():
    from app.ui.ios import _open
    return _open[-1] if _open else None


def find(root, text, cls=QWidget):
    """Botón, mosaico o fila visible con ese texto."""
    from app.ui.ios import Row
    for b in root.findChildren(QAbstractButton):
        if b.isVisible() and b.text().strip() == text:
            return b
    for r in root.findChildren(Row):
        if r.isVisible() and r.title.text() == text:
            return r
    raise AssertionError(f"no está «{text}»: " + ", ".join(
        [b.text().strip() for b in root.findChildren(QAbstractButton) if b.isVisible() and b.text()] +
        [r.title.text() for r in root.findChildren(Row) if r.isVisible()]))


def tap(w):
    """Pulsa sin bloquear: los botones que abren una hoja esperan a que se cierre."""
    assert w.isEnabled(), "el botón está apagado"
    QTimer.singleShot(0, w.click if isinstance(w, QAbstractButton) else w.clicked.emit)
    yield from spin(120)


def go(env, title):
    yield from tap(find(env.win, title))
    yield from until(lambda: not getattr(page(env), "task", None) or not getattr(page(env).task, "busy", False))
    return page(env)


def page(env):
    return env.win.pages[env.win.current_key]


# ---------------------------------------------------------------- tamaños
@pytest.mark.parametrize("theme", ["light", "dark"])
@flow
def test_every_page_fits_every_size(env, theme):
    from tools import ui_audit
    from app.ui.main_window import PAGES, apply_theme
    apply_theme(theme)
    problems = []
    for key in PAGES:
        env.win.navigate(key)
        yield from spin(250)
        for w, h in ui_audit.SIZES:
            env.win.resize(w, h)
            yield from spin(90)
            found = ui_audit.audit(env.win.centralWidget())
            for _ in range(8):                       # puede estar dibujándose: solo cuenta lo que se queda así
                if not found:
                    break
                yield from spin(250)
                found = ui_audit.audit(env.win.centralWidget())
            problems += [f"{key} {w}x{h}: {x}" for x in found]
            if page(env).content.width() > page(env).scroll.viewport().width() + 1:
                problems.append(f"{key} {w}x{h}: no cabe a lo ancho")
    assert not problems, "\n".join(problems)


# ---------------------------------------------------------------- flujos
@flow
def test_home_shows_printers_and_test_print(env):
    yield from until(lambda: any(getattr(r, "title", None) and r.title.text() == "COCINA" for r in page(env).group.rows))
    yield from tap(find(env.win, "COCINA"))
    yield from tap(find(sheet(), "Imprimir ticket de prueba"))
    yield from until(lambda: sheet() and any(b.text().strip() == "Sí, salió" for b in sheet().findChildren(QAbstractButton)))
    yield from tap(find(sheet(), "Sí, salió"))
    assert sheet() is None
    assert any(c[0] == "raw" and c[1] == "COCINA" and b"COCINA" in c[2] for c in env.backend.calls)


@flow
def test_home_edit_and_delete(env):
    yield from until(lambda: len(page(env).group.rows) > 2)
    yield from tap(find(env.win, "COCINA"))
    yield from tap(find(sheet(), "Cambiar nombre, IP o driver"))
    f = sheet()
    f.name.setEditText("COCINA 2")
    f.ip.setText("192.168.1.251")
    yield from tap(find(f, "Guardar"))
    yield from until(lambda: sheet() is None)
    assert env.backend.p["COCINA 2"].ip == "192.168.1.251" and "COCINA" not in env.backend.p
    yield from until(lambda: any(getattr(r, "title", None) and r.title.text() == "COCINA 2" for r in page(env).group.rows))
    yield from tap(find(env.win, "COCINA 2"))
    yield from tap(find(sheet(), "Eliminar de esta PC"))
    yield from tap(find(sheet(), "Eliminar"))
    yield from until(lambda: "COCINA 2" not in env.backend.p and sheet() is None)


@flow
def test_add_by_hand_validates_and_creates(env):
    yield from until(lambda: len(page(env).group.rows) > 2)
    yield from tap(find(env.win, "Agregar a mano"))
    f = sheet()
    yield from tap(find(f, "Agregar impresora"))
    assert f.name.property("invalid") and sheet() is f            # sin nombre no avanza
    f.name.setEditText("CAJA")
    f.ip.setText("192.168.1.240")
    yield from tap(find(f, "Agregar impresora"))
    yield from until(lambda: f.created == "CAJA")
    yield from tap(find(f, "Listo"))
    assert env.backend.p["CAJA"].driver == "Generic / Text Only"


@flow
def test_add_by_hand_printer_off(env):
    """Impresora apagada: pregunta y permite agregarla igual."""
    yield from until(lambda: len(page(env).group.rows) > 2)
    yield from tap(find(env.win, "Agregar a mano"))
    f = sheet()
    f.name.setEditText("POSTRES")
    f.ip.setText("192.168.1.99")
    yield from tap(find(f, "Agregar impresora"))
    yield from until(lambda: sheet() is not f)
    yield from tap(find(sheet(), "Agregar igual"))
    yield from until(lambda: f.created == "POSTRES")
    yield from tap(find(f, "Listo"))


@flow
def test_install_from_network(env):
    p = yield from go(env, "Instalar impresoras")
    yield from until(lambda: len(p.cards) == 3)
    by = {c.c.ip: c for c in p.cards}
    assert by["192.168.1.250"].done and len(p.pending()) == 2     # la que ya está queda bloqueada
    c = by["192.168.1.240"]
    yield from tap(c.go)
    assert c.name.property("invalid") and not env.backend.p.get("CAJA")
    yield from tap(c.which)
    yield from tap(find(sheet(), "Imprimir su número"))
    yield from until(lambda: not p.task.busy)
    assert any(ip == "192.168.1.240" and b"240" in d for ip, d in env.sent)
    c.name.setEditText("COCINA")                                   # nombre repetido
    yield from tap(c.go)
    yield from tap(find(sheet(), "Entendido"))
    c.name.setEditText("CAJA")
    by["192.168.1.241"].name.setEditText("BARRA 2")
    yield from spin()
    yield from tap(p.in_all)
    yield from tap(find(sheet(), "Instalar"))
    yield from until(lambda: "BARRA 2" in env.backend.p and not p.task.busy)
    assert env.backend.p["CAJA"].ip == "192.168.1.240" and c.done and not p.pending()


@flow
def test_no_imprime_fixes_paused_queue(env):
    p = yield from go(env, "No imprime")
    yield from until(lambda: any(getattr(r, "title", None) and r.title.text() == "BARRA" for r in p.pick.rows))
    yield from tap(find(p, "BARRA"))
    yield from until(lambda: not p.task.busy and p.btns.isVisible())
    texts = [r.title.text() for r in p.fixes.rows]
    assert any("pausada" in t for t in texts) and any("conexión" in t for t in texts), texts
    yield from tap(find(p, "Reactivar la impresora"))
    yield from until(lambda: env.backend.p["BARRA"].enabled and not p.task.busy)
    yield from tap(find(p, "Quitar trabajos atascados"))
    yield from tap(find(sheet(), "Quitar trabajos"))
    yield from until(lambda: env.backend.p["BARRA"].jobs == 0 and sheet() is None and not p.task.busy)


@flow
def test_network_view(env):
    p = yield from go(env, "Ver la red")
    yield from until(lambda: len(p.hosts) > 5)
    assert [o.split()[-1] for o in p.seg.options] == ["6", "3", "1", "2", "60"]
    p.seg.set_index(4, True)
    yield from spin()
    assert p.map_g.isVisible() and not p.group.isVisible()
    QTimer.singleShot(0, lambda: p.map.picked.emit("192.168.1.120"))
    yield from spin(150)
    yield from tap(find(sheet(), "Ponérsela a una impresora"))
    assert env.win.current_key == "recovery" and page(env).new_ip.text() == "192.168.1.120"


@flow
def test_change_ip_updates_installed_printer(env):
    p = yield from go(env, "Cambiar IP")
    yield from tap(find(p, "Buscar en mi red"))
    yield from until(lambda: len(p.found) == 3 and not p.task.busy)
    p.pick("192.168.1.250")
    p.new_ip.setText("192.168.1.241")
    yield from tap(find(p, "Abrir la página de la impresora"))
    assert env.urls == ["http://192.168.1.250/"]
    yield from tap(find(p, "Ya la cambié: comprobar"))
    yield from until(lambda: sheet() is not None)
    yield from tap(find(sheet(), "Sí, actualizar"))
    yield from until(lambda: env.backend.p["COCINA"].ip == "192.168.1.241" and sheet() is None)


@flow
def test_other_network_adds_and_restores_temp_ip(env):
    from app.network import ip_recovery
    p = yield from go(env, "Cambiar IP")
    yield from tap(find(p, "No aparece, buscar en otra red"))
    yield from tap(find(sheet(), "192.168.123.x"))
    yield from tap(find(sheet(), "Buscar"))
    yield from until(lambda: ip_recovery.active_sessions() and not p.task.busy)
    assert p.temp.isVisible()
    yield from tap(find(p, "Dejar la red como estaba"))
    yield from until(lambda: not ip_recovery.active_sessions() and not p.task.busy)
    assert not p.temp.isVisible()


@flow
def test_ping_start_switch_stop(env):
    p = yield from go(env, "Ping")
    p.target.setText("192.168.1.240")
    yield from tap(p.go_btn)
    yield from until(lambda: "Sí responde" in p.big.t.text())
    p.preset(["192.168.1.240", "192.168.1.99"])                    # cambia de objetivo mientras corre
    yield from until(lambda: "1 de 2" in p.big.t.text())
    yield from tap(p.go_btn)
    yield from until(lambda: p.task is None)


@flow
def test_internet(env):
    p = yield from go(env, "Internet")
    yield from tap(p.start)
    yield from until(lambda: "93.2" in p.result.t.text())
    yield from tap(p.net)
    yield from until(lambda: p.checks.isVisible())


@flow
def test_navigation_and_theme(env):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    yield from go(env, "Ping")
    env.win.activateWindow()
    env.win.back()
    assert env.win.current_key == "printers"
    env.win.toggle_theme()
    env.win.toggle_theme()
    yield from tap(find(env.win, "Agregar a mano"))
    QTest.keyClick(sheet(), Qt.Key_Tab)
    env.win.resize(400, 560)                                        # la hoja sigue a la ventana
    yield from spin(80)
    s = sheet()
    assert s.width() == env.win.width() and s.card.width() <= 380 and s.card.geometry().bottom() <= s.height()
    env.win.back()                                                  # Atrás / Esc cierra la hoja, no la pantalla
    yield from spin(60)
    assert sheet() is None


# ---------------------------------------------------------------- cada botón
@flow
def test_tap_every_button_everywhere(env):
    """Pulsa todo lo que se puede pulsar en cada pantalla y en cada hoja que se abre. Nada debe fallar."""
    from app.ui.ios import Row, close_all_sheets
    from app.ui.main_window import PAGES
    from tools import ui_audit
    tapped, problems = set(), []

    def targets(root):
        out = [("b", b.accessibleName() or b.text().strip(), b) for b in root.findChildren(QAbstractButton)
               if b.isVisible() and b.isEnabled() and (b.text().strip() or b.accessibleName())]
        out += [("r", r.title.text(), r) for r in root.findChildren(Row) if r.isVisible() and r.property("tap")]
        return out

    for size in ((400, 640), (1280, 820)):
        env.win.resize(*size)
        for key in PAGES:
            for _ in range(60):
                close_all_sheets()
                if env.win.current_key != key:
                    env.win.navigate(key)
                    yield from spin(120)
                t = next((x for x in targets(page(env)) if (size, key, x[1]) not in tapped), None)
                if t is None:
                    break
                tapped.add((size, key, t[1]))
                yield from tap(t[2])
                s = sheet()
                if s:
                    yield from spin(230)
                    s = sheet()
                if s:
                    found = ui_audit.audit(s)
                    for _ in range(8):
                        if not found or sheet() is not s:
                            break
                        yield from spin(200)
                        found = ui_audit.audit(s) if sheet() is s else []
                    problems += [f"{key} {size} hoja «{t[1]}»: {p}" for p in found]
                    if sheet() is s and s.card.geometry().right() > s.width() or sheet() is s and s.card.geometry().bottom() > s.height():
                        problems.append(f"{key} {size}: la hoja «{t[1]}» se sale")
                assert not env.errors, f"{key}: «{t[1]}»\n{env.errors[0]}"
    assert len(tapped) > 90, len(tapped)
    assert not problems, "\n".join(sorted(set(problems)))
