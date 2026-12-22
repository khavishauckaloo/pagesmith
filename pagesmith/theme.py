"""The website's dark theme."""
from PyQt5.QtGui import QColor, QPalette


def palette() -> QPalette:
    """Dark colours for what the style sheet cannot reach, such as the title bar Qt draws on Wayland."""
    p = QPalette()
    for role, colour in ((QPalette.Window, "#131313"), (QPalette.WindowText, "#eeeeee"), (QPalette.Base, "#181818"),
                         (QPalette.AlternateBase, "#1f1f1f"), (QPalette.Text, "#eeeeee"), (QPalette.Button, "#181818"),
                         (QPalette.ButtonText, "#eeeeee"), (QPalette.ToolTipBase, "#181818"),
                         (QPalette.ToolTipText, "#eeeeee"), (QPalette.Highlight, "#444444"),
                         (QPalette.HighlightedText, "#ffffff"), (QPalette.PlaceholderText, "#777777")):
        p.setColor(role, QColor(colour))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor("#777777"))
    return p

QSS = """
* { font-family: "Liberation Mono", "DejaVu Sans Mono", monospace; font-size: 13px; color: #eeeeee; }
QMainWindow, QDialog, QWidget#root { background: #131313; }
QLabel#title { font-size: 20px; font-weight: bold; color: #ffffff; }
QLabel#muted { color: #a0a0a0; }
QLineEdit, QPlainTextEdit, QComboBox, QListWidget { background: #181818; border: 1px solid #2c2c2c; border-radius: 8px; padding: 7px; selection-background-color: #444444; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: #888888; }
QLineEdit:disabled { color: #777777; }
QComboBox QAbstractItemView { background: #181818; border: 1px solid #2c2c2c; selection-background-color: #242424; }
QListWidget::item { padding: 8px; border-radius: 6px; }
QListWidget::item:selected { background: #242424; color: #ffffff; }
QPushButton { background: #181818; border: 1px solid #444444; border-radius: 14px; min-height: 16px; padding: 6px 18px; font-weight: bold; }
QPushButton:hover { border-color: #e5e7eb; }
QPushButton#primary { background: #e5e7eb; color: #111111; border-color: #e5e7eb; }
QPushButton:disabled { color: #666666; border-color: #2c2c2c; background: #161616; }
QCheckBox::indicator, QListWidget::indicator { width: 14px; height: 14px; border: 1px solid #777777; border-radius: 3px; }
QCheckBox::indicator:checked, QListWidget::indicator:checked { background: #e5e7eb; }
QStatusBar { color: #a0a0a0; border-top: 1px solid #2c2c2c; }
"""
QSS += """
QTabWidget::pane { border: 1px solid #2c2c2c; border-radius: 8px; }
QTabBar::tab { background: #131313; border: 1px solid #2c2c2c; border-radius: 14px; padding: 7px 18px; margin: 0 6px 6px 0; }
QTabBar::tab:selected { background: #e5e7eb; color: #111111; }
QScrollArea { border: none; background: #131313; }
QTableWidget { background: #181818; border: 1px solid #2c2c2c; border-radius: 8px; gridline-color: #2c2c2c; }
QHeaderView::section { background: #131313; border: none; border-bottom: 1px solid #2c2c2c; padding: 6px; }
QTableWidget QLineEdit, QTableWidget QComboBox { border-radius: 6px; padding: 4px; }
QTableWidget QCheckBox { margin-left: 40px; }
QScrollBar:vertical { background: #131313; width: 10px; } QScrollBar:horizontal { background: #131313; height: 10px; }
QScrollBar::handle { background: #444444; border-radius: 5px; min-height: 30px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; border: none; width: 0; height: 0; }
"""
