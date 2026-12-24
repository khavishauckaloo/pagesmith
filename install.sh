#!/bin/sh
# Installs Pagesmith for the current user. Run it from this folder: ./install.sh
set -e
src=$(cd "$(dirname "$0")" && pwd)
for tool in git gh; do
    command -v "$tool" >/dev/null || { echo "Pagesmith needs $tool. Install it first: sudo apt install $tool"; exit 1; }
done
python3 -c 'import PyQt5' 2>/dev/null || sudo apt install -y python3-pyqt5
dest="$HOME/.local/share/pagesmith"
mkdir -p "$dest" "$HOME/.local/bin" "$HOME/.local/share/applications"
cp -r "$src/pagesmith" "$dest/"
printf '#!/bin/sh\nPYTHONPATH="%s" exec python3 -m pagesmith "$@"\n' "$dest" > "$HOME/.local/bin/pagesmith"
chmod +x "$HOME/.local/bin/pagesmith"
cat > "$HOME/.local/share/applications/pagesmith.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Pagesmith
Comment=Manage the projects on my website
Exec=$HOME/.local/bin/pagesmith
Icon=$dest/pagesmith/icon.png
Categories=Development;
DESKTOP
# A shortcut on the desktop too
desktop=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
if [ -d "$desktop" ] && [ "${desktop%/}" != "${HOME%/}" ]; then
    cp "$HOME/.local/share/applications/pagesmith.desktop" "$desktop/pagesmith.desktop"
    chmod +x "$desktop/pagesmith.desktop"
    # GNOME only starts desktop files that are marked as trusted
    gio set "$desktop/pagesmith.desktop" metadata::trusted true 2>/dev/null || true
    echo "Added a Pagesmith shortcut to your desktop."
else
    echo "No desktop folder found, so no desktop shortcut was added."
fi
echo "Installed. Open Pagesmith from your desktop or app menu. In a terminal: pagesmith help. To remove it: pagesmith uninstall"
