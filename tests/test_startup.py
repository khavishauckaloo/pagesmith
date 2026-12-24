"""Starting the app: reading the screen scale, the title bar, and what main() sets up."""
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

QtWidgets = pytest.importorskip("PyQt5.QtWidgets")

from pagesmith import __main__ as main_module  # noqa: E402
from pagesmith import ui  # noqa: E402
from pagesmith.lock import lock  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def fake_x11(monkeypatch, display, text):
    """Stands in for libX11 and records whether the display was closed."""
    closed = []

    class X:
        def __init__(self):
            self.XOpenDisplay = lambda name: display
            self.XResourceManagerString = lambda d: text
            self.XCloseDisplay = lambda d: closed.append(d)

    # plain functions accept the argtypes and restype the code sets on them
    monkeypatch.setattr(main_module.ctypes, "CDLL", lambda name: X())
    return closed


@pytest.mark.parametrize("display, text, expected, closed", [
    (7, b"Xft.dpi:\t192\n", "Xft.dpi:\t192\n", [7]),
    (7, None, "", [7]),
    (None, b"unused", "", []),
])
def test_reading_the_desktop_settings(monkeypatch, display, text, expected, closed):
    seen = fake_x11(monkeypatch, display, text)
    assert main_module.x_resources() == expected and seen == closed


def test_no_x_library(monkeypatch):
    def missing(name):
        raise OSError(name)
    monkeypatch.setattr(main_module.ctypes, "CDLL", missing)
    assert main_module.x_resources() == ""


@pytest.mark.parametrize("found, calls", [("/usr/bin/xprop", 1), (None, 0)])
def test_dark_title_bar(monkeypatch, found, calls):
    ran = []
    monkeypatch.setattr(main_module.shutil, "which", lambda name: found)
    monkeypatch.setattr(main_module.subprocess, "run", lambda args, **k: ran.append(args))

    class Window:
        def winId(self):
            return 42

    main_module.dark_title_bar(Window())
    assert len(ran) == calls
    if ran:
        assert ran[0][:3] == ["xprop", "-id", "42"] and ran[0][-1] == "dark"


class Started:
    """main() with Qt's application and Pagesmith's window replaced, so nothing opens."""

    def __init__(self, monkeypatch, folder, platform, problem=None):
        self.log = log = []

        class App:
            setAttribute = staticmethod(lambda *a: log.append("attribute"))

            def __init__(self, argv):
                pass

            def __getattr__(self, name):
                return lambda *a: log.append(name)

            def platformName(self):
                return platform

            def exec_(self):
                log.append("exec")
                return 0

        class Window:
            def __init__(self):
                if problem:
                    raise problem

            def showMaximized(self):
                log.append("shown")

        monkeypatch.setattr(QtWidgets, "QApplication", App)
        monkeypatch.setattr(QtWidgets.QMessageBox, "critical", lambda parent, title, text: log.append(text))
        monkeypatch.setattr(ui, "MainWindow", Window)
        monkeypatch.setattr(main_module, "choose_platform", lambda env: log.append("platform"))
        monkeypatch.setattr(main_module, "match_desktop_scale", lambda env: log.append("scale"))
        monkeypatch.setattr(main_module, "dark_title_bar", lambda window: log.append("dark"))
        monkeypatch.setattr(main_module, "data_dir", lambda: folder)
        monkeypatch.setattr(sys, "argv", ["pagesmith"])
        with pytest.raises(SystemExit) as stop:
            main_module.main()
        self.code = stop.value.code


@pytest.mark.parametrize("platform, dark", [("xcb", True), ("wayland", False)])
def test_start(monkeypatch, tmp_path, platform, dark):
    started = Started(monkeypatch, tmp_path, platform)
    assert started.code == 0 and started.log[:2] == ["platform", "scale"]  # both before Qt starts
    assert ("dark" in started.log) is dark and started.log[-2:] == ["shown", "exec"]


def test_a_damaged_state_file_is_shown_not_crashed_on(monkeypatch, tmp_path):
    started = Started(monkeypatch, tmp_path, "xcb", ValueError("state is damaged"))
    assert started.code == 1 and "state is damaged" in started.log and "exec" not in started.log


def test_the_window_does_not_open_twice(monkeypatch, tmp_path):
    held = lock(tmp_path)
    started = Started(monkeypatch, tmp_path, "xcb")
    held.close()
    assert started.code == 1 and any("already running" in line for line in started.log) and "exec" not in started.log


def test_run_as_a_module(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["pagesmith", "--help"])
    monkeypatch.delitem(sys.modules, "pagesmith.__main__")
    runpy.run_module("pagesmith", run_name="__main__")
    assert "Usage" in capsys.readouterr().out


def test_the_real_app_opens(tmp_path):
    """Nothing replaced but the home folder: the whole app starts, draws its window and is closed again."""
    site = tmp_path / "pagesmith-site"
    site.mkdir()
    (site / "catalog.json").write_text(json.dumps({"categories": [{"name": "Apps", "types": []}], "projects": []}))
    code = ("from PyQt5.QtCore import QTimer\n"
            "from PyQt5.QtWidgets import QApplication\n"
            "real = QApplication.exec_\n"
            "def run(app):\n"
            "    print([w.windowTitle() for w in app.topLevelWidgets() if w.isVisible()])\n"
            "    QTimer.singleShot(0, app.quit)\n"
            "    return real()\n"
            "QApplication.exec_ = run\n"
            "from pagesmith.__main__ import main\n"
            "main()\n")
    env = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(ROOT), "QT_QPA_PLATFORM": "offscreen"}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0 and "Pagesmith" in out.stdout, out.stderr
