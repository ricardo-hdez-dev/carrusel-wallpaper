"""Integración con XFCE: fondo en xfdesktop, tema GTK/xfwm4 y comandos de recarga."""
from __future__ import annotations

import re
import shutil
import subprocess

_RE_FONDO = re.compile(r"^/backdrop/screen\d+/monitor[^/]+/workspace\d+/last-image$")


def _xfconf(*args, timeout=5):
    return subprocess.run(["xfconf-query", *args], capture_output=True, text=True,
                          timeout=timeout)


def hay_xfconf():
    return shutil.which("xfconf-query") is not None


def propiedades_fondo():
    r = _xfconf("-c", "xfce4-desktop", "-l")
    return [p for p in r.stdout.split() if _RE_FONDO.match(p)]


def fondo_actual():
    props = propiedades_fondo()
    if not props:
        return None
    # Prefiere el monitor principal; si no, el primero
    r = _xfconf("-c", "xfce4-desktop", "-p", props[0])
    return r.stdout.strip() or None


def poner_fondo(ruta):
    """El mismo fondo en todos los monitores y espacios de trabajo conocidos."""
    props = propiedades_fondo()
    for p in props:
        _xfconf("-c", "xfce4-desktop", "-p", p, "-s", str(ruta))
    return len(props)


def tema_actual():
    gtk = _xfconf("-c", "xsettings", "-p", "/Net/ThemeName").stdout.strip()
    wm = _xfconf("-c", "xfwm4", "-p", "/general/theme").stdout.strip()
    return gtk, wm


def poner_tema(gtk_nombre, wm_nombre=None):
    _xfconf("-c", "xsettings", "-p", "/Net/ThemeName", "-s", gtk_nombre)
    _xfconf("-c", "xfwm4", "-p", "/general/theme", "-s", wm_nombre or gtk_nombre)


def ejecutar(cmd, timeout=15):
    """Ejecuta un comando de recarga en su propia sesión (no muere con nosotros)."""
    try:
        r = subprocess.run(["sh", "-c", cmd], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           text=True, timeout=timeout, start_new_session=True)
        return r.returncode, r.stderr.strip()
    except subprocess.TimeoutExpired:
        return -1, f"tiempo agotado ({timeout} s)"


def notificar(titulo, cuerpo="", icono=None):
    if shutil.which("notify-send"):
        args = ["notify-send", "-a", "carrusel-wallpaper", titulo, cuerpo]
        if icono:
            args[1:1] = ["-i", str(icono)]
        subprocess.run(args, timeout=5, capture_output=True)
