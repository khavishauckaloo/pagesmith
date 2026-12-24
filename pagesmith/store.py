"""Pagesmith's memory: unpublished changes, syncing with GitHub and publishing.

The clone of the website is only ever a copy of GitHub. Everything you have changed but not yet
published lives in state.json, so a sync can never overwrite it.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from copy import deepcopy
from pathlib import Path

from . import site
from .github import GitHub, GitHubError, NotFound, run
from .model import (ICON_PATH, IMAGE_EXT, OLD_SHOT, OWNER, PLATFORMS, RESERVED, SHOT_DIR, STORE,
                    new_project, normalize, own_image, parse_repo, store_data, validate)

EMPTY = {"changes": {}, "base": {}, "removed": [], "categories": None, "categories_base": None,
         "seen": {}, "missing": {}, "unresolved": []}


class Quiet:
    """Progress nobody is watching: the window shows its own "Working…" instead."""

    def step(self, doing: str, done: str) -> None:
        pass

    def fail(self) -> None:
        pass


class Store:
    progress = Quiet()  # the command line replaces it to show each step

    def __init__(self, data_dir: Path, clone: Path, github: GitHub | None = None):
        self.dir = Path(data_dir)
        self.clone = Path(clone)
        self.github = github or GitHub()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state = deepcopy(EMPTY)
        path = self.dir / "state.json"
        if path.is_file():
            try:
                self.state.update(json.loads(path.read_text(encoding="utf-8")))
            except ValueError as e:
                raise ValueError(f"Pagesmith's saved state is damaged ({path}): {e}") from e

    def save_state(self) -> None:
        path = self.dir / "state.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        temp.replace(path)

    # ---------- what you see ----------
    def ready(self) -> bool:
        return (self.clone / site.CATALOG).is_file()

    def remote(self) -> dict:
        return site.load_catalog(self.clone)

    def categories(self) -> list[dict]:
        return deepcopy(self.state["categories"] if self.state["categories"] is not None else self.remote()["categories"])

    def projects(self) -> list[dict]:
        """The website's projects with your unpublished changes on top."""
        removed, changes = set(self.state["removed"]), self.state["changes"]
        out, seen = [], set()
        for p in self.remote()["projects"]:
            seen.add(p["repo"])
            if p["repo"] not in removed:
                out.append(changes[p["repo"]]["data"] if p["repo"] in changes else p)
        out += [c["data"] for slug, c in changes.items() if slug not in seen]
        return deepcopy(out)

    def project(self, slug: str) -> dict:
        found = next((p for p in self.projects() if p["repo"] == slug), None)
        if not found:
            raise ValueError(f"{slug} is not on the website.")
        return found

    def catalog(self) -> dict:
        return {"categories": self.categories(), "projects": self.projects()}

    def pending(self) -> bool:
        return bool(self.state["changes"] or self.state["removed"] or self.state["categories"] is not None)

    def suggested_message(self) -> str:
        if not self.ready():
            return ""
        live = {p["repo"]: p for p in self.remote()["projects"]}
        names = lambda items: ", ".join(items)
        added = [c["data"]["name"] for s, c in self.state["changes"].items() if s not in live]
        updated = [c["data"]["name"] for s, c in self.state["changes"].items() if s in live]
        removed = [live[s]["name"] for s in self.state["removed"] if s in live]
        parts = [f"{verb} {names(items)}" for verb, items in
                 (("Add", added), ("Update", updated), ("Remove", removed)) if items]
        if self.state["categories"] is not None:
            parts.append("Update categories")
        return "; ".join(parts)

    # ---------- pictures ----------
    def _change(self, slug: str) -> dict:
        """The unpublished entry for a project, created from what the website shows now."""
        if slug not in self.state["changes"]:
            live = next((p for p in self.remote()["projects"] if p["repo"] == slug), None)
            self.state["base"][slug] = live
            self.state["changes"][slug] = {"data": deepcopy(live) or new_project(slug), "uploads": {}, "deletes": []}
        return self.state["changes"][slug]

    def picture(self, slug: str, path: str) -> Path:
        """A local copy of a picture, downloaded the first time it is needed."""
        local = self.state["changes"].get(slug, {}).get("uploads", {}).get(path)
        if local:
            return Path(local)
        cached = self.dir / "cache" / slug / path
        if not cached.is_file():
            found = self.github.get(slug, path)
            if not found:
                raise NotFound(f"{slug}/{path} is not on GitHub.")
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(found[0])
        return cached

    def has_picture(self, slug: str, path: str) -> bool:
        """Whether a picture can be shown without downloading it."""
        uploads = self.state["changes"].get(slug, {}).get("uploads", {})
        return path in uploads or (self.dir / "cache" / slug / path).is_file()

    def staged_path(self, slug: str, path: str) -> Path:
        folder = self.dir / "staged" / slug
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{time.time_ns()}-{Path(path).name}"

    def shot_name(self, source: str, taken: list[str]) -> str:
        stem = re.sub(r"[^a-z0-9]+", "-", Path(source).stem.lower()).strip("-") or "screenshot"
        name, i = f"{SHOT_DIR}/{stem}.png", 2
        while name in taken:
            name, i = f"{SHOT_DIR}/{stem}-{i}.png", i + 1
        return name

    # ---------- editing ----------
    def save(self, data: dict, uploads: dict[str, bytes] | None = None, deletes: list[str] | None = None) -> None:
        """Keeps a project's form, new pictures and removed pictures until Publish."""
        slug = data["repo"]
        validate(data, self.categories())
        new_entry = slug not in self.state["changes"]
        change = self._change(slug)
        change["data"] = deepcopy(data)
        for path in deletes or []:
            if own_image(path):
                change["uploads"].pop(path, None)
                if path not in change["deletes"]:
                    change["deletes"].append(path)
        for path, content in (uploads or {}).items():
            if not own_image(path):
                raise ValueError(f"Pagesmith only writes pictures inside .github, not {path}.")
            target = self.staged_path(slug, path)
            target.write_bytes(content)
            change["uploads"][path] = str(target)
            if path in change["deletes"]:
                change["deletes"].remove(path)
        if new_entry and not change["uploads"] and not change["deletes"] and data == self.state["base"][slug]:
            del self.state["changes"][slug], self.state["base"][slug]  # saved without changing anything
        self.save_state()

    def add(self, link: str) -> str:
        """Reads a repository for the first time and keeps what it holds."""
        slug = parse_repo(link)
        self.progress.step(f"Finding {OWNER}/{slug}", f"Found {OWNER}/{slug}")
        if any(p["repo"].lower() == slug.lower() for p in self.projects()):
            raise ValueError(f"{slug} is already on the website. Select it in the list.")
        try:
            info = self.github.repo(slug)
        except NotFound:
            raise ValueError(f"GitHub has no repository {OWNER}/{slug}. Create it first, then add it here.") from None
        slug = info["name"]
        if info["owner"]["login"].lower() != OWNER.lower():
            raise ValueError("Only your own repositories can be added.")
        if info.get("fork"):
            raise ValueError(f"{slug} is a fork of someone else's project, so it is not added.")
        if info.get("private"):
            raise ValueError(f"{slug} is private. Visitors could not open it, so make it public first.")
        categories = self.categories()
        data = new_project(slug)
        about = (info.get("description") or "").strip()
        data.update(name=slug.replace("_", " ").replace("-", " ").title(), tagline=about.rstrip("."), description=about,
                    tags=[info["language"]] if info.get("language") else [],
                    category=categories[0]["name"] if categories else "")
        self.progress.step(f"Reading {STORE}", f"Read {STORE}")
        stored = self.github.get(slug, STORE)
        sha = None
        if stored:
            sha = stored[1]
            data = normalize(self._parse(slug, stored[0]), data)
        self.progress.step("Looking for the icon and screenshots", "Looked for the icon and screenshots")
        if not data["icon"] and self.github.sha(slug, ICON_PATH):
            data["icon"] = ICON_PATH
        if not data["screenshots"]:
            data["screenshots"] = [f for f in self.github.files(slug, SHOT_DIR) if f.lower().endswith(IMAGE_EXT)]
        if not data["screenshots"] and self.github.sha(slug, OLD_SHOT):
            data["screenshots"] = [OLD_SHOT]
        self._ensure_category(data)
        if slug in self.state["removed"]:
            self.state["removed"].remove(slug)
        change = self._change(slug)
        change["data"] = data
        self.state["seen"][slug] = sha
        self.state["missing"].pop(slug, None)
        self.save_state()
        return slug

    def _parse(self, slug: str, content: bytes) -> dict:
        try:
            data = json.loads(content)
        except ValueError as e:
            raise ValueError(f"{slug}/{STORE} is not valid JSON: {e}") from e
        if not isinstance(data, dict):
            raise ValueError(f"{slug}/{STORE} must hold an object.")
        return data

    def remove(self, slugs: list[str]) -> None:
        """Takes projects off the website. Their repositories are not touched."""
        live = {p["repo"] for p in self.remote()["projects"]}
        for slug in slugs:
            self.state["changes"].pop(slug, None)
            self.state["base"].pop(slug, None)
            self.state["missing"].pop(slug, None)
            self.state["seen"].pop(slug, None)
            if slug in live and slug not in self.state["removed"]:
                self.state["removed"].append(slug)
        self.save_state()

    def move_old_screenshot(self, slug: str) -> None:
        """Moves .github/screenshot.png into .github/app/ and repoints the README."""
        self.progress.step(f"Reading {OLD_SHOT}", f"Read {OLD_SHOT}")
        old = self.github.get(slug, OLD_SHOT)
        if not old:
            raise ValueError(f"{slug} has no {OLD_SHOT} to move.")
        target, i = f"{SHOT_DIR}/screenshot.png", 2
        while (there := self.github.get(slug, target)) and there[0] != old[0]:
            target, i = f"{SHOT_DIR}/screenshot-{i}.png", i + 1
        self.progress.step(f"Copying it to {target}", f"Copied to {target}")
        self.github.put(slug, target, old[0], "Move screenshot into .github/app")
        readme = self.github.get(slug, "README.md")
        if readme and OLD_SHOT.encode() in readme[0]:
            self.progress.step("Updating the README", "README points at the new place")
            self.github.put(slug, "README.md", readme[0].replace(OLD_SHOT.encode(), target.encode()),
                            "Point README at the moved screenshot")
        self.progress.step("Removing the old file", "Old file removed")
        self.github.delete(slug, OLD_SHOT, "Move screenshot into .github/app")
        data = self.project(slug)
        shots = [target if s == OLD_SHOT else s for s in data["screenshots"]]
        data["screenshots"] = list(dict.fromkeys(shots if target in shots else shots + [target]))
        self._change(slug)["data"] = data
        self.save_state()

    def fill_downloads(self, slug: str) -> list[dict]:
        """One entry for each installer in the latest release, sorted into platforms."""
        rules = (("Windows", r"\.(exe|msi|msix)$|(windows|win32|win64|[-_.]win(?=[-_.])).*\.(zip|7z)$"),
                 ("macOS", r"\.(dmg|pkg)$|(macos|darwin|osx|[-_.]mac(?=[-_.])).*\.(zip|tar\.gz|tgz)$"),
                 ("Linux", r"\.(appimage|deb|rpm|flatpak|snap)$|linux.*\.(zip|tar\.gz|tar\.xz|tgz)$"))
        assets = self.github.release_assets(slug)
        if not assets:
            raise ValueError(f"{slug} has no files in a latest release. Add links by hand instead.")
        found = [{"platform": name, "url": a["url"], "keep_updated": True}
                 for name, rule in rules for a in assets if re.search(rule, a["name"], re.I)]
        if not found:
            raise ValueError("The latest release has files, but none that look like an installer. Add links by hand.")
        return sorted(found, key=lambda d: PLATFORMS.index(d["platform"]))

    # ---------- categories and types ----------
    def _set_categories(self, categories: list[dict], projects: list[dict] = ()) -> None:
        if self.state["categories"] is None:
            self.state["categories_base"] = self.remote()["categories"]
        self.state["categories"] = categories
        for data in projects:
            self._change(data["repo"])["data"] = data
        if categories == self.remote()["categories"]:  # back to what the website has
            self.state.update(categories=None, categories_base=None)
        self.save_state()

    def _ensure_category(self, data: dict) -> None:
        """Adds a category or type named in a project-store.json that the website does not have yet."""
        if not data["category"]:
            return
        categories = self.categories()
        found = next((c for c in categories if c["name"].lower() == data["category"].lower()), None)
        changed = False
        if not found:
            found = {"name": data["category"], "types": []}
            categories.append(found)
            changed = True
        data["category"] = found["name"]
        if data["type"]:
            match = next((t for t in found["types"] if t.lower() == data["type"].lower()), None)
            if match:
                data["type"] = match
            else:
                found["types"].append(data["type"])
                changed = True
        if changed:
            self._set_categories(categories)

    @staticmethod
    def _name(name: str, taken: list[str]) -> str:
        name = " ".join(name.split())
        if not name or len(name) > 40:
            raise ValueError("A name needs 1 to 40 characters.")
        if name.lower() in RESERVED:
            raise ValueError(f"{name} is already used by the website itself.")
        if name.lower() in (t.lower() for t in taken):
            raise ValueError(f"{name} already exists.")
        return name

    def _category(self, categories: list[dict], name: str) -> dict:
        found = next((c for c in categories if c["name"] == name), None)
        if not found:
            raise ValueError("Choose a category first.")
        return found

    def add_category(self, name: str) -> None:
        categories = self.categories()
        categories.append({"name": self._name(name, [c["name"] for c in categories]), "types": []})
        self._set_categories(categories)

    def rename_category(self, old: str, new: str) -> None:
        categories = self.categories()
        found = self._category(categories, old)
        found["name"] = self._name(new, [c["name"] for c in categories if c is not found])
        moved = [dict(p, category=found["name"]) for p in self.projects() if p["category"] == old]
        self._set_categories(categories, moved)

    def delete_category(self, name: str) -> None:
        categories = self.categories()
        self._category(categories, name)
        used = [p["name"] for p in self.projects() if p["category"] == name]
        if used:
            raise ValueError(f"Move these projects to another category first: {', '.join(used)}.")
        if len(categories) == 1:
            raise ValueError("The website needs at least one category.")
        self._set_categories([c for c in categories if c["name"] != name])

    def add_type(self, category: str, name: str) -> None:
        categories = self.categories()
        found = self._category(categories, category)
        found["types"].append(self._name(name, found["types"]))
        self._set_categories(categories)

    def rename_type(self, category: str, old: str, new: str) -> None:
        categories = self.categories()
        found = self._category(categories, category)
        if old not in found["types"]:
            raise ValueError("Choose a type first.")
        new = self._name(new, [t for t in found["types"] if t != old])
        found["types"][found["types"].index(old)] = new
        moved = [dict(p, type=new) for p in self.projects() if p["category"] == category and p["type"] == old]
        self._set_categories(categories, moved)

    def delete_type(self, category: str, name: str) -> None:
        categories = self.categories()
        found = self._category(categories, category)
        if name not in found["types"]:
            raise ValueError("Choose a type first.")
        used = [p["name"] for p in self.projects() if p["category"] == category and p["type"] == name]
        if used:
            raise ValueError(f"Move these projects to another type first: {', '.join(used)}.")
        found["types"].remove(name)
        self._set_categories(categories)

    # ---------- the website's clone ----------
    def git(self, *args: str) -> str:
        return run(["git", *args], self.clone)

    def pull(self) -> str:
        """Makes the clone an exact copy of the website on GitHub."""
        note = ""
        if not (self.clone / ".git").is_dir():
            if self.clone.exists() and any(self.clone.iterdir()):
                raise GitHubError(f"{self.clone} exists but is not a clone of the website. Move it away, then Sync.")
            run(["git", "clone", self.github.site_url, str(self.clone)])
        elif self.git("status", "--porcelain").strip():
            # Someone edited the clone by hand: keep that work on a branch before replacing it.
            branch = f"pagesmith-backup-{int(time.time())}"
            self.git("checkout", "-b", branch)
            self.git("add", "-A")
            self.git("commit", "-m", "Backup of edits found in the clone")
            self.git("checkout", "main")
            note = f" Edits found in {self.clone} were saved on the branch {branch}."
        self.git("fetch", "origin", "main")
        if not note and self.git("rev-list", "origin/main..HEAD").strip():  # commits GitHub does not have
            branch = f"pagesmith-backup-{int(time.time())}"
            self.git("branch", branch, "HEAD")
            note = f" Older commits in {self.clone} were kept on the branch {branch}."
        self.git("reset", "--hard", "origin/main")
        self.git("clean", "-fd")
        return note

    # ---------- sync ----------
    def sync(self) -> dict:
        """Takes GitHub's version of the website and of each project-store.json.

        Returns {"message", "conflicts": [...], "missing": {...}, "errors": [...]}.
        """
        self.progress.step("Getting the website from GitHub", "Website is up to date")
        note = self.pull()
        live = {p["repo"]: p for p in self.remote()["projects"]}
        shutil.rmtree(self.dir / "cache", ignore_errors=True)
        conflicts, errors, updated = [], [], []
        self.state["removed"] = [s for s in self.state["removed"] if s in live]
        self.state["unresolved"] = []

        if self.state["categories"] is not None:
            remote = self.remote()["categories"]
            if remote == self.state["categories"]:
                self.state["categories"] = None
            elif remote != self.state["categories_base"]:
                conflicts.append({"kind": "categories", "theirs": remote})

        for p in self.projects():
            slug = p["repo"]
            self.progress.step(f"Checking {slug}", f"Checked {slug}")
            try:
                info = self.github.repo(slug)
                if info.get("private"):
                    self.state["missing"][slug] = "The repository is private now."
                    self.progress.fail()
                    continue
                self.state["missing"].pop(slug, None)
                stored = self.github.get(slug, STORE)
                change = self.state["changes"].get(slug)
                sha = stored[1] if stored else None
                theirs = normalize(self._parse(slug, stored[0]), p) if stored else None
                if change:
                    base, now = self.state["base"].get(slug), live.get(slug)
                    repo_moved = stored and sha != self.state["seen"].get(slug) and theirs != p
                    site_moved = now != base and now != p  # changed or removed from elsewhere
                    if repo_moved or site_moved:
                        conflicts.append({"kind": "project", "slug": slug, "sha": sha,
                                          "theirs": theirs if repo_moved else now})
                        continue
                elif stored and sha != self.state["seen"].get(slug) and theirs != p:
                    self._ensure_category(theirs)
                    self._change(slug)["data"] = theirs
                    updated.append(theirs["name"])
                self.state["seen"][slug] = sha
                if not p["screenshots"] and slug not in self.state["changes"]:  # pushed by hand
                    found = [f for f in self.github.files(slug, SHOT_DIR) if f.lower().endswith(IMAGE_EXT)]
                    if found:
                        self._change(slug)["data"] = dict(p, screenshots=found)
                        updated.append(p["name"])
            except NotFound:
                self.state["missing"][slug] = "The repository was deleted or renamed."
                self.progress.fail()
            except (GitHubError, ValueError) as e:
                errors.append(f"{slug}: {e}")
                self.progress.fail()
        listed = {p["repo"] for p in self.projects()}
        self.state["missing"] = {s: r for s, r in self.state["missing"].items() if s in listed}
        self.state["unresolved"] = [c.get("slug", "categories") for c in conflicts]
        self.save_state()
        message = "Synced with GitHub." + note
        if updated:
            message += f" New details from the repositories: {', '.join(updated)}. Publish to show them on the website."
        return {"message": message, "conflicts": conflicts, "missing": dict(self.state["missing"]), "errors": errors}

    def resolve(self, conflict: dict, keep_mine: bool) -> None:
        """Settles something that changed both here and on GitHub."""
        key = conflict.get("slug", "categories")
        self.state["unresolved"] = [k for k in self.state["unresolved"] if k != key]
        if conflict["kind"] == "categories":
            if keep_mine:
                self.state["categories_base"] = conflict["theirs"]
            else:
                self.state["categories"] = None
        else:
            slug = conflict["slug"]
            live = next((p for p in self.remote()["projects"] if p["repo"] == slug), None)
            self.state["seen"][slug] = conflict["sha"]
            self.state["base"][slug] = live
            if not keep_mine:
                self.state["changes"].pop(slug, None)
                theirs = conflict["theirs"]  # None when it was removed from the website
                if theirs:
                    self._ensure_category(theirs)
                if theirs and theirs != live:
                    self._change(slug)["data"] = theirs
        self.save_state()

    # ---------- publish ----------
    def check_site_unchanged(self) -> None:
        """Stops a publish from silently overwriting a change made to the website from elsewhere."""
        remote = self.remote()
        live = {p["repo"]: p for p in remote["projects"]}
        for slug, change in self.state["changes"].items():
            base, now = self.state["base"].get(slug), live.get(slug)
            if now != base and now != change["data"]:
                raise ValueError(f"{slug} changed on the website. Press Sync first.")
        mine = self.state["categories"]
        if mine is not None and remote["categories"] not in (mine, self.state["categories_base"]):
            raise ValueError("The categories changed on the website. Press Sync first.")

    def check_publish(self) -> None:
        categories = self.categories()
        for p in self.projects():
            try:
                validate(p, categories)
            except ValueError as e:
                raise ValueError(f"{p['repo']}: {e}") from e

    def publish(self, message: str) -> dict:
        """Sends your changes: pictures and project-store.json to the projects, then the website."""
        message = message.strip()
        if not message:
            raise ValueError("Write a commit message first.")
        if not self.pending():
            raise ValueError("There is nothing to publish.")
        self.progress.step("Getting the latest website", "Got the latest website")
        self.pull()
        self.progress.step("Checking nothing changed elsewhere", "Nothing changed elsewhere, and every project is valid")
        if self.state["unresolved"]:
            raise ValueError("Something changed both here and on GitHub. Press Sync and choose which version to keep.")
        self.check_site_unchanged()
        self.check_publish()
        writable = {s: c for s, c in self.state["changes"].items() if s not in self.state["missing"]}

        for slug, change in writable.items():  # look before writing anything
            if self.github.sha(slug, STORE) != self.state["seen"].get(slug):
                raise ValueError(f"{slug}/{STORE} changed on GitHub. Press Sync first.")
        for slug, change in writable.items():
            for path, local in change["uploads"].items():
                self.progress.step(f"Uploading {slug}/{path}", f"Uploaded {slug}/{path}")
                self.github.put(slug, path, Path(local).read_bytes(), f"Update {path.rsplit('/', 1)[-1]}")
            text = json.dumps(store_data(change["data"]), indent=2, ensure_ascii=False) + "\n"
            self.progress.step(f"Writing {slug}/{STORE}", f"Wrote {slug}/{STORE}")
            self.state["seen"][slug] = self.github.put(slug, STORE, text.encode(), f"Update {STORE}")
            self.save_state()

        self.progress.step("Building the pages", "Built the pages")
        catalog = self.catalog()
        (self.clone / site.CATALOG).write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        try:
            site.Renderer(self.clone, catalog).render()
            self.git("add", "-A")
            changed = bool(self.git("status", "--porcelain").strip())
            if changed:
                self.progress.step("Committing and pushing the website", "Committed and pushed the website")
                self.git("commit", "-m", message)
                self.git("push", "origin", "HEAD:main")
        except GitHubError as e:
            self.git("reset", "--hard", "origin/main")
            self.git("clean", "-fd")
            hint = " Press Sync, then Publish again." if "rejected" in str(e) else ""
            raise GitHubError(f"The website was not updated: {e}{hint}") from e
        except BaseException:  # including Ctrl-C
            self.git("reset", "--hard", "HEAD")
            self.git("clean", "-fd")
            raise

        warnings = [f"{s} is missing on GitHub, so only the website was updated."
                    for s in self.state["changes"] if s in self.state["missing"]]
        for slug, change in writable.items():
            for path in change["deletes"]:
                self.progress.step(f"Deleting {slug}/{path}", f"Deleted {slug}/{path}")
                try:
                    self.github.delete(slug, path, f"Remove {path.rsplit('/', 1)[-1]}")
                except GitHubError as e:
                    warnings.append(f"Could not delete {slug}/{path}: {e}")
                    self.progress.fail()
        self.state.update(changes={}, base={}, removed=[], categories=None, categories_base=None)
        shutil.rmtree(self.dir / "staged", ignore_errors=True)
        shutil.rmtree(self.dir / "cache", ignore_errors=True)
        self.save_state()
        done = ("Published. The website updates in a few minutes." if changed
                else "Published to the project repositories. The website's pages did not need to change.")
        return {"message": done, "warnings": warnings}

    # ---------- preview ----------
    def preview(self, slug: str | None = None) -> Path:
        """Builds the website with your unpublished changes in a separate folder."""
        self.check_publish()
        target = self.dir / "preview"
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(self.clone, target, ignore=shutil.ignore_patterns(".git"))
        images = {(s, path): Path(local).as_uri()
                  for s, c in self.state["changes"].items() for path, local in c["uploads"].items()}
        site.Renderer(target, self.catalog(), images).render()
        return target / (f"projects/{slug}.html" if slug else "projects.html")
