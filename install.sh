#!/usr/bin/env bash
# Instala carrusel-wallpaper: comando en ~/.local/bin, entrada de menú y atajo Super+W (si está libre).
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
CMD="$BIN/carrusel-wallpaper"
ATAJO="${CARRUSEL_ATAJO:-<Super>w}"

python3 -c "import PIL, numpy, gi" 2>/dev/null || {
  echo "Faltan dependencias: python-pillow, python-numpy, python-gobject (GTK 3)." >&2; exit 1; }

mkdir -p "$BIN" "$APPS"
chmod +x "$DIR/bin/carrusel-wallpaper"
ln -sfn "$DIR/bin/carrusel-wallpaper" "$CMD"

cat >"$APPS/carrusel-wallpaper.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Wallpaper Carousel
Name[es]=Carrusel de fondos
Comment=Pick a wallpaper and recolor the desktop to match
Comment[es]=Elige un fondo y recolorea el escritorio a juego
Exec=$CMD carrusel
Icon=$DIR/assets/carrusel-wallpaper.svg
Terminal=false
Categories=Utility;Settings;DesktopSettings;
StartupNotify=false
DESKTOP
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" >/dev/null 2>&1 || true

# Atajo de teclado en XFCE (solo si no está ocupado)
if command -v xfconf-query >/dev/null; then
  PROP="/commands/custom/$ATAJO"
  ACTUAL="$(xfconf-query -c xfce4-keyboard-shortcuts -p "$PROP" 2>/dev/null || true)"
  if [ -z "$ACTUAL" ]; then
    xfconf-query -c xfce4-keyboard-shortcuts -p "$PROP" -n -t string -s "$CMD carrusel"
    echo "Atajo $ATAJO -> carrusel"
  elif [ "$ACTUAL" != "$CMD carrusel" ]; then
    echo "Aviso: $ATAJO ya está asignado a '$ACTUAL'; no se cambió (usa CARRUSEL_ATAJO=...)."
  fi
fi

echo "Instalado: $CMD"
echo "Siguiente paso: convierte tus configs en plantillas (ver README) o prueba:"
echo "  carrusel-wallpaper paleta <imagen>"
