"""Interfaz de línea de comandos: carrusel-wallpaper <comando> ...

  paleta <imagen> [-f vista|json|sh] [-a N|GRADOS]   genera la paleta sin aplicarla
  aplicar <imagen> [-a N|GRADOS] [--sin-gtk]         fondo + tema completo
  restaurar <tema>                                    aplica un tema guardado
  tema guardar <nombre> [--desde-sh F] [--fondo F] [--gtk NOMBRE] [--extra k=#hex ...]
  tema listar
  plantilla importar <archivo> --nombre N [--recargar CMD] [--tema T]
  plantilla listar
  recorte agregar <imagen> --nombre N                 regenera esa imagen desde el fondo
  carrusel                                            abre el carrusel visual
  rotar [--aleatorio] [--forzar]                      aplica el siguiente fondo
  rotacion activar [--cada MIN] [--aleatorio] | desactivar | estado
  fondos | estado
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import cache, config, escritorio, paleta as P, plantillas, salida, temas
from .config import DESTINOS, PLANTILLAS_DIR


def _acento(valor):
    if valor is None:
        return None
    if valor.isdigit() and int(valor) < 10:
        return int(valor)          # índice de candidato
    return float(valor)           # matiz en grados


def _toml_str(s):
    return json.dumps(str(s), ensure_ascii=False)  # JSON string == TOML basic string


def _agregar_destino(tabla, campos):
    DESTINOS.parent.mkdir(parents=True, exist_ok=True)
    lineas = [f"\n[[{tabla}]]"] + [f"{k} = {_toml_str(v) if isinstance(v, (str, Path)) else v}"
                                   for k, v in campos.items()]
    with open(DESTINOS, "a", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")


def _imprimir_informe(inf):
    for p in inf.pasos:
        print(p)
    return 1 if inf.errores else 0


# --- comandos ---------------------------------------------------------------

def cmd_paleta(a):
    pal = cache.obtener(a.imagen, _acento(a.acento), not a.sin_cache)
    out = {"vista": salida.vista_terminal, "json": salida.a_json, "sh": salida.a_sh,
           "sh-neon": lambda p: salida.a_sh(p, neon=True)}
    print(out[a.formato](pal))
    return 0


def cmd_aplicar(a):
    from .aplicar import aplicar
    imagen = Path(a.imagen).expanduser().resolve()
    pal = cache.obtener(imagen, _acento(a.acento))
    print(salida.vista_terminal(pal) if not a.silencioso else "", end="\n" if not a.silencioso else "")
    inf = aplicar(pal.colores, imagen, con_gtk=not a.sin_gtk, origen=imagen.name)
    return _imprimir_informe(inf)


def cmd_restaurar(a):
    from .aplicar import aplicar
    t = temas.cargar(a.tema)
    inf = aplicar(t["colores"], temas.ruta_fondo(t), gtk_fijo=t.get("gtk"),
                  recortes_fijos=t["recortes"], iconos_fijo=t.get("iconos"),
                  origen=f"tema {a.tema}")
    return _imprimir_informe(inf)


def cmd_tema(a):
    if a.accion == "listar":
        for n in temas.listar():
            print(n)
        return 0
    # guardar
    if a.desde_sh:
        colores = temas.leer_sh(Path(a.desde_sh).expanduser().read_text())
        fondo = a.fondo
    else:
        est = temas.leer_estado()
        if not est:
            print("error: no hay un tema aplicado; usa --desde-sh", file=sys.stderr)
            return 1
        colores, fondo = est["colores"], a.fondo or est.get("fondo")
    for e in a.extra or []:
        k, _, v = e.partition("=")
        colores[k.strip()] = v.strip().upper()
    colores = P.completar(colores)
    recortes = {r["nombre"]: r["destino"] for r in config.cargar_destinos()["recorte"]}
    d = temas.guardar(a.nombre, colores, Path(fondo).expanduser() if fondo else None,
                      a.gtk, recortes, a.iconos)
    print(f"tema guardado en {d}")
    return 0


def cmd_plantilla(a):
    dest = config.cargar_destinos()
    if a.accion == "listar":
        for p in dest["plantilla"]:
            print(f"{p['nombre']:<16} {p['destino']}  ->  {p.get('recargar', '')}")
        return 0
    archivo = Path(a.archivo).expanduser()
    if any(p["nombre"] == a.nombre for p in dest["plantilla"]):
        print(f"error: ya existe una plantilla llamada '{a.nombre}'", file=sys.stderr)
        return 1
    nombre_tema = a.tema or temas.predeterminado()
    if not nombre_tema:
        print("error: primero guarda un tema con los colores actuales "
              "(tema guardar <nombre> --desde-sh ...)", file=sys.stderr)
        return 1
    colores = temas.cargar(nombre_tema)["colores"]
    original = archivo.read_text(encoding="utf-8", errors="surrogateescape")
    tpl, usadas, sueltos = plantillas.importar(original, colores)
    if plantillas.renderizar(tpl, colores) != original:
        print("error: la plantilla no reproduce el archivo original; no se guardó",
              file=sys.stderr)
        return 1
    PLANTILLAS_DIR.mkdir(parents=True, exist_ok=True)
    nombre_tpl = f"{a.nombre}{archivo.suffix or '.txt'}"
    (PLANTILLAS_DIR / nombre_tpl).write_text(tpl, encoding="utf-8", errors="surrogateescape")
    campos = {"nombre": a.nombre, "plantilla": nombre_tpl,
              "destino": str(archivo).replace(str(Path.home()), "~", 1)}
    if a.recargar:
        campos["recargar"] = a.recargar
    _agregar_destino("plantilla", campos)
    print(f"{a.nombre}: {len(usadas)} colores convertidos"
          + (f"; sin mapear: {', '.join(sorted(set(sueltos)))}" if sueltos else ""))
    return 0


def cmd_recorte(a):
    from PIL import Image
    archivo = Path(a.archivo).expanduser()
    with Image.open(archivo) as im:
        ancho, alto = im.size
    _agregar_destino("recorte", {"nombre": a.nombre,
                                 "destino": str(archivo).replace(str(Path.home()), "~", 1),
                                 "ancho": ancho, "alto": alto})
    print(f"recorte {a.nombre}: {ancho}x{alto}")
    return 0


def cmd_rotar(a):
    from . import rotacion
    from .aplicar import aplicar
    if not a.forzar and rotacion.ventana_en_pantalla_completa():
        print("hay una ventana en pantalla completa: se salta este turno")
        return 0
    fondo = rotacion.siguiente(a.aleatorio)
    if not fondo:
        print("error: no hay fondos en la carpeta configurada", file=sys.stderr)
        return 1
    pal = cache.obtener(fondo)
    inf = aplicar(pal.colores, fondo, origen=f"rotación: {fondo.name}")
    return _imprimir_informe(inf) if not a.silencioso else (1 if inf.errores else 0)


def cmd_rotacion(a):
    from . import rotacion
    if a.accion == "activar":
        rotacion.activar(a.cada, a.aleatorio)
        print(f"rotación activada: cada {a.cada} min{' (al azar)' if a.aleatorio else ''}")
    elif a.accion == "desactivar":
        rotacion.desactivar()
        print("rotación desactivada")
    activo, detalle = rotacion.estado()
    print(f"estado: {activo}")
    if activo == "active":
        print(detalle)
    return 0


def cmd_estado(_a):
    est = temas.leer_estado()
    gtk, wm = escritorio.tema_actual()
    print(f"fondo xfdesktop: {escritorio.fondo_actual()}")
    print(f"tema GTK: {gtk}   xfwm4: {wm}")
    if est:
        print(f"último aplicado: {est.get('origen')} ({est.get('fecha')})")
    print(f"temas guardados: {', '.join(temas.listar()) or '(ninguno)'}")
    print(f"plantillas: {len(config.cargar_destinos()['plantilla'])}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="carrusel-wallpaper",
                                 description="Carrusel de fondos y tema dinámico para XFCE")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("paleta", help="genera la paleta de una imagen sin aplicarla")
    p.add_argument("imagen")
    p.add_argument("-f", "--formato", choices=["vista", "json", "sh", "sh-neon"], default="vista")
    p.add_argument("-a", "--acento", help="índice de candidato (0-9) o matiz en grados")
    p.add_argument("--sin-cache", action="store_true")
    p.set_defaults(fn=cmd_paleta)

    p = sub.add_parser("aplicar", help="pone el fondo y recolorea el escritorio")
    p.add_argument("imagen")
    p.add_argument("-a", "--acento")
    p.add_argument("--sin-gtk", action="store_true", help="no regenerar el tema GTK/xfwm4")
    p.add_argument("-q", "--silencioso", action="store_true")
    p.set_defaults(fn=cmd_aplicar)

    p = sub.add_parser("restaurar", help="aplica un tema guardado")
    p.add_argument("tema")
    p.set_defaults(fn=cmd_restaurar)

    p = sub.add_parser("tema", help="temas guardados")
    p.add_argument("accion", choices=["guardar", "listar"])
    p.add_argument("nombre", nargs="?")
    p.add_argument("--desde-sh")
    p.add_argument("--fondo")
    p.add_argument("--gtk", help="tema GTK/xfwm4 fijo para este tema")
    p.add_argument("--iconos", help="tema de íconos fijo para este tema")
    p.add_argument("--extra", action="append", help="clave=#hex adicional (repetible)")
    p.set_defaults(fn=cmd_tema)

    p = sub.add_parser("plantilla", help="convierte configs en plantillas")
    p.add_argument("accion", choices=["importar", "listar"])
    p.add_argument("archivo", nargs="?")
    p.add_argument("--nombre")
    p.add_argument("--recargar", help="comando para recargar el programa")
    p.add_argument("--tema", help="tema guardado cuyos colores reconocer "
                   "(por defecto, el predeterminado)")
    p.set_defaults(fn=cmd_plantilla)

    p = sub.add_parser("recorte", help="imágenes que se regeneran recortando el fondo")
    p.add_argument("accion", choices=["agregar"])
    p.add_argument("archivo")
    p.add_argument("--nombre", required=True)
    p.set_defaults(fn=cmd_recorte)

    p = sub.add_parser("rotar", help="aplica el siguiente fondo (lo usa el timer)")
    p.add_argument("--aleatorio", action="store_true")
    p.add_argument("--forzar", action="store_true", help="aunque haya pantalla completa")
    p.add_argument("-q", "--silencioso", action="store_true")
    p.set_defaults(fn=cmd_rotar)

    p = sub.add_parser("rotacion", help="rotación automática con un timer de systemd")
    p.add_argument("accion", choices=["activar", "desactivar", "estado"])
    p.add_argument("--cada", type=int, default=45, help="minutos (mínimo 30; por defecto 45)")
    p.add_argument("--aleatorio", action="store_true")
    p.set_defaults(fn=cmd_rotacion)

    sub.add_parser("carrusel", help="abre el carrusel visual (Super+W)").set_defaults(
        fn=lambda a: __import__("carrusel_wallpaper.gui", fromlist=["main"]).main())
    sub.add_parser("estado").set_defaults(fn=cmd_estado)
    p = sub.add_parser("fondos", help="lista los fondos de la carpeta configurada")
    p.set_defaults(fn=lambda a: [print(f) for f in config.listar_fondos(
        config.cargar()["carpeta_fondos"])] and 0)

    a = ap.parse_args(argv)
    if a.cmd == "tema" and a.accion == "guardar" and not a.nombre:
        ap.error("tema guardar requiere un nombre")
    if a.cmd == "plantilla" and a.accion == "importar" and not (a.archivo and a.nombre):
        ap.error("plantilla importar requiere <archivo> y --nombre")
    try:
        return a.fn(a) or 0
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
