"""Smaller promises of the store and the page renderer."""
import json

import pytest

from fakes import remote_file
from pagesmith import model, site
from pagesmith.github import GitHubError
from pagesmith.store import Store


def publish_tool(store):
    store.add("tool")
    store.publish("Add Tool")


@pytest.mark.parametrize("name, platform", [
    ("tool-win.zip", "Windows"), ("tool-win-x64.zip", "Windows"), ("tool.msi", "Windows"),
    ("tool-mac.zip", "macOS"), ("tool-darwin-arm64.tar.gz", "macOS"), ("tool.dmg", "macOS"),
    ("tool.AppImage", "Linux"), ("tool-linux-x86_64.tar.gz", "Linux"),
])
def test_release_files_are_sorted_into_platforms(world, name, platform):
    store, github, *_ = world
    github.assets["tool"] = [{"name": name, "url": "https://x.y/" + name}]
    assert [d["platform"] for d in store.fill_downloads("tool")] == [platform]


def test_saving_without_changes_leaves_nothing_to_publish(world):
    store, *_ = world
    publish_tool(store)
    store.save(store.project("tool"))
    assert not store.pending()


def test_undoing_a_category_leaves_nothing_to_publish(world):
    store, *_ = world
    store.add_category("Games")
    store.delete_category("Games")
    assert not store.pending()


def test_a_project_removed_elsewhere_is_no_longer_reported_missing(world):
    store, github, _, tmp = world
    publish_tool(store)
    other = Store(tmp / "data2", tmp / "clone2", github)
    other.sync()
    del github.repos["tool"]
    assert "tool" in store.sync()["missing"]
    other.sync()
    other.remove(["tool"])
    other.publish("Remove Tool")
    assert store.sync()["missing"] == {}


def test_failed_push_changes_nothing_and_can_be_retried(world):
    store, _, bare, _ = world
    hook = bare / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    store.add("tool")
    with pytest.raises(RuntimeError, match="not updated"):
        store.publish("Add Tool")
    assert store.pending() and store.git("status", "--porcelain") == ""
    hook.unlink()
    store.sync()
    store.publish("Add Tool")
    assert "tool" in remote_file(bare, "catalog.json")


def test_hand_edits_in_the_clone_are_kept_on_a_branch(world):
    store, *_ = world
    (store.clone / "work.html").write_text("edited by hand")
    assert "pagesmith-backup-" in store.sync()["message"]
    assert (store.clone / "work.html").read_text() != "edited by hand"


def test_damaged_state_and_catalog_are_explained(world, tmp_path):
    store, *_ = world
    (store.clone / "catalog.json").write_text("{")
    with pytest.raises(ValueError, match="cannot be read"):
        store.projects()
    (tmp_path / "data/state.json").write_text("{")
    with pytest.raises(ValueError, match="damaged"):
        Store(tmp_path / "data", tmp_path / "clone")


def test_preview_uses_new_pictures_and_leaves_the_clone_alone(world):
    store, *_ = world
    store.add("tool")
    store.save(store.project("tool"), {".github/app/new.png": b"n"})
    data = store.project("tool")
    data["screenshots"] = [".github/app/new.png"]
    store.save(data)
    page = store.preview("tool").read_text()
    assert "file://" in page and not (store.clone / "projects/tool.html").exists()


def test_renderer_refuses_another_folder(tmp_path):
    with pytest.raises(ValueError, match="not the website"):
        site.Renderer(tmp_path, {"categories": [], "projects": []})


def test_a_project_removed_elsewhere_does_not_come_back_on_its_own(world):
    store, github, bare, tmp = world
    publish_tool(store)
    other = Store(tmp / "data2", tmp / "clone2", github)
    other.sync()
    mine = store.project("tool")
    mine["tagline"] = "Mine"
    store.save(mine)
    other.remove(["tool"])
    other.publish("Remove Tool")
    with pytest.raises(ValueError, match="Sync first"):
        store.publish("x")
    conflict = store.sync()["conflicts"][0]
    store.resolve(conflict, keep_mine=False)
    assert store.projects() == [] and not store.pending()


# ---------- the page renderer ----------
def test_website_without_a_catalog(tmp_path):
    with pytest.raises(ValueError, match="no catalog.json"):
        site.load_catalog(tmp_path)


@pytest.mark.parametrize("page, word", [("nothing", "filters"), ('<div class="filters" id="fcat"></div><p class="fcount">', "grid")])
def test_a_changed_projects_page_is_reported(world, page, word):
    store, *_ = world
    (store.clone / "projects.html").write_text(page)
    with pytest.raises(ValueError, match=word):
        site.Renderer(store.clone, store.catalog()).projects_page()


def test_note_under_the_download_button(world):
    store, *_ = world
    store.add("tool")
    data = store.project("tool")
    data.update(install_notes="Source **only** for now.", downloads=[])
    store.save(data)
    page = store.preview("tool").read_text()
    assert "Source <strong>only</strong> for now." in page and "dldrop" not in page


# ---------- the store ----------
def test_things_that_are_not_there(world):
    store, github, *_ = world
    with pytest.raises(ValueError, match="not on the website"):
        store.project("nope")
    with pytest.raises(RuntimeError, match="not on GitHub"):
        store.picture("tool", ".github/app/nope.png")
    with pytest.raises(ValueError, match="nothing to publish"):
        store.publish("x")
    github.add_repo("plain")
    with pytest.raises(ValueError, match="no .github/screenshot.png"):
        store.move_old_screenshot("plain")


def test_a_store_without_a_website_suggests_no_message(tmp_path):
    assert Store(tmp_path / "data", tmp_path / "clone").suggested_message() == ""


def test_pictures_are_downloaded_once(world):
    store, github, *_ = world
    first = store.picture("tool", ".github/icon.png")
    github.repos["tool"]["files"][".github/icon.png"] = b"newer"
    assert store.picture("tool", ".github/icon.png") == first and first.read_bytes() == b"icon"


def test_new_pictures_get_free_names(world):
    store, *_ = world
    taken = [".github/app/my-shot.png", ".github/app/my-shot-2.png"]
    assert store.shot_name("/x/My Shot!.jpg", taken) == ".github/app/my-shot-3.png"
    assert store.shot_name("/x/___.jpg", []) == ".github/app/screenshot.png"


def test_saving_pictures(world):
    store, *_ = world
    publish_tool(store)
    data = store.project("tool")
    with pytest.raises(ValueError, match="inside .github"):
        store.save(data, {"main.py": b"x"})
    store.save(data, deletes=["main.py", ".github/icon.png"])
    store.save(data, deletes=[".github/icon.png"])  # listed once however often it is removed
    assert store.state["changes"]["tool"]["deletes"] == [".github/icon.png"]
    store.save(data, {".github/icon.png": b"again"})  # chosen again, so no longer to be deleted
    assert store.state["changes"]["tool"]["deletes"] == []


def test_adding_twice_or_someone_elses(world):
    store, github, *_ = world
    store.add("tool")
    with pytest.raises(ValueError, match="already on the website"):
        store.add("TOOL")
    github.add_repo("borrowed", owner={"login": "someone"})
    with pytest.raises(ValueError, match="your own"):
        store.add("borrowed")
    github.add_repo("list", {model.STORE: b"[1]"})
    with pytest.raises(ValueError, match="must hold an object"):
        store.add("list")


def test_adding_back_a_removed_project(world):
    store, *_ = world
    publish_tool(store)
    store.remove(["tool"])
    store.remove(["tool"])
    assert store.state["removed"] == ["tool"]
    store.add("tool")
    assert store.state["removed"] == [] and [p["repo"] for p in store.projects()] == ["tool"]


def test_repository_without_pictures_or_categories(world):
    store, github, *_ = world
    github.add_repo("bare", description=None, language=None)
    store.add("bare")
    data = store.project("bare")
    assert (data["icon"], data["screenshots"], data["tags"], data["tagline"]) == ("", [], [], "")


def test_categories_named_by_a_repository(world):
    store, github, *_ = world
    github.add_repo("new", {model.STORE: json.dumps({"category": "Games", "type": "Puzzle"}).encode()})
    github.add_repo("same", {model.STORE: json.dumps({"category": "apps", "type": "media"}).encode()})
    github.add_repo("untyped", {model.STORE: json.dumps({"category": ""}).encode()})
    store.add("new")
    store.add("same")
    store.add("untyped")
    assert store.categories()[-1] == {"name": "Games", "types": ["Puzzle"]}
    assert (store.project("same")["category"], store.project("same")["type"]) == ("Apps", "Media")
    assert store.project("untyped")["category"] == ""


def test_moving_a_screenshot_without_overwriting_or_a_readme(world):
    store, github, *_ = world
    github.add_repo("two", {".github/screenshot.png": b"new", ".github/app/screenshot.png": b"another"})
    store.add("two")
    store.move_old_screenshot("two")
    files = github.repos["two"]["files"]
    assert files[".github/app/screenshot-2.png"] == b"new" and files[".github/app/screenshot.png"] == b"another"
    assert "README.md" not in files


def test_release_without_installers(world):
    store, github, *_ = world
    github.assets["tool"] = [{"name": "notes.txt", "url": "https://x.y/notes.txt"}]
    with pytest.raises(ValueError, match="none that look like"):
        store.fill_downloads("tool")


@pytest.mark.parametrize("name, word", [(" ", "1 to 40"), ("x" * 41, "1 to 40"), ("Pages", "already used")])
def test_bad_category_names(world, name, word):
    with pytest.raises(ValueError, match=word):
        world[0].add_category(name)


def test_things_that_cannot_be_done_with_categories(world):
    store, *_ = world
    for action in (lambda: store.add_type("Nope", "x"), lambda: store.rename_type("Apps", "Nope", "x"),
                   lambda: store.delete_type("Apps", "Nope")):
        with pytest.raises(ValueError, match="Choose a"):
            action()
    with pytest.raises(ValueError, match="at least one"):
        store.delete_category("Apps")


def test_a_folder_that_is_not_the_website_is_not_touched(world, tmp_path):
    github = world[1]
    folder = tmp_path / "mine"
    folder.mkdir()
    (folder / "keep.txt").write_text("keep")
    with pytest.raises(RuntimeError, match="not a clone"):
        Store(tmp_path / "data3", folder, github).pull()
    assert (folder / "keep.txt").read_text() == "keep"


def test_commits_github_does_not_have_are_kept(world):
    store, *_ = world
    (store.clone / "extra.txt").write_text("x")
    store.git("add", "-A")
    store.git("commit", "-m", "only here")
    assert "Older commits" in store.pull()
    assert "only here" in store.git("log", "--all", "--format=%s")


def other_computer(world):
    store, github, _, tmp = world
    other = Store(tmp / "data2", tmp / "clone2", github)
    other.sync()
    return other


@pytest.mark.parametrize("keep_mine, left", [(True, ["Apps", "Mine"]), (False, ["Apps", "Theirs"])])
def test_categories_changed_in_two_places(world, keep_mine, left):
    store = world[0]
    other = other_computer(world)
    store.add_category("Mine")
    other.add_category("Theirs")
    other.publish("theirs")
    with pytest.raises(ValueError, match="categories changed"):
        store.check_publish() or store.pull() or store.check_site_unchanged()
    conflict = store.sync()["conflicts"][0]
    assert conflict["kind"] == "categories"
    store.resolve(conflict, keep_mine)
    assert [c["name"] for c in store.categories()] == left


def test_categories_already_made_elsewhere_need_no_publish(world):
    store = world[0]
    other = other_computer(world)
    store.add_category("Same")
    other.add_category("Same")
    other.publish("same")
    assert store.sync()["conflicts"] == [] and not store.pending()


def test_sync_takes_new_details_and_reports_problems(world):
    store, github, *_ = world
    publish_tool(store)
    stored = json.loads(github.repos["tool"]["files"][model.STORE])
    github.repos["tool"]["files"][model.STORE] = json.dumps(dict(stored, tagline="From the repo")).encode()
    assert "New details" in store.sync()["message"] and store.project("tool")["tagline"] == "From the repo"
    github.repos["tool"]["info"]["private"] = True
    assert "private" in store.sync()["missing"]["tool"]
    github.repos["tool"]["info"]["private"] = False
    github.repos["tool"]["files"][model.STORE] = b"{oops"
    result = store.sync()
    assert result["missing"] == {} and "not valid JSON" in result["errors"][0]


def test_sync_with_no_screenshots_anywhere(world):
    store, github, *_ = world
    github.add_repo("plain")
    store.add("plain")
    store.publish("Add plain")
    assert store.sync()["message"] == "Synced with GitHub." and not store.pending()


def test_taking_their_version_when_it_matches_the_website(world):
    store, github, *_ = world
    publish_tool(store)
    mine = dict(store.project("tool"), tagline="Mine")
    store.save(mine)
    live = store.remote()["projects"][0]
    store.resolve({"kind": "project", "slug": "tool", "sha": "s", "theirs": dict(live)}, keep_mine=False)
    assert not store.pending()


def test_publish_checks_every_project(world):
    store, *_ = world
    store.add("tool")
    store.state["changes"]["tool"]["data"]["tagline"] = ""
    with pytest.raises(ValueError, match="tool: A title and a tagline"):
        store.publish("x")


def test_an_unexpected_failure_leaves_the_website_as_it_was(world, monkeypatch):
    store, _, bare, _ = world
    store.add("tool")

    def broken(self):
        (self.root / "junk.html").write_text("half done")
        raise KeyError("bug")

    monkeypatch.setattr(site.Renderer, "render", broken)
    with pytest.raises(KeyError):
        store.publish("x")
    assert store.git("status", "--porcelain") == "" and store.pending()


def test_publishing_only_repository_changes(world):
    store, github, bare, _ = world
    publish_tool(store)
    store.save(store.project("tool"), {".github/icon.png": b"new icon"})
    result = store.publish("icon")
    assert "did not need to change" in result["message"] and github.repos["tool"]["files"][".github/icon.png"] == b"new icon"


def test_publish_warns_about_what_it_could_not_do(world, monkeypatch):
    store, github, *_ = world
    github.add_repo("gone")
    publish_tool(store)
    store.add("gone")
    store.publish("Add gone")
    del github.repos["gone"]
    store.sync()
    store.save(dict(store.project("gone"), tagline="Still listed"))
    store.save(store.project("tool"), deletes=[".github/icon.png"])

    def refuse(slug, path, message):
        raise GitHubError("no permission")

    monkeypatch.setattr(github, "delete", refuse)
    warnings = " ".join(store.publish("x")["warnings"])
    assert "gone is missing" in warnings and "Could not delete tool/.github/icon.png: no permission" in warnings


def test_a_link_only_follows_releases_when_asked(world):
    store, *_ = world
    store.add("tool")
    url = "https://github.com/khavishauckaloo/tool/releases/download/v1/tool.deb"
    store.save(dict(store.project("tool"), downloads=[{"platform": "Linux", "url": url, "keep_updated": False}]))
    page = store.preview("tool").read_text()
    assert url in page and "data-keep" not in page


def test_your_unpublished_categories_survive_a_sync(world):
    store = world[0]
    store.add_category("Mine")
    assert store.sync()["conflicts"] == [] and store.categories()[-1]["name"] == "Mine"
