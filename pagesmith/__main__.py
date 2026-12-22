import sys
from pathlib import Path

from .uninstall import uninstall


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

    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import QApplication, QMessageBox

    from .theme import QSS, palette
    from .ui import MainWindow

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
    window.showMaximized()  # always fits, whatever the screen size and scaling
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
