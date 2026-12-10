"""Carpetas de Papirus del color del acento, sin root.

Crea un tema de íconos pequeño en ~/.local/share/icons/<prefijo>-A|B que hereda
del tema actual (p. ej. Papirus-Dark) y solo sobrescribe los íconos de carpetas,
recoloreando una variante existente de Papirus (folder-pink-*, folder-blue-*…).

Los tonos de la variante se detectan solos: por luminosidad, el más claro es el
frente de la carpeta, el siguiente la pestaña y el más oscuro el símbolo.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from . import color as C

TAMANOS = ["16x16", "22x22", "24x24", "32x32", "48x48", "64x64"]
_RE_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
_NEUTROS = {"#e4e4e4", "#ffffff", "#000000"}


def _tonos_variante(papirus, variante):
    """Colores de la variante ordenados de claro a oscuro."""
    vistos = set()
    for nombre in (f"folder-{variante}.svg", f"folder-{variante}-documents.svg"):
        f = papirus / "48x48" / "places" / nombre
        if f.is_file():
            vistos |= {h.lower() for h in _RE_HEX.findall(f.read_text())}
    tonos = [h for h in vistos if h not in _NEUTROS]
    return sorted(tonos, key=lambda h: -C.hex_a_oklch(h)[0])


def _mapa(tonos, colores):
    """Tonos de Papirus -> tonos derivados del acento (misma jerarquía de luz)."""
    l, c, h = C.hex_a_oklch(colores["accent"])
    destino = [
        C.oklch_a_hex(max(0.62, min(l, 0.74)), c, h),           # frente
        C.oklch_a_hex(max(0.55, min(l, 0.74)) - 0.07, c, h),    # pestaña
        C.oklch_a_hex(0.30, min(c, 0.08), h),                   # símbolo
    ]
    return {t: destino[min(i, 2)].lower() for i, t in enumerate(tonos)}


def generar(colores, papirus, variante, hereda, destino, nombre):
    papirus, destino = Path(papirus), Path(destino)
    tonos = _tonos_variante(papirus, variante)
    if not tonos:
        raise FileNotFoundError(f"no hay carpetas '{variante}' en {papirus}")
    mapa = _mapa(tonos, colores)
    sub = lambda m: mapa.get(m.group(0).lower(), m.group(0))  # noqa: E731
    pref = (f"folder-{variante}", f"user-{variante}")

    tmp = destino.with_name(destino.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    dirs = []
    for tam in TAMANOS:
        origen = papirus / tam / "places"
        if not origen.is_dir():
            continue
        salida = tmp / tam / "places"
        salida.mkdir(parents=True)
        dirs.append(tam)
        hechos = {}
        for entrada in sorted(origen.iterdir()):
            real = Path(os.path.realpath(entrada))
            if not real.name.startswith(pref):
                continue
            # Nombre canónico sin la variante: folder-pink-music.svg -> folder-music.svg
            canon = real.name.replace(f"-{variante}", "", 1)
            if canon not in hechos:
                (salida / canon).write_text(_RE_HEX.sub(sub, real.read_text()))
                hechos[canon] = True
            if entrada.name != canon and not entrada.name.startswith(pref):
                os.symlink(canon, salida / entrada.name)  # alias: inode-directory, etc.
    secciones = "".join(f"\n[{t}/places]\nSize={t.split('x')[0]}\nContext=Places\nType=Fixed\n"
                        for t in dirs)
    (tmp / "index.theme").write_text(
        f"[Icon Theme]\nName={nombre}\nComment=Carpetas del color del fondo (carrusel-wallpaper)\n"
        f"Inherits={hereda}\nDirectories={','.join(d + '/places' for d in dirs)}\n{secciones}")
    if shutil.which("gtk-update-icon-cache"):
        subprocess.run(["gtk-update-icon-cache", "-q", "-f", "-t", str(tmp)],
                       capture_output=True, timeout=20)
    if destino.exists():
        shutil.rmtree(destino)
    tmp.rename(destino)
    return destino
