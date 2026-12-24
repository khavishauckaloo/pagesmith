"""What a project is: the data kept in catalog.json and in each project-store.json."""
from __future__ import annotations

import re
from urllib.parse import unquote, urlparse

OWNER = "khavishauckaloo"
PLATFORMS = ("Windows", "macOS", "Linux")
SYMBOLS = ["code", "terminal", "clipboard", "clock", "mic", "lock", "camera", "box", "eye-off",
           "zap", "globe", "server", "layout", "layers", "book"]
STORE = "project-store.json"
ICON_PATH = ".github/icon.png"
SHOT_DIR = ".github/app"
OLD_SHOT = ".github/screenshot.png"
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
RESERVED = {"everything", "all", "pages"}


def split_tags(text: str) -> list[str]:
    """Tags are separated by semicolons or commas. A comma inside a number, as in 2,418, stays."""
    return [t.strip() for t in re.split(r";|,(?!(?<=\d,)\d{3}\b)", text) if t.strip()]


def check_slug(slug: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", slug or ""):
        raise ValueError("The repository name may only use letters, numbers, dots, dashes and underscores.")
    return slug


def parse_repo(text: str) -> str:
    """Accepts a name, owner/name or a GitHub link, and only for your own repositories."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Paste the link or the name of one of your repositories.")
    link = True
    if "://" in text or text.lower().startswith(("github.com/", "www.github.com/")):
        url = urlparse(text if "://" in text else "https://" + text)
        if url.netloc.lower() not in ("github.com", "www.github.com"):
            raise ValueError("That is not a GitHub link.")
        parts = [p for p in url.path.split("/") if p]
    elif text.startswith("git@github.com:"):
        parts = text.split(":", 1)[1].split("/")
    else:
        link, parts = False, text.strip("/").split("/")
    if len(parts) == 1 and not link:  # a bare name is one of yours
        parts = [OWNER, parts[0]]
    if len(parts) < 2:
        raise ValueError("That link does not point to a repository.")
    owner, name = parts[0], parts[1].removesuffix(".git")
    if owner.lower() != OWNER.lower():
        raise ValueError(f"Only your own repositories can be added ({OWNER}), not {owner}'s.")
    return check_slug(name)


def safe_path(path) -> bool:
    """A file inside the repository, not a web address or a way out of it."""
    return (isinstance(path, str) and bool(path) and not path.startswith("/") and "://" not in path
            and "\\" not in path and ".." not in path.split("/"))


def own_image(path: str) -> bool:
    """The only image files Pagesmith may write or delete in a project repository."""
    return safe_path(path) and (path == ICON_PATH or path.startswith(SHOT_DIR + "/"))


def web_link(url) -> bool:
    if not isinstance(url, str) or any(c.isspace() for c in url):
        return False
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(parsed.netloc)


def file_label(url: str) -> str:
    path = urlparse(url).path.rstrip("/")
    if path.endswith("/releases/latest"):
        return "Latest release"
    return unquote(path.rsplit("/", 1)[-1]) or urlparse(url).netloc


def new_project(slug: str) -> dict:
    return {"repo": slug, "name": "", "tagline": "", "description": "", "tags": [], "category": "",
            "type": "", "symbol": "code", "install_notes": "", "downloads": [], "icon": "", "screenshots": []}


def normalize(data: dict, fallback: dict) -> dict:
    """fallback with every valid value from a project-store.json applied. Bad values are ignored."""
    out = dict(fallback)
    if not isinstance(data, dict):
        return out
    for key in ("name", "tagline", "description", "category", "type", "install_notes"):
        if isinstance(data.get(key), str):
            out[key] = data[key].strip()
    if isinstance(data.get("symbol"), str) and re.fullmatch(r"[\w-]+", data["symbol"]):
        out["symbol"] = data["symbol"]
    if isinstance(data.get("tags"), list):
        out["tags"] = [str(t).strip() for t in data["tags"] if str(t).strip()]
    if isinstance(data.get("downloads"), list):
        out["downloads"] = [
            {"platform": d["platform"], "url": d["url"], "keep_updated": bool(d.get("keep_updated"))}
            for d in data["downloads"]
            if isinstance(d, dict) and d.get("platform") in PLATFORMS and web_link(d.get("url"))]
    if data.get("icon") == "" or safe_path(data.get("icon")):
        out["icon"] = data["icon"]
    shots = data.get("screenshots")
    if shots is None and safe_path(data.get("screenshot")):  # the older format
        shots = [data["screenshot"]]
    if isinstance(shots, list):
        out["screenshots"] = list(dict.fromkeys(s for s in shots if safe_path(s)))
    return out


def validate(project: dict, categories: list[dict]) -> None:
    if not project["name"].strip() or not project["tagline"].strip():
        raise ValueError("A title and a tagline are required.")
    category = next((c for c in categories if c["name"] == project["category"]), None)
    if not category:
        raise ValueError("Choose a category.")
    if project["type"] and project["type"] not in category["types"]:
        raise ValueError(f"{project['type']} is not a type of {category['name']}.")
    for d in project["downloads"]:
        if d["platform"] not in PLATFORMS or not web_link(d["url"]):
            raise ValueError(f"Download links must start with https:// ({d.get('url') or 'empty link'}).")


def store_data(project: dict) -> dict:
    """What goes into project-store.json: everything except the repository's own name."""
    return {k: v for k, v in project.items() if k != "repo"}
