"""Temas guardados (restaurables): ~/.config/carrusel-wallpaper/temas/<nombre>/tema.json

    {
      "nombre": "neon",
      "colores": {...},              # todas las claves (base + derivadas)
      "fondo": "/ruta/al/fondo.jpg",
      "gtk": "Neon",                 # tema GTK/xfwm4 fijo; null = generarlo
      "iconos": "Papirus-Dark",      # tema de íconos fijo; null = generarlo
      "recortes": {"rofi-banner": "recortes/rofi-banner.jpg"}
    }
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from . import paleta as P
from .config import STATE_DIR, TEMAS_DIR, expandir

ESTADO = STATE_DIR / "actual.json"


def ruta(nombre):
    return TEMAS_DIR / nombre


def predeterminado():
    """Tema a restaurar con la tecla `n`: `tema_restaurar` en config.toml o el primero guardado."""
    from .config import cargar
    nombre = cargar().get("tema_restaurar")
    disponibles = listar()
    if nombre in disponibles:
        return nombre
    return disponibles[0] if disponibles else None


def listar():
    if not TEMAS_DIR.is_dir():
        return []
    return sorted(p.name for p in TEMAS_DIR.iterdir() if (p / "tema.json").is_file())


def cargar(nombre):
    d = ruta(nombre)
    f = d / "tema.json"
    if not f.is_file():
        raise FileNotFoundError(f"no existe el tema guardado '{nombre}' ({f})")
    t = json.loads(f.read_text())
    t["colores"] = P.completar(t["colores"])
    t["recortes"] = {k: d / v for k, v in t.get("recortes", {}).items()}
    return t


def guardar(nombre, colores, fondo=None, gtk=None, recortes=None, iconos=None):
    """Guarda un tema. `recortes`: {nombre: ruta_actual} -> se copian dentro del tema."""
    d = ruta(nombre)
    (d / "recortes").mkdir(parents=True, exist_ok=True)
    rec = {}
    for k, origen in (recortes or {}).items():
        origen = expandir(origen)
        if origen.is_file():
            dest = d / "recortes" / f"{k}{origen.suffix}"
            shutil.copy2(origen, dest)
            rec[k] = str(dest.relative_to(d))
    datos = {"nombre": nombre, "colores": colores, "fondo": str(fondo) if fondo else None,
             "gtk": gtk, "iconos": iconos, "recortes": rec}
    (d / "tema.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2))
    return d


_RE_SH = re.compile(r'^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)=["\']?(#[0-9A-Fa-f]{6})["\']?', re.M)


def leer_sh(texto):
    """Lee un archivo de shell con colores (BG="#..."; nombres genéricos en mayúsculas o
    los alternativos de CLAVES_NEON) -> {clave: hex}."""
    inv = {v: k for k, v in P.CLAVES_NEON.items()}
    col = {}
    for nombre, hx in _RE_SH.findall(texto):
        clave = inv.get(nombre, nombre.lower())
        if clave in P.TODAS:
            col.setdefault(clave, hx.upper())
    faltan = [k for k in P.CLAVES if k not in col]
    if faltan:
        raise ValueError(f"al paleta.sh le faltan: {', '.join(faltan)}")
    return col


def leer_estado():
    try:
        return json.loads(ESTADO.read_text())
    except (OSError, ValueError):
        return None


def escribir_estado(datos):
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2))
    tmp.replace(ESTADO)


def ruta_fondo(t):
    return Path(t["fondo"]) if t.get("fondo") else None
