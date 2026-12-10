"""Interfaz de línea de comandos: carrusel-wallpaper <comando> ...

Fase 1:
  paleta <imagen> [--formato vista|json|sh] [--acento N|GRADOS] [--sin-cache]
  fondos                       lista los fondos de la carpeta configurada
"""
from __future__ import annotations

import argparse
import sys

from . import cache, config, salida


def _acento(valor):
    if valor is None:
        return None
    if valor.isdigit() and int(valor) < 10:
        return int(valor)          # índice de candidato
    return float(valor)           # matiz en grados


def main(argv=None):
    ap = argparse.ArgumentParser(prog="carrusel-wallpaper",
                                 description="Carrusel de fondos y tema dinámico para XFCE")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("paleta", help="genera la paleta de una imagen sin aplicarla")
    p.add_argument("imagen")
    p.add_argument("-f", "--formato", choices=["vista", "json", "sh"], default="vista")
    p.add_argument("-a", "--acento", help="índice de candidato (0-9) o matiz en grados")
    p.add_argument("--sin-cache", action="store_true")

    sub.add_parser("fondos", help="lista los fondos de la carpeta configurada")

    a = ap.parse_args(argv)
    if a.cmd == "paleta":
        try:
            pal = cache.obtener(a.imagen, _acento(a.acento), not a.sin_cache)
        except (OSError, ValueError) as e:
            print(f"error: no se pudo leer {a.imagen}: {e}", file=sys.stderr)
            return 1
        out = {"vista": salida.vista_terminal, "json": salida.a_json, "sh": salida.a_sh}
        print(out[a.formato](pal))
    elif a.cmd == "fondos":
        cfg = config.cargar()
        for f in config.listar_fondos(cfg["carpeta_fondos"]):
            print(f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
