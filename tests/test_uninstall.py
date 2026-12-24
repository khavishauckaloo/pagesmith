"""Uninstalling and the command line, in a pretend home folder."""
import sys

import pytest

from pagesmith import __main__ as main_module
from pagesmith import cli, uninstall


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(uninstall.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(uninstall, "desktop_dir", lambda: tmp_path / "Desktop")
    monkeypatch.setattr(cli, "CLONE", tmp_path / "pagesmith-site")
    for path in uninstall.installed():
        path.parent.mkdir(parents=True, exist_ok=True)
        if path == uninstall.data_dir():
            path.mkdir()
        else:
            path.write_text("x")
    (tmp_path / "pagesmith-site").mkdir()
    return tmp_path


def run(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["pagesmith", *args])
    main_module.main()


def test_uninstall_keeps_the_website_folder(home, monkeypatch):
    run(monkeypatch, "uninstall", "--yes")
    assert not any(p.exists() for p in uninstall.installed()) and (home / "pagesmith-site").is_dir()


def test_uninstall_asks_first(home, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    run(monkeypatch, "uninstall")
    assert all(p.exists() for p in uninstall.installed())


def test_usage(monkeypatch, capsys):
    run(monkeypatch, "--help")
    assert "Usage" in capsys.readouterr().out
    with pytest.raises(SystemExit) as stop:
        run(monkeypatch, "nonsense")
    assert stop.value.code == 2 and "invalid choice" in capsys.readouterr().err
    with pytest.raises(SystemExit) as stop:
        run(monkeypatch, "--no-color")  # options, but no command
    assert stop.value.code == 2


@pytest.mark.parametrize("answer, expected", [("/home/x/Bureau\n", "/home/x/Bureau"), ("", None), (OSError(), None)])
def test_finding_the_desktop_folder(tmp_path, monkeypatch, answer, expected):
    def run(*a, **k):
        if isinstance(answer, Exception):
            raise answer
        return uninstall.subprocess.CompletedProcess(a, 0, answer, "")

    monkeypatch.setattr(uninstall.subprocess, "run", run)
    monkeypatch.setattr(uninstall.Path, "home", classmethod(lambda cls: tmp_path))
    assert uninstall.desktop_dir() == (uninstall.Path(expected) if expected else tmp_path / "Desktop")


def test_folders_are_removed_with_their_contents(home, monkeypatch):
    folder = uninstall.data_dir()
    (folder / "cache").mkdir(parents=True)
    run(monkeypatch, "uninstall", "--yes")
    assert not folder.exists()
