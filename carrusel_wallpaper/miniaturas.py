"""Miniaturas 16:9 en caché: ~/.cache/carrusel-wallpaper/miniaturas/<clave>.jpg"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from PIL import Image, ImageOps

from .config import CACHE_DIR

TAM = (640, 360)
_DIR = CACHE_DIR / "miniaturas"


def ruta(imagen):
    st = os.stat(imagen)
    base = f"{os.path.realpath(imagen)}|{st.st_size}|{st.st_mtime_ns}|{TAM}"
    return _DIR / f"{hashlib.sha1(base.encode()).hexdigest()}.jpg"


def obtener(imagen):
    """Devuelve la ruta de la miniatura, generándola si hace falta."""
    destino = ruta(imagen)
    if destino.is_file():
        return destino
    _DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(imagen) as im:
        im.draft("RGB", (TAM[0] * 2, TAM[1] * 2))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im = ImageOps.fit(im, TAM, Image.Resampling.LANCZOS)
        tmp = destino.with_suffix(".tmp.jpg")
        im.save(tmp, quality=88)
        os.replace(tmp, destino)
    return Path(destino)
