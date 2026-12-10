"""Rotación automática con un timer de systemd --user (cero procesos en reposo).

El timer lanza `carrusel-wallpaper rotar`, que aplica el siguiente fondo (o uno
al azar) y termina. Si la ventana activa está en pantalla completa (un juego,
un video), se salta ese turno para no causar tirones.
"""
from __future__ import annotations

import os
import random
import shutil
import subprocess
from pathlib import Path

from . import config, escritorio
from .config import APP

UNIDAD = f"{APP}-rotar"
SYSTEMD_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user"
MINIMO_MIN = 30  # acordado: equipo modesto, rotar como mínimo cada 30 minutos


def ventana_en_pantalla_completa():
    """True si la ventana activa está en pantalla completa (requiere python-xlib)."""
    try:
        from Xlib import X, display
    except ImportError:
        return False
    try:
        d = display.Display()
        raiz = d.screen().root
        activa = raiz.get_full_property(d.intern_atom("_NET_ACTIVE_WINDOW"), X.AnyPropertyType)
        if not activa or not activa.value or not activa.value[0]:
            return False
        ventana = d.create_resource_object("window", activa.value[0])
        estado = ventana.get_full_property(d.intern_atom("_NET_WM_STATE"), X.AnyPropertyType)
        completa = d.intern_atom("_NET_WM_STATE_FULLSCREEN")
        return bool(estado and completa in estado.value)
    except Exception:  # noqa: BLE001 — sin X o ventana cerrada: no bloquear la rotación
        return False


def siguiente(aleatorio=False):
    fondos = config.listar_fondos(config.cargar()["carpeta_fondos"])
    if not fondos:
        return None
    actual = escritorio.fondo_actual()
    reales = [os.path.realpath(f) for f in fondos]
    idx = reales.index(os.path.realpath(actual)) if actual and \
        os.path.realpath(actual) in reales else -1
    if aleatorio and len(fondos) > 1:
        return random.choice([f for i, f in enumerate(fondos) if i != idx])
    return fondos[(idx + 1) % len(fondos)]


def _systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True,
                          timeout=20)


def activar(cada_min, aleatorio=False):
    if not shutil.which("systemctl"):
        raise OSError("systemd no está disponible")
    if cada_min < MINIMO_MIN:
        raise ValueError(f"el intervalo mínimo es {MINIMO_MIN} minutos")
    exe = shutil.which(APP) or str(Path(__file__).resolve().parent.parent / "bin" / APP)
    entorno = "".join(f"Environment={k}={os.environ[k]}\n"
                      for k in ("DISPLAY", "XAUTHORITY") if os.environ.get(k))
    SYSTEMD_DIR.mkdir(parents=True, exist_ok=True)
    (SYSTEMD_DIR / f"{UNIDAD}.service").write_text(
        f"[Unit]\nDescription=Rota el fondo y el tema (carrusel-wallpaper)\n\n"
        f"[Service]\nType=oneshot\n{entorno}"
        f"ExecStart={exe} rotar -q{' --aleatorio' if aleatorio else ''}\n"
        f"Nice=10\nIOSchedulingClass=idle\n")
    (SYSTEMD_DIR / f"{UNIDAD}.timer").write_text(
        f"[Unit]\nDescription=Rotación de fondos cada {cada_min} min\n\n"
        f"[Timer]\nOnActiveSec={cada_min}min\nOnUnitActiveSec={cada_min}min\n"
        f"AccuracySec=1min\n\n[Install]\nWantedBy=timers.target\n")
    _systemctl("daemon-reload")
    r = _systemctl("enable", "--now", f"{UNIDAD}.timer")
    if r.returncode != 0:
        raise OSError(r.stderr.strip())
    # Reiniciar para que el nuevo intervalo cuente desde ahora
    _systemctl("restart", f"{UNIDAD}.timer")


def desactivar():
    _systemctl("disable", "--now", f"{UNIDAD}.timer")
    for ext in ("timer", "service"):
        (SYSTEMD_DIR / f"{UNIDAD}.{ext}").unlink(missing_ok=True)
    _systemctl("daemon-reload")


def estado():
    r = _systemctl("list-timers", f"{UNIDAD}.timer", "--no-pager")
    activo = _systemctl("is-active", f"{UNIDAD}.timer").stdout.strip()
    return activo, r.stdout.strip()
