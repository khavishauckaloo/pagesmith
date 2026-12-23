"""Repository links, safe paths and reading project-store.json."""
import pytest

from pagesmith import model


@pytest.mark.parametrize("text", [
    "tool", "khavishauckaloo/tool", "https://github.com/khavishauckaloo/tool", "github.com/khavishauckaloo/tool",
    "www.github.com/khavishauckaloo/tool", "git@github.com:khavishauckaloo/tool.git",
    "https://github.com/KhavishAuckaloo/tool.git/", "https://github.com/khavishauckaloo/tool/tree/main?tab=readme",
])
def test_ways_of_naming_your_repository(text):
    assert model.parse_repo(text) == "tool"


@pytest.mark.parametrize("text", ["", "  ", "someone/tool", "https://github.com/khavishauckaloo",
                                  "https://github.com.evil.example/khavishauckaloo/tool", "..", "a b"])
def test_refused_links(text):
    with pytest.raises(ValueError):
        model.parse_repo(text)


@pytest.mark.parametrize("path, ours", [(".github/icon.png", True), (".github/app/a.png", True),
                                        (".github/screenshot.png", False), (".github/app/../x", False),
                                        ("/etc/passwd", False), ("src/main.py", False), ("", False)])
def test_which_pictures_are_ours(path, ours):
    assert model.own_image(path) is ours


def test_only_https_links():
    assert model.web_link("https://example.com/a.deb")
    for bad in ("http://example.com", "javascript:alert(1)", "https://", "https://a b.com", None):
        assert not model.web_link(bad)


def test_bad_values_in_a_store_file_are_ignored():
    start = dict(model.new_project("x"), name="Keep")
    out = model.normalize({"name": 5, "symbol": '"><x', "tags": "no", "repo": "other",
                           "downloads": [{"platform": "BeOS", "url": "https://x.y"}, "junk",
                                         {"platform": "Linux", "url": "http://x.y"}]}, start)
    assert out == start
    assert model.normalize(["not", "an", "object"], start) == start


@pytest.mark.parametrize("change, word", [({"name": " "}, "title"), ({"category": "Nope"}, "category"),
                                          ({"type": "Nope"}, "not a type")])
def test_validation(change, word):
    project = dict(model.new_project("x"), name="X", tagline="Y", category="Apps")
    model.validate(project, [{"name": "Apps", "types": []}])
    with pytest.raises(ValueError, match=word):
        model.validate(dict(project, **change), [{"name": "Apps", "types": []}])


@pytest.mark.parametrize("url, label", [
    ("https://github.com/o/r/releases/latest", "Latest release"),
    ("https://x.y/files/My%20App.deb", "My App.deb"),
    ("https://x.y/", "x.y"),
])
def test_what_a_download_link_is_called(url, label):
    assert model.file_label(url) == label
