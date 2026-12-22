"""Everything that talks to GitHub, through the gh command line tool, and to git."""
from __future__ import annotations

import base64
import json
import os
import subprocess
from pathlib import Path
from urllib.parse import quote

from .model import OWNER, STORE, check_slug, own_image, safe_path


class GitHubError(RuntimeError):
    pass


class NotFound(GitHubError):
    pass


def run(args: list[str], cwd: Path | None = None, stdin: str | None = None) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"}
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=180, env=env, input=stdin)
    except FileNotFoundError as e:
        raise GitHubError(f"{args[0]} is not installed.") from e
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GitHubError(f"Could not run {args[0]}: {e}") from e
    if r.returncode:
        message = (r.stderr or r.stdout).strip() or f"{args[0]} failed"
        if "HTTP 404" in message:
            raise NotFound(message)
        if "gh auth login" in message:
            message = "GitHub CLI is not signed in. Run: gh auth login"
        raise GitHubError(message)
    return r.stdout


class GitHub:
    site_url = f"https://github.com/{OWNER}/{OWNER}.github.io.git"

    def api(self, path: str, method: str = "GET", body: dict | None = None):
        args = ["gh", "api", "-X", method, path]
        if body is not None:
            args += ["--input", "-"]
        out = run(args, stdin=None if body is None else json.dumps(body))
        return json.loads(out) if out.strip() else {}

    def repo(self, slug: str) -> dict:
        return self.api(f"repos/{OWNER}/{check_slug(slug)}")

    def _contents(self, slug: str, path: str):
        if not safe_path(path):
            raise GitHubError(f"Not a file path inside the repository: {path}")
        try:
            return self.api(f"repos/{OWNER}/{check_slug(slug)}/contents/{quote(path)}")
        except NotFound:
            return None

    def sha(self, slug: str, path: str) -> str | None:
        found = self._contents(slug, path)
        return found["sha"] if isinstance(found, dict) else None

    def get(self, slug: str, path: str) -> tuple[bytes, str] | None:
        found = self._contents(slug, path)
        if not isinstance(found, dict):
            return None
        if found.get("encoding") != "base64":  # files over 1 MB come from the blob address
            blob = self.api(f"repos/{OWNER}/{slug}/git/blobs/{found['sha']}")
            return base64.b64decode(blob["content"]), found["sha"]
        return base64.b64decode(found["content"]), found["sha"]

    def files(self, slug: str, folder: str) -> list[str]:
        found = self._contents(slug, folder)
        return sorted(f["path"] for f in found if f["type"] == "file") if isinstance(found, list) else []

    def put(self, slug: str, path: str, content: bytes, message: str) -> str:
        """Writes one file, only the ones Pagesmith owns or the README, and returns its new sha."""
        if not (own_image(path) or path in (STORE, "README.md")):
            raise GitHubError(f"Pagesmith does not write {path}.")
        old = self.get(slug, path)
        if old and old[0] == content:
            return old[1]  # unchanged, so no empty commit
        body = {"message": message, "content": base64.b64encode(content).decode()}
        if old:
            body["sha"] = old[1]
        return self.api(f"repos/{OWNER}/{slug}/contents/{quote(path)}", "PUT", body)["content"]["sha"]

    def delete(self, slug: str, path: str, message: str) -> None:
        if not (own_image(path) or path == ".github/screenshot.png"):
            raise GitHubError(f"Pagesmith does not delete {path}.")
        sha = self.sha(slug, path)
        if sha:
            self.api(f"repos/{OWNER}/{slug}/contents/{quote(path)}", "DELETE", {"message": message, "sha": sha})

    def release_assets(self, slug: str) -> list[dict]:
        try:
            found = self.api(f"repos/{OWNER}/{check_slug(slug)}/releases/latest")
        except NotFound:
            return []
        return [{"name": a["name"], "url": a["browser_download_url"]} for a in found.get("assets", [])]
