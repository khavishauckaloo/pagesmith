"""The command line, run against the same stand-in GitHub as everything else."""
import io
import re
import sys

import pytest

from fakes import remote_file
from pagesmith import cli, model, site
from pagesmith.github import GitHubError
from pagesmith.lock import InUse, lock
from pagesmith.store import Store


@pytest.fixture
def cmd(world, monkeypatch, capsys):
    """cmd("list") runs one command and returns (exit status, what it printed). cmd.answers holds typed replies."""
    store, github, bare, tmp = world
    github.add_repo("other")
    monkeypatch.setattr(cli, "Store", lambda data, clone: Store(data, clone, github))
    monkeypatch.setattr(cli, "data_dir", lambda: tmp / "data")
    monkeypatch.setattr(cli, "CLONE", tmp / "clone")

    def run(*argv):
        monkeypatch.setattr(sys, "stdin", io.StringIO(run.answers))
        code = cli.run(list(argv))
        return code, capsys.readouterr().out

    run.answers = ""
    run.world = world
    run.store = lambda: Store(tmp / "data", tmp / "clone", github)
    return run


@pytest.fixture
def two(cmd):
    """Two published projects."""
    cmd("add", "tool")
    cmd("add", "other")
    assert cmd("publish", "-m", "Add both")[0] == 0
    return cmd


def picture(folder, name):
    from PyQt5.QtGui import QColor, QImage

    image = QImage(16, 9, QImage.Format_RGB32)
    image.fill(QColor("red"))
    assert image.save(str(folder / name))
    return str(folder / name)


def test_help_and_version(cmd):
    for word in ("help", "-h", "--help"):
        assert "Usage" in cmd(word)[1]
    assert re.match(r"pagesmith \d+\.\d+", cmd("--version")[1])
    assert cmd("--no-color")[0] == 2  # options but no command


def test_every_button_in_the_window_has_a_command():
    """Add a button to the window and this fails until the command line can do it too."""
    buttons = {"Sync": "sync", "Uninstall": "uninstall", "Preview": "preview", "Publish": "publish",
               "Add project": "add", "Remove": "remove", "Move old screenshots": "move-screenshots",
               "Choose icon": "icon set", "Remove icon": "icon remove", "Add screenshots": "shots add",
               "Remove selected": "shots remove", "Move left": "shots move", "Move right": "shots move",
               "Add link": "links add", "Remove link": "links remove", "Fill from latest release": "links fill",
               "Save": "edit"}
    source = (cli.Path(cli.__file__).with_name("ui.py")).read_text()
    assert set(re.findall(r'self\.button\(\w+, "([^"]+)"', source)) == set(buttons)
    for command in [*buttons.values(), "category add", "category rename", "category delete",
                    "type add", "type rename", "type delete"]:
        with pytest.raises(SystemExit) as stop:
            cli.parser().parse_args([*command.split(), "--help"])
        assert stop.value.code == 0, command


def test_the_website_has_to_be_loaded_first(cmd, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "CLONE", tmp_path / "fresh")
    code, out = cmd("list")
    assert code == 1 and "Run: pagesmith sync" in out
    code, out = cmd("sync")
    assert code == 0 and "Website is up to date" in out and (tmp_path / "fresh/catalog.json").is_file()


def test_add_list_show_status_publish(cmd):
    assert "no projects yet" in cmd("list")[1]
    assert "Nothing. The website matches" in cmd("status")[1]
    code, out = cmd("add", "tool")
    assert code == 0 and "✔ Found khavishauckaloo/tool" in out and "pagesmith publish" in out
    assert "unpublished" in cmd("list")[1] and "Add Tool" in cmd("status")[1]
    assert "No project matches" in cmd("list", "zzz")[1]
    code, out = cmd("show", "TOOL")
    assert code == 0 and "1. .github/screenshot.png" in out and "none" in out
    code, out = cmd("publish", "-m", "Add Tool")
    assert code == 0 and "✔ Committed and pushed the website" in out
    assert "tool" in remote_file(cmd.world[2], "catalog.json")
    assert "live" in cmd("list", "too")[1] and "Nothing to publish" in cmd("publish")[1]


@pytest.mark.parametrize("answers, args, message", [("Typed by me\n", (), "Typed by me"), ("", ("--yes",), "Add Tool")])
def test_the_commit_message(cmd, answers, args, message):
    cmd("add", "tool")
    cmd.answers = answers
    assert cmd("publish", *args)[0] == 0
    assert cmd.store().git("log", "-1", "--format=%s").strip() == message


def test_enter_takes_the_suggested_message(cmd, monkeypatch):
    cmd("add", "tool")
    typed = io.StringIO("\n")
    typed.isatty = lambda: True
    monkeypatch.setattr(sys, "stdin", typed)
    assert cli.run(["publish"]) == 0
    assert cmd.store().git("log", "-1", "--format=%s").strip() == "Add Tool"


def test_no_message_and_nobody_to_ask(cmd):
    cmd("add", "tool")
    code, out = cmd("publish")
    assert code == 1 and "commit message" in out and cmd.store().pending()


def test_editing_fields(two, tmp_path):
    (tmp_path / "d.txt").write_text("From a file.\n")
    code, out = two("edit", "tool", "--title", "Tool Two", "--tagline", "New", "--tags", "A, B", "--category", "apps",
                    "--type", "media", "--symbol", "lock", "--note", "Soon", "--description-file", str(tmp_path / "d.txt"))
    assert code == 0 and "✔ Saved Tool Two" in out
    p = two.store().project("tool")
    assert (p["name"], p["tags"], p["category"], p["type"], p["symbol"], p["install_notes"], p["description"]) == \
           ("Tool Two", ["A", "B"], "Apps", "Media", "lock", "Soon", "From a file.")
    two.answers = "Typed.\n\nSecond.\n"
    assert two("edit", "Tool Two", "--description", "-")[0] == 0
    assert two.store().project("tool")["description"] == "Typed.\n\nSecond."
    assert two("edit", "tool", "--type", "")[0] == 0 and two.store().project("tool")["type"] == ""


@pytest.mark.parametrize("args, words", [
    (("tool",), "Say what to change"), (("nope", "--title", "x"), "not on the website"),
    (("tool", "--category", "Nope"), "There is no category"), (("tool", "--type", "Nope"), "not a type of Apps"),
    (("tool", "--tagline", " "), "title and a tagline"),
])
def test_edits_that_are_refused(two, args, words):
    code, out = two("edit", *args)
    assert code == 1 and words in out and not two.store().pending()


def test_an_edit_that_changes_nothing(two):
    assert "nothing to publish" in two("edit", "tool", "--title", "Tool")[1]


def test_a_new_category_drops_a_type_it_does_not_have(two):
    two("category", "add", "Games")
    two("edit", "tool", "--type", "Media")
    assert two("edit", "tool", "--category", "Games")[0] == 0
    assert two.store().project("tool")["type"] == ""


def test_add_with_fields(cmd):
    code, out = cmd("add", "tool", "--tagline", "Mine")
    assert code == 0 and "✔ Saved Tool" in out and cmd.store().project("tool")["tagline"] == "Mine"
    code, out = cmd("add", "other", "--type", "Nope")
    assert code == 1 and "other is loaded, but your options were not applied" in out
    assert cmd.store().project("other")


def test_remove(two):
    assert "Name at least one project" in two("remove")[1]
    code, out = two("remove", "tool")
    assert code == 0 and "Nothing removed" in out and len(two.store().projects()) == 2
    two.answers = "y\n"
    assert "✔ Removed tool" in two("remove", "tool", "Tool")[1]
    assert "Remove tool" in two("status")[1]
    assert two("remove", "--all", "--yes")[0] == 0 and two.store().projects() == []


def test_icon(two, tmp_path):
    code, out = two("icon", "set", "other", picture(tmp_path, "i.png"))
    assert code == 0 and "hidden details removed" in out and two.store().project("other")["icon"] == model.ICON_PATH
    assert "1 new picture" in two("status")[1]
    assert two("icon", "remove", "tool")[0] == 0 and "1 to delete" in two("status")[1]
    assert "no icon to remove" in two("icon", "remove", "tool")[1]
    two("edit", "other", "--title", "Other")
    store = two.store()
    store.state["changes"]["other"]["data"]["icon"] = "logo.png"  # not one of ours, so the file stays
    store.save_state()
    assert two("icon", "remove", "other")[0] == 0 and two.store().state["changes"]["other"]["deletes"] == []
    assert two("icon", "set", "tool", str(tmp_path / "missing.png"))[0] == 1


def test_screenshots(two, tmp_path, monkeypatch):
    (tmp_path / "bad.png").write_text("no")
    assert "None yet" in two("shots", "list", "other")[1]
    code, out = two("shots", "add", "other", picture(tmp_path, "a.png"), str(tmp_path / "bad.png"),
                    picture(tmp_path, "b.png"), picture(tmp_path, "a.png"))
    assert code == 1 and "✘ bad.png is not a picture" in out and "✔ a.png → .github/app/a.png" in out
    shots = lambda: [s.rsplit("/", 1)[-1] for s in two.store().project("other")["screenshots"]]
    assert shots() == ["a.png", "b.png", "a-2.png"]
    assert two("shots", "add", "other", str(tmp_path / "bad.png"))[0] == 1 and len(shots()) == 3
    assert "3  .github/app/a-2.png" in two("shots", "list", "other")[1]
    for move, order in ((("b.png", "left"), ["b.png", "a.png", "a-2.png"]), (("1", "right"), ["a.png", "b.png", "a-2.png"]),
                        ((".github/app/a-2.png", "1"), ["a-2.png", "a.png", "b.png"])):
        assert two("shots", "move", "other", *move)[0] == 0 and shots() == order
    for move, words in ((("1", "left"), "cannot move"), (("1", "up"), "left, right"), (("9", "left"), "no screenshot 9")):
        assert words in two("shots", "move", "other", *move)[1]
    assert two("shots", "remove", "other", "a.png", "2", "1")[0] == 0 and shots() == ["b.png"]
    assert two("shots", "remove", "tool", "1")[0] == 0  # the old-style screenshot is not ours to delete
    assert two.store().state["changes"]["tool"]["deletes"] == []

    def offline(slug, folder):
        raise GitHubError("offline")

    monkeypatch.setattr(two.world[1], "files", offline)
    code, out = two("shots", "add", "other", picture(tmp_path, "c.png"))
    assert code == 1 and "✘ Checked the names already used" in out and "✘ offline" in out


def test_links(two):
    assert "None yet" in two("links", "list", "tool")[1]
    assert two("links", "add", "tool", "Linux", "https://x.y/a.deb", "--keep-updated")[0] == 0
    assert two("links", "add", "tool", "windows", "https://x.y/a.exe")[0] == 0
    out = two("links", "list", "tool")[1]
    assert "1. Linux" in out and "keeps updated" in out and "2. Windows" in out
    assert "https://" in two("links", "add", "tool", "macos", "http://x.y")[1]
    assert "no link 3" in two("links", "remove", "tool", "3")[1]
    assert two("links", "remove", "tool", "1", "2")[0] == 0 and two.store().project("tool")["downloads"] == []


def test_changing_a_link(two):
    two("links", "add", "tool", "linux", "https://x.y/a.deb")
    assert two("links", "edit", "tool", "1", "--platform", "macos", "--url", "https://x.y/a.dmg", "--keep-updated")[0] == 0
    link = two.store().project("tool")["downloads"][0]
    assert (link["platform"], link["url"], link["keep_updated"]) == ("macOS", "https://x.y/a.dmg", True)
    assert two("links", "edit", "tool", "1", "--no-keep-updated")[0] == 0
    assert two.store().project("tool")["downloads"][0]["keep_updated"] is False
    assert "Say what to change" in two("links", "edit", "tool", "1")[1]
    assert "no link 2" in two("links", "edit", "tool", "2", "--url", "https://x.y")[1]


def test_uninstall_works_with_damaged_state(cmd, monkeypatch):
    done = []
    monkeypatch.setattr(cli, "uninstall", lambda: done.append(True))
    (cmd.world[3] / "data" / "state.json").write_text("{oops")
    assert cmd("list")[0] == 1 and cmd("uninstall", "--yes")[0] == 0 and done


def test_links_from_the_latest_release(two):
    github = two.world[1]
    assert "no files in a latest release" in two("links", "fill", "tool")[1]
    github.assets["tool"] = [{"name": "tool.deb", "url": "https://x.y/tool.deb"}]
    assert two("links", "fill", "tool")[0] == 0 and two.store().project("tool")["downloads"][0]["url"].endswith("tool.deb")
    two("links", "add", "tool", "windows", "https://x.y/a.exe")
    assert "left as they were" in two("links", "fill", "tool")[1]
    assert two("links", "fill", "tool", "--yes")[0] == 0 and len(two.store().project("tool")["downloads"]) == 1


def test_categories_and_types(two):
    names = lambda: {c["name"]: c["types"] for c in two.store().categories()}
    assert two("category", "add", "Games")[0] == 0 and two("type", "add", "games", "Puzzle")[0] == 0
    assert two("type", "rename", "GAMES", "puzzle", "Logic")[0] == 0 and two("category", "rename", "games", "Fun")[0] == 0
    assert names()["Fun"] == ["Logic"] and "Update categories" in two("status")[1]
    out = two("category", "list")[1]
    assert "Fun" in out and "Logic" in out
    for command in (("type", "delete", "fun", "logic"), ("category", "delete", "fun")):
        assert "Nothing deleted" in two(*command)[1]
        assert two(*command, "--yes")[0] == 0
    assert list(names()) == ["Apps"]
    assert "Move these projects" in two("category", "delete", "Apps", "--yes")[1]
    assert "already exists" in two("category", "add", "apps")[1]
    assert two("category", "delete", "Nope", "--yes")[0] == 1


def test_move_old_screenshots(two, monkeypatch):
    assert "Nothing moved" in two("move-screenshots", "tool")[1]
    code, out = two("move-screenshots", "tool", "other", "--yes")
    assert code == 1 and "✔ Removing" not in out and "✔ Old file removed" in out and "✘ other has no" in out
    assert "Publish now" in out
    code, out = two("move-screenshots", "other", "--yes")
    assert code == 1 and "Publish now" not in out


def test_preview(two, monkeypatch):
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: opened.append(url) or True)
    assert "Opened in your browser" in two("preview", "tool")[1] and opened[0].endswith("projects/tool.html")
    assert "The preview is at" in two("preview", "--no-open")[1] and len(opened) == 1
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: False)
    assert "The preview is at" in two("preview")[1]


def test_publish_reports_each_change_to_a_repository(two, tmp_path, monkeypatch):
    two("shots", "add", "other", picture(tmp_path, "a.png"))
    two("icon", "remove", "tool")
    code, out = two("publish", "-m", "pictures")
    assert code == 0 and "✔ Uploaded other/.github/app/a.png" in out and "✔ Deleted tool/.github/icon.png" in out

    def refuse(slug, path, message):
        raise GitHubError("no permission")

    monkeypatch.setattr(two.world[1], "delete", refuse)
    two("shots", "remove", "other", "a.png")
    code, out = two("publish", "-m", "remove")
    assert code == 1 and "✘ Deleted other/.github/app/a.png" in out and "no permission" in out


def their_version(cmd, tagline):
    files = cmd.world[1].repos["tool"]["files"]
    files[model.STORE] = files[model.STORE].replace(b'"tagline": "tool does things"',
                                                    f'"tagline": "{tagline}"'.encode())


@pytest.mark.parametrize("answers, args, tagline, code", [
    ("m\n", (), "Mine", 0), ("g\n", (), "Theirs", 0), ("l\n", (), "Mine", 1), ("", (), "Mine", 1),
    ("", ("--keep", "mine"), "Mine", 0), ("", ("--keep", "github"), "Theirs", 0),
])
def test_sync_when_both_changed(two, answers, args, tagline, code):
    their_version(two, "Theirs")
    two("edit", "tool", "--tagline", "Mine")
    two.answers = answers
    got, out = two("sync", *args)
    assert got == code and two.store().project("tool")["tagline"] == tagline
    assert ("still to settle" in out) is bool(code)
    assert ("changed both here and on GitHub" in two("status")[1]) is bool(code)


def test_sync_with_missing_and_broken_repositories(two):
    github = two.world[1]
    del github.repos["other"]
    code, out = two("sync")
    assert code == 0 and "✘ Checked other" in out and len(two.store().projects()) == 2
    assert "missing" in two("list")[1] and "deleted or renamed" in two("status")[1]
    github.repos["tool"]["info"]["private"] = True
    assert "private" in two("sync")[1]
    github.repos["tool"]["info"]["private"] = False
    github.repos["tool"]["files"][model.STORE] = b"{oops"
    code, out = two("sync", "--remove-missing")
    assert code == 1 and "Could not check tool" in out and "✔ Removed other" in out
    assert [p["repo"] for p in two.store().projects()] == ["tool"]


def test_uninstall(cmd, monkeypatch):
    done = []
    monkeypatch.setattr(cli, "uninstall", lambda: done.append(True))
    cmd("add", "tool")
    code, out = cmd("uninstall")
    assert code == 0 and "they will be lost" in out and not done
    assert "uninstalled" in cmd("uninstall", "--yes")[1] and done


def test_only_one_pagesmith_changes_things(two, tmp_path):
    held = lock(two.world[3] / "data")  # as the window does
    code, out = two("edit", "tool", "--tagline", "x")
    assert code == 1 and "already running" in out
    assert two("list")[0] == 0  # looking is fine
    held.close()
    assert two("edit", "tool", "--tagline", "x")[0] == 0
    first = lock(tmp_path)
    with pytest.raises(InUse):
        lock(tmp_path)
    first.close()


def test_ctrl_c(two, monkeypatch):
    def stop(*a):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "find", stop)
    code, out = two("show", "tool")
    assert code == 130 and "Stopped." in out


def test_ctrl_c_while_publishing_puts_the_website_copy_back(two, monkeypatch):
    two("edit", "tool", "--tagline", "x")

    def stop(self):
        (self.root / "half.html").write_text("half")
        raise KeyboardInterrupt

    monkeypatch.setattr(site.Renderer, "render", stop)
    assert two("publish", "-m", "x")[0] == 130
    store = two.store()
    assert store.git("status", "--porcelain") == "" and store.pending()


def test_no_color(two, monkeypatch):
    monkeypatch.setenv("PAGESMITH_FORCE_COLOR", "1")
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert "\033[" in two("list")[1]
    assert "\033[" not in two("list", "--no-color")[1] and "\033[" not in two("--no-color", "list")[1]
