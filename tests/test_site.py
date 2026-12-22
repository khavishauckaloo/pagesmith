import json
import subprocess

import pytest

from pagesmith.site import Project, Site


@pytest.fixture
def web(tmp_path):
    files = {
        "projects.html": '<div id="grid"></div>',
        "work.html": '<html data-root=""><head><title>W</title><meta name="description" content=""><link rel="canonical" href="x">'
                     '<link href="assets/style.css?v=1"></head><body><main>w</main><script src="assets/data.js?v=1"></script></body></html>',
        "assets/data.js": 'const SITE=[];',
        "sitemap.xml": "<urlset></urlset>",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text)
    return Site(tmp_path)


def test_create_edit_delete(web):
    web.save(Project("demo", "Demo <1>", "A tool", "First **bold**\n\nSecond", "Python, Qt"))
    loaded = web.load("demo")
    assert (loaded.name, loaded.chips, loaded.description) == ("Demo <1>", "Python, Qt", "First **bold**\n\nSecond")
    page = web.page("demo").read_text()
    assert "../assets/style.css" in page and "Demo &lt;1&gt;" in page
    loaded.tagline = "Better"
    web.save(loaded)
    assert web.slugs() == ["demo"] and web.load("demo").tagline == "Better"
    web.delete("demo")
    assert web.slugs() == [] and not web.page("demo").exists() and "demo" not in web.read("sitemap.xml")


def test_rejects_paths(web):
    with pytest.raises(ValueError):
        web.page("../index")


def test_upload_replaces_existing_image(monkeypatch):
    from pagesmith import site
    calls = []

    def fake(args, cwd=None, check=True, stdin=None):
        calls.append((args, stdin))
        return '{"sha": "abc"}'

    monkeypatch.setattr(site, "run", fake)
    site.upload_image("demo", "icon", b"png")
    body = json.loads(calls[-1][1])
    assert body["sha"] == "abc" and calls[-1][0][-3].endswith("demo/contents/.github/icon.png")


def test_publish_keeps_one_commit(web, tmp_path_factory):
    remote = tmp_path_factory.mktemp("remote")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "t"], ["config", "user.email", "t@example.com"],
                 ["add", "-A"], ["commit", "-qm", "site"], ["remote", "add", "origin", str(remote)], ["push", "-qu", "origin", "main"]):
        web.git(*args)
    web.save(Project("demo", "Demo", "A tool"))
    web.publish("Update projects")
    assert web.git("rev-list", "--count", "origin/main").strip() == "1"
    assert not web.dirty() and not web.unpushed()
    assert web.sync() == "Up to date with GitHub."
