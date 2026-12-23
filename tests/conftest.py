"""Shared fixtures. Nothing here touches the real home folder, GitHub or the network."""
import json
import os

import pytest

from fakes import SHELL, FakeGitHub, git
from pagesmith.store import Store

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_AUTHOR_NAME", "t"), monkeypatch.setenv("GIT_AUTHOR_EMAIL", "t@t")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "t"), monkeypatch.setenv("GIT_COMMITTER_EMAIL", "t@t")
    seed = tmp_path / "seed"
    (seed / "assets").mkdir(parents=True)
    (seed / "projects").mkdir()
    (seed / "projects.html").write_text(SHELL.format(
        '<div class="filters" id="fcat"></div><p class="fcount"></p>\n<div class="grid" id="grid">\n</div>\n'))
    (seed / "work.html").write_text(SHELL.format("work"))
    (seed / "assets/data.js").write_text('const SITE=[{"t":"About","u":"index.html","g":"Pages","d":"","c":"Pages"}];')
    (seed / "sitemap.xml").write_text("<urlset></urlset>")
    (seed / "catalog.json").write_text(json.dumps({"categories": [{"name": "Apps", "types": ["Media"]}], "projects": []}))
    bare = tmp_path / "remote.git"
    git("init", "-q", "--bare", "-b", "main", str(bare), cwd=tmp_path)
    git("init", "-q", "-b", "main", cwd=seed)
    git("add", "-A", cwd=seed), git("commit", "-qm", "start", cwd=seed)
    git("push", "-q", str(bare), "main", cwd=seed)
    github = FakeGitHub(str(bare))
    github.add_repo("tool", {".github/icon.png": b"icon", ".github/screenshot.png": b"shot",
                             "README.md": b"![s](.github/screenshot.png)"})
    store = Store(tmp_path / "data", tmp_path / "clone", github)
    store.sync()
    return store, github, bare, tmp_path
