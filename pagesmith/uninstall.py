"""Removes what install.sh added and Pagesmith's own data. The website clone is left alone."""
import shutil
from pathlib import Path


def data_dir() -> Path:
    return Path.home() / ".local/share/pagesmith-data"


def installed() -> list[Path]:
    home = Path.home()
    return [home / ".local/share/pagesmith", data_dir(), home / ".local/bin/pagesmith",
            home / ".local/share/applications/pagesmith.desktop", home / ".config/Pagesmith"]


def uninstall() -> None:
    for path in installed():
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
