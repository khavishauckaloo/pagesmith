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
echo "Installed. Open Pagesmith from your app menu. To remove it: pagesmith uninstall"
