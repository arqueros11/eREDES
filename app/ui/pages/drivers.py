"""Drivers: tu biblioteca de controladores y programas de cada marca, en una sola lista."""
from __future__ import annotations

import json

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog

from app.core import paths
from app.core.platform_info import arch_key, os_key
from app.core.validation import ValidationError

from ..bus import bus, notify
from ..dialogs import need_admin
from ..ios import (AdaptiveBox, Combo, FieldRow, Group, Notice, Row, Sheet, ask_text, big_button, choose, field,
                   hero_button)
from ..widgets import TaskPanel, confirm, info_dialog
from .base import BasePage

SIG_LABEL = {"valida": "Firma válida", "invalida": "Firma inválida", "sin_firma": "Sin firma", "no_verificable": "Sin verificar",
             "no_verificada": "Sin verificar", "no_aplica": "No lleva firma"}
FILES = "Drivers (*.inf *.exe *.msi *.pkg *.mpkg *.ppd *.gz *.dmg *.zip);;Todos (*)"


def _lib():
    from app.drivers.library import DriverLibrary
    return DriverLibrary()


class DriversPage(BasePage):
    key = "drivers"
    title = "Drivers"
    hint = "Tus controladores y programas por marca, listos para instalar."
    icon = "mdi6.folder-cog"
    color = "teal"

    def __init__(self):
        super().__init__()
        bar = AdaptiveBox(480)
        self.search = field("Buscar driver, marca o modelo")
        self.search.setMinimumHeight(50)
        self.search.textChanged.connect(lambda _t: self.load())
        bar.add(self.search, 1)
        bar.add(hero_button("Agregar driver", "mdi6.plus", self.add_driver))
        self.hero.add(bar)
        self.task = TaskPanel()
        self.add(self.task)
        from PySide6.QtWidgets import QVBoxLayout
        self.list = QVBoxLayout()
        self.list.setSpacing(20)
        self.add(self.list)
        self.groups: list[Group] = []
        self.note = Notice()
        self.note.hide()
        self.add(self.note)
        g = Group("Más")
        g.add(Row("Marcas y modelos", "Crear, cambiar nombre o eliminar", "mdi6.tune", "indigo", on_click=self.brands))
        g.add(Row("Abrir la carpeta DRIVERS", "", "mdi6.folder-open", "blue",
                  on_click=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.drivers_dir())))))
        g.add(Row("Leer la carpeta otra vez", "Si copiaste archivos a mano", "mdi6.refresh", "teal", on_click=self.sync, chevron=False))
        g.add(Row("Comprobar archivos", "Que ninguno esté dañado o cambiado", "mdi6.shield-check", "green", on_click=self.verify_all,
                  chevron=False))
        g.add(Row("Buscar repetidos", "", "mdi6.content-copy", "gray", on_click=self.duplicates, chevron=False))
        self.add(g)
        self.end()
        bus.data_changed.connect(lambda area: area == "drivers" and self._shown_once and self.load())

    def first_show(self):
        self.load()
        self.sync(quiet=True)

    # ------------------------------------------------------------ lista
    def sync(self, quiet: bool = False):
        def done(rep):
            self.load()
            if rep.errors:
                info_dialog(self, "Algunos archivos no se pudieron leer", f"{len(rep.errors)} con problemas", "\n".join(rep.errors), "warning")
            elif not quiet:
                notify("ok", "Carpeta leída", f"{rep.added} nuevos · {rep.updated} cambiados · {rep.removed} quitados")
        self.task.run(lambda ctx: _lib().sync(ctx.progress), on_result=done)

    def load(self):
        for g in self.groups:
            self.list.removeWidget(g)
            g.hide()
            g.deleteLater()
        self.groups = []
        q = self.search.text().strip()
        rows = _lib().packages(search=q) if q else _lib().packages()
        by: dict[str, list] = {}
        for r in rows:
            by.setdefault(r["manufacturer"], []).append(r)
        for m, rs in sorted(by.items()):
            g = Group(m.replace("_", " ").title() if len(m) > 6 else m)
            for r in sorted(rs, key=lambda x: (x["model"], x["pkg_type"] == "TOOL", x["filename"])):
                self._row(g, r)
            self.list.addWidget(g)
            self.groups.append(g)
        self.note.setVisible(not rows)
        if q:
            self.note.set("No encontré ninguno", f"Nada coincide con «{q}».", "info")
        else:
            self.note.set("Todavía no hay drivers", "Pulsa «Agregar driver» y elige el archivo del fabricante.", "info")

    def _row(self, g, r):
        from app.drivers.analyzers import is_compatible
        tool = r["pkg_type"] == "TOOL"
        ok, _why = is_compatible(r["os"], r["arch"], os_key(), arch_key())
        name = r["filename"].rsplit(".", 1)[0] if tool else r["filename"]
        kind = "Programa para configurarla" if tool else f"Driver {r['pkg_type']}"
        val, tone = ("Instalado", "ok") if r["installed"] else ("", "") if ok else (
            "Solo Windows" if r["os"] == "windows" else "Solo Mac" if r["os"] == "macos" else "No sirve aquí", "muted")
        g.add(Row(name, f"{r['model'].strip('_').title() if r['model'].startswith('_') else r['model']} · {kind}",
                  "mdi6.tools" if tool else "mdi6.printer", ("teal" if tool else "blue") if ok else "gray", value=val, tone=tone,
                  on_click=lambda pid=r["id"]: self.open_pkg(pid)))

    # ------------------------------------------------------------ un paquete
    def open_pkg(self, pid: int):
        from app.drivers.installers import precheck
        lib = _lib()
        r = lib.package(pid)
        if not r:
            self.load()
            return
        tool = r["pkg_type"] == "TOOL"
        s = Sheet(self, r["filename"], 540)
        act: list = []

        def go(k):
            act.append(k)
            s.accept()
        if tool:
            ok = os_key() == "windows"
            s.add(Notice("Programa del fabricante", r["requirements"] or "", "info") if ok else
                  Notice("Es un programa de Windows", "Ábrelo desde eREDES en una PC con Windows.", "warn"))
        else:
            pc = precheck(lib, pid)
            ok = pc.ok
            s.add(Notice("Listo para instalar" if ok else "No sirve en este equipo",
                         "\n".join(pc.warnings if ok else pc.blocking), "ok" if ok else "warn"))
        b = big_button("Abrir" if tool else "Instalar", "Primary", "mdi6.open-in-new" if tool else "mdi6.check-bold",
                       lambda: go("open" if tool else "install"))
        b.setEnabled(ok)
        s.add(b)
        g = Group()
        g.add(Row("Marca y modelo", value=f"{r['manufacturer']} {r['model']}"))
        if r["version"]:
            g.add(Row("Versión", value=r["version"]))
        g.add(Row("Funciona en", value=f"{r['os'].title()} · {r['arch']}"))
        g.add(Row("Firma", value=SIG_LABEL.get(r["signature_status"], r["signature_status"])))
        names = json.loads(r["driver_names"] or "[]")
        if names:
            g.add(Row("Controladores", ", ".join(names), wrap=True))
        s.add(g)
        g = Group()
        g.add(Row("Comprobar archivo y firma", "", "mdi6.shield-check", "green", on_click=lambda: go("verify")))
        g.add(Row("Reemplazar por una versión nueva", "", "mdi6.refresh", "blue", on_click=lambda: go("update")))
        if not tool:
            g.add(Row("Corregir sus datos", "Sistema, versión y nombre", "mdi6.pencil", "indigo", on_click=lambda: go("meta")))
        g.add(Row("Eliminar", "Va a la papelera de eREDES", "mdi6.delete", "red", on_click=lambda: go("del"), title_tone="bad"))
        s.add(g)
        s.exec()
        k = act[0] if act else ""
        {"open": self.open_tool, "install": self.install, "verify": self.verify_one, "update": self.update_pkg, "meta": self.edit_meta,
         "del": self.del_pkg}.get(k, lambda _p: None)(pid)

    def _try(self, fn, *a, ok_msg=""):
        try:
            r = fn(*a)
            if ok_msg:
                notify("ok", ok_msg)
            return True if r is None else r
        except (ValidationError, OSError) as e:
            info_dialog(self, "No se pudo", str(e), kind="error")
            return None

    def open_tool(self, pid):
        from app.drivers.installers import open_tool
        self.task.run(lambda _c: open_tool(_lib(), pid), cancellable=False, on_result=lambda r: notify("ok", r.message) if r.ok else
                      info_dialog(self, "No se pudo abrir", r.message, r.detail, "warning"))

    def install(self, pid, confirmed=False, chosen=None):
        from app.drivers.installers import install_package
        if need_admin(self):
            return
        names = json.loads(_lib().package(pid)["driver_names"] or "[]")
        if len(names) > 1 and not chosen:
            n = choose(self, "¿Qué modelo es?", [(x, x, "mdi6.printer", "blue") for x in names[:60]])
            if not n:
                return
            chosen = [n]

        def done(r):
            from PySide6.QtCore import QTimer
            QTimer.singleShot(40, lambda: after(r))

        def after(r):
            if r.ok:
                notify("ok", "Driver instalado", r.message)
                self.load()
            elif r.data.get("needs_confirmation"):
                if confirm(self, "Antes de instalar", "Revisa los avisos.", r.detail, danger=True, ok_text="Instalar",
                           require_check="Confío en el origen de este driver"):
                    self.install(pid, True, chosen)
            else:
                info_dialog(self, "No se pudo instalar", r.message, r.detail, "error")
        self.task.run(lambda _c: install_package(_lib(), pid, confirmed, chosen), on_result=done)

    def del_pkg(self, pid):
        if confirm(self, "¿Eliminar este archivo?", "Se mueve a la papelera de eREDES.", danger=True, ok_text="Eliminar"):
            if self._try(_lib().delete_package, pid, ok_msg="Eliminado"):
                self.load()

    def edit_meta(self, pid):
        lib = _lib()
        r = lib.package(pid)
        s = Sheet(self, "Datos del driver", 520)
        g = Group(footer="El nombre del controlador debe ser exactamente el que muestra el sistema.")
        os_ = Combo()
        os_.addItems(["windows", "macos", "multiplataforma", "desconocido"])
        os_.setCurrentText(r["os"])
        arch, ver = field("x64, x86, arm64", r["arch"]), field("1.0", r["version"])
        names = field("POS-80", ", ".join(json.loads(r["driver_names"] or "[]")))
        for t, w in (("Sistema", os_), ("Procesador", arch), ("Versión", ver), ("Controlador", names)):
            g.add(FieldRow(t, w))
        s.add(g)
        s.add_button(big_button("Guardar", "Primary", None, s.accept))
        if s.exec():
            self._try(lambda: lib.update_package_metadata(
                pid, os_=os_.currentText(), arch=arch.text().strip(), version=ver.text().strip(),
                driver_names=[x.strip() for x in names.text().split(",") if x.strip()]), ok_msg="Guardado")
            self.load()

    def update_pkg(self, pid):
        f, _ = QFileDialog.getOpenFileName(self, "Elegir la versión nueva")
        if f and confirm(self, "Reemplazar archivo", "La versión actual va a la papelera de eREDES.", ok_text="Reemplazar"):
            if self._try(_lib().update_package_file, pid, f, ok_msg="Reemplazado"):
                self.sync(quiet=True)

    def verify_one(self, pid):
        def work(_c):
            lib = _lib()
            return lib.verify_integrity(pid), lib.reverify_signature(pid)

        def done(res):
            st, det, sig = res[0][0][1], res[0][0][2], res[1]
            info_dialog(self, "El archivo está bien" if st == "ok" else "El archivo cambió o falta",
                        SIG_LABEL.get(sig[0], sig[0]), f"{det}\n{sig[1]}", "ok" if st == "ok" else "error")
            self.load()
        self.task.run(work, on_result=done)

    def verify_all(self):
        def done(res):
            bad = [(r, st, d) for r, st, d in res if st != "ok"]
            info_dialog(self, "Todo está bien" if not bad else "Hay archivos con problemas", f"{len(res) - len(bad)} de {len(res)} correctos",
                        "\n".join(f"{r['manufacturer']}/{r['model']}/{r['filename']}: {st} — {d}" for r, st, d in bad),
                        "ok" if not bad else "warning")
        self.task.run(lambda ctx: _lib().verify_integrity(progress=ctx.progress), on_result=done)

    def duplicates(self):
        groups = _lib().duplicates()
        if not groups:
            notify("ok", "No hay repetidos")
            return
        info_dialog(self, "Archivos repetidos", f"{len(groups)} archivos están más de una vez",
                    "\n\n".join("\n".join(r["rel_path"] for r in g) for g in groups), "warning")

    # ------------------------------------------------------------ agregar
    def add_driver(self):
        k = choose(self, "¿Qué vas a agregar?", [
            ("Un archivo", "file", "mdi6.file-document", "blue", "INF, EXE, MSI, PKG, PPD, DMG o ZIP"),
            ("Una carpeta completa", "dir", "mdi6.folder-open", "orange", "Cuando el driver trae varios archivos")])
        if not k:
            return
        src = (QFileDialog.getOpenFileName(self, "Elegir driver", "", FILES)[0] if k == "file" else
               QFileDialog.getExistingDirectory(self, "Elegir carpeta del driver"))
        if src:
            self.import_from(src)

    def import_from(self, src: str):
        lib = _lib()
        s = Sheet(self, "¿De qué impresora es?", 500)
        g = Group(footer="Si la marca o el modelo no están, escríbelos y se crean.")
        brand, model = Combo(editable=True), Combo(editable=True)
        mfrs = {m["name"]: m["id"] for m in lib.manufacturers()}
        brand.addItems(list(mfrs))

        def models():
            model.clear()
            mid = mfrs.get(brand.currentText().strip().upper())
            model.addItems([m["name"] for m in lib.models(mid)] if mid else [])
        brand.currentTextChanged.connect(lambda _t: models())
        models()
        g.add(FieldRow("Marca", brand))
        g.add(FieldRow("Modelo", model))
        s.add(g)
        s.add_button(big_button("Agregar", "Primary", None, s.accept))
        if not s.exec():
            return
        b, m = brand.currentText().strip(), model.currentText().strip() or "OTROS"
        if not b:
            notify("warning", "Falta la marca")
            return
        try:
            mid = mfrs.get(b.upper()) or lib.add_manufacturer(b)
            moid = next((x["id"] for x in lib.models(mid) if x["name"].lower() == m.lower()), None) or lib.add_model(mid, m)
        except (ValidationError, OSError) as e:
            info_dialog(self, "No se pudo crear", str(e), kind="error")
            return

        def work(ctx):
            li = _lib()
            made = li.import_into_model(moid, src, ctx.progress)
            li.sync(ctx.progress)
            return made

        def done(made):
            notify("ok", "Agregado", ", ".join(c.name for c in made))
            bus.data_changed.emit("drivers")
        self.task.run(work, on_result=done, on_error=lambda e: info_dialog(self, "No se pudo agregar", e, kind="error"))

    # ------------------------------------------------------------ marcas y modelos
    def brands(self):
        lib = _lib()
        k = choose(self, "Marcas", [("Marca nueva", "+", "mdi6.plus", "green"),
                                    *[(m["name"], m["id"], "mdi6.folder-cog", "teal" if m["n_packages"] else "gray",
                                       f"{m['n_packages']} archivos") for m in lib.manufacturers()]])
        if k == "+":
            n = ask_text(self, "Marca nueva", "Nombre", ok="Crear")
            if n and self._try(lib.add_manufacturer, n, ok_msg=f"{n.upper()} creada"):
                self.load()
        elif k:
            self._brand(k)

    def _brand(self, mid):
        lib = _lib()
        row = lib.db.one("SELECT * FROM manufacturers WHERE id=?", (mid,))
        k = choose(self, row["name"], [
            ("Modelo nuevo", ("new", 0), "mdi6.plus", "green"),
            *[(m["name"], ("model", m["id"], m["name"]), "mdi6.printer", "blue", f"{m['n_packages']} archivos") for m in lib.models(mid)],
            ("Cambiar nombre de la marca", ("ren", 0), "mdi6.pencil", "indigo"), ("Eliminar la marca", ("del", 0), "mdi6.delete", "red")])
        if not k:
            return
        if k[0] == "new":
            n = ask_text(self, "Modelo nuevo", "Nombre del modelo", ok="Crear")
            if n:
                self._try(lib.add_model, mid, n, ok_msg=f"{n} creado")
        elif k[0] == "ren":
            n = ask_text(self, "Cambiar nombre", "Nombre", row["name"])
            if n:
                self._try(lib.rename_manufacturer, mid, n, row["notes"], row["limitations"], ok_msg="Guardado")
        elif k[0] == "del":
            if confirm(self, f"¿Eliminar {row['name']}?", "Su carpeta va a la papelera de eREDES.", danger=True, ok_text="Eliminar"):
                self._try(lib.delete_manufacturer, mid, ok_msg="Marca eliminada")
        else:
            _t, moid, name = k
            a = choose(self, name, [("Cambiar nombre", "ren", "mdi6.pencil", "indigo"), ("Eliminar", "del", "mdi6.delete", "red")])
            if a == "ren":
                n = ask_text(self, "Cambiar nombre", "Nombre del modelo", name)
                if n:
                    self._try(lib.rename_model, moid, n, ok_msg="Guardado")
            elif a == "del" and confirm(self, f"¿Eliminar {name}?", "Su carpeta va a la papelera de eREDES.", danger=True,
                                        ok_text="Eliminar"):
                self._try(lib.delete_model, moid, ok_msg="Modelo eliminado")
        self.load()
