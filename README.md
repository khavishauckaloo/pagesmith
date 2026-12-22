# Pagesmith

A small desktop app for the Projects page of [my website](https://khavishauckaloo.github.io/). Create, edit and delete project pages, then publish them without writing HTML.

![Editing a project in Pagesmith](.github/screenshot.png)

## What it does

- Creates, edits and deletes project pages, with their cards, search entries and sitemaps.
- Uploads each project's icon and screenshot.
- Publishes to GitHub Pages, optionally keeping a single commit.

| A new project | The page it creates |
| :---: | :---: |
| ![New project form](docs/new.png) | ![Generated project page](docs/page.png) |

## Install

```bash
git clone https://github.com/khavishauckaloo/pagesmith.git
cd pagesmith && ./install.sh
```

You also need `git`, signed in to GitHub. The easiest way is `sudo apt install gh && gh auth login`.

## Use

1. Press **Get website**. It clones your site into `~/pagesmith-site`.
2. Press **New**, type the repository name and press **Fill from GitHub**.
3. Write the description. Leave a blank line between paragraphs; `**bold**` works.
4. **Upload icon** and **Upload screenshot**, then **Save**.
5. Press **Preview**, then **Publish**.

To change a project, select it in the list. **Delete** removes its page from the site, not its repository.

## Images and downloads

Images are saved in the project's own repository as `.github/icon.png` and `.github/screenshot.png`. Uploading commits there immediately, after you confirm. Hidden metadata is removed first. The repository must be public.

Download links are not stored anywhere: each page reads the latest release and lists only the platforms that have a file.

## License

[MIT](LICENSE)
