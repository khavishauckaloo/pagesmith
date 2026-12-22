import ctypes
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .uninstall import uninstall


def choose_platform(env) -> None:
    """On Wayland, run through XWayland when it is there.

    Qt 5 draws its own title bar on GNOME Wayland and can leave it hidden under the top bar, where the window
    cannot be dragged. Through XWayland the desktop draws the title bar and places the window itself.
    Setting QT_QPA_PLATFORM yourself overrides this."""
    if not env.get("QT_QPA_PLATFORM") and env.get("XDG_SESSION_TYPE") == "wayland" and env.get("DISPLAY"):
        env["QT_QPA_PLATFORM"] = "xcb;wayland"  # the second is used if the first cannot start


def x_resources() -> str:
    """The settings the desktop publishes to X programs, or "" when there is no X display."""
    try:
        x = ctypes.CDLL("libX11.so.6")
    except OSError:
        return ""
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XResourceManagerString.argtypes = x.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x.XResourceManagerString.restype = ctypes.c_char_p
    display = x.XOpenDisplay(None)
    if not display:
        return ""
    text = (x.XResourceManagerString(display) or b"").decode(errors="replace")
    x.XCloseDisplay(display)
    return text


def match_desktop_scale(env, resources=x_resources) -> None:
    """Draws at the desktop's scale. Qt 5 does not do this by itself through XWayland, so a scaled screen
    showed everything tiny. The desktop gives the scale as Xft.dpi, where 96 means 100%.
    Setting QT_SCALE_FACTOR yourself overrides this."""
    if env.get("QT_SCALE_FACTOR") or not env.get("QT_QPA_PLATFORM", "xcb").startswith("xcb"):
        return
    if env.get("XDG_SESSION_TYPE") == "wayland" and not env.get("QT_QPA_PLATFORM"):
        return  # running as a Wayland program, which the desktop already scales
    found = re.search(r"^Xft\.dpi:\s*([0-9.]+)", resources(), re.MULTILINE)
    if found and float(found.group(1)) > 96:
        env["QT_SCALE_FACTOR"] = f"{float(found.group(1)) / 96:g}"


def dark_title_bar(window) -> None:
    """Asks GNOME for the dark version of the title bar it draws. Harmless if it cannot."""
    if shutil.which("xprop"):
        subprocess.run(["xprop", "-id", str(int(window.winId())), "-f", "_GTK_THEME_VARIANT", "8u",
                        "-set", "_GTK_THEME_VARIANT", "dark"], capture_output=True, timeout=5, check=False)


def main() -> None:
    args = sys.argv[1:]
    if args[:1] == ["uninstall"]:
        if "--yes" not in args and input("Uninstall Pagesmith? Unpublished changes are lost. [y/N] ").strip().lower() != "y":
            print("Nothing removed.")
            return
        uninstall()
        print("Pagesmith is uninstalled. Your website folder and repositories were not touched.")
        return
    if args:
        print("Usage: pagesmith            open the app\n       pagesmith uninstall  remove it")
        sys.exit(0 if args[0] in ("-h", "--help") else 2)

    choose_platform(os.environ)
    match_desktop_scale(os.environ)  # before Qt starts

    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import QApplication, QMessageBox

    from .theme import QSS, palette
    from .ui import MainWindow

    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("Pagesmith")
    app.setDesktopFileName("pagesmith")
    app.setStyle("Fusion")
    app.setPalette(palette())
    app.setStyleSheet(QSS)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png"))))
    try:
        window = MainWindow()
    except (OSError, ValueError) as e:
        QMessageBox.critical(None, "Pagesmith", str(e))
        sys.exit(1)
    if app.platformName() == "xcb":
        dark_title_bar(window)
    window.showMaximized()  # always fits, whatever the screen size and scaling
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
