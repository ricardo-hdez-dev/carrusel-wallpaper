"""Aplica una paleta al escritorio: fondo, plantillas, recortes, tema GTK/xfwm4 y recargas."""
from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

from . import escritorio as E
from . import gtk, iconos, plantillas, temas
from .config import PLANTILLAS_DIR, cargar_destinos, expandir

PREFIJO_GTK = "Carrusel"
BASE_GTK = "~/.themes/Nordic-darker"


@dataclass
class Informe:
    pasos: list = field(default_factory=list)
    errores: list = field(default_factory=list)
    _t: float = field(default_factory=time.monotonic)

    def paso(self, texto):
        self.pasos.append(f"[{time.monotonic() - self._t:5.2f}s] {texto}")

    def error(self, texto):
        self.errores.append(texto)
        self.paso(f"ERROR: {texto}")


def escribir_si_cambia(destino, contenido):
    """Escritura atómica conservando permisos (p. ej. scripts ejecutables)."""
    destino = Path(destino)
    if destino.is_file() and destino.read_text(encoding="utf-8", errors="surrogateescape") == contenido:
        return False
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(f".{destino.name}.carrusel-tmp")
    tmp.write_text(contenido, encoding="utf-8", errors="surrogateescape")
    if destino.exists():
        shutil.copymode(destino, tmp)
    os.replace(tmp, destino)
    return True


def recortar(fondo, destino, ancho, alto):
    """Recorte tipo "cover" centrado del fondo al tamaño indicado."""
    with Image.open(fondo) as im:
        im.draft("RGB", (ancho * 2, alto * 2))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im = ImageOps.fit(im, (ancho, alto), Image.Resampling.LANCZOS)
        destino = Path(destino)
        tmp = destino.with_name(f".{destino.name}.carrusel-tmp{destino.suffix}")
        im.save(tmp, quality=90)
        os.replace(tmp, destino)


def _slot(actual, prefijo):
    return f"{prefijo}-B" if actual == f"{prefijo}-A" else f"{prefijo}-A"


def aplicar(colores, fondo=None, gtk_fijo=None, recortes_fijos=None, iconos_fijo=None, *,
            con_gtk=True,
            con_recargas=True, origen=None, notificar=True):
    """Aplica `colores` (todas las claves). Devuelve un Informe.

    gtk_fijo: nombre de un tema GTK existente (p. ej. "Neon") en vez de generarlo.
    recortes_fijos: {nombre: archivo} para copiar en lugar de recortar del fondo.
    """
    inf = Informe()
    dest = cargar_destinos()
    cfg_gtk = dest.get("gtk", {})
    recargas = []

    # 1. Fondo (lo primero: es lo que el usuario ve de inmediato)
    if fondo:
        cfg_f = dest.get("fundido", {})
        viejo = E.fondo_actual()
        fundido = None
        if cfg_f.get("activo", False) and viejo and os.path.isfile(viejo) \
                and os.path.realpath(viejo) != os.path.realpath(fondo):
            from .fundido import Fundido
            fundido = Fundido(viejo, int(cfg_f.get("duracion_ms", 600)))
            if not fundido.esperar_listo():
                inf.paso("fundido: el auxiliar no respondió, cambio directo")
        n = E.poner_fondo(fondo)
        if fundido:
            fundido.soltar()
        inf.paso(f"fondo puesto en {n} monitor(es)/espacio(s)"
                 + (" con fundido" if fundido else ""))

    # 2. Plantillas
    for p in dest["plantilla"]:
        try:
            tpl = (PLANTILLAS_DIR / p["plantilla"]).read_text(encoding="utf-8",
                                                              errors="surrogateescape")
            cambio = escribir_si_cambia(expandir(p["destino"]),
                                        plantillas.renderizar(tpl, colores))
            inf.paso(f"{p['nombre']}: {'actualizado' if cambio else 'sin cambios'}")
            if cambio and p.get("recargar") and p["recargar"] not in recargas:
                recargas.append(p["recargar"])
        except (OSError, KeyError) as e:
            inf.error(f"plantilla {p.get('nombre', '?')}: {e}")

    # 3. Recortes del fondo (imágenes de rofi, etc.)
    for r in dest["recorte"]:
        try:
            destino = expandir(r["destino"])
            fijo = (recortes_fijos or {}).get(r["nombre"])
            if fijo and Path(fijo).is_file():
                shutil.copy2(fijo, destino)
            elif fondo:
                recortar(fondo, destino, int(r["ancho"]), int(r["alto"]))
            else:
                continue
            inf.paso(f"recorte {r['nombre']}: listo")
        except (OSError, KeyError, ValueError) as e:
            inf.error(f"recorte {r.get('nombre', '?')}: {e}")

    # 4. Tema GTK + xfwm4
    if con_gtk and cfg_gtk.get("activo", True):
        try:
            if gtk_fijo:
                carpeta = expandir(cfg_gtk.get("carpeta", "~/.themes")) / gtk_fijo
                if carpeta.is_dir():
                    gtk.inyectar_colores(carpeta, colores)
                if E.tema_actual() != (gtk_fijo, gtk_fijo):
                    E.poner_tema(gtk_fijo)
                inf.paso(f"tema GTK/xfwm4: {gtk_fijo}")
            else:
                prefijo = cfg_gtk.get("prefijo", PREFIJO_GTK)
                nombre = _slot(E.tema_actual()[0], prefijo)
                temas_dir = expandir(cfg_gtk.get("carpeta", "~/.themes"))
                gtk.generar(colores, cfg_gtk.get("base", BASE_GTK), temas_dir / nombre, nombre)
                E.poner_tema(nombre)
                inf.paso(f"tema GTK/xfwm4 generado: {nombre}")
        except (OSError, ValueError) as e:
            inf.error(f"tema GTK: {e}")

    # 4b. Íconos: carpetas de Papirus del color del acento
    cfg_ic = dest.get("iconos", {})
    if con_gtk and cfg_ic.get("activo", False):
        try:
            if iconos_fijo:
                if E.iconos_actual() != iconos_fijo:
                    E.poner_iconos(iconos_fijo)
                inf.paso(f"íconos: {iconos_fijo}")
            else:
                nombre = _slot(E.iconos_actual(), cfg_ic.get("prefijo", "Carrusel-Iconos"))
                carpeta = expandir(cfg_ic.get("carpeta", "~/.local/share/icons"))
                iconos.generar(colores, expandir(cfg_ic.get("papirus", "/usr/share/icons/Papirus")),
                               cfg_ic.get("variante", "blue"), cfg_ic.get("hereda", "Papirus-Dark"),
                               carpeta / nombre, nombre)
                E.poner_iconos(nombre)
                inf.paso(f"íconos generados: {nombre}")
        except (OSError, ValueError) as e:
            inf.error(f"íconos: {e}")

    # 5. Recargas (una vez cada comando, en orden)
    if con_recargas:
        for cmd in recargas:
            rc, err = E.ejecutar(cmd)
            if rc != 0:
                inf.error(f"recarga '{cmd}' devolvió {rc}: {err[:200]}")
            else:
                inf.paso(f"recargado: {cmd}")

    temas.escribir_estado({"colores": colores, "fondo": str(fondo) if fondo else None,
                           "origen": origen, "gtk": E.tema_actual()[0],
                           "fecha": time.strftime("%Y-%m-%d %H:%M:%S")})
    if notificar:
        E.notificar("Tema aplicado" if not inf.errores else "Tema aplicado con errores",
                    origen or "", fondo)
    return inf
