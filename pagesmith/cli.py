"""The command line: everything the window does, with a ✔ for each step.

A command that edits a project saves at once, like the Save button. Nothing is sent until "publish".
"""
from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .lock import lock
from .model import ICON_PATH, OLD_SHOT, PLATFORMS, SHOT_DIR, SYMBOLS, own_image, split_tags
from .store import Store
from .term import Term
from .uninstall import data_dir, uninstall

CLONE = Path.home() / "pagesmith-site"
PLATFORM_NAMES = {p.lower(): p for p in PLATFORMS}  # typed in any case, saved as written

HELP = (
    ("Look", (("status", "what is waiting to be published"),
              ("list [SEARCH]", "every project on the website"),
              ("show PROJECT", "one project in full"),
              ("preview [PROJECT]", "open the site with your changes"))),
    ("Projects", (("add LINK [fields]", "load one of your repositories"),
                  ("edit PROJECT [fields]", "change title, tagline, tags, category…"),
                  ("remove PROJECT…", "take projects off the website"),
                  ("move-screenshots PROJECT…", "move old screenshots into .github/app"))),
    ("Pictures and links", (("icon set|remove PROJECT", "the project's icon"),
                            ("shots list|add|remove|move", "screenshots and their order"),
                            ("links list|add|edit|remove|fill", "the download menu"))),
    ("Categories and types", (("category list|add|rename|delete", "the website's categories"),
                              ("type add|rename|delete", "the types inside a category"))),
    ("GitHub", (("sync", "get the latest from GitHub"),
                ("publish [-m MESSAGE]", "send your changes"))),
    ("Pagesmith", (("", "no command opens the window"),
                   ("uninstall", "remove Pagesmith"),
                   ("COMMAND --help", "the options of one command"))),
)
FIELDS = (("title", "name"), ("tagline", "tagline"), ("tags", "tags"), ("category", "category"), ("type", "type"),
          ("symbol", "symbol"), ("note", "install_notes"), ("description", "description"))


def show_help(term: Term) -> None:
    term.say(f"\n  {term.paint('pagesmith', 'head')} {term.paint('- the projects on your website', 'dim')}")
    term.say("  " + term.paint("─" * 62, "dim"))
    term.say(f"\n  Usage: {term.paint('pagesmith [COMMAND]', 'info')}")
    for title, rows in HELP:
        term.say("\n" + term.paint(title, "head"))
        for command, what in rows:
            text = f"pagesmith {command}".strip()
            term.say(f"  {term.paint(text, 'info')}{' ' * (44 - len(text))}{term.paint(what, 'dim')}")
    term.say()


def parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS, help="plain text")
    top = argparse.ArgumentParser(prog="pagesmith", add_help=False, parents=[common])
    commands = top.add_subparsers(dest="command", metavar="COMMAND")

    def command(group, name, run, help, *, writes=True, site=True):
        p = group.add_parser(name, help=help, description=help, parents=[common])
        p.set_defaults(run=run, writes=writes, site=site, store=True)
        return p

    def yes(p):
        p.add_argument("-y", "--yes", action="store_true", help="do not ask")

    def fields(p):
        p.add_argument("--title")
        p.add_argument("--tagline")
        p.add_argument("--tags", help='separated by commas, e.g. "Python, GTK4"')
        p.add_argument("--category")
        p.add_argument("--type", help='use "" for none')
        p.add_argument("--symbol", choices=SYMBOLS)
        p.add_argument("--note", help="the note under the download button")
        text = p.add_mutually_exclusive_group()
        text.add_argument("--description", help="blank lines separate paragraphs; - reads from the keyboard or a pipe")
        text.add_argument("--description-file", metavar="FILE")

    command(commands, "status", status, "What is waiting to be published.", writes=False)
    p = command(commands, "list", list_projects, "Every project on the website.", writes=False)
    p.add_argument("search", nargs="?", default="")
    p = command(commands, "show", show, "One project in full.", writes=False)
    p.add_argument("project")
    p = command(commands, "preview", preview, "Build the site with your changes and open it.")
    p.add_argument("project", nargs="?")
    p.add_argument("--no-open", action="store_true", help="only build it and print where it is")

    p = command(commands, "add", add, "Load one of your repositories.")
    p.add_argument("link", help="name, owner/name or GitHub link")
    fields(p)
    p = command(commands, "edit", edit, "Change a project's details.")
    p.add_argument("project")
    fields(p)
    for name, run, help in (("remove", remove, "Take projects off the website. Repositories are not touched."),
                            ("move-screenshots", move_screenshots,
                             f"Move {OLD_SHOT} into {SHOT_DIR}/ and update the README. Commits at once.")):
        p = command(commands, name, run, help)
        p.add_argument("projects", nargs="*", metavar="PROJECT")
        p.add_argument("--all", action="store_true", help="every project")
        yes(p)

    def group(name, help):
        return commands.add_parser(name, help=help, description=help).add_subparsers(
            dest="action", required=True, metavar="ACTION")

    icon = group("icon", "The project's icon.")
    p = command(icon, "set", icon_set, "Choose a picture as the icon.")
    p.add_argument("project")
    p.add_argument("file")
    command(icon, "remove", icon_remove, "Remove the icon.").add_argument("project")

    shots = group("shots", "Screenshots, shown on the website in this order.")
    command(shots, "list", shots_list, "List a project's screenshots.", writes=False).add_argument("project")
    p = command(shots, "add", shots_add, "Add screenshots.")
    p.add_argument("project")
    p.add_argument("files", nargs="+", metavar="FILE")
    p = command(shots, "remove", shots_remove, "Remove screenshots, by number or file name.")
    p.add_argument("project")
    p.add_argument("shots", nargs="+", metavar="SHOT")
    p = command(shots, "move", shots_move, "Move a screenshot.")
    p.add_argument("project")
    p.add_argument("shot", help="number or file name")
    p.add_argument("to", help="left, right, or the new number")

    links = group("links", "Download links.")
    command(links, "list", links_list, "List a project's download links.", writes=False).add_argument("project")
    p = command(links, "add", links_add, "Add a download link.")
    p.add_argument("project")
    p.add_argument("platform", type=str.lower, choices=list(PLATFORM_NAMES))
    p.add_argument("url")
    p.add_argument("--keep-updated", action="store_true", help="follow this file in newer releases")
    p = command(links, "edit", links_edit, "Change a download link.")
    p.add_argument("project")
    p.add_argument("number", type=int)
    p.add_argument("--platform", type=str.lower, choices=list(PLATFORM_NAMES))
    p.add_argument("--url")
    p.add_argument("--keep-updated", action=argparse.BooleanOptionalAction)
    p = command(links, "remove", links_remove, "Remove download links, by number.")
    p.add_argument("project")
    p.add_argument("numbers", nargs="+", type=int, metavar="NUMBER")
    p = command(links, "fill", links_fill, "Make links from the files of the latest release.")
    p.add_argument("project")
    yes(p)

    category = group("category", "The website's categories.")
    command(category, "list", category_list, "List categories and their types.", writes=False)
    command(category, "add", category_add, "Add a category.").add_argument("name")
    p = command(category, "rename", category_rename, "Rename a category everywhere.")
    p.add_argument("old")
    p.add_argument("new")
    p = command(category, "delete", category_delete, "Delete an unused category.")
    p.add_argument("name")
    yes(p)

    kind = group("type", "The types inside a category.")
    for name, run, help, extra in (("add", type_add, "Add a type.", ("name",)),
                                   ("rename", type_rename, "Rename a type everywhere.", ("old", "new")),
                                   ("delete", type_delete, "Delete an unused type.", ("name",))):
        p = command(kind, name, run, help)
        for argument in ("category", *extra):
            p.add_argument(argument)
        if name == "delete":
            yes(p)

    p = command(commands, "sync", sync, "Get the latest website and project details from GitHub.", site=False)
    p.add_argument("--keep", choices=("mine", "github"), help="which version wins when both changed")
    p.add_argument("--remove-missing", action="store_true", help="remove projects whose repository is gone")
    p = command(commands, "publish", publish, "Send your changes to GitHub.")
    p.add_argument("-m", "--message", help="the website's commit message")
    yes(p)
    p = command(commands, "uninstall", remove_app, "Remove Pagesmith.", site=False)
    p.set_defaults(store=False)  # it must work even if the saved state is damaged
    yes(p)
    return top


def run(argv: list[str]) -> int:
    """Runs one command and returns the exit status."""
    if argv[0] in ("help", "-h", "--help"):
        show_help(Term())
        return 0
    if argv[0] in ("-V", "--version"):
        print(f"pagesmith {__version__}")
        return 0
    args = parser().parse_args(argv)
    term = Term(False if "no_color" in args else None)
    if not args.command:
        show_help(term)
        return 2
    try:
        handle = lock(data_dir()) if args.writes else None
        try:
            store = Store(data_dir(), CLONE) if args.store else None
            if store:
                store.progress = term
            if args.site and not store.ready():
                raise ValueError("The website has not been loaded yet. Run: pagesmith sync")
            code = args.run(store, term, args) or 0
            term.done()
            return code
        finally:
            if handle:
                handle.close()
    except KeyboardInterrupt:
        term.say()
        term.fail("Stopped.")
        return 130
    except Exception as e:  # say what went wrong instead of printing a traceback
        if term.pending:
            term.fail()
        term.fail(str(e))
        return 1


# ---------- shared ----------
def find(store: Store, text: str) -> dict:
    """A project by repository name or title, whatever the capitals."""
    wanted = text.lower()
    for key in ("repo", "name"):
        for p in store.projects():
            if p[key].lower() == wanted:
                return p
    raise ValueError(f"{text} is not on the website. See: pagesmith list")


def chosen(store: Store, args) -> list[str]:
    if args.all:
        return [p["repo"] for p in store.projects()]
    if not args.projects:
        raise ValueError("Name at least one project, or use --all.")
    return list(dict.fromkeys(find(store, p)["repo"] for p in args.projects))


def save(store: Store, term: Term, data: dict, uploads=None, deletes=None) -> None:
    store.save(data, uploads, deletes)
    if data["repo"] in store.state["changes"]:
        term.ok(f"Saved {data['name']}")
        waiting(term)
    else:
        term.ok(f"{data['name']} matches the website, so there is nothing to publish")


def waiting(term: Term) -> None:
    term.note("Not on the website yet. Run: pagesmith publish")


def apply_fields(store: Store, data: dict, args) -> bool:
    """Puts the options given into data. Returns whether there were any."""
    if args.description_file:
        args.description = Path(args.description_file).read_text(encoding="utf-8")
    elif args.description == "-":
        args.description = sys.stdin.read()
    given = {key: getattr(args, option) for option, key in FIELDS if getattr(args, option) is not None}
    for key, value in given.items():
        data[key] = split_tags(value) if key == "tags" else value.strip()
    if "category" in given or "type" in given:
        categories = store.categories()
        category = next((c for c in categories if c["name"].lower() == data["category"].lower()), None)
        if not category:
            raise ValueError(f"There is no category {data['category']}. See: pagesmith category list")
        data["category"] = category["name"]
        match = next((t for t in category["types"] if t.lower() == data["type"].lower()), None)
        if match is None and "type" in given and data["type"]:
            raise ValueError(f"{data['type']} is not a type of {category['name']}.")
        data["type"] = match or ""  # a new category may not have the old type
    return bool(given)


def spot(paths: list[str], text: str) -> int:
    """Which screenshot is meant: its number in the list, its file name or its path."""
    if text.isdigit() and 1 <= int(text) <= len(paths):
        return int(text) - 1
    for i, path in enumerate(paths):
        if text in (path, Path(path).name):
            return i
    raise ValueError(f"There is no screenshot {text}. See: pagesmith shots list")


# ---------- looking ----------
def status(store, term, args):
    term.heading("Waiting to be published")
    if not store.pending():
        term.ok("Nothing. The website matches what you have here.")
    live = {p["repo"] for p in store.remote()["projects"]}
    for slug, change in store.state["changes"].items():
        pictures = f", {len(change['uploads'])} new picture(s)" if change["uploads"] else ""
        gone = f", {len(change['deletes'])} to delete" if change["deletes"] else ""
        term.say(f"  {term.paint('•', 'warn')} {'Update' if slug in live else 'Add'} "
                 f"{term.paint(change['data']['name'], 'name')}{term.paint(pictures + gone, 'dim')}")
    for slug in store.state["removed"]:
        term.say(f"  {term.paint('•', 'warn')} Remove {term.paint(slug, 'name')}")
    if store.state["categories"] is not None:
        term.say(f"  {term.paint('•', 'warn')} Update categories")
    for slug, reason in store.state["missing"].items():
        term.warn(f"{slug}: {reason}")
    for what in store.state["unresolved"]:
        term.warn(f"{what} changed both here and on GitHub. Run: pagesmith sync")


def list_projects(store, term, args):
    text = args.search.lower()
    rows = []
    for p in store.projects():
        if text not in f"{p['name']} {p['repo']}".lower():
            continue
        slug = p["repo"]
        state = (("missing", "bad") if slug in store.state["missing"]
                 else ("unpublished", "warn") if slug in store.state["changes"] else ("live", "dim"))
        rows.append([("✘" if state[0] == "missing" else "✔", "bad" if state[0] == "missing" else "ok"),
                     (p["name"] or slug, "name"), (slug, ""), (p["category"], "info"), (p["type"], "dim"),
                     (str(len(p["screenshots"])), ""), (str(len(p["downloads"])), ""), state])
    if not rows:
        term.warn("No project matches." if text else "There are no projects yet. Run: pagesmith add LINK")
        return
    term.table(["", "TITLE", "REPOSITORY", "CATEGORY", "TYPE", "SHOTS", "LINKS", "STATUS"], rows)
    term.note(f"{len(rows)} project(s)")


def show(store, term, args):
    p = find(store, args.project)
    term.heading(p["name"] or p["repo"])
    for label, value in (("Repository", p["repo"]), ("Tagline", p["tagline"]), ("Tags", "; ".join(p["tags"])),
                         ("Category", p["category"]), ("Type", p["type"]), ("Symbol", p["symbol"]),
                         ("Icon", p["icon"]), ("Note", p["install_notes"])):
        term.say(f"  {term.paint(label.ljust(12), 'title')}{value or term.paint('none', 'dim')}")
    for title, lines in (("Description", p["description"].splitlines()),
                         ("Screenshots", [f"{i}. {s}" for i, s in enumerate(p["screenshots"], 1)]),
                         ("Download links", link_lines(term, p))):
        term.heading(title)
        for line in lines or [term.paint("none", "dim")]:
            term.say(f"  {line}")


def preview(store, term, args):
    slug = find(store, args.project)["repo"] if args.project else None
    term.step("Building the preview", "Preview built")
    page = store.preview(slug)
    term.done()
    if not args.no_open and webbrowser.open(page.as_uri()):
        term.ok("Opened in your browser")
    else:
        term.note(f"The preview is at {page}")


# ---------- projects ----------
def add(store, term, args):
    term.heading("Adding a project")
    slug = store.add(args.link)
    data = store.project(slug)
    term.ok(f"Loaded {data['name']}")
    try:
        given = apply_fields(store, data, args)
        if given:
            save(store, term, data)
    except (OSError, ValueError):
        term.warn(f"{slug} is loaded, but your options were not applied. Fix them with: pagesmith edit {slug}")
        raise
    if not given:
        term.note(f"Check it with: pagesmith show {slug}")
        waiting(term)


def edit(store, term, args):
    data = find(store, args.project)
    if not apply_fields(store, data, args):
        raise ValueError("Say what to change, for example --tagline \"…\". See: pagesmith edit --help")
    term.heading(f"Editing {data['name']}")
    save(store, term, data)


def remove(store, term, args):
    slugs = chosen(store, args)
    term.note("Their repositories and files are not touched.")
    if not term.confirm(f"Take {', '.join(slugs)} off the website?", args.yes):
        term.warn("Nothing removed.")
        return
    store.remove(slugs)
    for slug in slugs:
        term.ok(f"Removed {slug}")
    waiting(term)


def move_screenshots(store, term, args):
    slugs = chosen(store, args)
    term.note(f"This commits to each repository straight away: {OLD_SHOT} moves to {SHOT_DIR}/.")
    if not term.confirm(f"Move the screenshot in {', '.join(slugs)}?", args.yes):
        term.warn("Nothing moved.")
        return
    failed = 0
    for slug in slugs:
        term.heading(slug)
        try:
            store.move_old_screenshot(slug)
            term.ok("Screenshot moved")
        except Exception as e:
            failed += 1
            term.fail(str(e))
    if failed < len(slugs):
        term.note("Publish now so the website points to the new place: pagesmith publish")
    return 1 if failed else 0


# ---------- pictures ----------
def icon_set(store, term, args):
    from . import images

    data = find(store, args.project)
    term.step("Preparing the picture", "Picture resized and its hidden details removed")
    content = images.clean_png(args.file, "icon")
    data["icon"] = ICON_PATH
    term.done()
    save(store, term, data, {ICON_PATH: content})


def icon_remove(store, term, args):
    data = find(store, args.project)
    if not data["icon"]:
        raise ValueError("There is no icon to remove.")
    deletes = [data["icon"]] if own_image(data["icon"]) else []
    data["icon"] = ""
    save(store, term, data, deletes=deletes)


def shots_list(store, term, args):
    data = find(store, args.project)
    term.heading(f"Screenshots of {data['name']}")
    if not data["screenshots"]:
        term.note("None yet. Add some with: pagesmith shots add")
    for i, path in enumerate(data["screenshots"], 1):
        term.say(f"  {term.paint(str(i).rjust(2), 'dim')}  {path}")


def shots_add(store, term, args):
    from . import images

    data = find(store, args.project)
    slug = data["repo"]
    term.heading(f"Adding screenshots to {data['name']}")
    term.step(f"Looking in {slug}/{SHOT_DIR}", "Checked the names already used")
    change = store.state["changes"].get(slug, {})
    taken = store.github.files(slug, SHOT_DIR) + data["screenshots"] + change.get("deletes", [])
    uploads, failed = {}, 0
    for file in args.files:
        term.step(f"Preparing {Path(file).name}", "")
        try:
            content = images.clean_png(file, "screenshot")
        except ValueError:
            failed += 1
            term.fail(f"{Path(file).name} is not a picture Pagesmith can read")
            continue
        path = store.shot_name(file, taken + list(uploads))
        uploads[path] = content
        data["screenshots"].append(path)
        term.pending = f"{Path(file).name} → {path}"
    term.done()
    if uploads:
        save(store, term, data, uploads)
    return 1 if failed else 0


def shots_remove(store, term, args):
    data = find(store, args.project)
    paths = [data["screenshots"][spot(data["screenshots"], s)] for s in args.shots]
    paths = list(dict.fromkeys(paths))
    for path in paths:
        data["screenshots"].remove(path)
        term.ok(f"Removed {path}")
    save(store, term, data, deletes=[p for p in paths if own_image(p)])


def shots_move(store, term, args):
    data = find(store, args.project)
    order = data["screenshots"]
    at = spot(order, args.shot)
    to = {"left": at - 1, "right": at + 1}.get(args.to.lower())
    if to is None:
        if not args.to.isdigit():
            raise ValueError("Move it left, right, or to a number.")
        to = int(args.to) - 1
    if not 0 <= to < len(order):
        raise ValueError("That screenshot cannot move that way.")
    order.insert(to, order.pop(at))
    save(store, term, data)
    for i, path in enumerate(order, 1):
        term.say(f"  {term.paint(str(i).rjust(2), 'dim')}  {path}")


# ---------- links ----------
def link_lines(term, p) -> list[str]:
    return [f"{i}. {term.paint(d['platform'].ljust(8), 'info')}{d['url']}"
            + (term.paint("  keeps updated", "dim") if d["keep_updated"] else "")
            for i, d in enumerate(p["downloads"], 1)]


def links_list(store, term, args):
    data = find(store, args.project)
    term.heading(f"Download links of {data['name']}")
    for line in link_lines(term, data) or [term.paint("None yet.", "dim")]:
        term.say(f"  {line}")




def links_add(store, term, args):
    data = find(store, args.project)
    platform = PLATFORM_NAMES[args.platform]
    data["downloads"].append({"platform": platform, "url": args.url.strip(), "keep_updated": args.keep_updated})
    save(store, term, data)


def check_links(data: dict, numbers: list[int]) -> None:
    wrong = [n for n in numbers if not 1 <= n <= len(data["downloads"])]
    if wrong:
        raise ValueError(f"There is no link {wrong[0]}. See: pagesmith links list")


def links_edit(store, term, args):
    data = find(store, args.project)
    check_links(data, [args.number])
    given = {"platform": PLATFORM_NAMES.get(args.platform), "url": args.url and args.url.strip(),
             "keep_updated": args.keep_updated}
    given = {key: value for key, value in given.items() if value is not None}
    if not given:
        raise ValueError("Say what to change: --platform, --url or --keep-updated.")
    data["downloads"][args.number - 1].update(given)
    save(store, term, data)


def links_remove(store, term, args):
    data = find(store, args.project)
    check_links(data, args.numbers)
    data["downloads"] = [d for i, d in enumerate(data["downloads"], 1) if i not in args.numbers]
    save(store, term, data)


def links_fill(store, term, args):
    data = find(store, args.project)
    term.step("Reading the latest release", "Read the latest release")
    found = store.fill_downloads(data["repo"])
    term.done()
    if data["downloads"] and not term.confirm("Replace the links listed now with the release's files?", args.yes):
        term.warn("Links left as they were.")
        return
    data["downloads"] = found
    for line in link_lines(term, data):
        term.say(f"  {line}")
    save(store, term, data)


# ---------- categories and types ----------
def category_list(store, term, args):
    used = [p["category"] for p in store.projects()]
    term.table(["CATEGORY", "TYPES", "PROJECTS"],
               [[(c["name"], "name"), (", ".join(c["types"]), "info"), (str(used.count(c["name"])), "")]
                for c in store.categories()])


def named(names: list[str], text: str) -> str:
    """The name as it is written, whatever capitals were typed."""
    return next((n for n in names if n.lower() == text.lower()), text)


def category_name(store, text: str) -> str:
    return named([c["name"] for c in store.categories()], text)


def type_names(store, category: str, text: str) -> str:
    return named([t for c in store.categories() if c["name"] == category for t in c["types"]], text)


def changed(term, text: str) -> None:
    term.ok(text)
    waiting(term)


def category_add(store, term, args):
    store.add_category(args.name)
    changed(term, f"Added the category {args.name}")


def category_rename(store, term, args):
    old = category_name(store, args.old)
    store.rename_category(old, args.new)
    changed(term, f"Renamed {old} to {args.new}")


def category_delete(store, term, args):
    name = category_name(store, args.name)
    if not term.confirm(f"Delete the category {name} and its types?", args.yes):
        term.warn("Nothing deleted.")
        return
    store.delete_category(name)
    changed(term, f"Deleted {name}")


def type_add(store, term, args):
    category = category_name(store, args.category)
    store.add_type(category, args.name)
    changed(term, f"Added {args.name} to {category}")


def type_rename(store, term, args):
    category = category_name(store, args.category)
    old = type_names(store, category, args.old)
    store.rename_type(category, old, args.new)
    changed(term, f"Renamed {old} to {args.new}")


def type_delete(store, term, args):
    category = category_name(store, args.category)
    name = type_names(store, category, args.name)
    if not term.confirm(f"Delete the type {name}?", args.yes):
        term.warn("Nothing deleted.")
        return
    store.delete_type(category, name)
    changed(term, f"Deleted {name}")


# ---------- GitHub ----------
def keep_which(term, what: str, choice: str | None) -> bool | None:
    """True keeps yours, False takes GitHub's, None decides later."""
    if not choice:
        term.warn(f"{what} changed both here and on GitHub.")
        answer = term.read("Keep [m]ine, use [g]itHub's, or decide [l]ater?").lower()
        choice = {"m": "mine", "g": "github"}.get(answer[:1])
    return None if not choice else choice == "mine"


def sync(store, term, args):
    term.heading("Syncing with GitHub")
    result = store.sync()
    term.done()
    later = 0
    for conflict in result["conflicts"]:
        what = conflict.get("slug", "The list of categories and types")
        keep = keep_which(term, what, args.keep)
        if keep is None:
            later += 1
        else:
            store.resolve(conflict, keep)
            term.ok(f"{what}: kept {'yours' if keep else 'the GitHub version'}")
    gone = []
    for slug, reason in result["missing"].items():
        term.warn(f"{slug}: {reason}")
        if term.confirm("Remove it from the website?", args.remove_missing):
            gone.append(slug)
    if gone:
        store.remove(gone)
        term.ok(f"Removed {', '.join(gone)}")
    for error in result["errors"]:
        term.fail(f"Could not check {error}")
    term.say()
    term.ok(result["message"])
    if later:
        term.warn(f"{later} conflict(s) still to settle before you can publish.")
    if store.pending():
        waiting(term)
    return 1 if result["errors"] or later else 0


def publish(store, term, args):
    if not store.pending():
        term.ok("Nothing to publish. The website matches what you have here.")
        return
    message = args.message
    if message is None:
        suggested = store.suggested_message()
        message = suggested if args.yes else term.read(f"Commit message [{suggested}]:")
        if not message and sys.stdin.isatty():
            message = suggested  # Enter takes the suggestion
    term.heading("Publishing")
    result = store.publish(message)
    term.done()
    for warning in result["warnings"]:
        term.warn(warning)
    term.say()
    term.ok(result["message"])
    return 1 if result["warnings"] else 0


def remove_app(store, term, args):
    try:
        store = Store(data_dir(), CLONE)
        if store.ready() and store.pending():
            term.warn("You have unpublished changes; they will be lost.")
    except (OSError, ValueError):
        pass  # nothing readable to lose
    term.note("Your website folder and repositories are not touched.")
    if not term.confirm("Uninstall Pagesmith?", args.yes):
        term.warn("Nothing removed.")
        return
    uninstall()
    term.ok("Pagesmith is uninstalled.")
