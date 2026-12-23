"""A stand-in for GitHub: a real local git repository for the website, a dictionary for the project repositories."""
import hashlib
import subprocess

from pagesmith import model
from pagesmith.github import GitHub, NotFound

SHELL = ('<html data-root=""><head><title>x</title><meta name="description" content=""><link rel="canonical" href="">'
         '<meta property="og:title" content=""><meta property="og:description" content=""><meta property="og:url" content="">'
         '</head><body><a href="index.html">h</a><a href="projects.html">p</a><main id="main">{}</main>'
         '<div class="filters scope" id="fscope"></div><script src="assets/data.js?v=1"></script></body></html>')


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True)


class FakeGitHub(GitHub):
    """Only the network calls are replaced; put() and delete() keep their real rules."""

    def __init__(self, site_url):
        self.site_url = site_url
        self.repos = {}
        self.assets = {}

    def add_repo(self, name, files=None, **info):
        self.repos[name] = {"info": {"name": name, "owner": {"login": model.OWNER}, "description": f"{name} does things.",
                                     "language": "Python", "fork": False, "private": False, **info},
                            "files": dict(files or {})}

    def repo(self, slug):
        if slug not in self.repos:
            raise NotFound("HTTP 404")
        return self.repos[slug]["info"]

    def _sha(self, content):
        return hashlib.sha1(content).hexdigest()

    def sha(self, slug, path):
        found = self.get(slug, path)
        return found[1] if found else None

    def get(self, slug, path):
        content = self.repos.get(slug, {}).get("files", {}).get(path)
        return None if content is None else (content, self._sha(content))

    def files(self, slug, folder):
        return sorted(p for p in self.repos[slug]["files"] if p.startswith(folder + "/"))

    def api(self, path, method="GET", body=None):
        import base64
        parts = path.split("/", 4)
        slug, file = parts[2], parts[4]
        if method == "PUT":
            content = base64.b64decode(body["content"])
            self.repos[slug]["files"][file] = content
            return {"content": {"sha": self._sha(content)}}
        del self.repos[slug]["files"][file]
        return {}

    def release_assets(self, slug):
        return self.assets.get(slug, [])


def remote_file(bare, name):
    return subprocess.run(["git", "show", f"main:{name}"], cwd=bare, capture_output=True, text=True, check=True).stdout


def log(bare):
    return subprocess.run(["git", "log", "--format=%s", "main"], cwd=bare, capture_output=True, text=True).stdout.split("\n")[:-1]
