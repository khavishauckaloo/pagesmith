"""The gh and git wrapper, with the commands themselves replaced."""
import base64
import json
import subprocess

import pytest

from pagesmith import github
from pagesmith.github import GitHub, GitHubError, NotFound


@pytest.mark.parametrize("stderr, error, word", [("gh: Not Found (HTTP 404)", NotFound, "404"),
                                                 ("run gh auth login first", GitHubError, "not signed in"),
                                                 ("boom", GitHubError, "boom")])
def test_command_errors(monkeypatch, stderr, error, word):
    monkeypatch.setattr(github.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 1, "", stderr))
    with pytest.raises(error, match=word):
        github.run(["gh"])


@pytest.mark.parametrize("raised, word", [(FileNotFoundError(), "not installed"),
                                          (subprocess.TimeoutExpired("gh", 1), "Could not run")])
def test_command_cannot_run(monkeypatch, raised, word):
    def run(*a, **k):
        raise raised
    monkeypatch.setattr(github.subprocess, "run", run)
    with pytest.raises(GitHubError, match=word):
        github.run(["gh"])


class Recorded(GitHub):
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def api(self, path, method="GET", body=None):
        self.calls.append((method, path, body))
        answer = self.answers.get(path)
        if answer is None and method == "GET":
            raise NotFound("HTTP 404")
        return answer


def b64(content):
    return base64.b64encode(content).decode()


BASE = "repos/khavishauckaloo/tool"


def test_big_files_come_from_the_blob_address():
    api = Recorded({f"{BASE}/contents/README.md": {"sha": "s1", "encoding": "none", "content": ""},
                    f"{BASE}/git/blobs/s1": {"content": b64(b"big")}})
    assert api.get("tool", "README.md") == (b"big", "s1")


def test_unchanged_file_is_not_committed_again():
    api = Recorded({f"{BASE}/contents/README.md": {"sha": "s1", "encoding": "base64", "content": b64(b"same")}})
    assert api.put("tool", "README.md", b"same", "m") == "s1"
    assert [c[0] for c in api.calls] == ["GET"]


def test_listing_and_release_files():
    api = Recorded({f"{BASE}/contents/.github/app": [{"type": "file", "path": "b"}, {"type": "dir", "path": "d"},
                                                     {"type": "file", "path": "a"}],
                    f"{BASE}/releases/latest": {"assets": [{"name": "a.deb", "browser_download_url": "u"}]}})
    assert api.files("tool", ".github/app") == ["a", "b"]
    assert api.release_assets("tool") == [{"name": "a.deb", "url": "u"}]
    assert api.files("tool", "nothing") == [] and api.release_assets("other") == []


def test_bad_names_never_reach_github():
    api = Recorded({})
    for call in (lambda: api.get("../x", "README.md"), lambda: api.get("tool", "../secret"), lambda: api.repo("a/b")):
        with pytest.raises((ValueError, GitHubError)):
            call()
    assert api.calls == []


def test_api_sends_the_body_as_json(monkeypatch):
    seen = {}
    monkeypatch.setattr(github, "run", lambda args, cwd=None, stdin=None: seen.update(args=args, stdin=stdin) or "")
    assert GitHub().api("x", "PUT", {"a": 1}) == {}
    assert seen["args"] == ["gh", "api", "-X", "PUT", "x", "--input", "-"] and json.loads(seen["stdin"]) == {"a": 1}


def test_file_addresses_and_versions():
    file = {"sha": "s1", "encoding": "base64", "content": b64(b"x")}
    api = Recorded({f"{BASE}/contents/README.md": file, BASE: {"name": "tool"},
                    f"{BASE}/contents/.github": [{"type": "file", "path": "a"}],
                    f"{BASE}/contents/.github/icon.png": None})
    assert api.repo("tool") == {"name": "tool"}
    assert api.sha("tool", "README.md") == "s1" and api.sha("tool", ".github") is None
    assert api.get("tool", ".github") is None  # a folder is not a file


def test_writing_and_deleting():
    new = {"content": {"sha": "s2"}}

    class Writes(Recorded):
        def api(self, path, method="GET", body=None):
            if method == "GET":
                return super().api(path, method, body)
            self.calls.append((method, path, body))
            return new

    api = Writes({f"{BASE}/contents/README.md": {"sha": "s1", "encoding": "base64", "content": b64(b"old")},
                  f"{BASE}/contents/.github/icon.png": {"sha": "s3"}})
    assert api.put("tool", "README.md", b"new", "m") == "s2"
    assert api.calls[-1][2]["sha"] == "s1"  # GitHub needs the old version to replace a file
    assert api.put("tool", ".github/app/a.png", b"a", "m") == "s2" and "sha" not in api.calls[-1][2]
    api.delete("tool", ".github/icon.png", "gone")
    assert api.calls[-1] == ("DELETE", f"{BASE}/contents/.github/icon.png", {"message": "gone", "sha": "s3"})
    before = len([c for c in api.calls if c[0] == "DELETE"])
    api.delete("tool", ".github/app/not-there.png", "gone")
    assert len([c for c in api.calls if c[0] == "DELETE"]) == before


def test_api_reads_the_answer(monkeypatch):
    monkeypatch.setattr(github, "run", lambda args, cwd=None, stdin=None: '{"a": 1}')
    assert GitHub().api("x") == {"a": 1}


def test_a_good_command_returns_its_output(monkeypatch):
    monkeypatch.setattr(github.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "out", ""))
    assert github.run(["git"]) == "out"
