"""The window, driven the way a person uses it. Dialogs are answered by the test."""
import time

import pytest

QtCore = pytest.importorskip("PyQt5.QtCore")
from PyQt5.QtCore import QPoint, Qt  # noqa: E402
from PyQt5.QtGui import QImage  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QScrollArea  # noqa: F401  # noqa: E402

from pagesmith.__main__ import choose_platform, match_desktop_scale  # noqa: E402
from pagesmith.model import split_tags  # noqa: E402
from window import app, click_project, press, reveal, ui, wheel  # noqa: E402, F401

@pytest.mark.parametrize("name", ["category", "kind", "symbol", "platform"])
@pytest.mark.parametrize("focused", [True, False])
def test_the_mouse_wheel_scrolls_the_page_not_the_dropdown(ui, name, focused):
    if name == "platform":
        press(ui, "Add link")
        combo = ui.links.cellWidget(0, 0)
    else:
        combo = getattr(ui, name)
    combo.setCurrentIndex(0)
    bar = reveal(ui, combo)
    if focused:
        combo.setFocus()
    before = bar.value()
    wheel(combo, -1)
    assert combo.currentIndex() == 0
    assert bar.value() > before or before == bar.maximum()


def test_fill_in_save_and_publish(ui, world):
    ui.tagline.setText("A new tagline")
    ui.kind.setCurrentText("Media")
    press(ui, "Save")
    assert ui.summary.text() and ui.message.text() == "Update Tool"
    press(ui, "Publish")
    assert not ui.store.pending() and not ui.warnings and "Published" in ui.banner.text()


def test_leaving_a_project_with_edits_asks(ui):
    ui.tagline.setText("Changed")
    ui.answer = False
    click_project(ui, "other")
    assert ui.current == "tool" and ui.tagline.text() == "Changed"
    assert [i.data(Qt.UserRole) for i in ui.list.selectedItems()] == ["tool"]
    ui.answer = True
    click_project(ui, "other")
    assert ui.current == "other"


def test_closing_with_edits_asks(ui):
    ui.tagline.setText("Changed")
    ui.answer = False
    assert not ui.close() and ui.isVisible()
    ui.answer = True
    assert ui.close()


def test_removing_another_project_never_throws_away_your_edits(ui):
    ui.tagline.setText("Not saved yet")
    next(i for i in ui.items() if i.data(Qt.UserRole) == "other").setCheckState(Qt.Checked)
    press(ui, "Remove")
    assert ui.current == "tool" and ui.tagline.text() == "Not saved yet"
    assert "Save first" in ui.warnings[-1] and len(ui.store.projects()) == 2
    press(ui, "Save")
    next(i for i in ui.items() if i.data(Qt.UserRole) == "other").setCheckState(Qt.Checked)
    press(ui, "Remove")
    assert ui.current == "tool" and [p["repo"] for p in ui.store.projects()] == ["tool"]


def test_remove_the_link_you_are_in(ui):
    for url in ("https://a.example/1", "https://a.example/2", "https://a.example/3", "https://a.example/4"):
        press(ui, "Add link")
        ui.links.cellWidget(ui.links.rowCount() - 1, 1).setText(url)
    # the dropdown goes last: after closing it, offscreen Qt loses the next simulated click
    for column, row, left in ((1, 1, ["1", "3", "4"]), (2, 2, ["1", "3"]), (0, 0, ["3"])):
        widget = ui.links.cellWidget(row, column)
        reveal(ui, widget)
        spot = QPoint(47, widget.height() // 2) if column == 2 else widget.rect().center()  # 2: on the tick box
        QTest.mouseClick(widget, Qt.LeftButton, pos=spot)
        if column == 0:
            widget.hidePopup()
        press(ui, "Remove link")
        assert [d["url"][-1] for d in ui.form()["downloads"]] == left


def test_pictures(ui, tmp_path, monkeypatch):
    for name in ("one.png", "two.png"):
        image = QImage(20, 10, QImage.Format_RGB32)
        image.fill(Qt.red)
        image.save(str(tmp_path / name))
    (tmp_path / "bad.png").write_text("no")
    chosen = [str(tmp_path / n) for n in ("one.png", "two.png", "bad.png")]
    monkeypatch.setattr(ui, "choose_files", lambda title, many: chosen if many else chosen[:1])
    press(ui, "Add screenshots")
    assert "bad.png" in ui.warnings[-1] and ui.shot_paths[-2:] == [".github/app/one.png", ".github/app/two.png"]
    ui.shots.setCurrentRow(len(ui.shot_paths) - 1)
    press(ui, "Move left")
    assert ui.shot_paths[-2:] == [".github/app/two.png", ".github/app/one.png"]
    ui.shots.clearSelection()
    ui.shots.item(len(ui.shot_paths) - 1).setSelected(True)
    press(ui, "Remove selected")
    assert ".github/app/one.png" not in ui.shot_paths
    press(ui, "Choose icon")
    press(ui, "Save")
    assert ".github/app/two.png" in ui.store.project("tool")["screenshots"]


def test_search_and_select_all(ui):
    ui.filter.setText("oth")
    ui.select_all.click()
    assert ui.checked() == ["other"] and "1 selected" in ui.select_all.text()


def test_categories_and_types(ui, monkeypatch):
    ui.tabs.setCurrentIndex(1)
    names = iter(["Games", "Puzzle", "Logic", "Fun"])
    monkeypatch.setattr(ui, "ask_text", lambda label, value="": next(names))
    ui.guard(ui.add_category)
    ui.cat_list.setCurrentRow(ui.cat_list.count() - 1)
    ui.guard(ui.add_type)
    ui.type_list.setCurrentRow(0)
    ui.guard(ui.rename_type)
    ui.guard(ui.rename_category)
    assert ui.store.categories()[-1] == {"name": "Fun", "types": ["Logic"]}
    ui.cat_list.setCurrentRow(ui.cat_list.count() - 1)
    ui.type_list.setCurrentRow(0)
    ui.guard(ui.delete_type)
    ui.guard(ui.delete_category)
    assert [c["name"] for c in ui.store.categories()] == ["Apps"] and not ui.warnings


def test_sync_asks_about_a_missing_repository(ui, world):
    del world[1].repos["other"]
    ui.answer = False
    press(ui, "Sync")
    assert "deleted" in ui.questions[-1] and len(ui.store.projects()) == 2
    ui.answer = True
    press(ui, "Sync")
    assert [p["repo"] for p in ui.store.projects()] == ["tool"]


def test_slow_work_does_not_freeze_the_window(ui):
    ticks, during = [], []
    timer = QtCore.QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(20)
    # looked at from the window's own thread, halfway through the work
    QtCore.QTimer.singleShot(300, lambda: during.append((len(ticks), ui.centralWidget().isEnabled(), ui.close())))

    def slow():
        time.sleep(0.6)
        return "done"

    assert ui.background(slow) == "done"
    count, enabled, closed = during[0]
    assert count > 5 and not enabled and not closed
    assert ui.centralWidget().isEnabled() and not ui.busy

    def fails():
        raise ValueError("no network")

    with pytest.raises(ValueError, match="no network"):
        ui.background(fails)
    assert ui.centralWidget().isEnabled()


@pytest.mark.parametrize("text, tags", [
    ("Python, PySide6,SQLite; D-Bus", ["Python", "PySide6", "SQLite", "D-Bus"]),
    ("2,418 tests; GTK4,", ["2,418 tests", "GTK4"]),
    ("Python,100 tests", ["Python", "100 tests"]),
])
def test_tags_split_on_commas_and_semicolons(text, tags):
    assert split_tags(text) == tags


def test_uses_xwayland_only_on_wayland_with_a_display():
    env = {"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0"}
    choose_platform(env)
    assert env["QT_QPA_PLATFORM"] == "xcb;wayland"
    for env in ({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}, {"XDG_SESSION_TYPE": "wayland"},
                {"XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0", "QT_QPA_PLATFORM": "wayland"}):
        before = dict(env)
        choose_platform(env)
        assert env == before


def test_matches_the_desktop_scale_through_xwayland():
    def scale(env, dpi="192"):
        match_desktop_scale(env, lambda: f"Xcursor.size:\t48\nXft.dpi:\t{dpi}\n")
        return env.get("QT_SCALE_FACTOR")

    xwayland = {"XDG_SESSION_TYPE": "wayland", "QT_QPA_PLATFORM": "xcb;wayland"}
    assert scale(dict(xwayland)) == "2"
    assert scale(dict(xwayland), "120") == "1.25"
    assert scale(dict(xwayland), "96") is None
    assert scale({"XDG_SESSION_TYPE": "x11"}) == "2"
    assert scale({"XDG_SESSION_TYPE": "wayland"}) is None  # Wayland scales by itself
    assert scale({"QT_QPA_PLATFORM": "wayland"}) is None
    assert scale({**xwayland, "QT_SCALE_FACTOR": "1"}) == "1"


@pytest.mark.parametrize("name", ["shots", "links", "description"])
def test_the_wheel_passes_over_lists_with_nothing_to_scroll(ui, name):
    widget = getattr(ui, name)
    bar = reveal(ui, widget)
    bar.setValue(max(0, bar.value() - 150))
    before = bar.value()
    wheel(widget.viewport())
    assert bar.value() > before
