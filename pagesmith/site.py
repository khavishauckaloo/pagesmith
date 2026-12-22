"""Reads and writes the Projects pages of a local clone of the website."""
from __future__ import annotations

import base64
import html
import json
import re
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

OWNER = "khavishauckaloo"
BASE = f"https://{OWNER}.github.io/"
SITE_REPO = f"https://github.com/{OWNER}/{OWNER}.github.io.git"
CATEGORIES = {"Apps": "app", "Scripts": "script"}
TYPES = {"": "", "Productivity": "productivity", "Privacy": "privacy", "Media": "media",
         "Automation": "automation", "Developer tools": "developer-tools", "Encryption": "cryptography"}
ICONS = ["code", "terminal", "clipboard", "clock", "mic", "lock", "camera", "box", "eye-off",
         "zap", "globe", "server", "layout", "layers", "book"]
SITEMAPS = ("sitemap.xml", "sitemap-pages.xml")


@dataclass
class Project:
    slug: str = ""
    name: str = ""
    tagline: str = ""
    description: str = ""  # blank line between paragraphs, **bold**
    chips: str = ""        # comma separated
    category: str = "Apps"
    kind: str = ""
    icon: str = "code"
    downloads: bool = True


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def plain(fragment: str) -> str:
    fragment = re.sub(r"</?strong>", "**", fragment)
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def rich(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(text))


def paragraphs(text: str) -> str:
    return "".join(f'<p class="t">{rich(p.strip())}</p>' for p in re.split(r"\n\s*\n", text) if p.strip())


def icon_svg(name: str) -> str:
    return f'<svg class="i " aria-hidden="true"><use href="#i-{esc(name)}"/></svg>'


def check_slug(slug: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", slug):
        raise ValueError("The repository name may only use letters, numbers, dots, dashes and underscores.")


class Site:
    def __init__(self, root: Path):
        self.root = Path(root)
        missing = [f for f in ("projects.html", "work.html", "assets/data.js") if not (self.root / f).is_file()]
        if missing:
            raise ValueError(f"This folder is not the website: {', '.join(missing)} not found.")

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def page(self, slug: str) -> Path:
        check_slug(slug)
        return self.root / "projects" / f"{slug}.html"

    # ---------- cards ----------
    def cards(self) -> list[re.Match]:
        return list(re.finditer(r'<a class="card"[^>]*?data-slug="([^"]+)".*?</a>', self.read("projects.html"), re.S))

    def slugs(self) -> list[str]:
        return [m.group(1) for m in self.cards()]

    def load(self, slug: str) -> Project:
        card = next(m.group(0) for m in self.cards() if m.group(1) == slug)
        attr = lambda n: html.unescape((re.search(rf'data-{n}="([^"]*)"', card) or [None, ""])[1])
        p = Project(slug=slug, category=attr("cat") or "Apps", kind=attr("type"),
                    name=plain(re.search(r"<h3>(.*?)</h3>", card, re.S)[1]),
                    tagline=plain(re.search(r"<p>(.*?)</p>", card, re.S)[1]))
        icon = re.search(r'href="#i-([\w-]+)"', card)
        p.icon = icon[1] if icon else "code"
        if self.page(slug).is_file():
            s = self.page(slug).read_text(encoding="utf-8")
            chips = re.search(r'<ul class="chips">(.*?)</ul>', s, re.S)
            p.chips = ", ".join(plain(c) for c in re.findall(r"<li>(.*?)</li>", chips[1])) if chips else ""
            intro = s.split("<h2", 1)[0]
            p.description = "\n\n".join(plain(t) for t in re.findall(r'<p class="t">(.*?)</p>', intro, re.S))
            p.downloads = 'class="dls"' in s
        return p

    # ---------- saving ----------
    def save(self, p: Project) -> None:
        check_slug(p.slug)
        if not (p.name.strip() and p.tagline.strip()):
            raise ValueError("A title and a tagline are required.")
        page = self.page(p.slug)
        new_text = self.edit_page(page.read_text(encoding="utf-8"), p) if page.is_file() else self.new_page(p)
        self.write(f"projects/{p.slug}.html", new_text)
        self.save_card(p)
        self.save_search(p.slug, p)
        self.save_sitemaps(p.slug, keep=True)
        self.bump()

    def head(self, s: str, p: Project) -> str:
        title = esc(f"{p.name} — {p.tagline}")
        summary = esc(f"{p.name}: {p.tagline}. {plain(rich(p.description))}"[:160].replace("\n", " "))
        url = f"{BASE}projects/{p.slug}.html"
        s = re.sub(r"<title>.*?</title>", lambda _: f"<title>{title}</title>", s, 1, re.S)
        for attr, value in (('name="description"', summary), ('property="og:title"', title),
                            ('property="og:description"', summary), ('property="og:url"', url)):
            s = re.sub(rf'(<meta {attr} content=")[^"]*', lambda m: m[1] + value, s, 1)
        return re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m[1] + url, s, 1)

    def title_block(self, p: Project) -> str:
        chips = "".join(f"<li>{esc(c.strip())}</li>" for c in re.split(r",\s+", p.chips) if c.strip())
        return (f'<div class="ph"><span class="ib big"><img class="ai" src="https://raw.githubusercontent.com/{OWNER}/{p.slug}'
                f'/HEAD/.github/icon.png" alt="" width="56" height="56" onerror="this.remove()">{icon_svg(p.icon)}</span>'
                f'<div><h1>{esc(p.name)}</h1><p class="lead">{esc(p.tagline)}</p></div></div>\n'
                f'<ul class="chips">{chips}</ul>\n')

    def edit_page(self, s: str, p: Project) -> str:
        """Changes the title, chips and description; keeps the screenshot and download area."""
        old = self.load(p.slug)
        if (p.name, p.tagline, p.description.strip()) != (old.name, old.tagline, old.description.strip()):
            s = self.head(s, p)
        chips = re.search(r'<ul class="chips">.*?</ul>', s, re.S)
        s = re.sub(r'<div class="ph">.*?<ul class="chips">.*?</ul>\n?', lambda _: self.title_block(p), s, 1, re.S)
        if chips and p.chips == old.chips:  # a tag may itself contain a comma
            s = re.sub(r'<ul class="chips">.*?</ul>', lambda _: chips[0], s, 1, re.S)
        old = "\n\n".join(plain(t) for t in re.findall(r'<p class="t">(.*?)</p>', s.split("<h2", 1)[0], re.S))
        if p.description.strip() != old.strip():
            start = s.index("</figure>") + len("</figure>") if "</figure>" in s else s.index("</ul>") + 5
            end = s.index("<h2", start)
            s = s[:start] + "\n" + paragraphs(p.description) + "\n" + s[end:]
        return s

    def new_page(self, p: Project) -> str:
        """Builds a page inside the header and footer of work.html, so it follows the site's design."""
        shell = self.read("work.html")
        top = shell[:shell.index("<main")]
        bottom = shell[shell.index("</main>") + 7:]

        def deeper(part: str) -> str:
            part = part.replace('data-root=""', 'data-root="../"').replace(" aria-current=page", "")
            part = re.sub(r'(href|src)="(?!https?:|mailto:|#|\.\./)([^"]+)"', r'\1="../\2"', part)
            return part.replace('href="../projects.html"', 'href="../projects.html" aria-current=page')

        repo = f"https://github.com/{OWNER}/{p.slug}"
        arrow = icon_svg("arrow-up-right")
        get = ""
        if p.downloads:
            get = (f'<div class="dls"><a class="btn pri dl" href="{repo}/releases/latest">{icon_svg("download")}Download{arrow}</a></div>'
                   '<p class="t sub">Opens the latest release on GitHub.</p>\n')
        main = (f'<main id="main" class="w">\n<a class="back" href="../projects.html">{icon_svg("arrow-left")}All projects</a>\n'
                f'{self.title_block(p)}<figure class="shot"><img src="https://raw.githubusercontent.com/{OWNER}/{p.slug}/HEAD/.github/screenshot.png" '
                f'alt="Screenshot of {esc(p.name)}" loading="lazy" onerror="this.closest(\'figure\').hidden=true"></figure>\n'
                f'{paragraphs(p.description)}\n<h2>{icon_svg("download")}Get it</h2>\n{get}'
                f'<a class="btn" href="{repo}">{icon_svg("github")}View on GitHub{arrow}</a>\n</main>')
        return self.head(deeper(top), p) + main + deeper(bottom)

    def save_card(self, p: Project) -> None:
        topic = CATEGORIES.get(p.category, "")
        found = next((m for m in self.cards() if m.group(1) == p.slug), None)
        old = re.search(r'data-topics="([^"]*)"', found.group(0)) if found else None
        topics = [t for t in (html.unescape(old[1]).split() if old else ["portfolio"]) if t not in CATEGORIES.values()]
        topics = sorted(set(topics + [t for t in (topic, TYPES.get(p.kind)) if t]))
        card = (f'<a class="card" data-slug="{p.slug}" data-cat="{esc(p.category)}" data-type="{esc(p.kind)}" '
                f'data-topics="{esc(" ".join(topics))}" href="projects/{p.slug}.html"><span class="ib"><img class="ai" '
                f'src="https://raw.githubusercontent.com/{OWNER}/{p.slug}/HEAD/.github/icon.png" alt="" width="40" height="40" '
                f'onerror="this.remove()">{icon_svg(p.icon)}</span><svg class="i go" aria-hidden="true"><use href="#i-arrow-up-right"/></svg>'
                f'<h3>{esc(p.name)}</h3><p>{esc(p.tagline)}</p></a>')
        s = self.read("projects.html")
        if found:
            s = s[:found.start()] + card + s[found.end():]
        elif self.cards():
            end = self.cards()[-1].end()
            s = s[:end] + card + s[end:]
        else:
            s, n = re.subn(r'(<div[^>]*id="grid"[^>]*>)', lambda m: m[1] + card, s, 1)
            if not n:
                raise ValueError("Could not find the project grid in projects.html.")
        self.write("projects.html", s)

    def save_search(self, slug: str, p: Project | None) -> None:
        s = self.read("assets/data.js").strip()
        items = json.loads(s[s.index("["):s.rindex("]") + 1])
        url = f"projects/{slug}.html"
        entry = p and {"t": p.name, "u": url, "d": p.tagline, "g": "Projects", "i": p.icon,
                       "p": f"https://raw.githubusercontent.com/{OWNER}/{slug}/HEAD/.github/icon.png", "c": p.category}
        at = next((i for i, x in enumerate(items) if x["u"] == url), None)
        if at is not None:
            items[at:at + 1] = [entry] if entry else []
        elif entry:
            items.insert(sum(x["g"] == "Projects" for x in items), entry)
        self.write("assets/data.js", "const SITE=" + json.dumps(items, ensure_ascii=False).replace("</", "<\\/") + ";")

    def save_sitemaps(self, slug: str, keep: bool) -> None:
        url = f"<url><loc>{BASE}projects/{slug}.html</loc></url>"
        for name in SITEMAPS:
            if (self.root / name).is_file():
                s = self.read(name).replace(url, "")
                if keep:
                    s = s.replace("</urlset>", url + "</urlset>")
                self.write(name, s)

    def bump(self) -> None:
        """Makes browsers fetch the new search list instead of a cached one."""
        stamp = str(int(time.time()))
        for f in [*self.root.glob("*.html"), *self.root.glob("projects/*.html")]:
            s = f.read_text(encoding="utf-8")
            t = re.sub(r"(assets/data\.js)\?v=\w+", rf"\1?v={stamp}", s)
            if t != s:
                f.write_text(t, encoding="utf-8")

    def delete(self, slug: str) -> None:
        page = self.page(slug)
        found = next((m for m in self.cards() if m.group(1) == slug), None)
        if found:
            s = self.read("projects.html")
            self.write("projects.html", s[:found.start()] + s[found.end():])
        page.unlink(missing_ok=True)
        self.save_search(slug, None)
        self.save_sitemaps(slug, keep=False)
        self.bump()

    # ---------- git ----------
    def git(self, *args: str, check: bool = True) -> str:
        return run(["git", *args], self.root, check)

    def dirty(self) -> bool:
        return bool(self.git("status", "--porcelain").strip())

    def unpushed(self) -> bool:
        return self.git("rev-parse", "HEAD") != self.git("rev-parse", "origin/main")

    def sync(self) -> str:
        """Takes GitHub's version, but never over work that has not been published."""
        if self.dirty() or self.unpushed():
            return "Not synced: this folder has changes that are not published yet."
        self.git("fetch", "origin", "main")
        self.git("reset", "--hard", "origin/main")
        return "Up to date with GitHub."

    def publish(self, message: str, single_commit: bool = True) -> str:
        if self.dirty():
            self.git("add", "-A")
            self.git("commit", "-m", message, *(["--amend"] if single_commit else []))
        elif not self.unpushed():
            return "Nothing to publish."
        self.git("push", "--force-with-lease", "origin", "HEAD:main")
        return "Published. The site updates in a few minutes."


def run(args: list[str], cwd: Path | None = None, check: bool = True, stdin: str | None = None) -> str:
    import os
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=180, env=env, input=stdin)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"Could not run {args[0]}: {e}") from e
    if check and r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"{args[0]} failed")
    return r.stdout


def repo_info(slug: str) -> dict:
    check_slug(slug)
    path = f"repos/{OWNER}/{slug}"
    try:
        return json.loads(run(["gh", "api", path]))
    except RuntimeError:
        try:
            with urllib.request.urlopen(f"https://api.github.com/{path}", timeout=20) as r:
                return json.load(r)
        except OSError as e:
            raise RuntimeError(f"GitHub could not find {slug}: {e}") from e


def change_topics(slug: str, add: list[str] = (), remove: list[str] = ()) -> None:
    check_slug(slug)
    args = ["gh", "repo", "edit", f"{OWNER}/{slug}"]
    for flag, topics in (("--add-topic", add), ("--remove-topic", remove)):
        if topics:
            args += [flag, ",".join(topics)]
    run(args)


def upload_image(slug: str, kind: str, png: bytes) -> None:
    """Commits .github/icon.png or .github/screenshot.png to a project repository."""
    check_slug(slug)
    if kind not in ("icon", "screenshot"):
        raise ValueError(f"Unknown image: {kind}")
    path = f"repos/{OWNER}/{slug}/contents/.github/{kind}.png"
    body = {"message": f"Update {kind}", "content": base64.b64encode(png).decode()}
    try:  # replacing a file needs the id of the old one
        body["sha"] = json.loads(run(["gh", "api", path]))["sha"]
    except RuntimeError as e:
        if "404" not in str(e):
            raise
    run(["gh", "api", "-X", "PUT", path, "--input", "-"], stdin=json.dumps(body))
