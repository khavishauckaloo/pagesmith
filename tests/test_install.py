"""install.sh, run into a pretend home folder."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a Unix shell")
def test_install_adds_the_command_and_both_launchers(tmp_path):
    home, tools = tmp_path / "home", tmp_path / "tools"
    (home / "Desktop").mkdir(parents=True)
    tools.mkdir()
    for name, body in (("gh", ""), ("git", ""), ("gio", ""), ("xdg-user-dir", f'echo "{home}/Desktop"')):
        (tools / name).write_text(f"#!/bin/sh\n{body}\n")
        (tools / name).chmod(0o755)
    env = {**os.environ, "HOME": str(home), "PATH": f"{tools}:{os.environ['PATH']}"}
    subprocess.run(["sh", str(ROOT / "install.sh")], env=env, check=True, capture_output=True)
    for path in (".local/bin/pagesmith", ".local/share/applications/pagesmith.desktop", "Desktop/pagesmith.desktop",
                 ".local/share/pagesmith/pagesmith/ui.py"):
        assert (home / path).is_file(), path
    out = subprocess.run([str(home / ".local/bin/pagesmith"), "--help"], env=env, capture_output=True, text=True)
    assert out.returncode == 0 and "Usage" in out.stdout
