"""The website's dark theme."""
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
QPushButton { background: #181818; border: 1px solid #444444; border-radius: 16px; padding: 7px 18px; font-weight: bold; }
QPushButton:hover { border-color: #e5e7eb; }
QPushButton#primary { background: #e5e7eb; color: #111111; border-color: #e5e7eb; }
QPushButton:disabled { color: #666666; border-color: #2c2c2c; background: #161616; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #777777; border-radius: 3px; }
QCheckBox::indicator:checked { background: #e5e7eb; }
QStatusBar { color: #a0a0a0; border-top: 1px solid #2c2c2c; }
"""
