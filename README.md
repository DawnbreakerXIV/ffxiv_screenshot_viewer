# FFXIV Screenshot Viewer

Turn your FINAL FANTASY XIV screenshot folder into a searchable gallery that opens in your web browser. 100% offline and private. Nothing is ever uploaded.

![The gallery in the Dawn theme: your screenshots, each with the patch it was taken in](docs/grid-dawn.png)

## Why I made this

I take a *lot* of screenshots in FFXIV, and they're memories to me. They remind me of the times I took them, the friends I met and the things I did in the game. When I had to free up some space I sent them to a cloud backup, and when I got them back, every file had lost its original date. With thousands of screenshots in no order, finding one specific shot I remembered taking became really annoying.

But FFXIV writes the date and time into each screenshot's file name, so I realised I could still recover them. And if I was going to do that, I wanted to make viewing them nicer too. A file explorer can't do much for you, so I built my own little gallery: a page on your own computer, made for FFXIV, with as many ways to browse and customise it as I could fit in.

## Download

**[Download the viewer (ZIP)](https://github.com/DawnbreakerXIV/ffxiv_screenshot_viewer/archive/refs/heads/main.zip)**

Unzip it anywhere and you will find `ffxiv_screenshot_viewer.py`. That one file is the whole program.

## What it does

- Finds your screenshot folder by itself, plus an optional backup folder (external drive, NAS...)
- Sorts everything by date, with search, a date picker and favourites
- Full-size viewer with zoom, slideshow and fullscreen
- Shows which game patch each screenshot was taken in, with the expansion's logo in the full-size viewer. The original 2010-2012 game shows as `1.X`
- Search by patch, expansion, month, year or file name, and combine them with commas (see [Searching](#searching))
- Immersion wall: a screen full of your screenshots, slowly rotating
- Nine looks, including the game's own Dark, Light, Classic FF and Clear themes
- Works on Windows, macOS and Linux, and has a Lite mode for older computers

## Setup

### 1. Install Python (one time only)

Python is the free program that runs the viewer.

- **Windows:** go to [python.org/downloads](https://www.python.org/downloads/), download and run the installer. **Tick the box "Add python.exe to PATH" on the first screen**, then click *Install Now*.
- **macOS:** the same website works. Many Macs already have it.
- **Linux:** it is almost always installed already.

### 2. Download the viewer

Use the download link above, then unzip the file (right-click, *Extract All* on Windows).

### 3. Run it

- **Windows:** double-click `ffxiv_screenshot_viewer.py`. A black window appears for a moment, then your gallery opens in your browser.
- **macOS / Linux:** open *Terminal*, type `python3 ` (with a space after it), drag the file into the window, press Enter.

The viewer also saves a page called `ffxiv_screenshots_v1.2.html` next to the script. Next time you can simply open that page. To pick up new screenshots, run the script again.

### 4. (Optional) If it can't find your screenshots

In the gallery, click **Change Folder**, paste the full path of your screenshot folder, click **Download .py File**, and run the downloaded file. FFXIV normally saves screenshots here:

`Documents\My Games\FINAL FANTASY XIV - A Realm Reborn\screenshots`

Tip: in File Explorer, click the folder's address bar and copy what is shown.

### 5. Using the gallery

- **Click** a screenshot to open it. Use the arrow keys (or **A** and **D**) to move through them, **Esc** to close.
- **Click the ♥** to mark a favourite. Favourites are kept in your browser. On the Favourites tab, **Save favourites** writes them to a small file and **Load favourites** brings them back, for example in a new browser or after moving your screenshots. Each time you run the script it also looks for your newest saved file, next to the script or in your Downloads folder, and adds it for you. Turn that off with `AUTO_LOAD_FAVOURITES` at the top of the script. A small dot on the Favourites tab, and a note beside the Save button, tell you when you have changes that aren't saved to a file yet. On the heart of each screenshot, a tiny dot means it was favourited since your last save, and a tiny ring means it was un-favourited since.
- **Filter & Sort** lets you search, choose dates, sort and change the number of columns. See [Searching](#searching) below.
- In **Filter & Sort**, **Group headings** puts headings between your screenshots by month and year, by patch, or both. Patch headings show the expansion logo and how many screenshots are in each patch.
- Press **B** to blur everything instantly.
- The palette button changes the theme.

![Full-size viewer with the patch, patch name and expansion logo](docs/lightbox.png)

### Searching

Type a patch, an expansion, a month, a year, a weekday or part of a file name. To use several at once, separate them with commas and all of them must match. Click the **?** in the search box any time to see everything you can type.

| Type | Finds |
|---|---|
| `7.58` | screenshots from that patch |
| `6.x` or `endwalker` or `EW` | every Endwalker patch (abbreviations: `ARR`, `HW`, `SB`/`StB`, `ShB`, `EW`, `DT`, `EC`) |
| `7.5x` | every 7.5x patch |
| `6.0 to 6.5`, `2019 to 2021`, `EW to DT` | everything from one patch, year or expansion to the other, both included |
| `after 6.3`, `before 2020` | everything after or before that patch or year, not including it |
| `since 6.3`, `until 2020` | the same, but including that patch or year |
| `december`, `2024`, `sunday`, `20`, `10:30` | a month, year, weekday, day of the month or time |
| `endwalker, december` | Endwalker screenshots taken in December |
| `heavensward or stormblood, 2019` | either expansion, but only from 2019 |
| `dt, -june` | Dawntrail, leaving out June |
| anything else | part of a file name, patch name or expansion name |

Each filter shows up as a chip with the number of screenshots it matches. Click the × to remove it. If two filters can never match together (like patch `7.58` and `March`, since that patch wasn't live in March), the viewer says why and offers a one-click fix.

![Searching 7.5, march: each filter becomes a chip with a match count, and a warning explains why the two can't be combined](docs/search-conflict.png)

### Something went wrong?

| Problem | Fix |
|---|---|
| "python is not recognized" | Python is not installed, or "Add to PATH" was not ticked. Reinstall it with the box ticked. |
| The gallery is empty | Use **Change Folder** (step 4). |
| It feels slow | Open *Filter & Sort* and turn on **Lite mode**. |
| Copy image does not work | Run it in live mode instead (see below). |

## For advanced users

```bash
python ffxiv_screenshot_viewer.py                          # auto-detect everything
python ffxiv_screenshot_viewer.py "<folder>" "<backup>"    # choose folders
python ffxiv_screenshot_viewer.py --serve                  # live mode: folder picker, Apply Now, Rescan, copy image
python ffxiv_screenshot_viewer.py --thumbs                 # small previews (needs: pip install pillow)
```

Patch labels read the time in each file name as your computer's clock. If your screenshots were taken in another timezone, set `SCREENSHOT_TIMEZONE` near the top of the script (for example `"Europe/Lisbon"`, `"UTC"` or `"-05:00"`), or set `SHOW_PATCHES = False` to turn them off.

Other options: `--port N`, `--no-open`, `--open`, `--no-subfolders`, `--version`. Requires Python 3.7+ and any modern browser. No packages needed.

## How it works

The script scans your screenshot folder, reads the date and time from each file name, and builds one web page, your gallery, that opens in your browser. In it you can browse, search, sort and favourite your screenshots, and each one shows the patch it was taken in. The patch comes from `PATCH_TABLE` at the bottom of the script, which is where new patches get added. Nothing leaves your computer. It's all in one Python file so it's easy to download and run.

## Privacy

This tool works completely offline. No accounts, no tracking, and nothing is ever uploaded or loaded from the internet (fonts included).

- Your screenshots are never moved, edited, or deleted.
- Besides your screenshot folders, the script only reads files named `ffxiv_favourites_*.json`, in its own folder and your Downloads folder.
- It's just one plain-text file with no installer or background processes, so you can open it and read every line yourself.
- Live mode (`--serve`) stays strictly on your computer and isn't visible to other devices on your Wi-Fi.
- Press **B** to instantly blur the screen; your Mac or Windows username is also hidden automatically.

One thing to know: the generated `.html` page contains your folder paths and file names (not your images). So if you share anything, **share the script, NEVER the generated page.**

## Credits and licence

- Script: MIT licence (see `LICENSE`).
- Embedded font: Cinzel, (c) 2020 The Cinzel Project Authors, SIL Open Font License 1.1.
- Expansion logos: (c) SQUARE ENIX CO., LTD. All Rights Reserved. Official FINAL FANTASY XIV logos, shown here as unofficial fan use.
- FINAL FANTASY is a registered trademark of Square Enix Holdings Co., Ltd. This project is not affiliated with or endorsed by Square Enix.
- Made by Dawn Aeri of Zodiark, with the help of Claude (Anthropic). Unofficial fan tool.
