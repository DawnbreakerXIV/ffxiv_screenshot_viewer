# FFXIV Screenshot Viewer

Turn your FINAL FANTASY XIV screenshot folder into a searchable gallery that opens in your web browser. 100% offline and private. Nothing is ever uploaded.

## Download

**[Download the viewer (ZIP)](https://github.com/DawnbreakerXIV/ffxiv_screenshot_viewer/archive/refs/heads/main.zip)**

Unzip it anywhere and you will find `ffxiv_screenshot_viewer_v1.0.py`. That one file is the whole program.

## What it does

- Finds your screenshot folder by itself, plus an optional backup folder (external drive, NAS...)
- Sorts everything by date, with search, a date picker and favourites
- Full-size viewer with zoom, slideshow and fullscreen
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

- **Windows:** double-click `ffxiv_screenshot_viewer_v1.0.py`. A black window appears for a moment, then your gallery opens in your browser.
- **macOS / Linux:** open *Terminal*, type `python3 ` (with a space after it), drag the file into the window, press Enter.

The viewer also saves a page called `ffxiv_screenshots_v1.0.html` next to the script. Next time you can simply open that page. To pick up new screenshots, run the script again.

### 4. (Optional) If it can't find your screenshots

In the gallery, click **Change Folder**, paste the full path of your screenshot folder, click **Download .py File**, and run the downloaded file. FFXIV normally saves screenshots here:

`Documents\My Games\FINAL FANTASY XIV - A Realm Reborn\screenshots`

Tip: in File Explorer, click the folder's address bar and copy what is shown.

### 5. Using the gallery

- **Click** a screenshot to open it. Use the arrow keys to move through them, **Esc** to close.
- **Click the ♥** to mark a favourite.
- **Filter & Sort** lets you search and choose dates. **Immersion** starts the screenshot wall.
- Press **B** to blur everything instantly.
- The palette button changes the theme.

### Something went wrong?

| Problem | Fix |
|---|---|
| "python is not recognized" | Python is not installed, or "Add to PATH" was not ticked. Reinstall it with the box ticked. |
| The gallery is empty | Use **Change Folder** (step 4). |
| It feels slow | Open *Filter & Sort* and turn on **Lite mode**. |
| Copy image does not work | Run it in live mode instead (see below). |

## For advanced users

```bash
python ffxiv_screenshot_viewer_v1.0.py                          # auto-detect everything
python ffxiv_screenshot_viewer_v1.0.py "<folder>" "<backup>"    # choose folders
python ffxiv_screenshot_viewer_v1.0.py --serve                  # live mode: folder picker, Apply Now, Rescan, copy image
python ffxiv_screenshot_viewer_v1.0.py --thumbs                 # small previews (needs: pip install pillow)
```

Other options: `--port N`, `--no-open`, `--open`, `--no-subfolders`, `--version`. Requires Python 3.7+ and any modern browser. No packages needed.

## Privacy

This tool works completely offline. No accounts, no tracking, and nothing is ever uploaded or loaded from the internet (fonts included).

- Your screenshots are never moved, edited, or deleted.
- It's just one plain-text file with no installer or background processes, so you can open it and read every line yourself.
- Live mode (`--serve`) stays strictly on your computer and isn't visible to other devices on your Wi-Fi.
- Press **B** to instantly blur the screen; your Mac or Windows username is also hidden automatically.

One thing to know: the generated `.html` page contains your folder paths and file names (not your images). So if you share anything, **share the script, NEVER the generated page.**

## Credits and licence

- Script: MIT licence (see `LICENSE`).
- Embedded font: Cinzel, (c) 2020 The Cinzel Project Authors, SIL Open Font License 1.1.
- FINAL FANTASY is a registered trademark of Square Enix Holdings Co., Ltd. This project is not affiliated with or endorsed by Square Enix.
- Made by Dawn Aeri of Zodiark, with the help of Claude (Anthropic). Unofficial fan tool.
