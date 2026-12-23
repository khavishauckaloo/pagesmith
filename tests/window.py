"""The window fixture and the things a person does with it."""
import pytest

QtCore = pytest.importorskip("PyQt5.QtCore")
from PyQt5.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PyQt5.QtGui import QWheelEvent  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QApplication, QScrollArea  # noqa: E402

from pagesmith.theme import QSS  # noqa: E402
from pagesmith.ui import MainWindow  # noqa: E402

app = QApplication.instance() or QApplication([])
app.setStyleSheet(QSS)


@pytest.fixture
def ui(world, monkeypatch):
    """A shown window with two published projects, tool and other, and tool selected."""
    store, github, bare, tmp = world
    github.add_repo("other")
    store.add("tool")
    store.add("other")
    store.publish("Add both")
    window = MainWindow(store)
    window.warnings, window.questions, window.answer = [], [], True
    monkeypatch.setattr(window, "warn", window.warnings.append)
    monkeypatch.setattr(window, "ask", lambda q: window.questions.append(q) or window.answer)
    window.resize(1140, 700)
    window.show()
    click_project(window, "tool")
    assert window.current == "tool"
    yield window
    window.answer = True
    window.close()


def click_project(window, slug):
    item = next(i for i in window.items() if i.data(Qt.UserRole) == slug)
    QTest.mouseClick(window.list.viewport(), Qt.LeftButton, pos=window.list.visualItemRect(item).center())
    app.processEvents()


def press(window, text):
    from PyQt5.QtWidgets import QPushButton
    button = next(b for b in window.findChildren(QPushButton) if b.text() == text and b.isVisible())
    scroll = window.findChild(QScrollArea)
    if scroll.isAncestorOf(button):
        scroll.ensureWidgetVisible(button)
        app.processEvents()
    QTest.mouseClick(button, Qt.LeftButton)
    app.processEvents()


def wheel(widget, steps=-1):
    """One notch of the mouse wheel over a widget. Qt only passes real wheel events up to the parent by itself,
    so a widget that ignores this one has it handed to its parent here."""
    while widget:
        middle = QPointF(widget.rect().center())
        event = QWheelEvent(middle, QPointF(widget.mapToGlobal(middle.toPoint())), QPoint(), QPoint(0, 120 * steps),
                            Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        QApplication.sendEvent(widget, event)
        if event.isAccepted():
            break
        widget = widget.parentWidget()
    app.processEvents()


def reveal(window, widget):
    scroll = window.findChild(QScrollArea)
    scroll.ensureWidgetVisible(widget)
    app.processEvents()
    return scroll.verticalScrollBar()
