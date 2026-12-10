"""Motor de paleta: imagen -> paleta oscura legible derivada del fondo.

Pasos:
1. Reducir la imagen (draft JPEG + thumbnail) para que incluso 30 MB tarde poco.
2. Pasar los píxeles a OKLCH.
3. Matiz base = pico del histograma de matices ponderado por croma (favorece
   las zonas oscuras teñidas, que son las que "se sienten" como el ambiente).
4. Acentos = centros de cuantización vivos y representativos; el mejor es el
   acento principal y el resto quedan como candidatos alternativos.
5. Construir bases oscuras, acentos y colores semánticos con L fijas y validar
   el contraste WCAG contra el fondo.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageOps

from . import color as C

VERSION = 2  # súbela si cambia el algoritmo: invalida la caché

# Orden canónico de claves (genéricas, en inglés para el proyecto público)
CLAVES = [
    "bg", "surface0", "surface1", "border", "muted", "text",
    "accent", "accent_strong", "accent_light",
    "yellow", "orange", "red", "green", "blue", "cyan", "purple",
]

# Derivadas: variantes que usan algunos configs (ANSI brillantes de la terminal,
# texto atenuado, bordes suaves). Se calculan con `completar()` si faltan.
DERIVADAS = ["red_bright", "green_bright", "yellow_bright", "blue_bright",
             "cyan_bright", "accent_bright", "text_dim", "border_dim"]
TODAS = CLAVES + DERIVADAS

# Nombres alternativos (en español) usados por el tema "Neón" del autor; `tema guardar
# --desde-sh` los reconoce y `paleta -f sh-neon` los escribe.
CLAVES_NEON = {
    "bg": "BG", "surface0": "SURFACE0", "surface1": "SURFACE1", "border": "BORDER",
    "muted": "MUTED", "text": "TEXT", "accent": "ROSA", "accent_strong": "MAGENTA",
    "accent_light": "ROSA_CLARO", "yellow": "AMBAR", "orange": "NARANJA",
    "red": "ROJO", "green": "MENTA", "blue": "AZUL", "cyan": "CIAN",
    "purple": "LAVANDA",
}

# Colores semánticos: (matiz OKLCH, L, C). Se armonizan un poco hacia el acento.
SEMANTICOS = {
    "red": (22, 0.68, 0.17),
    "orange": (58, 0.76, 0.11),
    "yellow": (95, 0.88, 0.11),
    "green": (158, 0.84, 0.08),
    "cyan": (200, 0.83, 0.07),
    "blue": (268, 0.73, 0.10),
    "purple": (305, 0.75, 0.11),
}

CROMA_MIN_ACENTO = 0.045  # por debajo, un color se considera gris
MATIZ_NEUTRO = 260        # matiz de respaldo para imágenes en escala de grises


def completar(colores):
    """Agrega las claves derivadas que falten (no pisa las existentes)."""
    col = dict(colores)

    def brillante(hx):
        l, c, h = C.hex_a_oklch(hx)
        return C.oklch_a_hex(l + (1 - l) * 0.33, c * 0.83, h)

    for base in ("red", "green", "yellow", "blue", "cyan"):
        col.setdefault(f"{base}_bright", brillante(col[base]))
    col.setdefault("accent_bright", col["accent_light"])
    l, c, h = C.hex_a_oklch(col["text"])
    col.setdefault("text_dim", C.oklch_a_hex(l - 0.048, c * 1.25, h))
    if "border_dim" not in col:
        a = C.srgb_a_oklab(C.hex_a_rgb(col["surface1"]))
        b = C.srgb_a_oklab(C.hex_a_rgb(col["border"]))
        l, c, h = C.oklab_a_oklch(a + (b - a) * 0.4)
        col["border_dim"] = C.oklch_a_hex(l, c, h)
    return {k: col[k] for k in TODAS if k in col} | {k: v for k, v in col.items() if k not in TODAS}


@dataclass
class Paleta:
    colores: dict[str, str]
    meta: dict = field(default_factory=dict)

    def a_dict(self):
        return {"version": VERSION, "colores": self.colores, "meta": self.meta}


# --- Lectura de la imagen ---------------------------------------------------

def cargar_pixeles(ruta, lado=192):
    """Devuelve los píxeles (N, 3) en 0..1, reduciendo la imagen sin leerla entera."""
    with Image.open(ruta) as im:
        im.draft("RGB", (lado * 4, lado * 4))  # JPEG: decodifica ya reducido
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            fondo = Image.new("RGBA", im.size, (0, 0, 0, 255))
            im = Image.alpha_composite(fondo, im)
        im = im.convert("RGB")
        im.thumbnail((lado, lado), Image.Resampling.BILINEAR)
        return np.asarray(im, dtype=np.float64).reshape(-1, 3) / 255.0, im


def _cuantizar(im, n=64):
    """Centros (k, 3) en 0..1 y su fracción de píxeles, con median cut de Pillow."""
    q = im.quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    pal = np.array(q.getpalette()[: n * 3], dtype=np.float64).reshape(-1, 3) / 255
    cuentas = np.bincount(np.asarray(q).ravel(), minlength=len(pal))[: len(pal)]
    usados = cuentas > 0
    return pal[usados], cuentas[usados] / cuentas.sum()


# --- Análisis ---------------------------------------------------------------

def _matiz_base(lch):
    """Pico del histograma circular de matices, ponderado por croma y oscuridad."""
    l, c, h = lch[:, 0], lch[:, 1], lch[:, 2]
    peso = c * (1.25 - l)
    peso[c < 0.015] = 0
    total = peso.sum()
    colorido = float(np.average(c))
    if total < 1e-6:
        return None, colorido
    hist, _ = np.histogram(h, bins=72, range=(0, 360), weights=peso)
    # Suavizado circular (ventana de ±15°)
    k = np.array([1, 2, 3, 4, 3, 2, 1], dtype=np.float64)
    ext = np.concatenate([hist[-3:], hist, hist[:3]])
    suave = np.convolve(ext, k, mode="valid")
    i = int(np.argmax(suave))
    # Media circular de los píxeles dentro de ±20° del pico, para afinar
    centro = i * 5 + 2.5
    cerca = np.abs((h - centro + 180) % 360 - 180) <= 20
    ang = np.radians(h[cerca])
    w = peso[cerca]
    fino = np.degrees(np.arctan2((np.sin(ang) * w).sum(), (np.cos(ang) * w).sum())) % 360
    return float(fino), colorido


def _candidatos_acento(centros, fracciones, maximo=5):
    """Centros vivos ordenados por puntuación, separados al menos 28° de matiz."""
    lch = C.oklab_a_oklch(C.srgb_a_oklab(centros))
    puntuados = []
    for (l, c, h), f in zip(lch, fracciones):
        if c < CROMA_MIN_ACENTO or l < 0.25:
            continue
        # Representativo (fracción), vivo (croma) y ni muy oscuro ni lavado
        luz = 1 - min(abs(l - 0.68) / 0.45, 1) * 0.6
        puntuados.append((np.sqrt(f) * c ** 1.4 * luz, float(l), float(c), float(h)))
    puntuados.sort(reverse=True)
    elegidos = []
    for p, l, c, h in puntuados:
        if all(C.diferencia_matiz(h, e["h"]) >= 28 for e in elegidos):
            elegidos.append({"h": round(h, 1), "c": round(c, 3), "l": round(l, 3),
                             "puntaje": round(float(p), 5)})
        if len(elegidos) >= maximo:
            break
    return elegidos


# --- Construcción -----------------------------------------------------------

def construir(matiz_base, colorido, acento, croma_acento):
    """Genera los 16 colores a partir del matiz base y del acento (OKLCH)."""
    # Croma de las bases: más teñidas cuanto más colorida es la imagen
    cb = float(np.clip(0.010 + colorido * 0.30, 0.012, 0.045))
    hb = matiz_base if matiz_base is not None else acento
    if matiz_base is None:
        cb = 0.012

    col = {}
    col["bg"] = C.oklch_a_hex(0.165, cb * 0.85, hb)
    col["surface0"] = C.oklch_a_hex(0.205, cb * 0.95, hb)
    col["surface1"] = C.oklch_a_hex(0.250, cb * 1.05, hb)
    # Borde: a medio camino entre base y acento, con más croma
    col["border"] = C.oklch_a_hex(0.42, min(0.10, cb * 1.6 + 0.03),
                                  C.mezclar_matiz(hb, acento, 0.6))
    bg = col["bg"]
    col["muted"], _ = C.asegurar_contraste(0.70, min(0.05, cb + 0.015), hb, bg, 4.5)
    col["text"], _ = C.asegurar_contraste(0.935, min(0.025, cb * 0.5 + 0.008), hb, bg, 12)

    ca = float(np.clip(croma_acento, 0.09, 0.20))
    col["accent"], _ = C.asegurar_contraste(0.72, ca, acento, bg, 5.5)
    col["accent_strong"], _ = C.asegurar_contraste(0.58, min(0.24, ca * 1.25), acento, bg, 3.0)
    col["accent_light"], _ = C.asegurar_contraste(0.86, ca * 0.45, acento, bg, 9)

    for nombre, (h, l, c) in SEMANTICOS.items():
        # Armoniza hasta 12° hacia el acento sin perder el significado del color
        d = ((acento - h + 180) % 360) - 180
        h2 = (h + float(np.clip(d * 0.15, -12, 12))) % 360
        col[nombre], _ = C.asegurar_contraste(l, c, h2, bg, 4.5)
    return {k: col[k] for k in CLAVES}


def informe_contraste(col):
    bg = col["bg"]
    pares = {
        "text/bg": (col["text"], bg, 7.0),
        "text/surface1": (col["text"], col["surface1"], 7.0),
        "muted/bg": (col["muted"], bg, 4.5),
        "accent/bg": (col["accent"], bg, 4.5),
        "accent_strong/bg": (col["accent_strong"], bg, 3.0),
        "bg/accent": (bg, col["accent"], 4.5),  # texto oscuro sobre acento
    }
    for k in SEMANTICOS:
        pares[f"{k}/bg"] = (col[k], bg, 4.5)
    return {k: {"ratio": round(C.contraste(a, b), 2), "minimo": m,
                "ok": C.contraste(a, b) >= m} for k, (a, b, m) in pares.items()}


def generar(ruta, acento=None):
    """Imagen -> Paleta. `acento`: índice de candidato (int) o matiz en grados (float)."""
    pix, im = cargar_pixeles(ruta)
    lch = C.oklab_a_oklch(C.srgb_a_oklab(pix))
    matiz_base, colorido = _matiz_base(lch)
    centros, fr = _cuantizar(im)
    candidatos = _candidatos_acento(centros, fr)

    if isinstance(acento, int) and 0 <= acento < len(candidatos):
        h_ac, c_ac = candidatos[acento]["h"], candidatos[acento]["c"]
    elif isinstance(acento, float):
        h_ac, c_ac = acento % 360, 0.15
    elif candidatos:
        h_ac, c_ac = candidatos[0]["h"], candidatos[0]["c"]
    else:  # imagen gris: acento suave con el tono base o uno neutro azulado
        h_ac = matiz_base if matiz_base is not None else MATIZ_NEUTRO
        c_ac = 0.09

    colores = completar(construir(matiz_base, colorido, h_ac, c_ac))
    meta = {
        "imagen": os.path.abspath(ruta),
        "matiz_base": None if matiz_base is None else round(matiz_base, 1),
        "colorido": round(colorido, 4),
        "acento": {"h": round(h_ac, 1), "c": round(c_ac, 3)},
        "candidatos": candidatos,
        "contraste": informe_contraste(colores),
    }
    return Paleta(colores, meta)
