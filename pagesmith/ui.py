"""The one window: a list of projects and a form."""
from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QSettings, Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                             QLineEdit, QListWidget, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                             QVBoxLayout, QWidget)

from . import images, site

DEFAULT = Path.home() / "pagesmith-site"


class MainWindow(QMainWindow):
    def __init__(self, root: Path | None = None):
        super().__init__()
        self.setWindowTitle("Pagesmith")
        self.resize(1040, 720)
        self.settings = QSettings("Pagesmith", "Pagesmith")
        self.site: site.Site | None = None
        self.current: str | None = None  # slug being edited, None for a new project
        self.loaded = site.Project()

        base = QWidget(objectName="root")
        outer = QVBoxLayout(base)
        top = QHBoxLayout()
        top.addWidget(QLabel("Pagesmith", objectName="title"))
        self.folder = QLabel("No website folder", objectName="muted")
        top.addWidget(self.folder, 1)
        self.button(top, "Get website", self.clone)
        self.button(top, "Choose folder", self.choose)
        self.button(top, "Sync", self.sync)
        outer.addLayout(top)

        body = QHBoxLayout()
        left = QVBoxLayout()
        self.filter = QLineEdit(placeholderText="Search projects")
        self.filter.textChanged.connect(self.apply_filter)
        self.list = QListWidget()
        self.list.currentTextChanged.connect(self.select)
        left.addWidget(self.filter)
        left.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.button(row, "New", self.new)
        self.delete_button = self.button(row, "Delete", self.delete)
        left.addLayout(row)
        body.addLayout(left, 1)

        right = QVBoxLayout()
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        slug_row = QHBoxLayout()
        self.slug = QLineEdit(placeholderText="exact repository name")
        slug_row.addWidget(self.slug)
        self.fill_button = self.button(slug_row, "Fill from GitHub", self.fill)
        form.addRow("Repository", slug_row)
        self.name, self.tagline = QLineEdit(), QLineEdit()
        self.chips = QLineEdit(placeholderText="Python, GTK4, SQLite")
        self.category, self.kind, self.icon = QComboBox(), QComboBox(), QComboBox()
        self.category.addItems(site.CATEGORIES)
        self.kind.addItems(site.TYPES)
        self.icon.addItems(site.ICONS)
        self.downloads = QCheckBox("Has downloads (adds the download button)")
        self.description = QPlainTextEdit(placeholderText="Leave a blank line between paragraphs. **bold** works.")
        for label, widget in (("Title", self.name), ("Tagline", self.tagline), ("Tags", self.chips),
                              ("Category", self.category), ("Type", self.kind), ("Icon", self.icon), ("", self.downloads)):
            form.addRow(label, widget)
        pictures = QHBoxLayout()
        self.button(pictures, "Upload icon", lambda: self.upload("icon"))
        self.button(pictures, "Upload screenshot", lambda: self.upload("screenshot"))
        pictures.addStretch(1)
        form.addRow("Images", pictures)
        right.addLayout(form)
        right.addWidget(QLabel("Description"))
        right.addWidget(self.description, 1)
        actions = QHBoxLayout()
        actions.addStretch(1)
        self.button(actions, "Save", self.save).setObjectName("primary")
        self.button(actions, "Preview", self.preview)
        right.addLayout(actions)
        publish = QHBoxLayout()
        self.message = QLineEdit("Update projects")
        self.single = QCheckBox("Keep one commit")
        self.single.setChecked(True)
        publish.addWidget(self.message, 1)
        publish.addWidget(self.single)
        self.button(publish, "Publish", self.publish).setObjectName("primary")
        right.addLayout(publish)
        body.addLayout(right, 2)
        outer.addLayout(body, 1)
        self.setCentralWidget(base)

        saved = Path(root or self.settings.value("root", str(DEFAULT)))
        if (saved / "projects.html").is_file():
            self.open(saved)
        else:
            self.statusBar().showMessage("Press Get website, or choose the folder where you cloned it.")
        self.new()

    def button(self, layout, text, slot) -> QPushButton:
        b = QPushButton(text)
        b.clicked.connect(lambda _=False: self.guard(slot))
        layout.addWidget(b)
        return b

    def guard(self, action) -> None:
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            action()
        except Exception as e:  # show every failure instead of closing
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Pagesmith", str(e))
            return
        QApplication.restoreOverrideCursor()

    def need_site(self) -> site.Site:
        if not self.site:
            raise ValueError("Get or choose the website folder first.")
        return self.site

    def ask(self, question: str) -> bool:
        QApplication.setOverrideCursor(Qt.ArrowCursor)
        answer = QMessageBox.question(self, "Pagesmith", question, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        QApplication.restoreOverrideCursor()
        return answer == QMessageBox.Yes

    # ---------- folder ----------
    def open(self, root: Path) -> None:
        self.site = site.Site(root)
        self.folder.setText(str(root))
        self.settings.setValue("root", str(root))
        self.refresh()

    def choose(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Website folder", str(Path.home()))
        if path:
            self.open(Path(path))

    def clone(self) -> None:
        if not (DEFAULT / ".git").is_dir():
            site.run(["git", "clone", site.SITE_REPO, str(DEFAULT)])
        self.open(DEFAULT)
        self.statusBar().showMessage(self.need_site().sync())

    def sync(self) -> None:
        self.statusBar().showMessage(self.need_site().sync())
        self.refresh()
        self.new()

    # ---------- list and form ----------
    def refresh(self, select: str | None = None) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems(self.need_site().slugs())
        if select:
            for item in self.list.findItems(select, Qt.MatchExactly):
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        self.apply_filter()

    def apply_filter(self) -> None:
        for i in range(self.list.count()):
            self.list.item(i).setHidden(self.filter.text().lower() not in self.list.item(i).text().lower())

    def show_project(self, p: site.Project) -> None:
        self.loaded = p
        for widget, value in ((self.slug, p.slug), (self.name, p.name), (self.tagline, p.tagline), (self.chips, p.chips)):
            widget.setText(value)
        for widget, value in ((self.category, p.category), (self.kind, p.kind), (self.icon, p.icon)):
            if widget.findText(value) < 0:
                widget.addItem(value)
            widget.setCurrentText(value)
        self.description.setPlainText(p.description)
        self.downloads.setChecked(p.downloads)
        editing = self.current is not None
        self.slug.setEnabled(not editing)
        self.downloads.setEnabled(not editing or not (self.site and self.site.page(p.slug).is_file()))
        self.delete_button.setEnabled(editing)

    def select(self, slug: str) -> None:
        if slug:
            self.guard(lambda: self.edit(slug))

    def edit(self, slug: str) -> None:
        project = self.need_site().load(slug)
        self.current = slug
        self.show_project(project)

    def new(self) -> None:
        self.current = None
        self.list.clearSelection()
        self.list.setCurrentRow(-1)
        self.show_project(site.Project())

    def form(self) -> site.Project:
        return site.Project(self.slug.text().strip(), self.name.text().strip(), self.tagline.text().strip(),
                            self.description.toPlainText().strip(), self.chips.text().strip(),
                            self.category.currentText(), self.kind.currentText(), self.icon.currentText(),
                            self.downloads.isChecked())

    def fill(self) -> None:
        info = site.repo_info(self.slug.text().strip())
        topics = info.get("topics") or []
        about = (info.get("description") or "").strip()
        self.name.setText(self.name.text() or info["name"].replace("_", " ").replace("-", " ").title())
        self.tagline.setText(self.tagline.text() or about.rstrip("."))
        self.chips.setText(self.chips.text() or info.get("language") or "")
        if not self.description.toPlainText():
            self.description.setPlainText(about)
        self.category.setCurrentText("Scripts" if "script" in topics else "Apps")
        self.downloads.setChecked("script" not in topics)

    def upload(self, kind: str) -> None:
        slug = self.slug.text().strip()
        site.check_slug(slug)
        QApplication.restoreOverrideCursor()
        path, _ = QFileDialog.getOpenFileName(self, f"Choose the {kind}", str(Path.home()),
                                              "Pictures (*.png *.jpg *.jpeg *.webp)")
        confirmed = bool(path) and self.ask(f"Upload this as .github/{kind}.png to {site.OWNER}/{slug}?\n\n"
                                            "It is committed to that repository straight away.")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        if confirmed:
            site.upload_image(slug, kind, images.clean_png(path, kind))
            self.statusBar().showMessage(f"Uploaded the {kind}. GitHub can take a few minutes to show it.")

    def save(self) -> None:
        s, p = self.need_site(), self.form()
        if self.current is None and p.slug in s.slugs():
            raise ValueError(f"{p.slug} already exists. Select it in the list to edit it.")
        s.save(p)
        self.current = p.slug
        self.refresh(p.slug)
        self.show_project(s.load(p.slug))
        self.statusBar().showMessage(f"Saved {p.slug}. Preview it, then press Publish.")
        QApplication.restoreOverrideCursor()
        if self.ask(f"Make sure {p.slug} has the portfolio topic on GitHub?\n\nWithout it the website hides the card."):
            QApplication.setOverrideCursor(Qt.WaitCursor)
            site.change_topics(p.slug, add=["portfolio", site.CATEGORIES.get(p.category, "app")])
        else:
            QApplication.setOverrideCursor(Qt.WaitCursor)

    def delete(self) -> None:
        s, slug = self.need_site(), self.current
        if not slug or not self.ask(f"Delete the page, card and search entry for {slug}?\nThe repository is not deleted."):
            return
        s.delete(slug)
        self.refresh()
        self.new()
        self.statusBar().showMessage(f"Deleted {slug}. Press Publish to update the site.")
        if self.ask(f"Also remove the portfolio topic from {slug}?\n\nIf you keep it, the website adds the card back."):
            site.change_topics(slug, remove=["portfolio"])

    def preview(self) -> None:
        s = self.need_site()
        page = s.page(self.current) if self.current else s.root / "projects.html"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(page)))

    def publish(self) -> None:
        self.statusBar().showMessage(self.need_site().publish(self.message.text().strip() or "Update projects",
                                                              self.single.isChecked()))
