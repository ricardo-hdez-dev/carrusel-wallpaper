"""Genera un tema GTK 2/3/4 + xfwm4 recoloreando un tema base (Nordic-darker por defecto).

Generaliza ~/.config/tema-neon/gtk/recolorear.py: en vez de matices fijos, cada
color azulado del tema base se reemplaza interpolando en OKLab entre "anclas"
de la paleta (bg, surface0, surface1, border, text para los grises; accent_strong,
accent, accent_light para los azules de acento). Neutros puros y colores
semánticos que no son azules se conservan.

Los temas se escriben alternando dos nombres (<prefijo>-A / <prefijo>-B): al
cambiar de nombre, GTK3 y xfwm4 recargan sin el truco de "cambiar y regresar".
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from . import color as C

# Colores de Nordic-darker -> clave de la paleta (destino exacto)
EXACTOS_NORDIC = {
    "1f232b": "bg", "2a2f3a": "surface0", "4c566a": "border", "5e81ac": "accent_strong",
    "d8dee9": "text", "8a909e": "muted", "a3be8c": "green", "bf616a": "red",
    "ebcb8b": "yellow", "81a1c1": "accent", "88c0d0": "accent_light", "8fbcbb": "cyan",
}
# Anclas de luminosidad para grises: (hex de Nordic, clave destino)
ANCLAS_GRIS = [("1f232b", "bg"), ("2a2f3a", "surface0"), ("3b4252", "surface1"),
               ("4c566a", "border"), ("8a909e", "muted"), ("d8dee9", "text")]
ANCLAS_ACENTO = [("5e81ac", "accent_strong"), ("81a1c1", "accent"), ("88c0d0", "accent_light")]
IGNORAR = ("cinnamon", "gnome-shell", "metacity-1", "plank")


def _hls(rgb):
    """rgb (N,3) en 0..1 -> (h grados, l, s) vectorizado, igual que colorsys."""
    mx, mn = rgb.max(1), rgb.min(1)
    l = (mx + mn) / 2
    d = mx - mn
    den = np.where(l <= 0.5, mx + mn, 2 - mx - mn)
    s = np.where(d == 0, 0, d / np.where(den == 0, 1, den))
    r, g, b = rgb.T
    dd = np.where(d == 0, 1, d)
    h = np.select([mx == r, mx == g], [((g - b) / dd) % 6, (b - r) / dd + 2], (r - g) / dd + 4)
    return np.where(d == 0, 0, h * 60), l, s


def _lab(hx):
    return C.srgb_a_oklab(C.hex_a_rgb(hx))


class Recoloreador:
    def __init__(self, colores):
        self.exactos = {k: colores[v].lstrip("#").lower() for k, v in EXACTOS_NORDIC.items()}
        self.gris = self._anclas(ANCLAS_GRIS, colores)
        self.acento = self._anclas(ANCLAS_ACENTO, colores)

    @staticmethod
    def _anclas(lista, colores):
        src = np.array([_lab("#" + h)[0] for h, _ in lista])
        dst = np.array([_lab(colores[k]) for _, k in lista])
        orden = np.argsort(src)
        src, dst = src[orden], dst[orden]
        # Extremos: negro y blanco para que la interpolación cubra 0..1
        src = np.concatenate([[0.0], src, [1.0]])
        dst = np.vstack([[0, 0, 0], dst, [1, 0, 0]])
        return src, dst

    @staticmethod
    def _interp(L, anclas):
        src, dst = anclas
        return np.stack([np.interp(L, src, dst[:, i]) for i in range(3)], axis=-1)

    def transformar(self, rgb8):
        """rgb8: (N,3) uint8 -> (N,3) uint8."""
        rgb = rgb8.astype(np.float64) / 255
        h, l, s = _hls(rgb)
        azulado = (s >= 0.04) & (l >= 0.02) & (h >= 170) & (h <= 260)
        es_acento = azulado & (s > 0.25) & (l > 0.35) & (l < 0.75)
        L = C.srgb_a_oklab(rgb)[:, 0]
        nuevo = rgb.copy()
        for mascara, anclas in ((azulado & ~es_acento, self.gris), (es_acento, self.acento)):
            if mascara.any():
                lab = self._interp(L[mascara], anclas)
                nuevo[mascara] = np.clip(C.oklab_a_srgb(lab), 0, 1)
        out = np.round(nuevo * 255).astype(np.uint8)
        out[~azulado] = rgb8[~azulado]
        return out

    # --- texto -------------------------------------------------------------
    def _hex(self, m):
        t = m.group(1)
        corto = len(t) == 3
        t6 = "".join(c * 2 for c in t) if corto else t
        if t6.lower() in self.exactos:
            n = self.exactos[t6.lower()]
        else:
            rgb = np.array([[int(t6[i:i + 2], 16) for i in (0, 2, 4)]], np.uint8)
            n = "{:02x}{:02x}{:02x}".format(*self.transformar(rgb)[0])
            if n == t6.lower():
                return m.group(0)
        return "#" + n

    def _rgb(self, m):
        v = np.array([[int(m.group(i)) for i in (2, 3, 4)]], np.uint8)
        r, g, b = self.transformar(v)[0]
        return f"{m.group(1)}({r}, {g}, {b}{m.group(5)}"

    def texto(self, ruta):
        s = open(ruta, encoding="utf-8", errors="surrogateescape").read()
        n = re.sub(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", self._hex, s)
        n = re.sub(r"(rgba?)\(\s*(\d+),\s*(\d+),\s*(\d+)(\s*[,)])", self._rgb, n)
        if n != s:
            open(ruta, "w", encoding="utf-8", errors="surrogateescape").write(n)

    def png(self, ruta):
        im = Image.open(ruta)
        modo = im.mode
        a = np.array(im.convert("RGBA"))
        plano = a[..., :3].reshape(-1, 3)
        clave = (plano[:, 0].astype(np.uint32) << 16) | (plano[:, 1].astype(np.uint32) << 8) | plano[:, 2]
        unicos, inv = np.unique(clave, return_inverse=True)
        u = np.stack([(unicos >> 16) & 255, (unicos >> 8) & 255, unicos & 255], 1).astype(np.uint8)
        t = self.transformar(u)
        if np.array_equal(t, u):
            return
        a[..., :3] = t[inv.reshape(-1)].reshape(a.shape[:2] + (3,))
        Image.fromarray(a, "RGBA").convert(modo if modo in ("RGBA", "RGB", "LA") else "RGBA").save(ruta)


MARCA_INI = "/* carrusel-wallpaper: colores con nombre (no editar) */"
MARCA_FIN = "/* fin carrusel-wallpaper */"


def bloque_colores(colores):
    """@define-color cw_<clave> para que ~/.config/gtk-3.0/*.css use @cw_accent, etc.
    GTK3 lee el gtk.css del usuario una sola vez, pero resuelve los colores con
    nombre a través del tema, que sí se recarga: así cambian también las apps abiertas."""
    lineas = [f"@define-color cw_{k} {v};" for k, v in colores.items()]
    return "\n".join([MARCA_INI, *lineas, MARCA_FIN]) + "\n"


def inyectar_colores(tema_dir, colores):
    """Agrega (o reemplaza) el bloque de colores en gtk-3.0/gtk*.css del tema. Idempotente."""
    cambiado = False
    for css in sorted((Path(tema_dir).expanduser() / "gtk-3.0").glob("gtk*.css")):
        s = css.read_text(encoding="utf-8", errors="surrogateescape")
        nuevo = bloque_colores(colores)
        if MARCA_INI in s and MARCA_FIN in s:
            ini = s.index(MARCA_INI)
            fin = s.index(MARCA_FIN) + len(MARCA_FIN) + 1
            s2 = s[:ini] + nuevo + s[fin:]
        else:
            s2 = nuevo + s
        if s2 != s:
            css.write_text(s2, encoding="utf-8", errors="surrogateescape")
            cambiado = True
    return cambiado


def generar(colores, base, destino, nombre):
    """Copia `base` en `destino` y lo recolorea con la paleta. Devuelve la ruta."""
    base, destino = Path(base).expanduser(), Path(destino).expanduser()
    if not (base / "index.theme").is_file():
        raise FileNotFoundError(f"tema base no encontrado: {base}")
    tmp = destino.with_name(destino.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(base, tmp, symlinks=True, ignore=shutil.ignore_patterns(*IGNORAR))
    rec = Recoloreador(colores)
    for raiz, _d, archivos in os.walk(tmp):
        for f in archivos:
            p = os.path.join(raiz, f)
            if os.path.islink(p):
                continue
            if f.endswith((".css", ".svg", "gtkrc", "themerc", ".rc", ".theme")):
                rec.texto(p)
            elif f.endswith(".png"):
                rec.png(p)
    inyectar_colores(tmp, colores)
    idx = tmp / "index.theme"
    s = re.sub(r"(?m)^(Name|GtkTheme|MetacityTheme)=.*$", lambda m: f"{m.group(1)}={nombre}",
               idx.read_text())
    idx.write_text(s)
    if destino.exists():
        shutil.rmtree(destino)
    tmp.rename(destino)
    return destino
