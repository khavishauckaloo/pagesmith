<p align="center"><img src=".github/icon.png" alt="" width="96" height="96"></p>

# Pagesmith

[![Tests](https://github.com/khavishauckaloo/pagesmith/actions/workflows/tests.yml/badge.svg)](https://github.com/khavishauckaloo/pagesmith/actions/workflows/tests.yml)

A desktop app that manages the Projects section of
[khavishauckaloo.github.io](https://khavishauckaloo.github.io)
([website source](https://github.com/khavishauckaloo/khavishauckaloo.github.io)). No HTML to write.

![The Projects tab](.github/app/projects.png)

| Screenshots and download links | Categories and types |
| :---: | :---: |
| ![Images and downloads](.github/app/images-and-downloads.png) | ![Categories](.github/app/categories.png) |

## Install (Linux)

You need Python 3.10+, `git` and the [GitHub CLI](https://cli.github.com/).

```sh
gh auth login            # once
gh auth setup-git        # lets git push with that login
git clone https://github.com/khavishauckaloo/pagesmith.git
cd pagesmith
./install.sh
```

Open **Pagesmith** from the desktop shortcut or your app menu, or run `pagesmith`. The first launch downloads the website.

## The idea

There are two kinds of repository, and Pagesmith treats them differently.

| | Website repository | Your project repositories |
| --- | --- | --- |
| Holds | `catalog.json` and the pages built from it | the project's own code |
| Pagesmith writes | the list, categories, types and pages | only `project-store.json`, `.github/icon.png` and `.github/app/` |
| Commit message | yours | a short automatic one per file |

It never changes a repository's About text, topics or settings, and never creates or deletes a repository.
Only your own public repositories that are not forks can be added.

### Files

**`catalog.json`** (in the website repository) is the list of what the website shows: every category,
type and project. The pages are generated from it.

**`project-store.json`** (in each project repository) describes that one project:

```json
{
  "name": "Tuckbox",
  "tagline": "Clipboard and snippet manager for Linux",
  "description": "Blank lines separate paragraphs. **Bold** works.",
  "tags": ["Python", "GTK4"],
  "category": "Apps",
  "type": "Productivity",
  "symbol": "clipboard",
  "install_notes": "",
  "downloads": [{"platform": "Linux", "url": "https://…", "keep_updated": true}],
  "icon": ".github/icon.png",
  "screenshots": [".github/app/main.png", ".github/app/settings.png"]
}
```

**Images** live here:

```
.github/
├── icon.png
└── app/
    ├── main.png
    └── settings.png
```

## Using it

1. **Sync** takes the latest website and each project's `project-store.json` from GitHub.
2. **Add project**: create the repository on GitHub yourself first, then paste its link. Its files are
   read once and remembered.
3. Edit the form and press **Save**. Nothing has been sent yet; a `•` marks unpublished changes.
4. **Preview** opens the site with your changes in your browser.
5. Write a commit message and press **Publish**.

Every action reports success or failure in the banner at the top.

### Screenshots

Add several at once, remove wrong ones, and order them with **Move left** and **Move right**. The website
shows them as a slideshow. Pictures are resized and their hidden metadata (such as location) is removed.
**Move old screenshots** moves an existing `.github/screenshot.png` into `.github/app/` and updates the README.
This one commits to the repository immediately, after asking.

### Download links

Add one link per file and choose its platform. The website's **Download** menu lists only the platforms you
added. **Fill from latest release** creates the links from your release's files. **Keep updated** makes a link
follow the matching file in newer releases, for example `app-1.0.0.deb` to `app-1.1.0.deb`.

### Categories and types

The second tab creates, renames and deletes them. Renaming updates every project that uses the name.
Deleting is blocked while a project uses it.

### Removing and missing repositories

**Remove** takes projects off the website and leaves their repositories as they are. Tick several, or
**Select all**, to remove them together. If a repository was deleted, renamed or made private, Sync marks it
and asks whether to remove it. Nothing is removed without your answer.

### When something changed in two places

If a project changed both in the app and on GitHub, Sync asks which version to keep. Publish refuses until
you have synced and chosen, so neither side is overwritten by accident.

## Where things are kept

| Path | Contents |
| --- | --- |
| `~/pagesmith-site` | a copy of the website, refreshed from GitHub. Do not edit it by hand |
| `~/.local/share/pagesmith-data` | your unpublished changes |

## Uninstall

Press **Uninstall** in the app, or run `pagesmith uninstall`. Unpublished changes are deleted with the app.
`~/pagesmith-site` and your repositories are left alone.

## Development

```sh
sudo apt install python3-pytest
python3 -m pytest
```

To check that the tests still run every line and every side of every `if`:

```sh
sudo apt install python3-coverage
python3 -m coverage run -m pytest && python3 -m coverage report
```

The tests never touch your real website, repositories or home folder: GitHub is replaced by a stand-in, the
website by a throwaway git repository, and the window is driven off screen.
GitHub Actions runs them on every push, and fails if a line or branch is left untested.

| Module | Job |
| --- | --- |
| `model.py` | what a project is and what is allowed |
| `site.py` | builds the static pages |
| `github.py` | GitHub API (through `gh`) and git |
| `store.py` | unpublished changes, sync and publish |
| `ui.py` | the window |

## License

[MIT](LICENSE)
