"""How the command line looks: colours, ✔ steps, tables and questions."""
from __future__ import annotations

import os
import sys

CODES = {"head": "1;36", "title": "1;34", "name": "33", "ok": "32", "bad": "31", "warn": "33", "dim": "90",
         "info": "36", "tag": "35", "bold": "1"}


class Term:
    """Also the store's progress report: step() starts a line, and it gets its ✔ or ✘ when the step ends."""

    def __init__(self, colour: bool | None = None):
        live = sys.stdout.isatty()
        if colour is None:
            colour = "NO_COLOR" not in os.environ and (live or "PAGESMITH_FORCE_COLOR" in os.environ)
        self.colour, self.live = colour, live
        self.pending: str | None = None  # what the finished step will say

    def paint(self, text: str, style: str) -> str:
        return f"\033[{CODES[style]}m{text}\033[0m" if self.colour else text

    def say(self, text: str = "") -> None:
        print(text, flush=True)

    def heading(self, text: str) -> None:
        self.done()
        self.say("\n" + self.paint(text, "head"))

    def step(self, doing: str, done: str) -> None:
        self.done()
        self.pending = done
        if self.live:  # shown while the step runs, then replaced by the ✔ line
            print(f"  {self.paint('•', 'dim')} {self.paint(doing + '…', 'dim')}", end="\r", flush=True)

    def _finish(self, mark: str, style: str, text: str) -> None:
        clear = "\033[K" if self.live else ""
        self.say(f"{clear}  {self.paint(mark, style)} {text}")

    def done(self) -> None:
        if self.pending:
            text, self.pending = self.pending, None
            self._finish("✔", "ok", text)

    def fail(self, text: str | None = None) -> None:
        text, self.pending = text or self.pending, None
        self._finish("✘", "bad", text)

    def ok(self, text: str) -> None:
        self.done()
        self._finish("✔", "ok", text)

    def warn(self, text: str) -> None:
        self.done()
        self._finish("!", "warn", self.paint(text, "warn"))

    def note(self, text: str) -> None:
        self.done()
        self.say("  " + self.paint(text, "dim"))

    def table(self, headers: list[str], rows: list[list[tuple[str, str]]]) -> None:
        """Each cell is (text, style). An empty style leaves the text as it is."""
        widths = [max(len(h), *(len(r[i][0]) for r in rows)) for i, h in enumerate(headers)]

        def line(left, mid, right):
            return self.paint(left + mid.join("─" * (w + 2) for w in widths) + right, "dim")

        def row(cells):
            bar = self.paint("│", "dim")
            return bar + bar.join(
                f" {self.paint(text, style) if style else text}{' ' * (w - len(text))} "
                for (text, style), w in zip(cells, widths)) + bar

        self.say(line("┌", "┬", "┐"))
        self.say(row([(h, "title") for h in headers]))
        self.say(line("├", "┼", "┤"))
        for cells in rows:
            self.say(row(cells))
        self.say(line("└", "┴", "┘"))

    def read(self, question: str) -> str:
        """The answer typed, or "" when there is nobody to answer."""
        self.done()
        try:
            return input(f"  {self.paint('?', 'info')} {question} ").strip()
        except EOFError:
            self.say()
            return ""

    def confirm(self, question: str, yes: bool = False) -> bool:
        return yes or self.read(question + " [y/N]").lower() in ("y", "yes")
