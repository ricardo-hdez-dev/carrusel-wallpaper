"""Formatos de salida de una paleta: JSON, shell (estilo paleta.sh) y vista en terminal."""
from __future__ import annotations

import json

from . import paleta as P
from .color import hex_a_rgb


def a_json(pal):
    return json.dumps(pal.a_dict(), ensure_ascii=False, indent=2)


def a_sh(pal, neon=False):
    """Variables de shell (BG="#..."). Con neon=True usa además los nombres alternativos
    de CLAVES_NEON (ROSA, MAGENTA…) para reemplazar un paleta.sh con esos nombres."""
    img = pal.meta.get("imagen", "")
    lineas = [f"# Paleta generada por carrusel-wallpaper a partir de:", f"# {img}", ""]
    for k in P.CLAVES:
        nombre = P.CLAVES_NEON[k] if neon else k.upper()
        lineas.append(f'{nombre}="{pal.colores[k]}"')
    if neon:
        lineas += ["", "# Nombres genéricos"]
        lineas += [f'{k.upper()}="{pal.colores[k]}"' for k in P.CLAVES]
    return "\n".join(lineas) + "\n"


def _bloque(hx, ancho=6):
    r, g, b = (round(v * 255) for v in hex_a_rgb(hx))
    return f"\x1b[48;2;{r};{g};{b}m{' ' * ancho}\x1b[0m"


def _texto(hx, fondo, txt):
    r, g, b = (round(v * 255) for v in hex_a_rgb(hx))
    R, G, B = (round(v * 255) for v in hex_a_rgb(fondo))
    return f"\x1b[38;2;{r};{g};{b};48;2;{R};{G};{B}m{txt}\x1b[0m"


def vista_terminal(pal):
    col = pal.colores
    bg = col["bg"]
    filas = []
    for k in P.CLAVES:
        muestra = _texto(col[k], bg, f"  {k:<14}") if k not in ("bg", "surface0", "surface1") \
            else _texto(col["text"], col[k], f"  {k:<14}")
        filas.append(f"{_bloque(col[k])} {col[k]}  {muestra}")
    m = pal.meta
    filas.append("")
    filas.append(f"matiz base: {m.get('matiz_base')}°  acento: {m['acento']['h']}°  "
                 f"colorido: {m.get('colorido')}")
    cands = m.get("candidatos", [])
    if cands:
        from .color import oklch_a_hex
        filas.append("candidatos de acento: " + " ".join(
            f"{i}:{_bloque(oklch_a_hex(0.72, max(c['c'], 0.09), c['h']), 3)}"
            for i, c in enumerate(cands)))
    malos = [k for k, v in m.get("contraste", {}).items() if not v["ok"]]
    filas.append("contraste WCAG: " + ("todo OK" if not malos else "FALLA " + ", ".join(malos)))
    return "\n".join(filas)
