"""Drivers incluidos en eREDES → carpeta DRIVERS del técnico.

Los drivers que se agregan al proyecto (carpeta DRIVERS del repositorio) viajan dentro de la app.
Al abrirla se copian a la carpeta DRIVERS de ese equipo, así llegan también con cada actualización.

Reglas:
  * Nunca se sobrescribe ni se borra nada de la carpeta del técnico.
  * Cada archivo se copia una sola vez: si el técnico lo borra, no vuelve a aparecer.
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

log = logging.getLogger("eredes.drivers.seed")

SEEDED_KEY = "seeded_drivers"


def seed_bundled_drivers(src: Path | None = None, dst: Path | None = None) -> list[str]:
    """Copia los drivers incluidos que falten. Devuelve las rutas relativas copiadas."""
    from app.core import config, paths
    src = src or paths.bundled_drivers_dir()
    dst = dst or paths.drivers_dir()
    if not src.is_dir():
        return []
    try:
        if src.resolve() == dst.resolve():   # en desarrollo son la misma carpeta
            return []
    except OSError:
        return []
    seeded = set(config.get(SEEDED_KEY) or [])
    copied: list[str] = []
    for f in sorted(src.rglob("*")):
        if not f.is_file() or f.name in (".DS_Store", "Thumbs.db"):
            continue
        rel = f.relative_to(src).as_posix()
        if rel in seeded:
            continue
        target = dst / rel
        seeded.add(rel)
        if target.exists():
            continue                     # ya lo tiene (o el técnico puso uno con el mismo nombre)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".eredes-tmp")
            shutil.copy2(f, tmp)
            tmp.replace(target)
            if f.name != ".keep":
                copied.append(rel)
        except OSError as e:
            seeded.discard(rel)          # se reintentará la próxima vez
            log.warning("No se pudo copiar el driver incluido %s: %s", rel, e)
    config.set(SEEDED_KEY, sorted(seeded))
    if copied:
        log.info("Drivers incluidos copiados a %s: %s", dst, ", ".join(copied))
    return copied
