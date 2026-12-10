#!/usr/bin/env bash
# Instala carrusel-wallpaper: enlace del comando en ~/.local/bin.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HOME/.local/bin"
mkdir -p "$BIN"
chmod +x "$DIR/bin/carrusel-wallpaper"
ln -sfn "$DIR/bin/carrusel-wallpaper" "$BIN/carrusel-wallpaper"
echo "Instalado: $BIN/carrusel-wallpaper -> $DIR/bin/carrusel-wallpaper"
python3 -c "import PIL, numpy" 2>/dev/null || echo "Falta Pillow o numpy (python-pillow, python-numpy)."
