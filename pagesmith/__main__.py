import sys
from pathlib import Path

from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

from .theme import QSS
from .ui import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Pagesmith")
    app.setDesktopFileName("pagesmith")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png"))))
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
