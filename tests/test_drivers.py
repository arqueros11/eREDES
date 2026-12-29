import json
import sys
import zipfile

import pytest

from app.core.validation import ValidationError
from app.drivers import analyzers

INF = """; driver de prueba
[Version]
Signature="$Windows NT$"
Class=Printer
ClassGuid={4D36E979-E325-11CE-BFC1-08002BE10318}
Provider=%MFG%
DriverVer=05/10/2023,7.5.0.0
CatalogFile=tm.cat

[Manufacturer]
%MFG%=EPSON,NTamd64,NTx86

[EPSON.NTamd64]
"EPSON TM-T20II Receipt" = TM_T20II, USBPRINT\\EPSONTM-T20II
%TM88%   = TM_T88, USBPRINT\\EPSONTM-T88

[EPSON.NTx86]
"EPSON TM-T20II Receipt" = TM_T20II

[Strings]
MFG="EPSON"
TM88="EPSON TM-T88VI Receipt"
"""

PPD = """*PPD-Adobe: "4.3"
*FileVersion: "2.1"
*Manufacturer: "EPSON"
*ModelName: "TM-T20"
*NickName: "EPSON TM-T20 Receipt"
*cupsFilter: "application/vnd.cups-raster 0 rastertotmtest_inexistente"
"""


def test_inf_parse(tmp_path):
    f = tmp_path / "tm.inf"
    f.write_text(INF, encoding="utf-8")
    info = analyzers.analyze_inf(f)
    assert info.os == "windows"
    assert info.version == "7.5.0.0"
    assert info.provider == "EPSON"
    assert info.arch == "x64,x86"
    assert "EPSON TM-T20II Receipt" in info.driver_names
    assert "EPSON TM-T88VI Receipt" in info.driver_names
    assert info.signature_status == "invalida"   # falta tm.cat
    (tmp_path / "tm.cat").write_bytes(b"x")
    assert analyzers.analyze_inf(f).signature_status == "no_verificada"


def test_inf_utf16(tmp_path):
    f = tmp_path / "u.inf"
    f.write_bytes(b"\xff\xfe" + INF.encode("utf-16-le"))
    assert "EPSON TM-T20II Receipt" in analyzers.analyze_inf(f).driver_names


def test_ppd_and_filters(tmp_path):
    f = tmp_path / "tm.ppd"
    f.write_text(PPD)
    info = analyzers.analyze_ppd(f)
    assert info.driver_names == ["EPSON TM-T20 Receipt"]
    assert info.version == "2.1"
    assert analyzers.missing_cups_filters(info) == ["rastertotmtest_inexistente"]


def test_compat():
    assert analyzers.is_compatible("windows", "x64,x86", "windows", "x64")[0]
    assert not analyzers.is_compatible("windows", "x64", "macos", "arm64")[0]
    assert not analyzers.is_compatible("windows", "x86", "windows", "x64")[0]
    assert not analyzers.is_compatible("windows", "x64", "windows", "arm64")[0]
    assert analyzers.is_compatible("macos", "universal", "macos", "arm64")[0]


def test_pe_arch(tmp_path):
    f = tmp_path / "a.exe"
    data = bytearray(b"MZ" + b"\x00" * 58 + (64).to_bytes(4, "little") + b"PE\x00\x00" + (0x8664).to_bytes(2, "little"))
    f.write_bytes(bytes(data))
    assert analyzers._pe_arch(f) == "x64"


def test_library_sync_and_dynamic_brands(lib, tmp_path):
    (lib.root / "EPSON" / "TM-T20").mkdir()
    (lib.root / "EPSON" / "TM-T20" / "tm.inf").write_text(INF)
    (lib.root / "NUEVA_MARCA" / "M1").mkdir(parents=True)
    (lib.root / "NUEVA_MARCA" / "M1" / "x.ppd").write_text(PPD)
    (lib.root / "CBX" / "suelto.ppd").write_text(PPD)
    rep = lib.sync()
    names = [m["name"] for m in lib.manufacturers()]
    assert "NUEVA_MARCA" in names and "BIENEX" in names and "BIXOLON" not in names
    assert rep.packages == 3 and rep.added == 3
    assert lib.sync().added == 0  # sin cambios
    cbx = [m for m in lib.manufacturers() if m["name"] == "CBX"][0]
    assert [mo["name"] for mo in lib.models(cbx["id"])] == ["_GENERAL"]
    assert len(lib.duplicates()) == 1  # x.ppd y suelto.ppd son iguales
    assert lib.packages(search="TM-T88")


def test_library_crud(lib):
    mid = lib.add_manufacturer("star")
    assert (lib.root / "STAR").is_dir()
    with pytest.raises(ValidationError):
        lib.add_manufacturer("STAR")
    moid = lib.add_model(mid, "TSP100")
    lib.rename_model(moid, "TSP143")
    assert (lib.root / "STAR" / "TSP143").is_dir()
    lib.rename_manufacturer(mid, "STAR_MICRONICS")
    assert (lib.root / "STAR_MICRONICS" / "TSP143").is_dir()
    lib.delete_model(moid)
    lib.delete_manufacturer(mid)
    assert not (lib.root / "STAR_MICRONICS").exists()


def test_delete_blocked_by_printer(lib):
    (lib.root / "EPSON" / "TM").mkdir()
    (lib.root / "EPSON" / "TM" / "a.ppd").write_text(PPD)
    lib.sync()
    pkg = lib.packages()[0]
    lib.db.execute("INSERT INTO printers(name,driver,driver_package_id,ip,port,os,created_at,updated_at)"
                   " VALUES('COCINA','x',?,'1.2.3.4',9100,'macos','t','t')", (pkg["id"],))
    epson = [m for m in lib.manufacturers() if m["name"] == "EPSON"][0]
    with pytest.raises(ValidationError):
        lib.delete_manufacturer(epson["id"])
    with pytest.raises(ValidationError):
        lib.delete_package(pkg["id"])


def test_import_zip_and_zipslip(lib, tmp_path):
    mid = lib.add_manufacturer("ZTEST")
    moid = lib.add_model(mid, "M")
    z = tmp_path / "drv.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("win64/tm.inf", INF)
        zf.writestr("win64/tm.cat", "x")
        zf.writestr("__MACOSX/._junk", "x")
    lib.import_into_model(moid, z)
    lib.sync()
    pk = lib.packages(moid)
    assert len(pk) == 1 and pk[0]["pkg_type"] == "INF" and pk[0]["arch"] == "x64,x86"
    bad = tmp_path / "evil.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("../../evil.txt", "x")
    with pytest.raises(ValidationError):
        lib.import_into_model(moid, bad)
    assert not (tmp_path / "evil.txt").exists()
    with pytest.raises(ValidationError):
        (tmp_path / "x.txt").write_text("x")
        lib.import_into_model(moid, tmp_path / "x.txt")


def test_integrity_and_install_block(lib):
    from app.drivers.installers import install_package, precheck
    (lib.root / "EPSON" / "TM").mkdir()
    f = lib.root / "EPSON" / "TM" / "tm.inf"
    f.write_text(INF)
    lib.sync()
    pid = lib.packages()[0]["id"]
    assert lib.verify_integrity(pid)[0][1] == "ok"
    f.write_text(INF + "\n; manipulado")
    assert lib.verify_integrity(pid)[0][1] == "modificado"
    pc = precheck(lib, pid)
    assert not pc.ok and any("SHA-256" in b for b in pc.blocking)
    import sys
    if not sys.platform.startswith("win"):
        assert any("no se instalan" in b for b in pc.blocking)  # INF en macOS
    r = install_package(lib, pid)
    assert not r.ok


def test_metadata_override(lib):
    (lib.root / "BIENEX" / "M1").mkdir()
    f = lib.root / "BIENEX" / "M1" / "setup.msi"
    f.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100)
    lib.sync()
    pid = lib.packages()[0]["id"]
    lib.update_package_metadata(pid, arch="x64", version="1.2", driver_names=["BIENEX 80mm"])
    r = lib.package(pid)
    assert r["arch"] == "x64" and json.loads(r["driver_names"]) == ["BIENEX 80mm"]
    # el override sobrevive a un re-análisis
    lib.db.execute("UPDATE driver_packages SET sha256='x', updated_at='2000' WHERE id=?", (pid,))
    lib.sync()
    assert lib.package(pid)["version"] == "1.2"


def test_seed_bundled_drivers(tmp_path):
    """Los drivers incluidos se copian una sola vez y nunca pisan ni resucitan archivos del técnico."""
    from app.database.db import Database, set_db
    from app.drivers.seed import seed_bundled_drivers

    set_db(Database(tmp_path / "s.db"))
    src, dst = tmp_path / "base", tmp_path / "DRIVERS"
    (src / "BIENEX" / "POS-80").mkdir(parents=True)
    (src / "BIENEX" / "POS-80" / "POS-80-Series.exe").write_bytes(b"MZ nuevo")
    (src / "EPSON" / "TM-T20").mkdir(parents=True)
    (src / "EPSON" / "TM-T20" / "driver.inf").write_text("x")
    (dst / "EPSON" / "TM-T20").mkdir(parents=True)
    (dst / "EPSON" / "TM-T20" / "driver.inf").write_text("del tecnico")

    copied = seed_bundled_drivers(src, dst)
    assert copied == ["BIENEX/POS-80/POS-80-Series.exe"]
    assert (dst / "BIENEX" / "POS-80" / "POS-80-Series.exe").read_bytes() == b"MZ nuevo"
    assert (dst / "EPSON" / "TM-T20" / "driver.inf").read_text() == "del tecnico"   # no se pisa
    # el técnico lo borra: no vuelve a aparecer
    (dst / "BIENEX" / "POS-80" / "POS-80-Series.exe").unlink()
    assert seed_bundled_drivers(src, dst) == []
    assert not (dst / "BIENEX" / "POS-80" / "POS-80-Series.exe").exists()
    # un driver nuevo en una actualización sí llega
    (src / "XPRINTER").mkdir()
    (src / "XPRINTER" / "xp80.inf").write_text("y")
    assert seed_bundled_drivers(src, dst) == ["XPRINTER/xp80.inf"]


def test_bienex_driver_is_bundled():
    from app.core import paths
    from app.drivers.analyzers import analyze
    f = paths.bundled_drivers_dir() / "BIENEX" / "POS-80" / "POS-80-Series.exe"
    assert f.exists()
    info = analyze(f)
    assert info.pkg_type == "EXE" and info.os == "windows"


def test_sync_concurrent_no_errors(lib):
    """Dos sincronizaciones a la vez (inicio de la app + pantalla Drivers) no deben chocar."""
    import threading

    from app.drivers.library import DriverLibrary
    d = lib.root / "BIENEX" / "POS-80"
    d.mkdir(parents=True, exist_ok=True)
    for i in range(5):
        (d / f"drv{i}.ppd").write_text('*PPD-Adobe: "4.3"\n*NickName: "X"\n')
    reps, errs = [], []

    def run():
        try:
            reps.append(DriverLibrary(lib.root).sync())
        except Exception as e:  # noqa: BLE001
            errs.append(e)
    ts = [threading.Thread(target=run) for _ in range(3)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs and all(not r.errors for r in reps), (errs, [r.errors for r in reps])


def test_manufacturer_tool_is_not_a_driver(lib, monkeypatch):
    """Un programa del fabricante marcado como herramienta se lista aparte y se abre (no se instala)."""
    import json
    import shutil

    from app.core import paths
    from app.drivers import installers
    src = paths.bundled_drivers_dir() / "BIENEX" / "POS-80"
    d = lib.root / "BIENEX" / "POS-80"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "LAN Port Setting Tool.exe", d)
    shutil.copy2(src / ".LAN Port Setting Tool.exe.eredes.json", d)
    shutil.copy2(src / "POS-80-Series.exe", d)
    lib.sync()
    tools = lib.tools()
    assert [t["filename"] for t in tools] == ["LAN Port Setting Tool.exe"]
    moid = tools[0]["model_id"]
    assert [p["filename"] for p, _ok, _w in lib.compatible_packages(moid)] == ["POS-80-Series.exe"]
    assert "cambiar la IP" in tools[0]["requirements"]
    # en macOS no se abre (es un programa de Windows) y nunca se ejecuta un archivo alterado
    launched = []
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: launched.append(a))
    monkeypatch.setattr(installers, "os_key", lambda: "windows")
    monkeypatch.setattr(installers, "arch_key", lambda: "x64")
    assert installers.open_tool(lib, tools[0]["id"]).ok and launched
    (d / "LAN Port Setting Tool.exe").write_bytes(b"MZ alterado")
    assert not installers.open_tool(lib, tools[0]["id"]).ok and len(launched) == 1
    assert json.loads((d / ".LAN Port Setting Tool.exe.eredes.json").read_text())["tool"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="Abre el programa real (Windows)")
def test_lan_tool_really_opens_on_windows(lib):
    import shutil
    import subprocess
    import time

    from app.core import paths
    from app.drivers import installers
    src = paths.bundled_drivers_dir() / "BIENEX" / "POS-80"
    d = lib.root / "BIENEX" / "POS-80"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "LAN Port Setting Tool.exe", d)
    shutil.copy2(src / ".LAN Port Setting Tool.exe.eredes.json", d)
    lib.sync()
    r = installers.open_tool(lib, lib.tools()[0]["id"])
    assert r.ok, r.message + r.detail
    time.sleep(4)
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq LAN Port Setting Tool.exe"],
                         capture_output=True, text=True).stdout
    subprocess.run(["taskkill", "/F", "/IM", "LAN Port Setting Tool.exe"], capture_output=True)
    assert "LAN Port Setting Tool.exe" in out, out


def test_brand_drivers_are_bundled():
    """Los drivers de cada marca que instala el equipo viajan dentro de la app."""
    from app.core import paths
    base = paths.bundled_drivers_dir()
    for rel in ("BIENEX/POS-80/POS-80-Series.exe", "XPRINTER/XP-80/XP80 Driver Setup V7.77.exe", "CBX/POS89E/SP-DRV2155Win.exe"):
        info = analyzers.analyze(base / rel)
        assert info.pkg_type == "EXE" and info.os == "windows" and "x64" in info.arch, rel


def test_advice_in_plain_words():
    from app.diagnostics.advice import advise, advise_net
    from app.diagnostics.connectivity import ConnCheck
    from app.diagnostics.printer_diag import Check
    off = advise([Check("Red", "Ping ICMP", "INDETERMINADO"), Check("Red", "Puerto TCP 9100", "DESCONECTADO")])
    assert off.tone == "bad" and "conexión" in off.title and off.problems[0].fix == "find"
    paper = advise([Check("Red", "Puerto TCP 9100", "OK"), Check("Impresora (ESC/POS)", "En línea", "ERROR"),
                    Check("Impresora (ESC/POS)", "Papel", "ERROR")])
    assert [p.title for p in paper.problems] == ["No tiene papel"]
    assert advise([Check("Red", "Puerto TCP 9100", "OK")]).tone == "ok"
    net = [ConnCheck("Ping al gateway", True, ""), ConnCheck("Resolución DNS", False, ""), ConnCheck("Conexión externa (x)", False, "")]
    assert "router responde" in advise_net(net).title
