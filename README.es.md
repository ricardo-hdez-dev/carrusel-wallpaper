<div align="center">

# carrusel-wallpaper

**Un carrusel de fondos para XFCE / X11 que recolorea todo el escritorio según el fondo que elijas.**

Español · [English](README.md)

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![GTK](https://img.shields.io/badge/GTK-3-7FE719?logo=gtk&logoColor=white)
![Plataforma](https://img.shields.io/badge/plataforma-XFCE%20%2F%20X11-FCC624?logo=linux&logoColor=black)
![Licencia](https://img.shields.io/badge/licencia-MIT-F963A2)

<img src="docs/screenshot.png" alt="Captura de carrusel-wallpaper" width="820">

</div>

Elige un fondo con `Super+W`. En unos 3 segundos, la barra, el lanzador, las notificaciones, la terminal, las apps GTK, los bordes de ventana y hasta las carpetas adoptan una paleta extraída de esa imagen. Si eliges un fondo rosa, todo se vuelve rosa; si eliges una ciudad azul de noche, todo se vuelve azul.

## Características

- **Carrusel visual**: miniaturas con animación suave que se manejan con el teclado, la rueda del ratón o un clic. La ventana **se tiñe en vivo** con la paleta del fondo seleccionado, así que ves el tema antes de aplicarlo. Con `↑/↓` pruebas acentos alternativos de la misma imagen.
- **Motor de paleta**: trabaja en **OKLCH**, un espacio de color perceptual. Las bases oscuras se tiñen con el tono dominante de la imagen y el acento sale de su color vivo más representativo. Los colores semánticos (rojo, verde, amarillo…) conservan su significado y se armonizan con el acento. Cada color se valida con el **contraste WCAG**. El tema siempre es oscuro y legible, aunque el fondo sea claro o gris.
- **Plantillas para cualquier programa**: convierte tus archivos de configuración en plantillas automáticamente con `plantilla importar`. La importación se verifica byte a byte, y cada plantilla puede tener su propio comando de recarga.
- **Tema GTK 2/3/4 + xfwm4**: se genera recoloreando un tema base estilo Nord (Nordic-darker). Alterna entre dos nombres para que GTK y xfwm4 recarguen sin parpadeo.
- **También cambian las apps GTK 3 que ya están abiertas**: tu `gtk.css` usa colores con nombre (`@cw_accent`…) que define el tema. GTK 3 lee `gtk.css` una sola vez por proceso, pero el tema sí lo recarga.
- **Carpetas de Papirus** del color del acento, sin root: un tema de íconos pequeño que hereda de Papirus.
- **Fundido** entre fondos, que xfdesktop no tiene, usando una ventana temporal de tipo escritorio y el compositor.
- **Rotación automática** con un timer de `systemd --user` (mínimo cada 30 minutos). Se salta el turno si hay una ventana en pantalla completa, como un juego o un video.
- **Temas guardados**: conserva tu tema hecho a mano y restáuralo exacto con una tecla (`n`) o con `restaurar <nombre>`.
- **Ligero**: no hay demonio. El carrusel solo vive mientras está abierto (~100 MB), y las paletas y miniaturas se guardan en caché en `~/.cache/carrusel-wallpaper/`. Incluso un JPEG de 30 MB se analiza en menos de 0.4 s.

## Requisitos

Arch Linux / CachyOS (los nombres de los paquetes pueden variar en otras distribuciones):

```bash
sudo pacman -S python python-gobject gtk3 python-pillow python-numpy xfconf
# opcionales: python-xlib (detectar pantalla completa), papirus-icon-theme, picom, libnotify
```

Una sesión de XFCE en X11 (probado en XFCE 4.20). Para el tema GTK/xfwm4 necesitas un tema base estilo Nord, como [Nordic-darker](https://github.com/EliverLara/Nordic), en `~/.themes`.

## Instalación

```bash
git clone https://github.com/ricardo-hdez-dev/carrusel-wallpaper.git
cd carrusel-wallpaper
./install.sh
```

Esto enlaza el comando `carrusel-wallpaper` en `~/.local/bin`, agrega una entrada al menú y asigna **Super+W**, solo si ese atajo está libre. Puedes elegir otro con `CARRUSEL_ATAJO='<Super>c' ./install.sh`.

## Inicio rápido

```bash
carrusel-wallpaper paleta ~/Imágenes/Fondos/ciudad.jpg    # ver una paleta en la terminal
carrusel-wallpaper aplicar ~/Imágenes/Fondos/ciudad.jpg   # fondo + tema completo
carrusel-wallpaper carrusel                               # el carrusel visual (Super+W)
```

De entrada, `aplicar` pone el fondo en todos los monitores. Para recolorear tus programas, indícale **qué archivos escribir**.

### Opción A: partir de los ejemplos

Copia `ejemplos/destinos.toml` y `ejemplos/plantillas/` a `~/.config/carrusel-wallpaper/` e incluye los archivos generados desde tus configs. Por ejemplo, agrega `include colores.conf` a `kitty.conf` o `@import "colores.rasi"` a tu tema de rofi.

### Opción B: importar tu tema actual (recomendado si ya tienes uno)

```bash
# 1. Guarda tus colores actuales como tema restaurable (archivo de shell con BG="#...", TEXT="#..." …)
carrusel-wallpaper tema guardar mi-tema --desde-sh ~/mis-colores.sh --gtk MiTemaGtk

# 2. Convierte cada archivo en plantilla: los hex que coincidan con el tema pasan a ser {{claves}}
carrusel-wallpaper plantilla importar ~/.config/kitty/colores.conf --nombre kitty \
    --recargar "pkill -USR1 -x kitty || true"
carrusel-wallpaper plantilla importar ~/.config/dunst/dunstrc --nombre dunst --recargar "dunstctl reload"

# 3. Imágenes que se recortan del fondo nuevo (p. ej. un banner de rofi)
carrusel-wallpaper recorte agregar ~/.config/rofi/images/banner.jpg --nombre rofi-banner
```

`carrusel-wallpaper restaurar mi-tema` deja todo exactamente como estaba.

## Comandos

| Comando | Acción |
|---|---|
| `carrusel` | Abre el carrusel |
| `aplicar <imagen> [-a N\|GRADOS] [--sin-gtk]` | Pone el fondo y aplica su tema (`-a`: índice de acento alternativo o matiz) |
| `paleta <imagen> [-f vista\|json\|sh]` | Muestra una paleta sin aplicarla |
| `restaurar <tema>` | Aplica un tema guardado |
| `tema guardar <nombre> [--desde-sh F] [--fondo F] [--gtk T] [--iconos T]` / `tema listar` | Temas guardados |
| `plantilla importar <archivo> --nombre N [--recargar CMD]` / `plantilla listar` | Plantillas |
| `recorte agregar <imagen> --nombre N` | Imagen que se regenera desde el fondo |
| `rotar [--aleatorio]` | Aplica el fondo siguiente (o uno al azar) |
| `rotacion activar [--cada MIN] [--aleatorio]` / `desactivar` / `estado` | Timer de rotación |
| `fondos` · `estado` | Lista los fondos · muestra el estado actual |

**Teclas del carrusel:** `←/→`, `h/l` o la rueda para navegar · `↑/↓` para cambiar el acento · `Enter` o clic para aplicar · `n` para restaurar el tema guardado · `Esc` para cerrar. Pulsar `Super+W` otra vez también lo cierra.

## Plantillas

Las plantillas van en `~/.config/carrusel-wallpaper/plantillas/` y se registran en `destinos.toml`.

| Sintaxis | Resultado |
|---|---|
| `{{accent}}` | `#F963A2` |
| `{{accent.hex}}` | `F963A2` (para formatos como el `#AARRGGBB` de polybar: `#D9{{surface0.hex}}`) |
| `{{accent.lower}}` | `#f963a2` |
| `{{accent.rgb}}` | `249, 99, 162` |

Claves disponibles: `bg surface0 surface1 border muted text accent accent_strong accent_light yellow orange red green blue cyan purple`, más las derivadas `red_bright green_bright yellow_bright blue_bright cyan_bright accent_bright text_dim border_dim`. Los `{{…}}` desconocidos, como el `{{status}}` de playerctl, no se tocan.

Archivos de configuración:

| Archivo | Para qué |
|---|---|
| `~/.config/carrusel-wallpaper/config.toml` | Carpeta de fondos y tema que restaura `n` ([ejemplo](ejemplos/config.toml)) |
| `~/.config/carrusel-wallpaper/destinos.toml` | Plantillas, recortes, tema GTK, íconos y fundido ([ejemplo](ejemplos/destinos.toml)) |
| `~/.config/carrusel-wallpaper/temas/<nombre>/` | Temas guardados |
| `~/.cache/carrusel-wallpaper/` | Caché de paletas y miniaturas |

## Limitaciones

- **Solo X11 + XFCE**: usa `xfconf` para el fondo y para el tema GTK/xfwm4.
- Las apps **GTK 4 / libadwaita** toman los colores nuevos solo al reabrirlas. **Electron** y **Qt** no siguen el tema GTK.
- Generar el tema de xfwm4 tarda 1–2 s, porque recolorea imágenes.

## Estructura del proyecto

```
carrusel_wallpaper/
├── paleta.py      # imagen -> paleta (OKLCH, WCAG)
├── color.py       # OKLab/OKLCH, ajuste de gama, contraste
├── aplicar.py     # aplica fondo, plantillas, recortes, GTK, íconos y recargas
├── plantillas.py  # renderizado de {{clave}} e importación automática
├── gtk.py         # recoloreado del tema GTK/xfwm4
├── iconos.py      # color de las carpetas de Papirus
├── gui.py         # el carrusel (GTK 3 + Cairo)
├── fundido.py     # fundido entre fondos
├── rotacion.py    # timer de systemd
└── cli.py         # línea de comandos
```

## Licencia

[MIT](LICENSE)
