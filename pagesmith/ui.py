"""The window: a Projects tab and a Categories & types tab."""
from __future__ import annotations

import re
import threading
from pathlib import Path

from PyQt5.QtCore import QEventLoop, QSize, Qt, QTimer, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QIcon, QPixmap
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
                             QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListView, QListWidget,
                             QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
                             QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import images
from .model import ICON_PATH, OLD_SHOT, PLATFORMS, SHOT_DIR, SYMBOLS, own_image
from .store import Store
from .uninstall import data_dir, uninstall

CLONE = Path.home() / "pagesmith-site"
PICTURES = "Pictures (*.png *.jpg *.jpeg *.webp *.gif)"


def split_tags(text: str) -> list[str]:
    """Tags are separated by semicolons or commas. A comma inside a number, as in 2,418, stays."""
    return [t.strip() for t in re.split(r";|,(?!(?<=\d,)\d{3}\b)", text) if t.strip()]


class Dropdown(QComboBox):
    """A dropdown the mouse wheel cannot change: scrolling over it moves the page instead."""

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)  # the wheel does not give it the keyboard either

    def wheelEvent(self, event) -> None:
        event.ignore()  # passed on to whatever is underneath


class MainWindow(QMainWindow):
    def __init__(self, store: Store | None = None):
        super().__init__()
        self.store = store or Store(data_dir(), CLONE)
        self.setWindowTitle("Pagesmith")
        screen = QApplication.primaryScreen().availableGeometry()  # the size used when not maximised
        self.resize(min(1140, screen.width() - 80), min(760, screen.height() - 140))
        self.current: str | None = None
        self.snapshot: dict | None = None  # the form as last loaded or saved
        self.icon_file = ""
        self.shot_paths: list[str] = []
        self.uploads: dict[str, bytes] = {}  # pictures chosen but not saved yet
        self.deletes: list[str] = []
        self.message_edited = False
        self.busy = False  # GitHub work is running in the background

        base = QWidget(objectName="root")
        outer = QVBoxLayout(base)
        top = QHBoxLayout()
        top.addWidget(QLabel("Pagesmith", objectName="title"))
        self.summary = QLabel("", objectName="muted")
        top.addWidget(self.summary, 1)
        self.button(top, "Sync", self.sync)
        self.button(top, "Uninstall", self.remove_app)
        outer.addLayout(top)
        self.banner = QLabel("", wordWrap=True, textInteractionFlags=Qt.TextSelectableByMouse)
        self.banner.hide()
        outer.addWidget(self.banner)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.build_projects(), "Projects")
        self.tabs.addTab(self.build_categories(), "Categories && types")
        outer.addWidget(self.tabs, 1)

        publish = QHBoxLayout()
        self.message = QLineEdit(placeholderText="Commit message for the website, e.g. Add Tuckbox")
        self.message.textEdited.connect(lambda text: setattr(self, "message_edited", bool(text)))
        publish.addWidget(self.message, 1)
        self.button(publish, "Preview", self.preview)
        self.button(publish, "Publish", self.publish).setObjectName("primary")
        outer.addLayout(publish)
        self.setCentralWidget(base)

        self.refresh()
        if self.store.ready():
            self.say("Press Sync to get the latest from GitHub.")
        else:
            QTimer.singleShot(100, lambda: self.guard(self.sync))

    # ---------- layout ----------
    def button(self, layout, text, slot) -> QPushButton:
        b = QPushButton(text)
        b.clicked.connect(lambda _=False: self.guard(slot))
        layout.addWidget(b)
        return b

    def build_projects(self) -> QWidget:
        tab = QWidget(objectName="root")
        body = QHBoxLayout(tab)
        left = QVBoxLayout()
        self.filter = QLineEdit(placeholderText="Search projects")
        self.filter.textChanged.connect(self.apply_filter)
        self.select_all = QCheckBox("Select all")
        self.select_all.clicked.connect(self.check_all)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self.selected)
        self.list.itemChanged.connect(lambda _: self.count_checked())
        left.addWidget(self.filter)
        left.addWidget(self.select_all)
        left.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.button(row, "Add project", self.add).setObjectName("primary")
        self.button(row, "Remove", self.remove)
        left.addLayout(row)
        self.button(left, "Move old screenshots", self.move_screenshots)
        body.addLayout(left, 1)

        inner = QWidget(objectName="root")
        right = QVBoxLayout(inner)
        self.repo = QLabel("Add a project, or select one on the left.", objectName="muted")
        right.addWidget(self.repo)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.name, self.tagline = QLineEdit(), QLineEdit()
        self.tags = QLineEdit(placeholderText="Python, GTK4, SQLite")
        self.category, self.kind, self.symbol = Dropdown(), Dropdown(), Dropdown()
        self.category.currentTextChanged.connect(lambda _: self.load_types(self.kind.currentText()))
        self.symbol.addItems(SYMBOLS)
        for label, widget in (("Title", self.name), ("Tagline", self.tagline), ("Tags", self.tags),
                              ("Category", self.category), ("Type", self.kind), ("Symbol", self.symbol)):
            form.addRow(label, widget)
        right.addLayout(form)

        right.addWidget(QLabel("Description"))
        self.description = QPlainTextEdit(placeholderText="Leave a blank line between paragraphs. **bold** works.")
        self.description.setMinimumHeight(130)
        right.addWidget(self.description)

        right.addWidget(QLabel("Icon"))
        row = QHBoxLayout()
        self.icon_view = QLabel("No icon", objectName="muted")
        self.icon_view.setMinimumSize(64, 64)
        row.addWidget(self.icon_view)
        self.button(row, "Choose icon", self.choose_icon)
        self.button(row, "Remove icon", self.remove_icon)
        row.addStretch(1)
        right.addLayout(row)

        right.addWidget(QLabel("Screenshots (shown as a slideshow, in this order)"))
        self.shots = QListWidget()
        self.shots.setViewMode(QListView.IconMode)
        self.shots.setFlow(QListView.LeftToRight)
        self.shots.setWrapping(False)
        self.shots.setMovement(QListView.Static)
        self.shots.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.shots.setIconSize(QSize(180, 112))
        self.shots.setFixedHeight(180)
        right.addWidget(self.shots)
        row = QHBoxLayout()
        self.button(row, "Add screenshots", self.add_shots)
        self.button(row, "Remove selected", self.remove_shots)
        self.button(row, "Move left", lambda: self.shift_shot(-1))
        self.button(row, "Move right", lambda: self.shift_shot(1))
        row.addStretch(1)
        right.addLayout(row)

        right.addWidget(QLabel("Download links (only the platforms listed here are offered)"))
        self.links = QTableWidget(0, 3)
        self.links.setHorizontalHeaderLabels(["Platform", "Link (https://…)", "Keep updated"])
        self.links.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.links.verticalHeader().setDefaultSectionSize(44)
        self.links.verticalHeader().hide()
        self.links.setColumnWidth(0, 130)
        self.links.setColumnWidth(2, 120)
        self.links.setMinimumHeight(190)
        right.addWidget(self.links)
        row = QHBoxLayout()
        self.button(row, "Add link", self.add_link)
        self.button(row, "Remove link", self.remove_link)
        self.button(row, "Fill from latest release", self.fill_links)
        row.addStretch(1)
        right.addLayout(row)

        right.addWidget(QLabel("Note under the download button (optional)"))
        self.notes = QLineEdit(placeholderText="No packaged release yet, but the source is on GitHub.")
        right.addWidget(self.notes)
        row = QHBoxLayout()
        row.addStretch(1)
        self.button(row, "Save", self.save).setObjectName("primary")
        right.addLayout(row)

        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(inner)
        self.form_box = inner
        body.addWidget(scroll, 3)
        return tab

    def build_categories(self) -> QWidget:
        tab = QWidget(objectName="root")
        body = QHBoxLayout(tab)
        for title, attr, actions in (
                ("Categories", "cat_list", (("Add", self.add_category), ("Rename", self.rename_category),
                                            ("Delete", self.delete_category))),
                ("Types in the selected category", "type_list", (("Add", self.add_type), ("Rename", self.rename_type),
                                                                 ("Delete", self.delete_type)))):
            column = QVBoxLayout()
            column.addWidget(QLabel(title))
            widget = QListWidget()
            setattr(self, attr, widget)
            column.addWidget(widget, 1)
            row = QHBoxLayout()
            for text, slot in actions:
                self.button(row, text, slot)
            column.addLayout(row)
            body.addLayout(column)
        self.cat_list.currentTextChanged.connect(lambda _: self.show_types())
        return tab

    # ---------- messages ----------
    def say(self, text: str, kind: str = "info") -> None:
        colour = {"ok": "#7ee787", "error": "#ff8a80", "info": "#a0a0a0"}[kind]
        self.banner.setStyleSheet(f"color:{colour}; border:1px solid {colour}; border-radius:8px; padding:8px;")
        self.banner.setText(text)
        self.banner.setVisible(bool(text))

    def guard(self, action) -> None:
        """Runs a button's action and always reports how it went."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.say("Working…")
        QApplication.processEvents()
        try:
            result = action()
            self.say(result or "", "ok")
        except Exception as e:  # show every failure instead of closing
            self.say(str(e), "error")
            self.warn(str(e))
        finally:
            QApplication.restoreOverrideCursor()

    def background(self, call):
        """Runs slow GitHub work away from the window, so the desktop does not think the app has frozen.

        The window keeps redrawing but takes no input until the work is done."""
        result, error = [], []

        def work():
            try:
                result.append(call())
            except BaseException as e:
                error.append(e)

        thread = threading.Thread(target=work)
        loop, timer = QEventLoop(), QTimer()
        timer.timeout.connect(lambda: None if thread.is_alive() else loop.quit())
        self.busy = True
        self.centralWidget().setEnabled(False)
        try:
            thread.start()
            timer.start(30)
            loop.exec_()
            thread.join()
        finally:
            timer.stop()
            self.centralWidget().setEnabled(True)
            self.busy = False
        if error:
            raise error[0]
        return result[0]

    def closeEvent(self, event) -> None:
        if self.busy:  # closing halfway through could leave a publish unfinished
            self.say("Still working with GitHub. Close the window when this has finished.", "info")
            event.ignore()
        elif self.unsaved() and not self.ask("Close without saving your edits?"):
            event.ignore()
        else:
            event.accept()

    def _dialog(self, call):
        QApplication.setOverrideCursor(Qt.ArrowCursor)
        try:
            return call()
        finally:
            QApplication.restoreOverrideCursor()

    def warn(self, text: str) -> None:
        self._dialog(lambda: QMessageBox.warning(self, "Pagesmith", text))

    def ask(self, question: str) -> bool:
        return self._dialog(lambda: QMessageBox.question(
            self, "Pagesmith", question, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)) == QMessageBox.Yes

    def ask_text(self, label: str, value: str = "") -> str | None:
        text, ok = self._dialog(lambda: QInputDialog.getText(self, "Pagesmith", label, QLineEdit.Normal, value))
        return text.strip() if ok and text.strip() else None

    def ask_version(self, question: str) -> bool | None:
        """True keeps yours, False takes GitHub's, None decides later."""
        def call():
            box = QMessageBox(QMessageBox.Question, "Pagesmith", question, parent=self)
            mine = box.addButton("Keep mine", QMessageBox.AcceptRole)
            theirs = box.addButton("Use GitHub's", QMessageBox.DestructiveRole)
            box.addButton("Decide later", QMessageBox.RejectRole)
            box.exec_()
            return True if box.clickedButton() is mine else False if box.clickedButton() is theirs else None
        return self._dialog(call)

    def choose_files(self, title: str, many: bool) -> list[str]:
        def call():
            if many:
                return QFileDialog.getOpenFileNames(self, title, str(Path.home()), PICTURES)[0]
            path = QFileDialog.getOpenFileName(self, title, str(Path.home()), PICTURES)[0]
            return [path] if path else []
        return self._dialog(call)

    # ---------- list ----------
    def need_site(self) -> None:
        if not self.store.ready():
            raise ValueError("The website has not been loaded yet. Press Sync.")

    def refresh(self, select: str | None = None) -> None:
        select = select or self.current
        projects = self.store.projects() if self.store.ready() else []
        self.list.blockSignals(True)
        self.list.clear()
        for p in projects:
            slug = p["repo"]
            missing = slug in self.store.state["missing"]
            mark = "  (missing)" if missing else "  •" if slug in self.store.state["changes"] else ""
            item = QListWidgetItem((p["name"] or slug) + mark, self.list)
            item.setData(Qt.UserRole, slug)
            item.setToolTip(self.store.state["missing"].get(slug, slug))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            if missing:
                item.setForeground(QColor("#ff8a80"))
            if slug == select:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        self.apply_filter()
        self.show_project(next((p for p in projects if p["repo"] == select), None))
        self.show_categories()
        self.update_summary()

    def update_summary(self) -> None:
        waiting = self.store.pending() and self.store.ready()
        self.summary.setText("Unpublished changes (•)" if waiting else "")
        if not self.message_edited:
            self.message.setText(self.store.suggested_message() if waiting else "")

    def items(self) -> list[QListWidgetItem]:
        return [self.list.item(i) for i in range(self.list.count())]

    def checked(self) -> list[str]:
        return [i.data(Qt.UserRole) for i in self.items() if i.checkState() == Qt.Checked]

    def chosen(self) -> list[str]:
        """The ticked projects, or the one being edited if none is ticked."""
        slugs = self.checked() or ([self.current] if self.current else [])
        if not slugs:
            raise ValueError("Select at least one project.")
        return slugs

    def apply_filter(self) -> None:
        text = self.filter.text().lower()
        for item in self.items():
            item.setHidden(text not in (item.text() + " " + item.data(Qt.UserRole)).lower())
        self.count_checked()

    def check_all(self, on: bool) -> None:
        for item in self.items():
            if not item.isHidden():
                item.setCheckState(Qt.Checked if on else Qt.Unchecked)

    def count_checked(self) -> None:
        shown = [i for i in self.items() if not i.isHidden()]
        self.select_all.setChecked(bool(shown) and all(i.checkState() == Qt.Checked for i in shown))
        ticked = len(self.checked())
        self.select_all.setText(f"Select all ({ticked} selected)" if ticked else "Select all")

    def selected(self, item, previous) -> None:
        if not item:
            return
        slug = item.data(Qt.UserRole)
        if slug != self.current and self.unsaved() and not self.ask("Discard the edits you have not saved?"):
            # after the click has finished, or Qt leaves the other project highlighted
            QTimer.singleShot(0, self.highlight_current)
            return
        self.guard(lambda: self.open(slug))

    def highlight_current(self) -> None:
        self.list.blockSignals(True)
        for item in self.items():
            if item.data(Qt.UserRole) == self.current:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)

    def open(self, slug: str) -> str:
        self.show_project(self.store.project(slug))
        return ""

    # ---------- form ----------
    def show_project(self, p: dict | None) -> None:
        self.current = p["repo"] if p else None
        self.uploads, self.deletes = {}, []
        self.form_box.setEnabled(bool(p))
        p = p or {"repo": "", "name": "", "tagline": "", "description": "", "tags": [], "category": "", "type": "",
                  "symbol": "code", "install_notes": "", "downloads": [], "icon": "", "screenshots": []}
        self.repo.setText(f"Repository: {p['repo']}" if self.current else "Add a project, or select one on the left.")
        self.name.setText(p["name"])
        self.tagline.setText(p["tagline"])
        self.tags.setText("; ".join(p["tags"]))
        self.description.setPlainText(p["description"])
        self.notes.setText(p["install_notes"])
        categories = [c["name"] for c in self.store.categories()] if self.store.ready() else []
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItems(categories)
        self.category.setCurrentIndex(categories.index(p["category"]) if p["category"] in categories else -1)
        self.category.blockSignals(False)
        self.load_types(p["type"])
        if self.symbol.findText(p["symbol"]) < 0:
            self.symbol.addItem(p["symbol"])
        self.symbol.setCurrentText(p["symbol"])
        self.icon_file, self.shot_paths = p["icon"], list(p["screenshots"])
        self.show_icon()
        self.show_shots()
        self.links.setRowCount(0)
        for d in p["downloads"]:
            self.add_row(d)
        self.snapshot = self.form() if self.current else None

    def load_types(self, value: str) -> None:
        self.kind.clear()
        self.kind.addItem("")
        if self.store.ready():
            for c in self.store.categories():
                if c["name"] == self.category.currentText():
                    self.kind.addItems(c["types"])
        self.kind.setCurrentText(value)

    def form(self) -> dict:
        downloads = []
        for row in range(self.links.rowCount()):
            url = self.links.cellWidget(row, 1).text().strip()
            if url:
                downloads.append({"platform": self.links.cellWidget(row, 0).currentText(), "url": url,
                                  "keep_updated": self.links.cellWidget(row, 2).isChecked()})
        return {"repo": self.current, "name": self.name.text().strip(), "tagline": self.tagline.text().strip(),
                "description": self.description.toPlainText().strip(),
                "tags": split_tags(self.tags.text()),
                "category": self.category.currentText(), "type": self.kind.currentText(),
                "symbol": self.symbol.currentText(), "install_notes": self.notes.text().strip(),
                "downloads": downloads, "icon": self.icon_file, "screenshots": list(self.shot_paths)}

    def unsaved(self) -> bool:
        return bool(self.current) and (self.form() != self.snapshot or bool(self.uploads or self.deletes))

    def need_saved(self) -> None:
        if self.unsaved():
            raise ValueError("You have edits that are not saved. Press Save first.")

    def need_current(self) -> str:
        if not self.current:
            raise ValueError("Select a project first.")
        return self.current

    def pixmap(self, path: str) -> QPixmap:
        picture = QPixmap()
        if path in self.uploads:
            picture.loadFromData(self.uploads[path])
        else:
            try:
                slug = self.current
                if self.store.has_picture(slug, path):
                    picture.load(str(self.store.picture(slug, path)))
                else:  # first time: download it
                    picture.load(str(self.background(lambda: self.store.picture(slug, path))))
            except Exception:  # shown as a name instead; offline or not pushed yet
                pass
        return picture

    def show_icon(self) -> None:
        picture = self.pixmap(self.icon_file) if self.icon_file and self.current else QPixmap()
        if picture.isNull():
            self.icon_view.setText(self.icon_file or "No icon")
        else:
            self.icon_view.setPixmap(picture.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def show_shots(self) -> None:
        self.shots.clear()
        for path in self.shot_paths:
            picture = self.pixmap(path)
            item = QListWidgetItem(Path(path).name, self.shots)
            if not picture.isNull():
                item.setIcon(QIcon(picture.scaled(180, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
            item.setData(Qt.UserRole, path)
            item.setToolTip(path)

    def choose_icon(self) -> str:
        self.need_current()
        files = self.choose_files("Choose the icon", False)
        if not files:
            return "No picture chosen."
        self.uploads[ICON_PATH] = images.clean_png(files[0], "icon")
        if ICON_PATH in self.deletes:
            self.deletes.remove(ICON_PATH)
        self.icon_file = ICON_PATH
        self.show_icon()
        return "Icon chosen. Press Save to keep it."

    def remove_icon(self) -> str:
        self.need_current()
        if not self.icon_file:
            raise ValueError("There is no icon to remove.")
        self.uploads.pop(self.icon_file, None)
        if own_image(self.icon_file):
            self.deletes.append(self.icon_file)
        self.icon_file = ""
        self.show_icon()
        return "Icon removed. Press Save to keep this change."

    def add_shots(self) -> str:
        slug = self.need_current()
        files = self.choose_files("Choose screenshots", True)
        if not files:
            return "No pictures chosen."
        try:  # never write over a picture that is already in the repository
            there = self.background(lambda: self.store.github.files(slug, SHOT_DIR))
        except Exception as e:
            raise ValueError(f"Could not look in {slug}/{SHOT_DIR}: {e}") from e
        bad = []
        for file in files:
            try:
                content = images.clean_png(file, "screenshot")
            except ValueError:
                bad.append(Path(file).name)
                continue
            path = self.store.shot_name(file, there + self.shot_paths + self.deletes + list(self.uploads))
            self.uploads[path] = content
            self.shot_paths.append(path)
        self.show_shots()
        if bad:
            raise ValueError(f"Not pictures Pagesmith can read: {', '.join(bad)}. The others were added.")
        return f"Added {len(files)} screenshot(s). Press Save to keep them."

    def remove_shots(self) -> str:
        paths = [i.data(Qt.UserRole) for i in self.shots.selectedItems()]
        if not paths:
            raise ValueError("Select the screenshots to remove.")
        for path in paths:
            self.shot_paths.remove(path)
            if self.uploads.pop(path, None) is None and own_image(path):
                self.deletes.append(path)
        self.show_shots()
        return f"Removed {len(paths)} screenshot(s). Press Save to keep this change."

    def shift_shot(self, step: int) -> str:
        row = self.shots.currentRow()
        if row < 0 or not 0 <= row + step < len(self.shot_paths):
            raise ValueError("Select a screenshot that can move that way.")
        order = self.shot_paths
        order[row], order[row + step] = order[row + step], order[row]
        self.show_shots()
        self.shots.setCurrentRow(row + step)
        return "Order changed. Press Save to keep it."

    def add_row(self, d: dict) -> None:
        row = self.links.rowCount()
        self.links.insertRow(row)
        platform = Dropdown()
        platform.addItems(PLATFORMS)
        platform.setCurrentText(d["platform"])
        keep = QCheckBox()
        keep.setChecked(d["keep_updated"])
        keep.setToolTip("Follow this file in your newest release")
        self.links.setItem(row, 1, QTableWidgetItem())
        for column, widget in enumerate((platform, QLineEdit(d["url"]), keep)):
            self.links.setCellWidget(row, column, widget)

    def add_link(self) -> str:
        self.need_current()
        self.add_row({"platform": "Linux", "url": "", "keep_updated": False})
        return "Choose the platform, paste the link, then press Save."

    def remove_link(self) -> str:
        row = self.links.currentRow()  # clicking anywhere in a row makes it the current one
        if row < 0 and self.links.rowCount() == 1:
            row = 0
        if row < 0:
            raise ValueError("Click inside the link you want to remove first.")
        self.links.removeRow(row)
        return "Link removed. Press Save to keep this change."

    def fill_links(self) -> str:
        slug = self.need_current()
        found = self.background(lambda: self.store.fill_downloads(slug))
        if self.links.rowCount() and not self.ask("Replace the links listed now with the files of the latest release?"):
            return "Links left as they were."
        self.links.setRowCount(0)
        for d in found:
            self.add_row(d)
        return f"Added {len(found)} link(s). Remove any you do not want, then press Save."

    def save(self) -> str:
        slug = self.need_current()
        data = self.form()
        wanted = {data["icon"], *data["screenshots"]}
        self.store.save(data, {p: c for p, c in self.uploads.items() if p in wanted},
                        [p for p in self.deletes if p not in wanted])
        self.uploads, self.deletes = {}, []
        self.refresh(slug)
        if not self.store.pending():
            return f"{data['name']} matches the website, so there is nothing to publish."
        return f"Saved {data['name']}. Preview it, then Publish."

    # ---------- project actions ----------
    def add(self) -> str:
        self.need_site()
        self.need_saved()
        link = self.ask_text("Link or name of your repository:")
        if not link:
            return "Nothing added."
        slug = self.background(lambda: self.store.add(link))
        self.filter.clear()
        self.refresh(slug)
        return f"Loaded {slug}. Check the details, press Save, then Publish."

    def remove(self) -> str:
        self.need_site()
        slugs = self.chosen()
        if self.current not in slugs:
            self.need_saved()  # the list is reloaded afterwards, which would drop your edits
        if not self.ask(f"Take {len(slugs)} project(s) off the website?\n\n" + "\n".join(slugs)
                        + "\n\nTheir repositories and files are not touched."):
            return "Nothing removed."
        self.store.remove(slugs)
        if self.current in slugs:
            self.current = None
        self.refresh()
        return f"Removed {len(slugs)}. Publish to update the website."

    def move_screenshots(self) -> str:
        self.need_site()
        self.need_saved()
        slugs = self.chosen()
        if not self.ask(f"In {len(slugs)} repository(ies), move {OLD_SHOT} to {SHOT_DIR}/screenshot.png and update "
                        "the README to match?\n\nThis commits to those repositories straight away."):
            return "Nothing moved."
        done, failed = [], []
        for slug in slugs:
            try:
                self.background(lambda: self.store.move_old_screenshot(slug))
                done.append(slug)
            except Exception as e:
                failed.append(f"{slug}: {e}")
        self.refresh()
        if failed:
            raise ValueError((f"Moved: {', '.join(done)}. Publish now.\n\n" if done else "") + "\n".join(failed))
        return f"Moved in {', '.join(done)}. Publish now so the website points to the new place."

    # ---------- categories and types ----------
    def show_categories(self) -> None:
        chosen = self.cat_list.currentItem().text() if self.cat_list.currentItem() else None
        names = [c["name"] for c in self.store.categories()] if self.store.ready() else []
        self.cat_list.blockSignals(True)
        self.cat_list.clear()
        self.cat_list.addItems(names)
        if names:
            self.cat_list.setCurrentRow(names.index(chosen) if chosen in names else 0)
        self.cat_list.blockSignals(False)
        self.show_types()

    def show_types(self) -> None:
        self.type_list.clear()
        item = self.cat_list.currentItem()
        if item:
            for c in self.store.categories():
                if c["name"] == item.text():
                    self.type_list.addItems(c["types"])

    def picked(self, widget: QListWidget, what: str) -> str:
        if not widget.currentItem():
            raise ValueError(f"Select a {what} first.")
        return widget.currentItem().text()

    def taxonomy(self, change, done: str) -> str:
        change()
        self.refresh()
        return f"{done} Publish to update the website."

    def add_category(self) -> str:
        self.need_site()
        self.need_saved()
        name = self.ask_text("Name of the new category:")
        return self.taxonomy(lambda: self.store.add_category(name), f"Added {name}.") if name else "Nothing added."

    def rename_category(self) -> str:
        self.need_saved()
        old = self.picked(self.cat_list, "category")
        new = self.ask_text(f"New name for {old}:", old)
        if not new or new == old:
            return "Name unchanged."
        return self.taxonomy(lambda: self.store.rename_category(old, new), f"Renamed {old} to {new}.")

    def delete_category(self) -> str:
        self.need_saved()
        name = self.picked(self.cat_list, "category")
        if not self.ask(f"Delete the category {name} and its types?"):
            return "Nothing deleted."
        return self.taxonomy(lambda: self.store.delete_category(name), f"Deleted {name}.")

    def add_type(self) -> str:
        self.need_saved()
        category = self.picked(self.cat_list, "category")
        name = self.ask_text(f"Name of the new type in {category}:")
        if not name:
            return "Nothing added."
        return self.taxonomy(lambda: self.store.add_type(category, name), f"Added {name}.")

    def rename_type(self) -> str:
        self.need_saved()
        category, old = self.picked(self.cat_list, "category"), self.picked(self.type_list, "type")
        new = self.ask_text(f"New name for {old}:", old)
        if not new or new == old:
            return "Name unchanged."
        return self.taxonomy(lambda: self.store.rename_type(category, old, new), f"Renamed {old} to {new}.")

    def delete_type(self) -> str:
        self.need_saved()
        category, name = self.picked(self.cat_list, "category"), self.picked(self.type_list, "type")
        if not self.ask(f"Delete the type {name}?"):
            return "Nothing deleted."
        return self.taxonomy(lambda: self.store.delete_type(category, name), f"Deleted {name}.")

    # ---------- sync, preview, publish ----------
    def sync(self) -> str:
        self.need_saved()
        result = self.background(self.store.sync)
        later = 0
        for conflict in result["conflicts"]:
            what = conflict.get("slug", "The list of categories and types")
            keep = self.ask_version(f"{what} changed both here and on GitHub. Which version do you want?")
            if keep is None:
                later += 1
            else:
                self.store.resolve(conflict, keep)
        gone = []
        for slug, reason in result["missing"].items():
            if self.ask(f"{slug}: {reason}\n\nRemove it from the website?"):
                gone.append(slug)
        if gone:
            self.store.remove(gone)
        self.current = None if self.current in gone else self.current
        self.refresh()
        kept = [s for s in result["missing"] if s not in gone]
        message = result["message"]
        if gone:
            message += f" Removed {', '.join(gone)}; Publish to update the website."
        if kept:
            message += f" Missing on GitHub: {', '.join(kept)}."
        if later:
            message += f" {later} conflict(s) still to settle: press Sync again before publishing."
        if result["errors"]:
            raise ValueError(message + "\n\nThese could not be checked:\n" + "\n".join(result["errors"]))
        return message

    def preview(self) -> str:
        self.need_site()
        self.need_saved()
        page = self.store.preview(self.current)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(page))):
            raise ValueError(f"Could not open a browser. The preview is at {page}")
        return "Preview opened in your browser."

    def publish(self) -> str:
        self.need_site()
        self.need_saved()
        message = self.message.text()
        result = self.background(lambda: self.store.publish(message))
        self.message_edited = False
        self.refresh()
        if result["warnings"]:
            raise ValueError(result["message"] + "\n\n" + "\n".join(result["warnings"]))
        return result["message"]

    def remove_app(self) -> str:
        warning = "\n\nYou have unpublished changes; they will be lost." if self.store.pending() else ""
        if not self.ask("Uninstall Pagesmith?" + warning + "\n\nYour website folder and repositories are not touched."):
            return "Pagesmith was not uninstalled."
        uninstall()
        self._dialog(lambda: QMessageBox.information(self, "Pagesmith", "Pagesmith is uninstalled."))
        QApplication.quit()
        return "Pagesmith is uninstalled."
