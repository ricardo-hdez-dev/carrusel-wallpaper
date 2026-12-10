"""Plantillas de configuración: {{clave}} -> color de la paleta.

Sintaxis (solo se reemplazan claves que existan en la paleta; lo demás, como
`{{status}}` de playerctl, se deja tal cual):
    {{accent}}        -> #F963A2
    {{accent.hex}}    -> F963A2      (útil para #AARRGGBB de polybar: #D9{{surface0.hex}})
    {{accent.lower}}  -> #f963a2
    {{accent.rgb}}    -> 249, 99, 162

`importar()` convierte un archivo de configuración existente en plantilla,
sustituyendo los hex que coincidan con una paleta conocida, y verifica que al
renderizar con esa misma paleta se obtenga el archivo original byte a byte.
"""
from __future__ import annotations

import re

from . import paleta as P

_RE_CLAVE = re.compile(r"\{\{\s*([a-z0-9_]+)(?:\.(hex|lower|rgb))?\s*\}\}")
_RE_HEX = re.compile(r"#([0-9A-Fa-f]{8}|[0-9A-Fa-f]{6})(?![0-9A-Za-z_])")


def _formato(hx, filtro):
    if filtro == "hex":
        return hx[1:]
    if filtro == "lower":
        return hx.lower()
    if filtro == "rgb":
        return ", ".join(str(int(hx[i:i + 2], 16)) for i in (1, 3, 5))
    return hx


def renderizar(texto, colores):
    def sub(m):
        clave, filtro = m.group(1), m.group(2)
        if clave not in colores:
            return m.group(0)
        return _formato(colores[clave].upper(), filtro)
    return _RE_CLAVE.sub(sub, texto)


def _inverso(colores):
    inv = {}
    for k in P.TODAS + [k for k in colores if k not in P.TODAS]:
        if k in colores:
            inv.setdefault(colores[k].upper().lstrip("#"), k)
    return inv


def importar(texto, colores):
    """Devuelve (plantilla, sustituciones, hex_sin_mapear)."""
    inv = _inverso(colores)
    usadas, sueltos = [], []

    def ref(clave, original6, filtro=None):
        if filtro is None and original6 != original6.upper():
            filtro = "lower"
        usadas.append(clave)
        return "{{" + clave + (f".{filtro}" if filtro else "") + "}}"

    def sub(m):
        t = m.group(1)
        if len(t) == 6:
            if t.upper() in inv:
                return ref(inv[t.upper()], t)
        else:  # 8 dígitos: #RRGGBBAA (rofi, dunst, gtk) o #AARRGGBB (polybar)
            if t[:6].upper() in inv:
                return ref(inv[t[:6].upper()], t[:6]) + t[6:]
            if t[2:].upper() in inv:
                return "#" + t[:2] + ref(inv[t[2:].upper()], t[2:], "hex")
        sueltos.append("#" + t)
        return m.group(0)

    plantilla = _RE_HEX.sub(sub, texto)
    return plantilla, usadas, sueltos
