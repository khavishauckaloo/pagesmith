<p align="center">
  <img src=".github/icon.png" width="128" alt="Pagesmith icon">
</p>

<h1 align="center">Pagesmith</h1>

<p align="center"><i>Manage your website's Projects section without writing HTML.</i></p>

<p align="center">
  <a href="https://github.com/khavishauckaloo/pagesmith/actions/workflows/tests.yml"><img src="https://github.com/khavishauckaloo/pagesmith/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/khavishauckaloo/pagesmith/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/platform-Linux-lightgrey" alt="Linux">
</p>

A Linux app, with a window and a full command line, that manages the Projects section of
[khavishauckaloo.github.io](https://khavishauckaloo.github.io)
([website source](https://github.com/khavishauckaloo/khavishauckaloo.github.io)). No HTML to write.

<p align="center">
  <img src=".github/app/projects.png" alt="The Projects tab">
</p>

| Screenshots and download links | Categories and types |
| :---: | :---: |
| ![Images and downloads](.github/app/images-and-downloads.png) | ![Categories](.github/app/categories.png) |

The same things from a terminal:

<p align="center">
  <img src=".github/app/cli-list.png" alt="Sync and list in a terminal">
</p>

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
If you only use the terminal, run `pagesmith sync` first; no display is needed.

To update an existing copy: `git pull && ./install.sh`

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

## Using the window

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

## Using the command line

Everything the window does is also a command, with a ✔ for each step. `pagesmith` alone opens the window.

<p align="center">
  <img src=".github/app/cli-help.png" alt="pagesmith help">
</p>

A project is named by its repository or its title, in any capitals. A command that changes a project saves
it at once, like the **Save** button. Nothing reaches the website until you run `pagesmith publish`.
(`move-screenshots` is the exception: it commits to the repository straight away, after asking.)

<p align="center">
  <img src=".github/app/cli-publish.png" alt="Adding screenshots and publishing">
</p>

### A new project, start to finish

```sh
pagesmith sync
pagesmith add khavishauckaloo/my-tool          # create the repository on GitHub first
pagesmith edit my-tool --tagline "Does one thing well" --tags "Python, Linux" \
                       --category Apps --type Automation --description-file about.txt
pagesmith icon set my-tool ~/Pictures/icon.png
pagesmith shots add my-tool ~/Pictures/main.png ~/Pictures/settings.png
pagesmith links fill my-tool                   # from the latest release
pagesmith preview my-tool
pagesmith publish -m "Add my-tool"
```

### Every command

| Command | Does |
| --- | --- |
| `status` | what is waiting to be published |
| `list [SEARCH]` | every project, or those matching a search |
| `show PROJECT` | one project in full |
| `preview [PROJECT] [--no-open]` | build the site with your changes and open it |
| `add LINK [fields]` | load one of your repositories |
| `edit PROJECT [fields]` | change its details |
| `remove PROJECT… \| --all` | take projects off the website |
| `move-screenshots PROJECT… \| --all` | move `.github/screenshot.png` into `.github/app/` |
| `icon set PROJECT FILE` · `icon remove PROJECT` | the icon |
| `shots list PROJECT` · `shots add PROJECT FILE…` | screenshots |
| `shots remove PROJECT SHOT…` | by number or file name |
| `shots move PROJECT SHOT left\|right\|NUMBER` | reorder the slideshow |
| `links list PROJECT` · `links fill PROJECT` | download links, or make them from the latest release |
| `links add PROJECT linux\|windows\|macos URL [--keep-updated]` | add a link |
| `links edit PROJECT NUMBER [--platform] [--url] [--[no-]keep-updated]` | change a link |
| `links remove PROJECT NUMBER…` | remove links |
| `category list` · `add NAME` · `rename OLD NEW` · `delete NAME` | categories |
| `type add CATEGORY NAME` · `rename CATEGORY OLD NEW` · `delete CATEGORY NAME` | types |
| `sync [--keep mine\|github] [--remove-missing]` | get the latest from GitHub |
| `publish [-m MESSAGE] [-y]` | send your changes |
| `uninstall` | remove Pagesmith |

The fields of `add` and `edit` are `--title`, `--tagline`, `--tags`, `--category`, `--type`, `--symbol`,
`--note`, and `--description` or `--description-file` (`--description -` reads what you type or pipe in).

### Questions and scripts

Anything that removes something asks first; `-y` answers yes. `publish` asks for the commit message unless
you give `-m` (with `-y`, it takes the suggested one). `sync` asks which version to keep when both changed, unless you give `--keep`.
A command exits with 0 when everything worked, 1 when something failed, 2 when it was typed wrong and 130
after Ctrl-C. `--no-color` or `NO_COLOR` turns colours off.

Only one Pagesmith changes things at a time. While the window is open, commands that only look
(`status`, `list`, `show`) still work; close the window to run the others.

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
website by a throwaway git repository, the window is driven off screen and every command is run.
A new button without a matching command fails the tests.
GitHub Actions runs them on every push, and fails if a line or branch is left untested.

| Module | Job |
| --- | --- |
| `model.py` | what a project is and what is allowed |
| `site.py` | builds the static pages |
| `github.py` | GitHub API (through `gh`) and git |
| `store.py` | unpublished changes, sync and publish |
| `ui.py` | the window |
| `cli.py` | the command line |
| `term.py` | colours, ✔ steps, tables and questions in the terminal |
| `lock.py` | stops the window and a command changing things at once |

## License

[MIT](LICENSE) © 2026 Khavish Auckaloo.
