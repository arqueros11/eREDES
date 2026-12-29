"""Traduce el diagnóstico técnico a «qué pasa y cómo se arregla», en palabras de todos los días.

No inventa nada: cada consejo sale de una comprobación real de `printer_diag.diagnose`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .printer_diag import DESCONECTADO, ERROR, OK, Check


@dataclass
class Problem:
    title: str
    text: str
    tone: str = "bad"                 # bad | warn
    fix: str = ""                     # acción que lo arregla (ver FIXES)


@dataclass
class Advice:
    title: str
    text: str
    tone: str                         # ok | warn | bad
    problems: list[Problem] = field(default_factory=list)


# acción -> texto del botón
FIXES = {
    "restart_spooler": "Reiniciar servicio de impresión",
    "resume_queue": "Reactivar la impresora",
    "clear_queue": "Quitar trabajos atascados",
    "find": "Buscarla en la red",
    "edit": "Corregir la IP",
    "install": "Instalarla ahora",
}


def advise(checks: list[Check], queue: str | None = None) -> Advice:
    by = {c.name: c for c in checks}
    out: list[Problem] = []

    def bad(name: str) -> bool:
        return name in by and by[name].status == ERROR

    tcp = next((c for c in checks if c.name.startswith("Puerto TCP")), None)
    ping = by.get("Ping ICMP")
    if tcp and tcp.status == DESCONECTADO:
        if ping and ping.status == OK:
            out.append(Problem("Esa IP responde, pero no como impresora",
                               "Hay un equipo en esa IP, pero no acepta impresiones en ese puerto. Puede ser otro "
                               "equipo que tomó la IP, o el puerto está mal.", "bad", "find"))
        else:
            out.append(Problem("No hay conexión con la impresora",
                               "Revisa que esté prendida y con el cable de red puesto. Si está prendida, quizá "
                               "cambió de IP: búscala en la red.", "bad", "find"))
    if bad("Servicio de impresión"):
        out.append(Problem("El servicio de impresión está detenido",
                           "Mientras esté detenido, esta PC no imprime en ninguna impresora.", "bad", "restart_spooler"))
    if bad("Cola de impresión"):
        if "no existe" in by["Cola de impresión"].detail:
            out.append(Problem("No está instalada en esta PC", by["Cola de impresión"].detail, "bad", "install"))
        else:
            out.append(Problem("La impresora está pausada en esta PC",
                               by["Cola de impresión"].detail, "bad", "resume_queue"))
    if bad("Dirección configurada"):
        out.append(Problem("Está configurada con otra dirección", by["Dirección configurada"].detail, "bad", "edit"))
    jobs = by.get("Trabajos en cola")
    if jobs:
        out.append(Problem("Hay trabajos esperando", jobs.detail + ". Uno atascado puede frenar a los demás.",
                           "bad" if jobs.status == ERROR else "warn", "clear_queue"))
    if bad("Papel"):
        out.append(Problem("No tiene papel", "Ponle un rollo nuevo y cierra bien la tapa."))
    elif bad("Papel casi agotado"):
        out.append(Problem("Queda poco papel", "Conviene cambiar el rollo pronto.", "warn"))
    if bad("Tapa"):
        out.append(Problem("La tapa está abierta", "Ciérrala hasta que haga clic."))
    if bad("Cortador"):
        out.append(Problem("El cortador está trabado",
                           "Apágala, abre la tapa, quita el papel atascado y vuelve a prenderla."))
    if bad("Temperatura / error recuperable"):
        out.append(Problem("El cabezal está muy caliente", "Déjala descansar unos minutos; se recupera sola."))
    if bad("Error irrecuperable"):
        out.append(Problem("Falla interna de la impresora", "Apágala y préndela. Si sigue, necesita servicio técnico."))
    if bad("En línea") and not any(p.title.startswith(("No tiene papel", "La tapa", "El cortador")) for p in out):
        out.append(Problem("La impresora está fuera de línea", "Pulsa el botón FEED o apágala y préndela."))
    if bad("Errores detectados"):
        out.append(Problem("La impresora informa un error", by["Errores detectados"].detail))
    elif bad("Estado (Printer-MIB)"):
        out.append(Problem("La impresora informa un estado raro", by["Estado (Printer-MIB)"].detail, "warn"))

    hard = [p for p in out if p.tone == "bad"]
    if hard:
        n = len(hard)
        return Advice(hard[0].title if n == 1 else f"Encontré {n} problemas", hard[0].text if n == 1 else
                      "Empieza por el primero.", "bad", hard + [p for p in out if p.tone != "bad"])
    if out:
        return Advice("Funciona, pero hay un aviso", out[0].title + ".", "warn", out)
    return Advice("Todo está bien", "Tiene conexión y no informa errores. Imprime una prueba para confirmarlo.", "ok")


def advise_net(checks) -> Advice:
    """Resumen simple de la prueba de conexión (ver connectivity.run_connectivity)."""
    gw = next((c for c in checks if "gateway" in c.name.lower()), None)
    dns = next((c for c in checks if "DNS" in c.name and "Conexión" not in c.name), None)
    ext = [c for c in checks if c.name.startswith("Conexión externa")]
    stab = next((c for c in checks if c.name.startswith("Estabilidad")), None)
    out = any(c.ok for c in ext)
    if gw and gw.ok is False and not out:
        return Advice("No hay conexión con el router", "El problema está dentro del local: revisa el cable, el Wi-Fi o el router.",
                      "bad")
    if ext and not out:
        return Advice("El router responde, pero no hay internet", "Reinicia el router. Si sigue igual, llama al proveedor.", "bad")
    if dns and dns.ok is False:
        return Advice("Hay internet, pero falla el DNS", "Las páginas no abren por nombre. Reinicia el router o usa el DNS 8.8.8.8.",
                      "bad")
    if stab and stab.ok is False:
        return Advice("Hay internet, pero es inestable", "Se pierden datos o hay cortes. Prueba por cable y reinicia el router.",
                      "warn")
    return Advice("Internet funciona bien", "Router, DNS y salida a internet responden.", "ok")
