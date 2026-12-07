#!/usr/bin/env bash
# Builds desktop/dist/HR_Bridge-x86_64.AppImage from hr_bridge_app.py.
# Requires $TOOLS (default ~/.local/opt/hr-bridge-build) containing a venv with
# PySide6 + PyInstaller ($TOOLS/venv) and the appimagetool binary ($TOOLS/appimagetool).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
TOOLS="${TOOLS:-$HOME/.local/opt/hr-bridge-build}"
WORK="$HERE/build"
DIST="$HERE/dist"

rm -rf "$WORK" "$DIST"
mkdir -p "$WORK" "$DIST"

"$TOOLS/venv/bin/pyinstaller" \
  --noconfirm --clean --onedir --windowed \
  --name hr-bridge \
  --distpath "$WORK/pyi-dist" --workpath "$WORK/pyi-work" --specpath "$WORK" \
  --add-data "$HERE/overlay.html:." \
  --add-data "$HERE/hr-bridge.png:." \
  --exclude-module tkinter \
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets \
  --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick \
  --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia \
  --exclude-module PySide6.QtPdf --exclude-module PySide6.QtCharts \
  "$HERE/hr_bridge_app.py"

APPDIR="$WORK/HR_Bridge.AppDir"
mkdir -p "$APPDIR/usr/bin"
cp -a "$WORK/pyi-dist/hr-bridge/." "$APPDIR/usr/bin/"
cp "$HERE/hr-bridge.png" "$APPDIR/hr-bridge.png"
ln -sf hr-bridge.png "$APPDIR/.DirIcon"

cat > "$APPDIR/hr-bridge.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=HR Bridge
Comment=Show your Wear OS watch heart rate on the PC and in OBS
Exec=hr-bridge
Icon=hr-bridge
Categories=Utility;AudioVideo;
Terminal=false
StartupWMClass=hr-bridge
EOF

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/hr-bridge" "$@"
EOF
chmod +x "$APPDIR/AppRun"

ARCH=x86_64 "$TOOLS/appimagetool" --no-appstream "$APPDIR" "$DIST/HR_Bridge-x86_64.AppImage"
ls -lh "$DIST/HR_Bridge-x86_64.AppImage"
