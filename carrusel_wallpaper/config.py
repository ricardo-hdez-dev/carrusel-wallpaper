"""Rutas y configuración (XDG). Sin rutas fijas: todo se deduce del usuario.

Archivo opcional: ~/.config/carrusel-wallpaper/config.toml
    carpeta_fondos = "~/Pictures/Wallpapers"
    tema_restaurar = "mi-tema"        # tema guardado que restaura la tecla `n`
"""
from __future__ import annotations

import os
import subprocess
import tomllib
from pathlib import Path

APP = "carrusel-wallpaper"
EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def _xdg(var, defecto):
    return Path(os.environ.get(var) or Path.home() / defecto)


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / APP
CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache") / APP
DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / APP
STATE_DIR = _xdg("XDG_STATE_HOME", ".local/state") / APP
PLANTILLAS_DIR = CONFIG_DIR / "plantillas"
TEMAS_DIR = CONFIG_DIR / "temas"
DESTINOS = CONFIG_DIR / "destinos.toml"


def _carpeta_imagenes():
    try:
        r = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True,
                           text=True, timeout=2)
        if r.returncode == 0 and r.stdout.strip():
            return Path(r.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.home() / "Pictures"


def cargar():
    cfg = {}
    archivo = CONFIG_DIR / "config.toml"
    if archivo.is_file():
        with open(archivo, "rb") as f:
            cfg = tomllib.load(f)
    carpeta = cfg.get("carpeta_fondos")
    if carpeta:
        cfg["carpeta_fondos"] = Path(os.path.expanduser(carpeta))
    else:
        base = _carpeta_imagenes()
        cand = [base / "Fondos", base / "Wallpapers", base / "wallpapers"]
        cfg["carpeta_fondos"] = next((c for c in cand if c.is_dir()), base)
    return cfg


def cargar_destinos():
    """Lee destinos.toml: [gtk], [[plantilla]] y [[recorte]]."""
    if not DESTINOS.is_file():
        return {"plantilla": [], "recorte": []}
    with open(DESTINOS, "rb") as f:
        d = tomllib.load(f)
    d.setdefault("plantilla", [])
    d.setdefault("recorte", [])
    return d


def expandir(ruta):
    return Path(os.path.expandvars(os.path.expanduser(str(ruta))))


def listar_fondos(carpeta):
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        return []
    return sorted((p for p in carpeta.iterdir()
                   if p.is_file() and p.suffix.lower() in EXTENSIONES),
                  key=lambda p: p.name.lower())
