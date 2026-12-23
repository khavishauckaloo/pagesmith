"""The window's less travelled paths: pop-ups, refusals, and things that go wrong."""
import pytest

QtCore = pytest.importorskip("PyQt5.QtCore")
from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QDesktopServices, QImage  # noqa: E402
from PyQt5.QtWidgets import QFileDialog, QInputDialog, QMessageBox  # noqa: E402

from pagesmith import model, ui as ui_module  # noqa: E402
from pagesmith.store import Store  # noqa: E402
from pagesmith.ui import MainWindow  # noqa: E402
from window import app, click_project, press, ui, wheel  # noqa: E402, F401


def in_the_popup(action):
    """Does something to the next pop-up once it is open."""
    def look():
        box = app.activeModalWidget()
        if box is None:
            QtCore.QTimer.singleShot(20, look)
        else:
            action(box)
    QtCore.QTimer.singleShot(20, look)


def click_button(label):
    return lambda box: next(b for b in box.buttons() if b.text().replace("&", "") == label).click()


def plain_window(world):
    """A window with its real pop-ups."""
    return MainWindow(world[0])


@pytest.mark.parametrize("label, answer", [("Yes", True), ("No", False)])
def test_yes_or_no(world, label, answer):
    window = plain_window(world)
    in_the_popup(click_button(label))
    assert window.ask("Sure?") is answer


@pytest.mark.parametrize("label, answer", [("Keep mine", True), ("Use GitHub's", False), ("Decide later", None)])
def test_which_version(world, label, answer):
    window = plain_window(world)
    in_the_popup(click_button(label))
    assert window.ask_version("Which?") is answer


@pytest.mark.parametrize("typed, accept, answer", [("  Games ", True, "Games"), ("   ", True, None), ("x", False, None)])
def test_typing_a_name(world, typed, accept, answer):
    window = plain_window(world)

    def fill(box):
        box.setTextValue(typed)
        box.accept() if accept else box.reject()

    in_the_popup(fill)
    assert window.ask_text("Name?") == answer


def test_warning(world):
    window, seen = plain_window(world), []
    in_the_popup(lambda box: (seen.append(box.text()), box.accept()))
    window.warn("Careful")
    assert seen == ["Careful"]


def test_choosing_files(world, monkeypatch):
    window = plain_window(world)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: (["a.png", "b.png"], ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: ("c.png", ""))
    assert window.choose_files("t", True) == ["a.png", "b.png"] and window.choose_files("t", False) == ["c.png"]
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: ("", ""))
    assert window.choose_files("t", False) == []


def test_the_first_start_loads_the_website(world, monkeypatch, tmp_path):
    synced = []
    monkeypatch.setattr(MainWindow, "sync", lambda self: synced.append(True) or "")
    window = MainWindow(Store(tmp_path / "new-data", tmp_path / "new-clone", world[1]))
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(400, loop.quit)
    loop.exec_()
    assert synced == [True]
    for action in (window.need_site, window.need_current, window.chosen):
        with pytest.raises(ValueError):
            action()
    window.load_types("")
    assert window.cat_list.count() == 0 and window.kind.count() == 1


# ---------- refusals ----------
@pytest.mark.parametrize("action, button, word", [
    ("remove_icon", None, "no icon"), ("remove_shots", None, "Select the screenshots"),
    ("shift", None, "can move that way"), ("remove_link", None, "Click inside the link"),
])
def test_nothing_chosen(ui, action, button, word):
    if action == "remove_icon":
        ui.guard(ui.remove_icon)
        ui.warnings.clear()
    if action == "remove_link":
        ui.guard(ui.add_link)
        ui.guard(ui.add_link)
        ui.links.setCurrentCell(-1, -1)
        ui.list.setFocus()
    actions = {"remove_icon": ui.remove_icon, "remove_shots": ui.remove_shots,
               "shift": lambda: ui.shift_shot(1), "remove_link": ui.remove_link}
    ui.guard(actions[action])
    assert word in ui.warnings[-1]


def test_removing_the_only_link_needs_no_click(ui):
    ui.guard(ui.add_link)
    ui.links.setCurrentCell(-1, -1)
    ui.list.setFocus()
    ui.guard(ui.remove_link)
    assert ui.links.rowCount() == 0


def test_cancelled_pop_ups_change_nothing(ui, monkeypatch):
    monkeypatch.setattr(ui, "choose_files", lambda title, many: [])
    monkeypatch.setattr(ui, "ask_text", lambda label, value="": None)
    ui.cat_list.setCurrentRow(0)
    ui.type_list.setCurrentRow(0)
    for action, said in ((ui.choose_icon, "No picture"), (ui.add_shots, "No pictures"), (ui.add, "Nothing added"),
                         (ui.add_category, "Nothing added"), (ui.add_type, "Nothing added"),
                         (ui.rename_category, "unchanged"), (ui.rename_type, "unchanged")):
        ui.guard(action)
        assert said in ui.banner.text()
    ui.answer = False
    for action, said in ((ui.remove, "Nothing removed"), (ui.move_screenshots, "Nothing moved"),
                         (ui.delete_category, "Nothing deleted"), (ui.delete_type, "Nothing deleted"),
                         (ui.remove_app, "not uninstalled")):
        ui.guard(action)
        assert said in ui.banner.text()
    assert not ui.store.pending() and not ui.warnings


def test_categories_with_none_selected(ui):
    ui.cat_list.clear()
    ui.show_types()
    assert ui.type_list.count() == 0
    ui.guard(ui.add_type)
    assert "Select a category" in ui.warnings[-1]


# ---------- the form ----------
def test_adding_a_project(ui, world, monkeypatch):
    world[1].add_repo("third")
    ui.filter.setText("zzz")
    monkeypatch.setattr(ui, "ask_text", lambda label, value="": "third")
    press(ui, "Add project")
    assert ui.current == "third" and ui.filter.text() == "" and not ui.warnings


def test_an_unusual_symbol_is_kept(ui):
    ui.show_project(dict(ui.store.project("tool"), symbol="rocket"))
    assert ui.form()["symbol"] == "rocket"


def test_your_commit_message_is_left_alone(ui):
    from PyQt5.QtTest import QTest
    ui.message.clear()
    QTest.keyClicks(ui.message, "My words")
    ui.tagline.setText("Changed")
    press(ui, "Save")
    assert ui.message.text() == "My words"


def test_save_that_changes_nothing_says_so(ui):
    press(ui, "Save")
    assert "nothing to publish" in ui.banner.text()


def test_removing_the_open_project(ui):
    press(ui, "Remove")
    assert ui.current is None and [p["repo"] for p in ui.store.projects()] == ["other"]


def test_picture_that_cannot_be_downloaded_shows_its_name(ui):
    ui.show_project(dict(ui.store.project("tool"), icon=".github/app/gone.png",
                         screenshots=[".github/app/gone.png"]))
    assert ui.icon_view.text() == ".github/app/gone.png" and ui.shots.item(0).icon().isNull()


def test_icon_chosen_removed_and_chosen_again(ui, tmp_path, monkeypatch):
    image = QImage(8, 8, QImage.Format_RGB32)
    image.fill(Qt.blue)
    image.save(str(tmp_path / "i.png"))
    monkeypatch.setattr(ui, "choose_files", lambda title, many: [str(tmp_path / "i.png")])
    press(ui, "Remove icon")
    assert ui.deletes == [model.ICON_PATH] and ui.icon_view.text() == "No icon"
    press(ui, "Choose icon")
    assert ui.deletes == [] and model.ICON_PATH in ui.uploads
    press(ui, "Remove icon")
    ui.show_project(dict(ui.store.project("tool"), icon="logo.png"))
    press(ui, "Remove icon")  # not one of ours, so the file itself stays
    assert ui.deletes == [] and ui.icon_file == ""


def test_adding_screenshots(ui, tmp_path, monkeypatch, world):
    image = QImage(8, 8, QImage.Format_RGB32)
    image.fill(Qt.blue)
    image.save(str(tmp_path / "s.png"))
    monkeypatch.setattr(ui, "choose_files", lambda title, many: [str(tmp_path / "s.png")])
    press(ui, "Add screenshots")
    assert "Added 1 screenshot" in ui.banner.text()
    ui.shots.item(ui.shots.count() - 1).setSelected(True)
    press(ui, "Remove selected")  # never saved, so there is nothing to delete
    assert ui.deletes == []
    ui.shots.clearSelection()
    ui.shots.item(0).setSelected(True)
    press(ui, "Remove selected")  # the old-style screenshot is not ours to delete
    assert ui.deletes == []
    ui.show_project(dict(ui.store.project("tool"), screenshots=[".github/app/mine.png"]))
    ui.shots.item(0).setSelected(True)
    press(ui, "Remove selected")
    assert ui.deletes == [".github/app/mine.png"]

    def offline(slug, folder):
        raise RuntimeError("offline")

    monkeypatch.setattr(world[1], "files", offline)
    press(ui, "Add screenshots")
    assert "Could not look in tool/.github/app: offline" in ui.warnings[-1]


@pytest.mark.parametrize("replace, count", [(True, 1), (False, 1)])
def test_fill_from_latest_release(ui, world, replace, count):
    world[1].assets["tool"] = [{"name": "tool.deb", "url": "https://x.y/tool.deb"}]
    press(ui, "Fill from latest release")
    assert ui.links.rowCount() == 1 and "Added 1 link" in ui.banner.text()
    ui.links.cellWidget(0, 1).setText("https://mine.example/x")
    ui.answer = replace
    press(ui, "Fill from latest release")
    url = ui.form()["downloads"][0]["url"]
    assert ui.links.rowCount() == count and url == ("https://x.y/tool.deb" if replace else "https://mine.example/x")


def test_saved_links_are_shown_again(ui):
    ui.guard(ui.add_link)
    ui.links.cellWidget(0, 1).setText("https://x.y/a.deb")
    press(ui, "Save")
    click_project(ui, "other")
    click_project(ui, "tool")
    assert ui.links.cellWidget(0, 1).text() == "https://x.y/a.deb"


# ---------- screenshots, sync, preview, publish, uninstall ----------
@pytest.mark.parametrize("others_fail", [False, True])
def test_moving_old_screenshots(ui, others_fail):
    ui.select_all.click()
    if not others_fail:
        next(i for i in ui.items() if i.data(Qt.UserRole) == "other").setCheckState(Qt.Unchecked)
    press(ui, "Move old screenshots")
    if others_fail:
        assert "Moved: tool" in ui.warnings[-1] and "other:" in ui.warnings[-1]
    else:
        assert "Moved in tool" in ui.banner.text()


def test_moving_when_every_one_fails(ui):
    click_project(ui, "other")
    press(ui, "Move old screenshots")
    assert ui.warnings[-1].startswith("other:")


@pytest.mark.parametrize("answer, tagline", [(True, "Mine"), (False, "Theirs"), (None, "Mine")])
def test_sync_conflict(ui, world, monkeypatch, answer, tagline):
    files = world[1].repos["tool"]["files"]
    files[model.STORE] = files[model.STORE].replace(b'"tagline": "tool does things"', b'"tagline": "Theirs"')
    ui.tagline.setText("Mine")
    press(ui, "Save")
    monkeypatch.setattr(ui, "ask_version", lambda question: answer)
    press(ui, "Sync")
    assert ui.store.project("tool")["tagline"] == tagline
    assert ("still to settle" in ui.banner.text()) is (answer is None)


def test_sync_reports_what_could_not_be_checked(ui, world):
    world[1].repos["other"]["files"][model.STORE] = b"{oops"
    press(ui, "Sync")
    assert "could not be checked" in ui.warnings[-1] and "other:" in ui.warnings[-1]


def test_sync_removing_the_open_project(ui, world):
    del world[1].repos["tool"]
    press(ui, "Sync")
    assert ui.current is None and "Removed tool" in ui.banner.text()


@pytest.mark.parametrize("opens", [True, False])
def test_preview(ui, monkeypatch, opens):
    seen = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: seen.append(url.toLocalFile()) or opens)
    press(ui, "Preview")
    assert seen[0].endswith("projects/tool.html")
    assert ("Preview opened" in ui.banner.text()) if opens else ("Could not open a browser" in ui.warnings[-1])


def test_publish_warnings_are_shown(ui, monkeypatch):
    monkeypatch.setattr(ui.store, "publish", lambda message: {"message": "Published.", "warnings": ["Could not delete x"]})
    press(ui, "Publish")
    assert "Could not delete x" in ui.warnings[-1]


@pytest.mark.parametrize("pending", [True, False])
def test_uninstall_button(ui, monkeypatch, pending):
    done, told = [], []
    monkeypatch.setattr(ui_module, "uninstall", lambda: done.append("removed"))
    monkeypatch.setattr(QMessageBox, "information", lambda *a: told.append(a[-1]))
    monkeypatch.setattr(ui_module.QApplication, "quit", lambda: done.append("quit"))
    if pending:
        ui.tagline.setText("Changed")
        press(ui, "Save")
    press(ui, "Uninstall")
    assert done == ["removed", "quit"] and told == ["Pagesmith is uninstalled."]
    assert ("they will be lost" in ui.questions[-1]) is pending


def test_clearing_the_selection_keeps_the_form(ui):
    ui.list.setCurrentItem(None)
    assert ui.current == "tool"


def test_choosing_a_category_offers_its_types(ui):
    ui.store.add_category("Games")
    ui.store.add_type("Games", "Puzzle")
    ui.show_project(ui.store.project("tool"))
    ui.category.setCurrentText("Games")
    assert [ui.kind.itemText(i) for i in range(ui.kind.count())] == ["", "Puzzle"]


def test_moving_a_screenshot_right(ui):
    ui.show_project(dict(ui.store.project("tool"), screenshots=[".github/app/a.png", ".github/app/b.png"]))
    ui.shots.setCurrentRow(0)
    press(ui, "Move right")
    assert ui.shot_paths == [".github/app/b.png", ".github/app/a.png"] and ui.shots.currentRow() == 1
