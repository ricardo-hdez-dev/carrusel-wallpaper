"""Carrusel GTK3: elige un fondo, previsualiza su paleta y aplícala con Enter.

Teclas: ←/→ (o h/l, rueda) navegar · ↑/↓ acento alternativo · Inicio/Fin ·
Enter aplicar · n restaurar el tema guardado predeterminado · Esc salir.
La ventana se tiñe con la paleta del fondo seleccionado (vista previa en vivo).
"""
from __future__ import annotations

import heapq
import itertools
import math
import os
import sys
import ctypes
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from . import cache, config, escritorio, miniaturas, temas  # noqa: E402
from .color import hex_a_rgb, oklch_a_hex  # noqa: E402

APP_ID = "io.github.ricardo_hdez_dev.CarruselWallpaper"
FUENTE = "JetBrainsMono Nerd Font"
ALTO = 480
MINI_W, MINI_H = miniaturas.TAM
CLAVES_UI = ["bg", "surface0", "surface1", "border", "muted", "text", "accent", "accent_light"]
NEUTRA = {"bg": "#14161C", "surface0": "#1C1F27", "surface1": "#262A34", "border": "#3E4558",
          "muted": "#9AA0AE", "text": "#E8EAF0", "accent": "#8FA8E8", "accent_light": "#C5D2F5"}


# --- Trabajo en segundo plano con prioridad --------------------------------

class Trabajador:
    """Cola de prioridad con hilos: lo urgente (fondo seleccionado) va primero."""

    def __init__(self, hilos=2):
        self._cola, self._cv = [], threading.Condition()
        self._n = itertools.count()
        self._hechos = set()
        for _ in range(hilos):
            threading.Thread(target=self._bucle, daemon=True).start()

    def enviar(self, prioridad, clave, fn, al_terminar):
        with self._cv:
            if clave in self._hechos:
                return
            self._hechos.add(clave)
            heapq.heappush(self._cola, (prioridad, next(self._n), fn, al_terminar))
            self._cv.notify()

    def subir(self, clave, prioridad, fn, al_terminar):
        """Vuelve a encolar con más prioridad (el duplicado posterior no hace daño)."""
        with self._cv:
            heapq.heappush(self._cola, (prioridad, next(self._n), fn, al_terminar))
            self._cv.notify()

    def _bucle(self):
        try:
            os.nice(5)  # no competir con el escritorio
        except OSError:
            pass
        while True:
            with self._cv:
                while not self._cola:
                    self._cv.wait()
                _, _, fn, fin = heapq.heappop(self._cola)
            try:
                res = fn()
            except Exception as e:  # noqa: BLE001 — una imagen rota no debe tumbar la app
                res = e
            _liberar_memoria()
            GLib.idle_add(fin, res)


def _liberar_memoria():
    """Devuelve al sistema la memoria de las decodificaciones grandes (PNG 4K ≈ 35 MB)."""
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


# --- Utilidades de dibujo ---------------------------------------------------

def _rgb(hx):
    return tuple(float(v) for v in hex_a_rgb(hx))


def _redondeado(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _texto(cr, txt, x, y, color, tam=11, negrita=False, centro=True, alfa=1.0, max_w=None):
    lay = PangoCairo.create_layout(cr)
    fd = Pango.FontDescription(f"{FUENTE} {'Bold ' if negrita else ''}{tam}")
    lay.set_font_description(fd)
    lay.set_text(txt, -1)
    if max_w:
        lay.set_width(int(max_w * Pango.SCALE))
        lay.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    w, h = lay.get_pixel_size()
    cr.set_source_rgba(*color, alfa)
    cr.move_to(x - w / 2 if centro else x, y)
    PangoCairo.show_layout(cr, lay)
    return w, h


# --- Ventana ----------------------------------------------------------------

class Carrusel(Gtk.ApplicationWindow):
    def __init__(self, app, fondos, inicial):
        super().__init__(application=app, title="Carrusel de fondos")
        self.app, self.fondos = app, fondos
        self.sel = inicial
        self.pos = float(inicial)            # posición animada (float)
        self.actual = inicial                # fondo puesto ahora mismo
        self.pixbufs, self.paletas = {}, {}  # i -> Pixbuf ; (i, acento) -> Paleta
        self.acento = {}                     # i -> índice de candidato elegido
        self.rects = []
        self.animando = False
        self.aplicando = False
        self.tuvo_foco = False
        self.trab = Trabajador()
        self.tema_base = temas.predeterminado()

        est = temas.leer_estado()
        base = (est or {}).get("colores") or NEUTRA
        self.ui = {k: _rgb(base.get(k, NEUTRA[k])) for k in CLAVES_UI}
        self.ui_obj = dict(self.ui)

        self._configurar_ventana()
        da = Gtk.DrawingArea()
        da.connect("draw", self._dibujar)
        self.add(da)
        self.da = da
        self.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK
                        | Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("key-press-event", self._tecla)
        self.connect("scroll-event", self._rueda)
        self.connect("button-press-event", self._clic)
        self.connect("focus-in-event", lambda *_: setattr(self, "tuvo_foco", True))
        self.connect("focus-out-event", self._sin_foco)
        self._encolar_todo()

    # Ventana sin bordes, translúcida, centrada en el monitor del puntero
    def _configurar_ventana(self):
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_app_paintable(True)
        pantalla = self.get_screen()
        visual = pantalla.get_rgba_visual()
        self.translucida = bool(visual and pantalla.is_composited())
        if visual:
            self.set_visual(visual)
        disp = Gdk.Display.get_default()
        _, px, py = disp.get_default_seat().get_pointer().get_position()[0:3]
        mon = disp.get_monitor_at_point(px, py) or disp.get_primary_monitor()
        g = mon.get_workarea()
        ancho = int(min(g.width * 0.94, 1800))
        self.set_default_size(ancho, ALTO)
        self.move(g.x + (g.width - ancho) // 2, g.y + (g.height - ALTO) // 2)

    # --- carga en segundo plano -------------------------------------------
    def _encolar_todo(self):
        orden = sorted(range(len(self.fondos)), key=lambda i: abs(i - self.sel))
        for i in orden:
            self.trab.enviar(10 + abs(i - self.sel), ("mini", i),
                             lambda i=i: self._cargar_mini(i),
                             lambda r, i=i: self._mini_lista(i, r))
        self._pedir_paleta(self.sel, urgente=True)
        for i in orden:  # paletas del resto, cuando no haya nada más que hacer
            self._pedir_paleta(i)

    def _cargar_mini(self, i):
        ruta = miniaturas.obtener(self.fondos[i])
        return GdkPixbuf.Pixbuf.new_from_file(str(ruta))

    def _mini_lista(self, i, pb):
        if isinstance(pb, GdkPixbuf.Pixbuf):
            self.pixbufs[i] = pb
            self.da.queue_draw()
        return False

    def _pedir_paleta(self, i, urgente=False):
        ac = self.acento.get(i) or None
        clave = ("pal", i, ac)
        if clave in self.paletas:
            return
        fn = lambda: cache.obtener(self.fondos[i], ac)  # noqa: E731
        fin = lambda r: self._paleta_lista(i, ac, r)  # noqa: E731
        if urgente:
            self.trab.subir(clave, 0, fn, fin)
        else:
            self.trab.enviar(100 + abs(i - self.sel), clave, fn, fin)

    def _paleta_lista(self, i, ac, pal):
        if not isinstance(pal, Exception):
            self.paletas[("pal", i, ac)] = pal
            if i == self.sel:
                self._fijar_colores()
            self.da.queue_draw()
        return False

    def _paleta_sel(self):
        return self.paletas.get(("pal", self.sel, self.acento.get(self.sel) or None))

    def _fijar_colores(self):
        pal = self._paleta_sel()
        if pal:
            self.ui_obj = {k: _rgb(pal.colores[k]) for k in CLAVES_UI}
            self._animar()

    # --- animación ----------------------------------------------------------
    def _animar(self):
        if not self.animando:
            self.animando = True
            self._t = time.monotonic()
            self.da.add_tick_callback(self._tick)

    def _tick(self, _w, _clock):
        ahora = time.monotonic()
        dt = min(ahora - self._t, 0.05)
        self._t = ahora
        k = 1 - math.exp(-dt * 14)   # suavizado exponencial, independiente de los FPS
        self.pos += (self.sel - self.pos) * k
        listo = abs(self.sel - self.pos) < 0.002
        for c in CLAVES_UI:
            a, b = self.ui[c], self.ui_obj[c]
            self.ui[c] = tuple(x + (y - x) * k for x, y in zip(a, b))
            listo &= all(abs(x - y) < 0.002 for x, y in zip(self.ui[c], b))
        if listo:
            self.pos = float(self.sel)
            self.ui = dict(self.ui_obj)
        self.da.queue_draw()
        self.animando = not listo
        return self.animando

    # --- navegación ---------------------------------------------------------
    def ir(self, i):
        if not self.fondos:
            return
        i = max(0, min(len(self.fondos) - 1, i))
        if i != self.sel:
            self.sel = i
            self._pedir_paleta(i, urgente=True)
            self._fijar_colores()
            self._animar()

    def cambiar_acento(self, paso):
        base = self.paletas.get(("pal", self.sel, None))
        n = len(base.meta.get("candidatos", [])) if base else 0
        if n < 2:
            return
        self.acento[self.sel] = ((self.acento.get(self.sel) or 0) + paso) % n
        self._pedir_paleta(self.sel, urgente=True)
        self._fijar_colores()
        self.da.queue_draw()

    def _tecla(self, _w, ev):
        k = Gdk.keyval_name(ev.keyval)
        if self.aplicando:
            return True
        acciones = {
            "Left": lambda: self.ir(self.sel - 1), "h": lambda: self.ir(self.sel - 1),
            "Right": lambda: self.ir(self.sel + 1), "l": lambda: self.ir(self.sel + 1),
            "Up": lambda: self.cambiar_acento(1), "k": lambda: self.cambiar_acento(1),
            "Down": lambda: self.cambiar_acento(-1), "j": lambda: self.cambiar_acento(-1),
            "Home": lambda: self.ir(0), "End": lambda: self.ir(len(self.fondos) - 1),
            "Page_Up": lambda: self.ir(self.sel - 5), "Page_Down": lambda: self.ir(self.sel + 5),
            "Return": self.aplicar, "KP_Enter": self.aplicar, "space": self.aplicar,
            "n": self.restaurar, "Escape": self.close, "q": self.close,
        }
        if k in acciones:
            acciones[k]()
            return True
        return False

    def _rueda(self, _w, ev):
        if ev.direction == Gdk.ScrollDirection.SMOOTH:
            _, dx, dy = ev.get_scroll_deltas()
            self._acum = getattr(self, "_acum", 0) + (dy or dx)
            if abs(self._acum) >= 1:
                self.ir(self.sel + (1 if self._acum > 0 else -1))
                self._acum = 0
        elif ev.direction in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.RIGHT):
            self.ir(self.sel + 1)
        else:
            self.ir(self.sel - 1)
        return True

    def _clic(self, _w, ev):
        if self.aplicando or ev.button != 1:
            return False
        for i, x, y, w, h in self.rects:  # ya vienen de arriba hacia abajo
            if x <= ev.x <= x + w and y <= ev.y <= y + h:
                if i == self.sel:
                    self.aplicar()
                else:
                    self.ir(i)
                return True
        return False

    def _sin_foco(self, *_):
        if self.tuvo_foco and not self.aplicando:
            self.close()

    # --- aplicar ------------------------------------------------------------
    def _ejecutar(self, fn):
        self.aplicando = True
        self.hide()
        self.app.hold()

        def hilo():
            try:
                fn()
            finally:
                GLib.idle_add(self.app.quit)
        threading.Thread(target=hilo, daemon=False).start()

    def aplicar(self):
        if not self.fondos:
            return
        from .aplicar import aplicar
        ruta = self.fondos[self.sel]
        ac = self.acento.get(self.sel) or None

        def fn():
            pal = cache.obtener(ruta, ac)
            aplicar(pal.colores, ruta, origen=ruta.name)
        self._ejecutar(fn)

    def restaurar(self):
        nombre = temas.predeterminado()
        if not nombre:
            return
        from .aplicar import aplicar

        def fn():
            t = temas.cargar(nombre)
            aplicar(t["colores"], temas.ruta_fondo(t), gtk_fijo=t.get("gtk"),
                    recortes_fijos=t["recortes"], iconos_fijo=t.get("iconos"),
                    origen=f"tema {nombre}")
        self._ejecutar(fn)

    # --- dibujo -------------------------------------------------------------
    def _dibujar(self, w, cr):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        ui = self.ui
        cr.set_operator(1)  # SOURCE: limpiar con transparencia
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(2)  # OVER
        _redondeado(cr, 0.5, 0.5, W - 1, H - 1, 18)
        cr.set_source_rgba(*ui["bg"], 0.93 if self.translucida else 1)
        cr.fill_preserve()
        cr.set_source_rgba(*ui["border"], 0.9)
        cr.set_line_width(1.5)
        cr.stroke()

        if not self.fondos:
            _texto(cr, "No hay fondos en la carpeta configurada", W / 2, H / 2 - 10,
                   ui["text"], 13)
            return

        # Carrusel
        k = min(1.0, (H - 170) / MINI_H)   # escala del central para que quepa
        cw, ch = MINI_W * k, MINI_H * k
        cx, cy = W / 2, 26 + ch / 2
        paso = cw * 0.66
        visibles = [i for i in range(len(self.fondos)) if abs(i - self.pos) <= (W / 2) / paso + 1.5]
        rects = []
        for i in sorted(visibles, key=lambda i: -abs(i - self.pos)):
            d = i - self.pos
            ad = abs(d)
            s = 1 - 0.22 * min(ad, 2.2)
            tw, th = cw * s, ch * s
            # Desplazamiento no lineal: los laterales se juntan como en un carrusel
            off = math.copysign(paso * (min(ad, 1) + max(ad - 1, 0) * 0.78), d)
            x, y = cx + off - tw / 2, cy - th / 2
            r = 14 * s
            # Sombra
            _redondeado(cr, x + 4, y + 8, tw, th, r)
            cr.set_source_rgba(0, 0, 0, 0.35 * (1 - min(ad, 2) / 3))
            cr.fill()
            cr.save()
            _redondeado(cr, x, y, tw, th, r)
            cr.clip()
            pb = self.pixbufs.get(i)
            if pb:
                cr.translate(x, y)
                cr.scale(tw / pb.get_width(), th / pb.get_height())
                Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
                cr.get_source().set_filter(1)  # GOOD
                cr.paint()
                cr.identity_matrix()
            else:
                cr.set_source_rgb(*ui["surface1"])
                cr.paint()
            # Atenuar los laterales con el color de fondo
            cr.set_source_rgba(*ui["bg"], min(ad, 1.6) * 0.38)
            cr.paint()
            cr.restore()
            if ad < 0.5:
                _redondeado(cr, x - 2, y - 2, tw + 4, th + 4, r + 2)
                cr.set_source_rgba(*ui["accent"], 1 - ad * 2)
                cr.set_line_width(3)
                cr.stroke()
            if i == self.actual:
                _redondeado(cr, x + 10 * s, y + 10 * s, 70 * s, 22 * s, 11 * s)
                cr.set_source_rgba(*ui["bg"], 0.8)
                cr.fill()
                _texto(cr, "actual", x + 45 * s, y + 12 * s, ui["accent_light"], 8 * s + 1)
            rects.append((i, x, y, tw, th))
        self.rects = list(reversed(rects))   # para el clic: el de encima primero

        # Nombre e índice
        y = cy + ch / 2 + 16
        nombre = self.fondos[self.sel].stem
        _texto(cr, nombre, W / 2, y, ui["text"], 12, negrita=True, max_w=W * 0.6)
        y += 28

        # Paleta
        pal = self._paleta_sel()
        if pal:
            claves = ["bg", "surface0", "surface1", "border", "muted", "text", "accent",
                      "accent_strong", "accent_light", "red", "orange", "yellow", "green",
                      "cyan", "blue", "purple"]
            t, g = 26, 6
            total = len(claves) * (t + g) - g
            x0 = W / 2 - total / 2
            for j, c in enumerate(claves):
                _redondeado(cr, x0 + j * (t + g), y, t, t, 7)
                cr.set_source_rgb(*_rgb(pal.colores[c]))
                cr.fill_preserve()
                cr.set_source_rgba(*ui["border"], 0.8)
                cr.set_line_width(1)
                cr.stroke()
            # Acentos alternativos
            cands = pal.meta.get("candidatos", [])
            if len(cands) > 1:
                elegido = self.acento.get(self.sel) or 0
                xr = x0 + total + 28
                _texto(cr, "acento ↑↓", xr, y + 5, ui["muted"], 9, centro=False)
                xr += 78
                for j, cnd in enumerate(cands):
                    cxr = xr + j * 24
                    cr.arc(cxr, y + t / 2, 8, 0, 2 * math.pi)
                    cr.set_source_rgb(*_rgb(oklch_a_hex(0.72, max(cnd["c"], 0.09), cnd["h"])))
                    cr.fill()
                    if j == elegido:
                        cr.arc(cxr, y + t / 2, 11, 0, 2 * math.pi)
                        cr.set_source_rgb(*ui["text"])
                        cr.set_line_width(2)
                        cr.stroke()
        else:
            _texto(cr, "calculando paleta…", W / 2, y + 4, ui["muted"], 10)
        y += 44

        restaurar = f"   n restaurar {self.tema_base}" if self.tema_base else ""
        ayuda = f"←/→ navegar   ↑/↓ acento   Enter aplicar{restaurar}   Esc salir"
        _texto(cr, ayuda, W / 2, y, ui["muted"], 9)
        _texto(cr, f"{self.sel + 1}/{len(self.fondos)}", 26, H - 28, ui["muted"], 9, centro=False)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.win = None

    def do_activate(self):
        if self.win:               # segunda invocación (Super+W otra vez): cerrar
            if not self.win.aplicando:
                self.win.close()
            return
        cfg = config.cargar()
        fondos = config.listar_fondos(cfg["carpeta_fondos"])
        actual = escritorio.fondo_actual()
        reales = [os.path.realpath(f) for f in fondos]
        inicial = reales.index(os.path.realpath(actual)) if actual and \
            os.path.realpath(actual) in reales else 0
        self.win = Carrusel(self, fondos, inicial)
        self.win.actual = inicial if actual and os.path.realpath(actual) in reales else -1
        self.win.show_all()
        self.win.present_with_time(Gdk.CURRENT_TIME)


def main():
    return App().run([sys.argv[0]])
