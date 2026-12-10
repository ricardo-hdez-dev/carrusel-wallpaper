"""Utilidades de color: sRGB <-> OKLab/OKLCH, ajuste de gama y contraste WCAG.

OKLCH es perceptual: L (0..1) es luminosidad percibida, C es croma y H el matiz
en grados. Trabajar ahí hace que "mismo L" se vea igual de claro en cualquier tono.
"""
from __future__ import annotations

import math

import numpy as np


# --- sRGB <-> lineal -------------------------------------------------------

def _a_lineal(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _a_srgb(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.abs(c) ** (1 / 2.4) - 0.055)


# --- OKLab (Björn Ottosson) -------------------------------------------------

_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                [0.2119034982, 0.6806995451, 0.1073969566],
                [0.0883024619, 0.2817188376, 0.6299787005]])
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                [1.9779984951, -2.4285922050, 0.4505937099],
                [0.0259040371, 0.7827717662, -0.8086757660]])
_M1_INV = np.linalg.inv(_M1)
_M2_INV = np.linalg.inv(_M2)


def srgb_a_oklab(rgb):
    """rgb: array (..., 3) en 0..1 -> OKLab (..., 3)."""
    lms = _a_lineal(rgb) @ _M1.T
    return np.cbrt(lms) @ _M2.T


def oklab_a_srgb(lab):
    """OKLab (..., 3) -> sRGB (..., 3) sin recortar (puede salir de 0..1)."""
    lms = (np.asarray(lab, dtype=np.float64) @ _M2_INV.T) ** 3
    return _a_srgb(lms @ _M1_INV.T)


def oklab_a_oklch(lab):
    lab = np.asarray(lab, dtype=np.float64)
    c = np.hypot(lab[..., 1], lab[..., 2])
    h = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    return np.stack([lab[..., 0], c, h], axis=-1)


def oklch_a_oklab(l, c, h):
    r = math.radians(h)
    return np.array([l, c * math.cos(r), c * math.sin(r)])


def en_gama(rgb, eps=1e-4):
    return bool(np.all(rgb >= -eps) and np.all(rgb <= 1 + eps))


def oklch_a_hex(l, c, h):
    """Convierte OKLCH a hex reduciendo el croma hasta caber en sRGB (conserva L y H)."""
    l = min(max(l, 0.0), 1.0)
    rgb = oklab_a_srgb(oklch_a_oklab(l, c, h))
    if not en_gama(rgb):
        lo, hi = 0.0, c
        for _ in range(24):
            mid = (lo + hi) / 2
            if en_gama(oklab_a_srgb(oklch_a_oklab(l, mid, h))):
                lo = mid
            else:
                hi = mid
        rgb = oklab_a_srgb(oklch_a_oklab(l, lo, h))
    rgb = np.clip(rgb, 0, 1)
    return "#{:02X}{:02X}{:02X}".format(*(round(float(v) * 255) for v in rgb))


def hex_a_rgb(hx):
    hx = hx.lstrip("#")
    return np.array([int(hx[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def hex_a_oklch(hx):
    return oklab_a_oklch(srgb_a_oklab(hex_a_rgb(hx)))


# --- Contraste WCAG 2.x -----------------------------------------------------

def luminancia(hx):
    r, g, b = _a_lineal(hex_a_rgb(hx))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
    return float((la + 0.05) / (lb + 0.05))


def asegurar_contraste(l, c, h, fondo, minimo, paso=0.01):
    """Aclara (L sube) el color OKLCH hasta que alcance `minimo` contra `fondo`."""
    hx = oklch_a_hex(l, c, h)
    while contraste(hx, fondo) < minimo and l < 0.99:
        l = min(0.99, l + paso)
        hx = oklch_a_hex(l, c, h)
    return hx, l


def diferencia_matiz(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


def mezclar_matiz(origen, destino, t):
    """Interpola matices por el camino corto: t=0 -> origen, t=1 -> destino."""
    d = ((destino - origen + 180) % 360) - 180
    return (origen + d * t) % 360
