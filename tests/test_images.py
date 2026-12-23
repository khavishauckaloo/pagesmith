"""Chosen pictures become clean, reasonably sized PNGs."""
import pytest

pytest.importorskip("PyQt5.QtGui")
from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QImage, QImageIOHandler, QImageWriter  # noqa: E402

from pagesmith import images  # noqa: E402


def picture(path, width, height):
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(Qt.red)
    assert image.save(str(path))
    return str(path)


def read(data):
    image = QImage()
    assert data.startswith(b"\x89PNG") and image.loadFromData(data)
    return image


def test_large_pictures_are_shrunk_and_small_ones_kept(tmp_path):
    big = picture(tmp_path / "a.png", 3200, 1000)
    assert read(images.clean_png(big, "screenshot")).width() == 1600
    assert read(images.clean_png(big, "icon")).width() == 256
    assert read(images.clean_png(picture(tmp_path / "b.jpg", 40, 30), "screenshot")).width() == 40


def test_a_rotated_photo_stays_upright(tmp_path):
    path = str(tmp_path / "photo.jpg")
    writer = QImageWriter(path)
    writer.setTransformation(QImageIOHandler.TransformationRotate90)
    image = QImage(60, 20, QImage.Format_RGB32)
    image.fill(Qt.red)
    assert writer.write(image)
    out = read(images.clean_png(path, "screenshot"))
    assert (out.width(), out.height()) == (20, 60)


def test_not_a_picture(tmp_path):
    (tmp_path / "x.png").write_text("hello")
    with pytest.raises(ValueError, match="not a picture"):
        images.clean_png(str(tmp_path / "x.png"), "icon")
