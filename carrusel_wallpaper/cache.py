"""Caché de paletas en ~/.cache/carrusel-wallpaper/paletas/<clave>.json.

La clave combina ruta real, tamaño, mtime y versión del algoritmo: no hace falta
leer la imagen entera (algunas pesan 30 MB) para saber si cambió.
"""
from __future__ import annotations

import hashlib
import json
import os

from . import paleta as P
from .config import CACHE_DIR


def clave(ruta, acento=None):
    st = os.stat(ruta)
    base = f"{os.path.realpath(ruta)}|{st.st_size}|{st.st_mtime_ns}|v{P.VERSION}|{acento!r}"
    return hashlib.sha1(base.encode()).hexdigest()


def obtener(ruta, acento=None, usar_cache=True):
    destino = CACHE_DIR / "paletas" / f"{clave(ruta, acento)}.json"
    if usar_cache and destino.is_file():
        try:
            d = json.loads(destino.read_text())
            return P.Paleta(d["colores"], d.get("meta", {}))
        except (ValueError, KeyError):
            pass
    pal = P.generar(ruta, acento)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    tmp.write_text(json.dumps(pal.a_dict(), ensure_ascii=False, indent=2))
    tmp.replace(destino)
    return pal
