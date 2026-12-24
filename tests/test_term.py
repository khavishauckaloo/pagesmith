"""The terminal's colours, steps, tables and questions."""
import io
import sys

import pytest

from pagesmith.term import Term


@pytest.mark.parametrize("tty, env, expected", [
    (True, {}, True), (False, {}, False), (False, {"PAGESMITH_FORCE_COLOR": "1"}, True), (True, {"NO_COLOR": "1"}, False),
])
def test_when_colour_is_used(monkeypatch, tty, env, expected):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("PAGESMITH_FORCE_COLOR", raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: tty)
    assert Term().colour is expected
    assert Term(False).paint("x", "ok") == "x" and Term(True).paint("x", "ok") == "\033[32mx\033[0m"


def test_a_step_gets_its_tick_when_the_next_thing_happens(capsys):
    term = Term(False)
    term.step("Reading", "Read")
    assert capsys.readouterr().out == ""  # not a terminal: nothing until it ends
    term.step("Writing", "Wrote")
    term.fail()
    term.heading("Next")
    assert capsys.readouterr().out == "  ✔ Read\n  ✘ Wrote\n\nNext\n"


def test_on_a_real_terminal_the_step_is_shown_while_it_runs(monkeypatch, capsys):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    term = Term(False)
    term.step("Reading", "Read")
    assert capsys.readouterr().out == "  • Reading…\r"
    term.done()
    assert capsys.readouterr().out == "\033[K  ✔ Read\n"


def test_table_columns_line_up(capsys):
    Term(False).table(["A", "LONG HEADING"], [[("a much longer cell", "name"), ("b", "")]])
    lines = capsys.readouterr().out.splitlines()
    assert len({len(line) for line in lines}) == 1 and "a much longer cell" in lines[3]


@pytest.mark.parametrize("typed, yes", [("y\n", True), (" YES \n", True), ("\n", False), ("no\n", False), ("", False)])
def test_yes_or_no(monkeypatch, typed, yes):
    monkeypatch.setattr(sys, "stdin", io.StringIO(typed))  # "" is nobody there to answer
    assert Term(False).confirm("Sure?") is yes


def test_yes_given_in_advance():
    assert Term(False).confirm("Sure?", True)
