"""Turns a chosen picture into a clean, reasonably sized PNG."""
from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PyQt5.QtGui import QImage, QPainter

LIMITS = {"icon": 256, "screenshot": 1600}


def clean_png(path: str, kind: str) -> bytes:
    source = QImage(path)
    if source.isNull():
        raise ValueError("That file is not a picture Pagesmith can read.")
    limit = LIMITS[kind]
    if max(source.width(), source.height()) > limit:
        source = source.scaled(limit, limit, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    # Painting onto a blank image leaves the hidden metadata behind.
    out = QImage(source.size(), QImage.Format_ARGB32)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.drawImage(0, 0, source)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    out.save(buffer, "PNG")
    return bytes(data)
