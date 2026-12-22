"""The workflow against a real local git repository and a stand-in for the GitHub API."""
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from pagesmith import model
from pagesmith.github import GitHub, NotFound
from pagesmith.store import Store

SHELL = ('<html data-root=""><head><title>x</title><meta name="description" content=""><link rel="canonical" href="">'
         '<meta property="og:title" content=""><meta property="og:description" content=""><meta property="og:url" content="">'
         '</head><body><a href="index.html">h</a><a href="projects.html">p</a><main id="main">{}</main>'
         '<div class="filters scope" id="fscope"></div><script src="assets/data.js?v=1"></script></body></html>')


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True)


class FakeGitHub(GitHub):
    """Only the network calls are replaced; put() and delete() keep their real rules."""

    def __init__(self, site_url):
        self.site_url = site_url
        self.repos = {}
        self.assets = {}

    def add_repo(self, name, files=None, **info):
        self.repos[name] = {"info": {"name": name, "owner": {"login": model.OWNER}, "description": f"{name} does things.",
                                     "language": "Python", "fork": False, "private": False, **info},
                            "files": dict(files or {})}

    def repo(self, slug):
        if slug not in self.repos:
            raise NotFound("HTTP 404")
        return self.repos[slug]["info"]

    def _sha(self, content):
        return hashlib.sha1(content).hexdigest()

    def sha(self, slug, path):
        found = self.get(slug, path)
        return found[1] if found else None

    def get(self, slug, path):
        content = self.repos.get(slug, {}).get("files", {}).get(path)
        return None if content is None else (content, self._sha(content))

    def files(self, slug, folder):
        return sorted(p for p in self.repos[slug]["files"] if p.startswith(folder + "/"))

    def api(self, path, method="GET", body=None):
        import base64
        parts = path.split("/", 4)
        slug, file = parts[2], parts[4]
        if method == "PUT":
            content = base64.b64decode(body["content"])
            self.repos[slug]["files"][file] = content
            return {"content": {"sha": self._sha(content)}}
        del self.repos[slug]["files"][file]
        return {}

    def release_assets(self, slug):
        return self.assets.get(slug, [])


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


def remote_file(bare, name):
    return subprocess.run(["git", "show", f"main:{name}"], cwd=bare, capture_output=True, text=True, check=True).stdout


def log(bare):
    return subprocess.run(["git", "log", "--format=%s", "main"], cwd=bare, capture_output=True, text=True).stdout.split("\n")[:-1]


def add_and_publish(store):
    store.add("https://github.com/khavishauckaloo/tool")
    return store.publish("Add Tool")


def test_add_publish_writes_only_allowed_files(world):
    store, github, bare, _ = world
    before = set(github.repos["tool"]["files"])
    info = dict(github.repos["tool"]["info"])
    add_and_publish(store)
    assert set(github.repos["tool"]["files"]) - before == {model.STORE}
    assert github.repos["tool"]["info"] == info
    assert log(bare) == ["Add Tool", "start"]
    assert 'data-slug="tool"' in remote_file(bare, "projects.html")
    assert "View on GitHub" in remote_file(bare, "projects/tool.html")
    assert not store.pending()


def test_only_own_public_repos(world):
    store, github, *_ = world
    github.add_repo("forked", fork=True)
    github.add_repo("secret", private=True)
    for link, word in (("https://github.com/someone/thing", "own"), ("forked", "fork"), ("secret", "private"),
                       ("gone", "no repository"), ("https://evil.example/khavishauckaloo/x", "not a GitHub")):
        with pytest.raises(ValueError, match=word):
            store.add(link)
    assert store.projects() == []


def test_screenshots_add_remove_reorder(world):
    store, github, bare, _ = world
    add_and_publish(store)
    data = store.project("tool")
    data["screenshots"] = [".github/app/two.png", ".github/app/one.png"]
    data["icon"] = ""
    store.save(data, {".github/app/one.png": b"1", ".github/app/two.png": b"2"}, [".github/icon.png"])
    store.publish("Screens")
    files = github.repos["tool"]["files"]
    assert files[".github/app/one.png"] == b"1" and ".github/icon.png" not in files
    assert ".github/screenshot.png" in files  # not one of ours to delete
    page = remote_file(bare, "projects/tool.html")
    assert page.index("two.png") < page.index("one.png") and "gbtn next" in page
    assert json.loads(files[model.STORE])["screenshots"] == data["screenshots"]
    data["screenshots"] = [".github/app/one.png"]
    store.save(data, deletes=[".github/app/two.png"])
    store.publish("Remove one")
    assert ".github/app/two.png" not in github.repos["tool"]["files"]
    assert "gbtn" not in remote_file(bare, "projects/tool.html")


def test_downloads(world):
    store, github, bare, _ = world
    add_and_publish(store)
    with pytest.raises(ValueError, match="no files"):
        store.fill_downloads("tool")
    base = "https://github.com/khavishauckaloo/tool/releases/download/v1/"
    github.assets["tool"] = [{"name": n, "url": base + n} for n in ("tool_1.0_all.deb", "tool.exe", "checks.txt")]
    data = store.project("tool")
    data["downloads"] = store.fill_downloads("tool")
    assert [d["platform"] for d in data["downloads"]] == ["Windows", "Linux"]
    store.save(data)
    store.publish("Downloads")
    page = remote_file(bare, "projects/tool.html")
    assert "<b>Windows</b>" in page and "<b>macOS</b>" not in page and 'data-keep="tool_1.0_all.deb"' in page
    data["downloads"] = [{"platform": "Linux", "url": "javascript:alert(1)", "keep_updated": False}]
    with pytest.raises(ValueError, match="https"):
        store.save(data)


def test_text_is_escaped(world):
    store, _, bare, _ = world
    store.add("tool")
    data = store.project("tool")
    data.update(name="<script>x</script>", tagline='"><img src=x>', description="**bold** <b>no</b>")
    store.save(data)
    store.publish("x")
    for name in ("projects.html", "projects/tool.html"):  # data.js is escaped by app.js when shown
        text = remote_file(bare, name)
        assert "<script>x" not in text and "<img src=x>" not in text
    assert "<strong>bold</strong> &lt;b&gt;" in remote_file(bare, "projects/tool.html")


def test_categories_and_types(world):
    store, github, bare, _ = world
    add_and_publish(store)
    store.add_category("Games")
    store.add_type("Games", "Puzzle")
    with pytest.raises(ValueError, match="already exists"):
        store.add_category("games")
    data = store.project("tool")
    data.update(category="Games", type="Puzzle")
    store.save(data)
    with pytest.raises(ValueError, match="Move these"):
        store.delete_category("Games")
    with pytest.raises(ValueError, match="Move these"):
        store.delete_type("Games", "Puzzle")
    store.rename_type("Games", "Puzzle", "Logic")
    store.rename_category("Games", "Fun")
    store.publish("Fun")
    stored = json.loads(github.repos["tool"]["files"][model.STORE])
    assert (stored["category"], stored["type"]) == ("Fun", "Logic")
    page = remote_file(bare, "projects.html")
    assert 'data-cat="Fun"' in page and 'data-for="Fun"' in page and 'data-type="Logic"' in page
    assert 'data-c="Fun"' in remote_file(bare, "work.html")
    store.delete_category("Apps")
    store.publish("Drop Apps")
    assert [c["name"] for c in json.loads(remote_file(bare, "catalog.json"))["categories"]] == ["Fun"]


def test_remove_leaves_repository_alone(world):
    store, github, bare, _ = world
    add_and_publish(store)
    files = dict(github.repos["tool"]["files"])
    store.remove(["tool"])
    assert store.suggested_message() == "Remove Tool"
    store.publish("Remove Tool")
    assert github.repos["tool"]["files"] == files
    assert "tool" not in remote_file(bare, "projects.html") + remote_file(bare, "sitemap.xml")
    assert subprocess.run(["git", "cat-file", "-e", "main:projects/tool.html"], cwd=bare,
                          capture_output=True).returncode != 0


def test_sync_conflict_and_missing(world):
    store, github, _, _ = world
    add_and_publish(store)
    theirs = json.loads(github.repos["tool"]["files"][model.STORE])
    theirs["tagline"] = "Theirs"
    github.repos["tool"]["files"][model.STORE] = json.dumps(theirs).encode()
    mine = store.project("tool")
    mine["tagline"] = "Mine"
    store.save(mine)
    with pytest.raises(ValueError, match="Sync first"):
        store.publish("x")
    result = store.sync()
    assert [c["slug"] for c in result["conflicts"]] == ["tool"]
    with pytest.raises(ValueError, match="choose which"):
        store.publish("x")
    store.resolve(result["conflicts"][0], keep_mine=False)
    assert store.project("tool")["tagline"] == "Theirs"
    store.publish("take theirs")
    assert store.sync()["conflicts"] == []
    del github.repos["tool"]
    result = store.sync()
    assert "deleted" in result["missing"]["tool"] and store.project("tool")  # never removed on its own


def test_change_made_on_another_computer_is_not_overwritten(world):
    store, github, bare, tmp = world
    add_and_publish(store)
    other = Store(tmp / "data2", tmp / "clone2", github)
    other.sync()
    mine = store.project("tool")
    mine["tagline"] = "Mine"
    store.save(mine)
    other.add_category("Elsewhere")
    other.publish("elsewhere")
    store.publish("mine")
    catalog = json.loads(remote_file(bare, "catalog.json"))
    assert catalog["projects"][0]["tagline"] == "Mine"
    assert "Elsewhere" in [c["name"] for c in catalog["categories"]]
    assert log(bare) == ["mine", "elsewhere", "Add Tool", "start"]


def test_move_old_screenshot(world):
    store, github, _, _ = world
    add_and_publish(store)
    store.move_old_screenshot("tool")
    files = github.repos["tool"]["files"]
    assert files[".github/app/screenshot.png"] == b"shot" and ".github/screenshot.png" not in files
    assert files["README.md"] == b"![s](.github/app/screenshot.png)"
    assert store.project("tool")["screenshots"] == [".github/app/screenshot.png"]


def test_state_survives_restart_and_bad_input(world):
    store, github, _, tmp = world
    store.add("tool")
    again = Store(tmp / "data", tmp / "clone", github)
    assert again.project("tool")["name"] == "Tool"
    with pytest.raises(ValueError, match="commit message"):
        again.publish("  ")
    github.add_repo("broken", {model.STORE: b"{oops"})
    with pytest.raises(ValueError, match="not valid JSON"):
        again.add("broken")


def test_old_store_format():
    data = model.normalize({"screenshot": ".github/screenshot.png", "downloads": True, "topics": ["a"]},
                           model.new_project("x"))
    assert data["screenshots"] == [".github/screenshot.png"] and data["downloads"] == [] and "topics" not in data
    assert model.normalize({"icon": "https://evil/x.png", "screenshots": ["../x"]}, model.new_project("x"))["screenshots"] == []


def test_pagesmith_refuses_other_files():
    for path in ("main.py", ".github/workflows/x.yml", "../README.md"):
        with pytest.raises(RuntimeError):
            GitHub().put("tool", path, b"x", "m")
        with pytest.raises(RuntimeError):
            GitHub().delete("tool", path, "m")


def test_sync_finds_screenshots_pushed_by_hand(world):
    store, github, *_ = world
    github.add_repo("plain")
    store.add("plain")
    store.publish("Add plain")
    github.repos["plain"]["files"][".github/app/hand.png"] = b"h"
    assert "New details" in store.sync()["message"]
    assert store.project("plain")["screenshots"] == [".github/app/hand.png"]
