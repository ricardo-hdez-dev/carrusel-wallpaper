"""Fundido entre fondos para xfdesktop (que no tiene transiciones).

Proceso auxiliar: muestra el fondo VIEJO en una ventana tipo "escritorio" por
monitor (encima de xfdesktop, debajo de las ventanas normales), avisa "listo",
espera "ya" por stdin (el aplicador ya cambió el fondo debajo) y se desvanece
con la opacidad del compositor (picom). Sin compositor, simplemente se cierra.

Uso interno:  python3 -m carrusel_wallpaper.fundido <fondo_viejo> [duracion_ms]
"""
from __future__ import annotations

import os
import select
import subprocess
import sys
import time

DURACION_MS = 600
ESPERA_XFDESKTOP_MS = 350   # tiempo para que xfdesktop pinte el fondo nuevo


class Fundido:
    """Lado del aplicador: lanza el auxiliar y lo sincroniza."""

    def __init__(self, viejo, duracion=DURACION_MS):
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = dict(os.environ, PYTHONPATH=raiz + os.pathsep + os.environ.get("PYTHONPATH", ""))
        self.p = subprocess.Popen(
            [sys.executable, "-m", "carrusel_wallpaper.fundido", str(viejo), str(duracion)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, env=env, start_new_session=True)

    def esperar_listo(self, timeout=3.0):
        listo, _, _ = select.select([self.p.stdout], [], [], timeout)
        return bool(listo) and self.p.stdout.readline().strip() == "listo"

    def soltar(self):
        try:
            self.p.stdin.write("ya\n")
            self.p.stdin.flush()
        except (BrokenPipeError, OSError):
            pass


# --- Lado del auxiliar (GTK) ------------------------------------------------

def _pixbuf_cover(ruta, ancho, alto):
    """Carga el fondo recortado tipo "cover" (como xfdesktop en modo zoom) vía Pillow."""
    from gi.repository import GdkPixbuf, GLib
    from PIL import Image, ImageOps
    with Image.open(ruta) as im:
        im.draft("RGB", (ancho, alto))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im = ImageOps.fit(im, (ancho, alto), Image.Resampling.BILINEAR)
        datos = GLib.Bytes.new(im.tobytes())
    return GdkPixbuf.Pixbuf.new_from_bytes(datos, GdkPixbuf.Colorspace.RGB, False, 8,
                                           ancho, alto, ancho * 3)


def _auxiliar(viejo, duracion):
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    disp = Gdk.Display.get_default()
    pantalla = Gdk.Screen.get_default()
    compuesto = pantalla.is_composited()
    ventanas, pendientes = [], set()

    def dibujar(w, cr, pb):
        Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
        cr.paint()
        if w in pendientes:
            pendientes.discard(w)
            if not pendientes:
                # Un ciclo más para que el compositor muestre el cuadro
                GLib.timeout_add(60, lambda: (print("listo", flush=True), False)[1])
        return False

    for i in range(disp.get_n_monitors()):
        g = disp.get_monitor(i).get_geometry()
        pb = _pixbuf_cover(viejo, g.width, g.height)
        w = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        w.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
        w.set_decorated(False)
        w.set_skip_taskbar_hint(True)
        w.set_skip_pager_hint(True)
        w.set_accept_focus(False)
        w.set_focus_on_map(False)
        w.set_app_paintable(True)
        w.set_default_size(g.width, g.height)
        w.move(g.x, g.y)
        w.connect("draw", dibujar, pb)
        ventanas.append(w)
        pendientes.add(w)
        w.show()

    def desvanecer():
        if not compuesto:
            Gtk.main_quit()
            return False
        t0 = time.monotonic()

        def paso():
            t = min(1.0, (time.monotonic() - t0) * 1000 / duracion)
            a = 1 - (t * t * (3 - 2 * t))   # suavizado (smoothstep)
            for w in ventanas:
                w.set_opacity(a)
            if t >= 1:
                Gtk.main_quit()
                return False
            return True
        GLib.timeout_add(16, paso)
        return False

    def leer_stdin(fuente, _cond):
        linea = fuente.readline()
        GLib.timeout_add(ESPERA_XFDESKTOP_MS, desvanecer)
        return False if linea is not None else False

    GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, leer_stdin)
    GLib.timeout_add_seconds(15, lambda: (Gtk.main_quit(), False)[1])  # seguridad
    Gtk.main()


if __name__ == "__main__":
    _auxiliar(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else DURACION_MS)
