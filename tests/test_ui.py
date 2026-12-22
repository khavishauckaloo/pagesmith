"""The window stays alive while GitHub work runs."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtCore = pytest.importorskip("PyQt5.QtCore")
from PyQt5.QtWidgets import QApplication  # noqa: E402

from pagesmith.__main__ import choose_platform  # noqa: E402
from pagesmith.store import Store  # noqa: E402
from pagesmith.ui import MainWindow, split_tags  # noqa: E402

app = QApplication.instance() or QApplication([])


def test_slow_work_does_not_freeze_the_window(tmp_path, monkeypatch):
    monkeypatch.setattr(MainWindow, "warn", lambda self, text: None)
    monkeypatch.setattr(QtCore.QTimer, "singleShot", lambda *a: None)  # no sync on start
    window = MainWindow(Store(tmp_path / "data", tmp_path / "clone"))
    ticks, during = [], []
    timer = QtCore.QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(20)

    def slow():
        time.sleep(0.5)
        during.append((len(ticks), window.centralWidget().isEnabled(), window.close()))
        return "done"

    assert window.background(slow) == "done"
    count, enabled, closed = during[0]
    assert count > 5 and not enabled and not closed
    assert window.centralWidget().isEnabled() and not window.busy

    def fails():
        raise ValueError("no network")

    with pytest.raises(ValueError, match="no network"):
        window.background(fails)
    assert window.centralWidget().isEnabled()


def test_tags_split_on_commas_and_semicolons():
    assert split_tags("Python, PySide6,SQLite; D-Bus") == ["Python", "PySide6", "SQLite", "D-Bus"]
    assert split_tags("2,418 tests; GTK4,") == ["2,418 tests", "GTK4"]


def test_uses_xwayland_only_on_wayland_with_a_display():
    env = {"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0"}
    choose_platform(env)
    assert env["QT_QPA_PLATFORM"] == "xcb;wayland"
    for env in ({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}, {"XDG_SESSION_TYPE": "wayland"},
                {"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0", "QT_QPA_PLATFORM": "wayland"}):
        before = dict(env)
        choose_platform(env)
        assert env == before
