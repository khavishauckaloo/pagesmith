"""Turns catalog.json into the website's static pages. No network, no git."""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import quote

from .model import OWNER, PLATFORMS, SHOT_DIR, check_slug, file_label, new_project, normalize

BASE = f"https://{OWNER}.github.io/"
CATALOG = "catalog.json"
SITEMAPS = ("sitemap.xml", "sitemap-pages.xml")


def load_catalog(root: Path) -> dict:
    path = Path(root) / CATALOG
    if not path.is_file():
        raise ValueError("The website on GitHub has no catalog.json yet. Push the updated website first, then press Sync.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        categories = [{"name": str(c["name"]), "types": [str(t) for t in c["types"]]} for c in data["categories"]]
        projects = [normalize(p, new_project(check_slug(p["repo"]))) for p in data["projects"]]
    except (ValueError, KeyError, TypeError) as e:
        raise ValueError(f"catalog.json on the website cannot be read: {e}") from e
    return {"categories": categories, "projects": projects}


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def rich(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(text))


def paragraphs(text: str) -> str:
    return "".join(f'<p class="t">{rich(p.strip())}</p>' for p in re.split(r"\n\s*\n", text) if p.strip())


def icon_svg(name: str) -> str:
    return f'<svg class="i " aria-hidden="true"><use href="#i-{esc(name)}"/></svg>'


def raw_url(slug: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{OWNER}/{slug}/HEAD/{quote(path)}"


class Renderer:
    def __init__(self, root: Path, catalog: dict, images: dict | None = None):
        """images maps (repo, path) to another address, used to preview pictures not uploaded yet."""
        self.root = Path(root)
        self.catalog = catalog
        self.images = images or {}
        missing = [f for f in ("projects.html", "work.html", "assets/data.js") if not (self.root / f).is_file()]
        if missing:
            raise ValueError(f"This is not the website: {', '.join(missing)} not found.")

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")

    def image(self, slug: str, path: str) -> str:
        return self.images.get((slug, path)) or raw_url(slug, path)

    def icon(self, p: dict, size: int) -> str:
        img = ""
        if p["icon"]:
            img = (f'<img class="ai" src="{esc(self.image(p["repo"], p["icon"]))}" alt="" width="{size}" '
                   f'height="{size}" onerror="this.remove()">')
        return img + icon_svg(p["symbol"])

    def render(self) -> None:
        self.projects_page()
        for p in self.catalog["projects"]:
            self.write(f"projects/{p['repo']}.html", self.project_page(p))
        keep = {f"{p['repo']}.html" for p in self.catalog["projects"]}
        for old in (self.root / "projects").glob("*.html"):
            if old.name not in keep:
                old.unlink()
        self.search_list()
        self.sitemaps()
        self.every_page()

    # ---------- projects.html ----------
    def card(self, p: dict) -> str:
        return (f'<a class="card" data-slug="{esc(p["repo"])}" data-cat="{esc(p["category"])}" data-type="{esc(p["type"])}" '
                f'href="projects/{p["repo"]}.html"><span class="ib">{self.icon(p, 40)}</span>'
                '<svg class="i go" aria-hidden="true"><use href="#i-arrow-up-right"/></svg>'
                f'<h3>{esc(p["name"])}</h3><p>{esc(p["tagline"])}</p></a>')

    def filters(self) -> str:
        def chip(attr: str, value: str, label: str, on: bool = False) -> str:
            return f'<button class="fchip{" on" if on else ""}" type="button" data-{attr}="{esc(value)}">{esc(label)}</button>'

        categories = self.catalog["categories"]
        out = ('<div class="filters" id="fcat" role="group" aria-label="Filter projects">'
               + chip("cat", "", "Everything", True) + "".join(chip("cat", c["name"], c["name"]) for c in categories) + "</div>")
        for c in categories:
            if c["types"]:
                out += (f'<div class="filters sub" data-for="{esc(c["name"])}" role="group" aria-label="Filter {esc(c["name"])}" hidden>'
                        + chip("type", "", "All", True) + "".join(chip("type", t, t) for t in c["types"]) + "</div>")
        return out

    def projects_page(self) -> None:
        s = self.read("projects.html")
        start = s.find('<div class="filters" id="fcat"')
        end = s.find('<p class="fcount')
        if start < 0 or end < start:
            raise ValueError("Could not find the filters in projects.html.")
        s = s[:start] + self.filters() + s[end:]
        cards = "".join(self.card(p) for p in self.catalog["projects"])
        s, n = re.subn(r'(<div[^>]*id="grid"[^>]*>).*?(</div>\s*</main>)',
                       lambda m: m[1] + "\n" + cards + "\n" + m[2], s, count=1, flags=re.S)
        if not n:
            raise ValueError("Could not find the project grid in projects.html.")
        self.write("projects.html", s)

    # ---------- project pages ----------
    def gallery(self, p: dict) -> str:
        shots = p["screenshots"]
        if not shots:
            return ""
        many = len(shots) > 1
        images = "".join(
            f'<img src="{esc(self.image(p["repo"], path))}" alt="Screenshot{f" {i}" if many else ""} of {esc(p["name"])}" '
            'loading="lazy" draggable="false">' for i, path in enumerate(shots, 1))
        controls = ""
        if many:
            controls = ('<button class="gbtn prev" type="button" aria-label="Previous screenshot">&#8249;</button>'
                        '<button class="gbtn next" type="button" aria-label="Next screenshot">&#8250;</button>'
                        f'<p class="gcount" aria-live="polite">1 / {len(shots)}</p>')
        focus = f' tabindex="0" aria-label="Screenshots of {esc(p["name"])}"' if many else ""
        return (f'<figure class="shot gallery{" many" if many else ""}"><div class="slides"{focus}>{images}</div>'
                f'{controls}</figure>\n')

    def downloads(self, p: dict) -> str:
        groups = ""
        for platform in PLATFORMS:
            links = ""
            for d in p["downloads"]:
                if d["platform"] != platform:
                    continue
                label = file_label(d["url"])
                keep = ""
                if d["keep_updated"] and "/releases/download/" in d["url"]:
                    keep = f' data-keep="{esc(label)}"'
                links += f'<a href="{esc(d["url"])}"{keep}><span>{esc(label)}</span></a>'
            if links:
                groups += f"<b>{platform}</b>{links}"
        out = ""
        if groups:
            out += (f'<div class="dls"><details class="dldrop"><summary class="btn pri">{icon_svg("download")}Download'
                    f' &#9662;</summary><div class="dlmenu">{groups}</div></details></div>\n')
        if p["install_notes"]:
            out += paragraphs(p["install_notes"]) + "\n"
        return out

    def head(self, s: str, p: dict) -> str:
        title = esc(f"{p['name']} — {p['tagline']}")
        text = f"{p['name']}: {p['tagline']}. {p['description']}".replace("**", "")
        summary = esc(" ".join(text.split())[:160].strip())
        url = f"{BASE}projects/{p['repo']}.html"
        s = re.sub(r"<title>.*?</title>", lambda _: f"<title>{title}</title>", s, count=1, flags=re.S)
        for attr, value in (('name="description"', summary), ('property="og:title"', title),
                            ('property="og:description"', summary), ('property="og:url"', url)):
            s = re.sub(rf'(<meta {attr} content=")[^"]*', lambda m: m[1] + value, s, count=1)
        return re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m[1] + url, s, count=1)

    def project_page(self, p: dict) -> str:
        """Builds the page inside the header and footer of work.html, so it follows the site's design."""
        shell = self.read("work.html")
        top = shell[:shell.index("<main")]
        bottom = shell[shell.index("</main>") + 7:]

        def deeper(part: str) -> str:
            part = part.replace('data-root=""', 'data-root="../"').replace(" aria-current=page", "")
            part = re.sub(r'(href|src)="(?!https?:|mailto:|#|\.\./)([^"]+)"', r'\1="../\2"', part)
            return part.replace('href="../projects.html"', 'href="../projects.html" aria-current=page')

        chips = "".join(f"<li>{esc(t)}</li>" for t in p["tags"])
        get = self.downloads(p)
        main = (
            f'<main id="main" class="w">\n<a class="back" href="../projects.html">{icon_svg("arrow-left")}All projects</a>\n'
            f'<div class="ph"><span class="ib big">{self.icon(p, 56)}</span>'
            f'<div><h1>{esc(p["name"])}</h1><p class="lead">{esc(p["tagline"])}</p></div></div>\n'
            f'<ul class="chips">{chips}</ul>\n{self.gallery(p)}{paragraphs(p["description"])}\n'
            f'<h2>{icon_svg("download")}Get it</h2>\n{get}'
            f'<a class="btn" href="https://github.com/{OWNER}/{p["repo"]}">{icon_svg("github")}View on GitHub'
            f'{icon_svg("arrow-up-right")}</a>\n</main>')
        return self.head(deeper(top), p) + main + deeper(bottom)

    # ---------- search, sitemaps, shared parts ----------
    def search_list(self) -> None:
        s = self.read("assets/data.js").strip()
        items = json.loads(s[s.index("["):s.rindex("]") + 1])
        projects = [{"t": p["name"], "u": f"projects/{p['repo']}.html", "d": p["tagline"], "g": "Projects",
                     "i": p["symbol"], "p": self.image(p["repo"], p["icon"]) if p["icon"] else "", "c": p["category"]}
                    for p in self.catalog["projects"]]
        items = projects + [x for x in items if x.get("g") != "Projects"]
        self.write("assets/data.js", "const SITE=" + json.dumps(items, ensure_ascii=False).replace("</", "<\\/") + ";")

    def sitemaps(self) -> None:
        urls = "".join(f"<url><loc>{BASE}projects/{p['repo']}.html</loc></url>" for p in self.catalog["projects"])
        for name in SITEMAPS:
            if (self.root / name).is_file():
                s = re.sub(rf"<url><loc>{re.escape(BASE)}projects/[^<]*</loc>.*?</url>", "", self.read(name), flags=re.S)
                self.write(name, s.replace("</urlset>", urls + "</urlset>"))

    def every_page(self) -> None:
        """Search filter buttons, and a new address for the search list so browsers do not use an old copy."""
        chips = '<button class="fchip on" type="button" data-c="">Everything</button>' + "".join(
            f'<button class="fchip" type="button" data-c="{esc(n)}">{esc(n)}</button>'
            for n in [c["name"] for c in self.catalog["categories"]] + ["Pages"])
        stamp = hashlib.sha1((self.root / "assets/data.js").read_bytes()).hexdigest()[:8]
        for f in [*self.root.glob("*.html"), *self.root.glob("projects/*.html")]:
            s = f.read_text(encoding="utf-8")
            t = re.sub(r'(<div class="filters scope" id="fscope"[^>]*>).*?(</div>)', lambda m: m[1] + chips + m[2], s,
                       count=1, flags=re.S)
            t = re.sub(r"(assets/data\.js)(\?v=\w+)?", rf"\1?v={stamp}", t)
            if t != s:
                f.write_text(t, encoding="utf-8")
