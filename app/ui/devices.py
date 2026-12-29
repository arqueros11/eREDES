"""Cómo se muestra cada tipo de equipo de la red: icono, color y nombre corto."""
from __future__ import annotations

_LOOK = [  # (texto en dev_type, icono, color, nombre)
    ("Posible impresora", "mdi6.printer", "orange", "Quizá impresora"),
    ("Impresora", "mdi6.printer", "green", "Impresora"),
    ("Cámara", "mdi6.cctv", "purple", "Cámara o grabador"),
    ("Router", "mdi6.router-wireless", "blue", "Router"),
    ("Equipo de red", "mdi6.router-wireless", "blue", "Equipo de red"),
    ("Este equipo", "mdi6.laptop", "indigo", "Esta PC"),
    ("Computadora", "mdi6.monitor", "indigo", "Computadora"),
    ("TV", "mdi6.television", "pink", "Televisor"),
    ("Celular", "mdi6.cellphone", "teal", "Celular o laptop"),
    ("Dispositivo Apple", "mdi6.apple", "gray", "Apple"),
    ("Equipo con SSH", "mdi6.server", "gray", "Servidor"),
]


def look(dev_type: str) -> tuple[str, str, str]:
    for key, icon, color, name in _LOOK:
        if (dev_type or "").startswith(key):
            return icon, color, name
    return "mdi6.help", "gray", dev_type or "Equipo"


def is_printer(dev_type: str) -> bool:
    return "mpresora" in (dev_type or "")


def is_virtual_printer(name: str, driver: str = "") -> bool:
    t = f"{name} {driver}".lower()
    return any(w in t for w in ("print to pdf", "xps", "onenote", "fax", "pdf", "anydesk", "send to"))
