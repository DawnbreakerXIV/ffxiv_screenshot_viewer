#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FINAL FANTASY XIV - Screenshot Viewer builder
=============================================
Scans your FFXIV screenshots (one or two folders) and writes ONE standalone HTML
viewer that opens straight from disk. Nothing needs configuring: the script looks
for your screenshot folder and for a backup drive on its own.

Usage
-----
    python ffxiv_screenshot_viewer.py                      auto-detect everything
    python ffxiv_screenshot_viewer.py "<folder>" "<backup>"   use these folders
    python ffxiv_screenshot_viewer.py --serve              live mode (native folder
                                                           picker, instant apply,
                                                           rescan button)
    python ffxiv_screenshot_viewer.py --thumbs             also build small preview
                                                           images (needs Pillow, optional)
    options: --port N   --no-open   --open

Requirements: Python 3.7+ and any browser from the last few years. No packages needed.
Windows: you can simply double-click this file - it builds the viewer and opens it.
macOS / Linux: run it from a terminal with  python3 ffxiv_screenshot_viewer.py

Made by Dawn Aeri of Zodiark, with the help of Claude (Anthropic). Unofficial fan tool;
FINAL FANTASY is a registered trademark of Square Enix Holdings Co., Ltd.
Expansion logos shown in the viewer: (c) SQUARE ENIX CO., LTD. All Rights Reserved.

Screenshots and dates
---------------------
  * Sub-folders are included (turn off with --no-subfolders or SCAN_SUBFOLDERS = False).
  * Dates are read from these file names:
        ffxiv_DDMMYYYY_HHMMSS_mmm                  (the game's own format)
        FINAL FANTASY XIV Online_YYYYMMDDHHMMSS
        <anything> DD_MM_YYYY HH_MM_SS             (day/month order worked out per folder)
        <anything> YYYY-MM-DD HH-MM-SS
    Everything is validated (real calendar date, sane year), so look-alike names are
    never mis-read. Files with no usable date use their modified date (shown in italics).
  * Only the first two formats are ever used to auto-detect a folder.

Patch labels
------------
  Each screenshot is matched to the patch that was live when it was taken. The patch
  timeline (PATCH_TABLE below) is in GMT, while the date in a file name is your computer's
  clock, so the script converts it using SCREENSHOT_TIMEZONE (empty = this computer's own
  timezone, daylight saving included). A patch counts as live from PATCH_LIVE_TIME_UK on its
  release date (10:00 GMT, or 09:00 GMT during British Summer Time); expansion early access
  uses the same time. Screenshots from the original 2010-2012 game (version 1.0, "Legacy") are
  labelled 1.X, those taken after its shutdown but before A Realm Reborn early access (alpha and
  beta testing) 2.0b, and anything older than March 2010 gets no label. Add a row to
  PATCH_TABLE for each new patch.

Version history   (bump __version__ below and add a line here for every change)
-------------------------------------------------------------------------------
  1.0    19 Dec 2026 First public release. Standalone offline viewer for one or two
                     screenshot folders; FFXIV-style UI with Eorzea clock; favourites,
                     search, date filter, lightbox, slideshow and immersion wall;
                     auto-detects folders (Windows, macOS, Linux); sub-folders scanned;
                     several file-name date formats; nine interface themes (Dawn plus the
                     game's Dark, Light, Classic FF and Clear Blue / White / Green / Grey /
                     Pink); Lite mode and optional preview images for older computers;
                     privacy blur and masked paths; "Download .py File" / --serve folder
                     changing.
  1.1    23 Dec 2026 Patch labels: every screenshot now shows the game patch it was taken in
                     (patch number, patch name and expansion), worked out from its date and
                     time against a built-in patch timeline (A Realm Reborn to Evercold).
                     Shown on each card and in the full-size viewer, and searchable.
                     The full-size viewer also shows the expansion's logo in a fixed box.
                     Older screenshots are labelled too: 1.X "Legacy" (the original 2010-2012
                     game) and 2.0 beta testing. Search "6.x" to find every patch of an
                     expansion. A / D step through the full-size viewer like the arrow keys.
                     The Favourite button no longer changes size, the Dawn tabs are centred,
                     and the Theme and Info buttons swapped places. New settings: SHOW_PATCHES,
                     SCREENSHOT_TIMEZONE, PATCH_LIVE_TIME_UK.
                     Smarter search: filters separated by commas must all match ("endwalker,
                     december"); "or" for either, "-" to leave something out; patches (7.58,
                     6.x, 7.5x), expansion names and abbreviations (ARR, HW, StB, ShB, EW, DT,
                     EC), months, years, weekdays, days and times are all understood. Your
                     filters show as chips with match counts, filters that can never be true
                     together are flagged with a one-click fix. Grid cards slim their footer
                     down as you add columns, so nothing is cut off.
  1.2    29 Dec 2026 Search accepts ranges: "6.0 to 6.5", "2019 to 2021", "EW to DT",
                     "after 6.3", "before 2020", and "since 6.3", "until 2020" (which count the
                     patch or year itself). "Save favourites" and "Load favourites"
                     (Favourites tab) back your favourites up to a file; loading matches by
                     file name, so they survive moving your screenshots. "Group headings" in
                     Filter & Sort can show month and year, patch (with the expansion
                     logo), or both. Lighter on big folders: cards are only drawn as they
                     scroll into view (far fewer page elements), and search warnings are
                     worked out once per search instead of on every change. Each run also
                     picks up your newest saved favourites file (AUTO_LOAD_FAVOURITES), and a dot
                     on the Favourites tab shows when changes are not saved to a file yet.

Choosing folders
----------------
  * Easiest : open the viewer, click "Change Folder", paste a full path and click
              "Download .py File". Run the downloaded script and refresh the page.
  * --serve : "Browse Folder" opens a real folder dialog and "Apply Now" switches
              folders instantly (and saves them into this script).
  * Or edit the three settings below by hand. Leave them empty for auto-detect.

A browser can never read the full disk path of a folder, which is why the native
picker only exists in --serve mode. Everything else works from a plain file://.
"""
from __future__ import annotations

import argparse
import bisect
import glob
import hashlib
import html
import json
import mimetypes
import os
import queue
import re
import shutil
import sys
import tempfile
import threading
import traceback
import urllib.parse
import webbrowser
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

__version__ = "1.2"
RELEASE_DATE = "29 December 2026"

# ==============================================================================
# SETTINGS  (all optional - leave a value empty "" to auto-detect it)
# The "Download .py File" button and "Apply Now" rewrite the two folder lines.
# ==============================================================================

SCREENSHOT_DIR = ""          # your main screenshot folder
BACKUP_SCREENSHOT_DIR = ""   # optional second folder (external drive, NAS, backup...)
OUTPUT_HTML = ""             # where to write the viewer; empty = next to this script
SCAN_SUBFOLDERS = True       # also include screenshots that sit inside sub-folders
SHOW_PATCHES = True          # label every screenshot with the game patch it was taken in
AUTO_LOAD_FAVOURITES = True  # pick up the newest ffxiv_favourites_*.json (next to this script or in Downloads) each run

# Patch labels compare the time in each file name (your computer's clock) with the GMT patch timeline.
SCREENSHOT_TIMEZONE = ""            # "" = this computer's timezone; or "UTC", "+01:00", "-05:00", "Europe/Lisbon"
PATCH_LIVE_TIME_UK = "10:00"        # patches and early access go live at this UK clock time (10:00 GMT, or 09:00 GMT in British Summer Time)

# ==============================================================================
# Look & wording (purely cosmetic)
# ==============================================================================

PAGE_TITLE = "FINAL FANTASY XIV Screenshots Viewer"
BRAND_EYEBROW = "Final Fantasy XIV"
BRAND_TITLE = "Screenshot Gallery"
BRAND_SUB = ""                       # optional small line under the title (empty = none)
LABEL_LOCAL = "Main Folder"          # e.g. "Laptop", "PC", "Steam Deck"
LABEL_BACKUP = "Backup Folder"       # e.g. "External Hard Drive", "NAS"

CREDIT_AUTHOR = "Dawn Aeri"
CREDIT_SERVER = "Zodiark"

DEFAULT_PORT = 8765

# File-name recognition (matched against the name WITHOUT its extension, case-insensitive).
#   STRONG  patterns identify a FFXIV screenshot by its name; only these are used to auto-detect folders.
#   GENERIC patterns merely give a DATE to files inside a folder you already chose.
_STEM_FFXIV = re.compile(r"^ffxiv_(\d{2})(\d{2})(\d{4})_(\d{2})(\d{2})(\d{2})_(\d{3})$", re.IGNORECASE)   # ffxiv_DDMMYYYY_HHMMSS_mmm
_STEM_MAC = re.compile(r"^FINAL FANTASY XIV Online_(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})$", re.IGNORECASE)  # ..._YYYYMMDDHHMMSS
_STEM_DMY = re.compile(r"^.+? (\d{2})_(\d{2})_(\d{4}) (\d{2})_(\d{2})_(\d{2})(?: \(\d+\))?$")             # <name> DD_MM_YYYY HH_MM_SS
_STEM_ISO = re.compile(r"^(?:.*?[ _-])?(\d{4})-(\d{2})-(\d{2})[ _T-](\d{2})[-_.](\d{2})[-_.](\d{2})(?:[-_.]\d+)?(?: \(\d+\))?$")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


# ==============================================================================
# Folder resolution - nothing below is specific to one person, language or PC
# ==============================================================================

def _clean(raw: str) -> str:
    """Trim whitespace and stray quotes, e.g. a path pasted with its quotes still on it."""
    return (raw or "").strip().strip('"').strip("'").strip()


def _as_path(raw: str) -> Path | None:
    """Turn text typed or pasted by the user into a Path (a leading ~ means the home folder); None if it is empty."""
    raw = _clean(raw)
    if not raw:
        return None
    try:
        return Path(raw).expanduser()
    except (OSError, RuntimeError, ValueError):
        return None


def _is_dir(p: Path | None) -> bool:
    """True if the path exists and is a folder; never raises (unreadable drives count as False)."""
    if p is None:
        return False
    try:
        return p.is_dir()
    except OSError:
        return False


def _resolve(p: Path) -> Path:
    """Absolute version of a path; falls back to the path as given if it cannot be resolved."""
    try:
        return p.resolve()
    except (OSError, RuntimeError):
        return Path(os.path.abspath(str(p)))


def _subdirs(p: Path, limit: int = 500) -> list[Path]:
    """Direct sub-folders of p (never raises, never huge)."""
    out: list[Path] = []
    try:
        with os.scandir(p) as it:
            for e in it:
                try:
                    if e.is_dir():
                        out.append(Path(e.path))
                except OSError:
                    continue
                if len(out) >= limit:
                    break
    except OSError:
        pass
    return out


def _count_ffxiv(folder: Path, depth: int = 2, cap: int = 3000) -> int:
    """FFXIV-named screenshots in a folder (and, within limits, its sub-folders). Strong names only."""
    n = 0
    seen = 0
    stack = [(str(folder), 0)]
    while stack:
        path, level = stack.pop()
        try:
            it = os.scandir(path)
        except OSError:
            continue
        with it:
            for e in it:
                if level:
                    seen += 1
                    if seen > cap:
                        return n
                try:
                    if e.is_dir(follow_symlinks=False):
                        if level < depth and not e.name.startswith((".", "@", "$")):
                            stack.append((e.path, level + 1))
                        continue
                except OSError:
                    continue
                if classify_name(e.name)[0] == "ffxiv":
                    n += 1
    return n


def _windows_known_folder(guid: str) -> Path | None:
    """Real Documents / Pictures location on Windows (handles OneDrive redirection & localized names)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class _GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

        u = uuid.UUID(guid)
        g = _GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8).from_buffer_copy(u.bytes[8:]))
        buf = ctypes.c_wchar_p()
        fn = ctypes.windll.shell32.SHGetKnownFolderPath
        fn.argtypes = [ctypes.POINTER(_GUID), wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
        fn.restype = ctypes.c_long
        if fn(ctypes.byref(g), 0, None, ctypes.byref(buf)) != 0 or not buf.value:
            return None
        result = Path(buf.value)
        ctypes.windll.ole32.CoTaskMemFree(buf)
        return result
    except Exception:  # any Windows API failure just means "folder not found this way"
        return None


_FOLDERID_DOCUMENTS = "FDD39AD0-238F-46AF-ADB4-6C85480369C7"
_FOLDERID_PICTURES = "33E28130-4E1E-4676-835A-98395C3BC3BB"
_XIV_NAME = re.compile(r"ffxiv|final\s*fantasy\s*xiv|\bxiv\b", re.IGNORECASE)


def _user_base_dirs() -> list[Path]:
    """Places people keep things in: real Documents/Pictures, OneDrive (any language), home."""
    home = Path.home()
    bases: list[Path] = []

    def add(p: Path | None) -> None:
        if p is not None and p not in bases and _is_dir(p):
            bases.append(p)

    add(_windows_known_folder(_FOLDERID_DOCUMENTS))
    add(_windows_known_folder(_FOLDERID_PICTURES))
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        v = os.environ.get(var)
        if v:
            root = Path(v)
            for sub in ("Documents", "Pictures"):
                add(root / sub)
            add(root)
    add(home / "Documents")
    add(home / "Pictures")
    for od in sorted(glob.glob(glob.escape(str(home)) + os.sep + "OneDrive*")):
        root = Path(od)
        for sub in _subdirs(root):
            add(sub)          # whatever the language calls Documents / Pictures
        add(root)
    for cs in sorted(glob.glob(glob.escape(str(home)) + "/Library/CloudStorage/*")):   # macOS: OneDrive, Dropbox, Google Drive...
        root = Path(cs)
        add(root / "Documents")
        add(root / "Pictures")
        add(root)
    add(home / "Library" / "Mobile Documents" / "com~apple~CloudDocs")                 # macOS: iCloud Drive
    add(home)
    return bases


def _local_candidates() -> list[Path]:
    """Every place FFXIV screenshots usually live: Documents/My Games, any folder named like the game, plus XIVLauncher, Steam Proton and macOS Wine locations."""
    out: list[Path] = []

    def add(p: Path) -> None:
        if p not in out:
            out.append(p)

    for base in _user_base_dirs():
        for game in _subdirs(base / "My Games"):
            if _XIV_NAME.search(game.name):
                add(game / "screenshots")
        for d in _subdirs(base):
            if _XIV_NAME.search(d.name):
                add(d)
                add(d / "screenshots")
                for sub in _subdirs(d):
                    if "screenshot" in sub.name.lower():
                        add(sub)

    # Linux (XIVLauncher / Steam Proton) and macOS (Wine bottle) - best effort
    home = glob.escape(str(Path.home()))
    game = "My Games" + os.sep + "FINAL FANTASY XIV - A Realm Reborn" + os.sep + "screenshots"
    patterns = [home + "/.xlcore/ffxivConfig/screenshots"]
    wine_roots = [
        home + "/.xlcore/wineprefix",
        home + "/.steam/steam/steamapps/compatdata/39210/pfx",
        home + "/.local/share/Steam/steamapps/compatdata/39210/pfx",
        home + "/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/compatdata/39210/pfx",
        home + "/Library/Application Support/FINAL FANTASY XIV ONLINE/Bottles/*",   # macOS
        home + "/Library/Application Support/CrossOver/Bottles/*",                  # macOS CrossOver
    ]
    for wr in wine_roots:
        for docs in ("Documents", "My Documents"):
            patterns.append(wr + "/drive_c/users/*/" + docs + "/" + game.replace(os.sep, "/"))
    for pat in patterns:
        for m in sorted(glob.glob(pat)):
            add(Path(m))
    return out


def auto_detect_local() -> Path | None:
    """Pick the screenshot folder: the candidate holding the most FFXIV-named files, or else the first one that exists."""
    best: Path | None = None
    best_n = 0
    first_existing: Path | None = None
    for c in _local_candidates():
        if not _is_dir(c):
            continue
        if first_existing is None:
            first_existing = c
        n = _count_ffxiv(c)
        if n > best_n:
            best, best_n = c, n
    chosen = best or first_existing
    return _resolve(chosen) if chosen else None


_HINT = re.compile(r"ffxiv|final\s*fantasy|\bxiv\b|screenshot|backup|archive|eorzea|games?|pictures|photos|my\s*games", re.IGNORECASE)


def _external_roots() -> list[Path]:
    """Top-level folders of external or secondary drives (Windows drive letters, /Volumes, /media, /mnt), skipping the system drive; used to find a backup folder."""
    roots: list[Path] = []
    if os.name == "nt":
        system = (os.environ.get("SystemDrive") or "C:").upper()[:2]
        try:
            import ctypes
            drive_type = ctypes.windll.kernel32.GetDriveTypeW
        except Exception:  # Windows drive API unavailable: treat every drive as fixed
            drive_type = None
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            drv = f"{letter}:"
            if drv == system:
                continue
            root = drv + "\\"
            if drive_type is not None and drive_type(root) not in (2, 3):  # removable or fixed only
                continue
            if _is_dir(Path(root)):
                roots.append(Path(root))
    else:
        for pat in ("/Volumes/*", "/media/*", "/media/*/*", "/run/media/*/*", "/mnt/*"):
            for m in sorted(glob.glob(pat)):
                if not _is_dir(Path(m)):
                    continue
                try:
                    if os.path.realpath(m) == "/":   # macOS: /Volumes/Macintosh HD is just the boot disk
                        continue
                except OSError:
                    continue
                roots.append(Path(m))
    return roots


def auto_detect_backup(primary: Path | None) -> Path | None:
    """Best folder (most FFXIV captures) on another drive. Never guesses a random photo folder."""
    best: Path | None = None
    best_n = 0
    budget = 250  # max folders inspected, keeps this instant even on huge drives

    def consider(folder: Path) -> None:
        nonlocal best, best_n, budget
        if budget <= 0:
            return
        budget -= 1
        rp = _resolve(folder)
        if primary is not None and rp == primary:
            return
        n = _count_ffxiv(rp)
        if n > best_n:
            best, best_n = rp, n

    for root in _external_roots():
        consider(root)
        for d1 in _subdirs(root, 200):
            if not _HINT.search(d1.name):
                continue
            consider(d1)
            for d2 in _subdirs(d1, 100):
                if not _HINT.search(d2.name):
                    continue
                consider(d2)
                for d3 in _subdirs(d2, 50):
                    if _HINT.search(d3.name):
                        consider(d3)
    return best


def resolve_screenshot_dir(cli: str | None, notes: list[str]) -> Path | None:
    """Choose the main folder: command line first, then the SCREENSHOT_DIR setting, then auto-detect. Explains each fallback in `notes`."""
    for label, raw in (("Command-line folder", cli), ("SCREENSHOT_DIR", SCREENSHOT_DIR)):
        p = _as_path(raw or "")
        if p is None:
            continue
        if _is_dir(p):
            return _resolve(p)
        notes.append(f"{label} was not found: {_clean(raw or '')}")
    found = auto_detect_local()
    if found:
        notes.append(f"Auto-detected your screenshot folder: {found}")
        return found
    notes.append(
        "Could not find your FFXIV screenshot folder automatically. Open the viewer and use "
        "'Change Folder', or run:  python ffxiv_screenshot_viewer.py \"<your screenshot folder>\""
    )
    return None


def resolve_backup_dir(primary: Path | None, cli: str | None, notes: list[str]) -> Path | None:
    """Choose the optional backup folder: command line, then BACKUP_SCREENSHOT_DIR, then a look through external drives. Never returns the main folder."""
    for label, raw in (("Command-line backup folder", cli), ("BACKUP_SCREENSHOT_DIR", BACKUP_SCREENSHOT_DIR)):
        p = _as_path(raw or "")
        if p is None:
            continue
        if not _is_dir(p):
            notes.append(f"{label} was not found (drive unplugged?): {_clean(raw or '')}")
            continue
        rp = _resolve(p)
        if primary is not None and rp == primary:
            notes.append(f"{label} is the same as the main folder; ignored.")
            continue
        return rp
    found = auto_detect_backup(primary)
    if found:
        notes.append(f"Auto-detected a backup folder: {found}")
    return found


def _unversioned(stem: str) -> str:
    """'name_v1.0' -> 'name' (so a version bump never orphans the preview-image cache)."""
    return re.sub(r"[_-]v\d+(?:\.\d+)*$", "", stem)


def output_name() -> str:
    """File name of the generated page; it carries the version so old pages are not overwritten by a newer script."""
    return f"ffxiv_screenshots_v{__version__}.html"


def resolve_output_path() -> Path:
    """Where the generated page should go: OUTPUT_HTML if set, otherwise next to this script."""
    name = output_name()
    p = _as_path(OUTPUT_HTML)
    if p is not None:
        return _resolve(p if p.suffix.lower() in (".html", ".htm") else p / name)
    sp = _script_path()
    return (sp.parent if sp else Path.cwd()) / name


# ==============================================================================
# Saved favourites
# ==============================================================================

def _linux_downloads_folder(home: Path) -> Path | None:
    """The Downloads folder a Linux desktop has set, which may have a translated name (for example ~/Descargas)."""
    value = os.environ.get("XDG_DOWNLOAD_DIR")
    if not value:
        try:
            for line in (home / ".config" / "user-dirs.dirs").read_text(encoding="utf-8").splitlines():
                m = re.match(r'\s*XDG_DOWNLOAD_DIR\s*=\s*"(.*)"', line)
                if m:
                    value = m.group(1)
        except OSError:
            return None       # not a Linux desktop, or the file is missing
    if not value:
        return None
    return Path(value.replace("$HOME", str(home))).expanduser()


def find_favourites_file() -> dict | None:
    """Newest ffxiv_favourites_*.json saved by the viewer, looked for next to this script and in the Downloads folder.

    Returns {"id", "name", "favourites"} for the page to add to the browser's favourites, or None.
    The id comes from the file's contents, so the page can tell it has already loaded this exact file.
    """
    if not AUTO_LOAD_FAVOURITES:
        return None
    sp = _script_path()
    home = Path.home()
    folders = [sp.parent if sp else Path.cwd(), home / "Downloads"]
    folders += [Path(d) / "Downloads" for d in sorted(glob.glob(glob.escape(str(home)) + os.sep + "OneDrive*"))]   # OneDrive keeps Downloads here
    xdg = _linux_downloads_folder(home)
    if xdg:
        folders.append(xdg)
    found = []
    for folder in folders:
        try:
            for path in folder.glob("ffxiv_favourites_*.json"):
                found.append((path.stat().st_mtime, path))
        except OSError:
            continue    # the folder does not exist or cannot be read
    for _, path in sorted(found, key=lambda item: item[0], reverse=True):
        try:
            raw = path.read_bytes()
            data = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError):
            continue    # unreadable or not JSON: try the next newest file
        if isinstance(data, dict) and data.get("app") == "ffxiv-screenshot-viewer" and isinstance(data.get("favourites"), list):
            return {"id": hashlib.sha1(raw).hexdigest()[:12], "name": path.name, "favourites": data["favourites"]}
    return None


# ==============================================================================
# Patch timeline  (release dates are GMT; each row: patch, date, expansion, patch name, early access?)
# To add a new patch, append one row at the end. Sub-patches use the name of their main patch.
# ==============================================================================


def _hhmm_ms(text: str, default: int) -> int:
    """Parse "HH:MM" into milliseconds since midnight, or return `default` if it is not a valid time."""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", text or "")
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return (int(m.group(1)) * 60 + int(m.group(2))) * 60_000
    return default


def _is_uk_summer_time(year: int, month: int, day: int) -> bool:
    """British Summer Time: from the last Sunday of March to the last Sunday of October (clocks change at 01:00 GMT)."""
    def last_sunday(m: int) -> date:
        last = date(year, m, 31)
        return last - timedelta(days=(last.weekday() + 1) % 7)
    return last_sunday(3) <= date(year, month, day) < last_sunday(10)


def _tz_setting():
    """SCREENSHOT_TIMEZONE -> ('system', None) | ('fixed', offset_ms) | ('zone', ZoneInfo)."""
    raw = (SCREENSHOT_TIMEZONE or "").strip()
    if not raw or raw.lower() in ("local", "system", "auto"):
        return "system", None
    if raw.upper() in ("UTC", "GMT", "Z"):
        return "fixed", 0
    m = re.match(r"^(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?$", raw, re.IGNORECASE)
    if m:
        off = (int(m.group(2)) * 60 + int(m.group(3) or 0)) * 60_000
        return "fixed", (off if m.group(1) == "+" else -off)
    try:
        from zoneinfo import ZoneInfo  # Python 3.9+
        return "zone", ZoneInfo(raw)
    except Exception:  # unknown name, or zoneinfo is missing (Python before 3.9)
        print(f"  ! Unknown SCREENSHOT_TIMEZONE {raw!r}; using this computer's timezone instead.")
        return "system", None


class _PatchLocator:
    """Finds the patch that was live for a screenshot time. Screenshot times are pseudo-UTC wall-clock
    values (see _mk_ts), so they are first turned into real GMT, then compared with the release times."""

    def __init__(self) -> None:
        self.mode, self.tz = _tz_setting()
        uk_ms = _hhmm_ms(PATCH_LIVE_TIME_UK, 10 * 3_600_000)
        self.live = []
        for _patch, day, _exp, _name, _early in PATCH_TABLE:
            y, mo, d = (int(x) for x in day.split("-"))
            summer = 3_600_000 if _is_uk_summer_time(y, mo, d) else 0   # UK clock is one hour ahead of GMT
            self.live.append(_mk_ts(y, mo, d, 0, 0, 0) + uk_ms - summer)
        self._off: dict[int, int] = {}      # offset (ms) from wall clock to GMT, cached per hour

    def _offset(self, ts: int) -> int:
        if self.mode == "fixed":
            return -self.tz
        hour = ts // 3_600_000
        off = self._off.get(hour)
        if off is None:
            try:
                naive = datetime.fromtimestamp(hour * 3600, timezone.utc).replace(tzinfo=None)
                aware = naive.replace(tzinfo=self.tz) if self.mode == "zone" else naive.astimezone()
                off = int(aware.timestamp()) * 1000 - hour * 3_600_000
            except (OverflowError, OSError, ValueError):
                off = 0
            self._off[hour] = off
        return off

    def index(self, ts: int) -> int:
        """Row in PATCH_TABLE, or -1 (no timestamp, or before A Realm Reborn early access)."""
        if not ts:
            return -1
        utc = ts + self._offset(ts)
        i = bisect.bisect_right(self.live, utc) - 1
        return i


def patch_rows_for_js() -> list:
    """The patch timeline in the shape the page's JavaScript expects: [patch, expansion, name, release date]."""
    return [[p, exp, name, d] for p, d, exp, name, _ea in PATCH_TABLE]


# ==============================================================================
# Expansion logos  (shown next to the patch name in the full-size viewer)
# Official FINAL FANTASY XIV expansion logos, (c) SQUARE ENIX CO., LTD. All Rights Reserved.
# Embedded here as small WebP images so the viewer stays one offline file. Unofficial fan use.
# ==============================================================================


def logos_for_js(used: set) -> dict:
    """Expansion name -> data: URI, only for the expansions that actually appear in your screenshots."""
    return {n: "data:image/webp;base64," + b for n, b in _LOGOS_B64.items() if n in used}


# ==============================================================================
# Scanning
# ==============================================================================

def _mk_ts(year: int, month: int, day: int, hour: int, minute: int, second: int, ms: int = 0) -> int:
    """Wall-clock fields -> pseudo-UTC epoch ms (0 when invalid). The clock values are kept as written,
    so the viewer shows what the file name says whatever your timezone is."""
    if not (2000 <= year <= 2100):
        return 0
    try:
        dt = datetime(year, month, day, hour, minute, second, 0, tzinfo=timezone.utc)
        return int(dt.timestamp()) * 1000 + ms
    except (ValueError, OverflowError, OSError):
        return 0


def classify_name(filename: str):
    """-> (kind, data).  kind: 'skip' (not an image) | 'ffxiv' (strong, data=ts) | 'exact' (data=ts)
    | 'dmy' (data=(a,b,year,H,M,S), day/month order unknown yet) | 'none'."""
    stem, ext = os.path.splitext(filename)
    if ext.lower() not in IMAGE_EXTS:
        return "skip", None
    m = _STEM_FFXIV.match(stem)
    if m:
        d, mo, y, h, mi, sec, ms = (int(x) for x in m.groups())
        ts = _mk_ts(y, mo, d, h, mi, sec, ms)
        return ("ffxiv", ts) if ts else ("none", None)
    m = _STEM_MAC.match(stem)
    if m:
        y, mo, d, h, mi, sec = (int(x) for x in m.groups())
        ts = _mk_ts(y, mo, d, h, mi, sec)
        return ("ffxiv", ts) if ts else ("none", None)
    m = _STEM_ISO.match(stem)
    if m:
        y, mo, d, h, mi, sec = (int(x) for x in m.groups())
        ts = _mk_ts(y, mo, d, h, mi, sec)
        return ("exact", ts) if ts else ("none", None)
    m = _STEM_DMY.match(stem)
    if m:
        a, b, y, h, mi, sec = (int(x) for x in m.groups())
        if _mk_ts(y, b, a, h, mi, sec) or _mk_ts(y, a, b, h, mi, sec):  # valid in at least one reading
            return "dmy", (a, b, y, h, mi, sec)
    return "none", None


def parse_ffxiv_timestamp(filename: str) -> int:
    """Timestamp (ms) for a FFXIV-style file name, 0 otherwise. Kept for compatibility."""
    kind, data = classify_name(filename)
    return data if kind == "ffxiv" else 0


def _decide_day_first(cands: list) -> bool:
    """Is 'NN_NN_YYYY' day-first (True) or month-first (False) in this folder?
    Evidence: a value above 12 settles it (strong), file dates break the rest (weak); default day-first."""
    dmy = mdy = 0
    for (a, b, y, _h, _mi, _s), mtime in cands:
        if a > 12 and b <= 12:
            dmy += 3
        elif b > 12 and a <= 12:
            mdy += 3
        elif a != b and mtime:
            try:
                taken = datetime.fromtimestamp(mtime).date()
                for is_dmy, (mo, d) in ((True, (b, a)), (False, (a, b))):
                    try:
                        if abs((date(y, mo, d) - taken).days) <= 1:
                            if is_dmy:
                                dmy += 1
                            else:
                                mdy += 1
                    except ValueError:
                        pass
            except (OverflowError, OSError, ValueError):
                pass
    return mdy <= dmy


def _ts_from_mtime(mtime: float) -> int:
    """Timestamp from a file's modified time, on the same wall-clock convention as dates parsed from file names."""
    try:
        dt = datetime.fromtimestamp(mtime)  # local wall clock, same convention as file-name dates
        return _mk_ts(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)
    except (OverflowError, OSError, ValueError):
        return 0


def _md5_hex(text: str) -> str:
    """MD5 hex digest of a text, used only to make stable short keys (not for security)."""
    data = text.encode("utf-8")
    try:
        return hashlib.md5(data, usedforsecurity=False).hexdigest()
    except TypeError:  # very old Pythons
        return hashlib.md5(data).hexdigest()


_SKIP_DIR_NAMES = {"thumbs", "__macosx", "system volume information", "node_modules"}
# macOS "packages" look like folders but hold app/library internals (a Photos library would flood the viewer)
_SKIP_DIR_SUFFIXES = (".photoslibrary", ".aplibrary", ".migratedphotolibrary", ".imovielibrary", ".app", ".bundle", ".framework", ".lrdata")
MAX_DEPTH = 8
MAX_FILES = 300_000


def scan_screenshots(folder: Path | None, source_tag: str, exclude=()) -> list[dict]:
    """Fast scan (sub-folders included). Each item: key, name, rel ('/' path inside the folder), ts (ms),
    ftime (date came from the file's modified time), full (Path). `exclude`: folders to ignore (our previews)."""
    if folder is None or not _is_dir(folder):
        return []
    base = _resolve(folder)
    base_s = str(base)
    ex_paths = {os.path.normcase(str(_resolve(Path(p)))) for p in exclude}
    ex_names = {Path(p).name.lower() for p in exclude}

    raw: list[tuple] = []
    stack = [(base_s, "", 0)]
    while stack and len(raw) < MAX_FILES:
        dpath, rel_prefix, depth = stack.pop()
        try:
            it = os.scandir(dpath)
        except OSError as exc:
            if depth == 0:
                print(f"  ! Could not read {base}: {exc}")
            continue
        with it:
            for e in it:
                name = e.name
                try:
                    is_dir = e.is_dir(follow_symlinks=False)  # never follow links: no loops
                except OSError:
                    continue
                if is_dir:
                    low = name.lower()
                    if (SCAN_SUBFOLDERS and depth < MAX_DEPTH and not low.startswith((".", "@", "$"))
                            and low not in _SKIP_DIR_NAMES and not low.endswith(_SKIP_DIR_SUFFIXES) and low not in ex_names
                            and os.path.normcase(e.path) not in ex_paths):
                        stack.append((e.path, rel_prefix + name + "/", depth + 1))
                    continue
                if name.startswith("._"):
                    continue
                kind, data = classify_name(name)
                if kind == "skip":
                    continue
                try:
                    if not e.is_file():
                        continue
                    mtime = e.stat().st_mtime if kind in ("none", "dmy") else 0.0
                except OSError:
                    continue
                raw.append((name, rel_prefix, kind, data, mtime))

    day_first = _decide_day_first([(d, m) for _n, _r, k, d, m in raw if k == "dmy"])
    items: list[dict] = []
    for name, rel_prefix, kind, data, mtime in raw:
        ts = 0
        if kind in ("ffxiv", "exact"):
            ts = data
        elif kind == "dmy":
            a, b, y, h, mi, sec = data
            first, second = ((a, b) if day_first else (b, a))          # (day, month)
            ts = _mk_ts(y, second, first, h, mi, sec) or _mk_ts(y, first, second, h, mi, sec)
        ftime = False
        if not ts and mtime:
            ts = _ts_from_mtime(mtime)
            ftime = bool(ts)
        rel = rel_prefix + name
        full = Path(os.path.join(base_s, *rel.split("/")))
        # NOTE: the key formula is unchanged from earlier versions so that
        # favourites you already saved in your browser keep working.
        items.append({
            "key": "ss_" + _md5_hex(f"{source_tag}:{full}")[:12],
            "name": name,
            "rel": rel,
            "ts": ts,
            "ftime": ftime,
            "full": full,
        })
    items.sort(key=lambda x: (-x["ts"], x["rel"]))
    return items


def folder_uri_prefix(folder: Path | None) -> str:
    """file:// address of a folder, with a trailing slash, so the page can build image links from relative paths."""
    if folder is None:
        return ""
    uri = _resolve(folder).as_uri()
    return uri if uri.endswith("/") else uri + "/"


def day_count(items: list[dict]) -> int:
    """Number of distinct calendar days that have at least one screenshot."""
    days = set()
    for it in items:
        if it["ts"]:
            days.add(it["ts"] // 86_400_000)
    return len(days)


# ==============================================================================
# Self-source (used by "Download .py File") + config rewriting
# ==============================================================================

def _script_path() -> Path | None:
    """Path of this script, or None when it is running without a file (for example pasted into a console)."""
    try:
        return Path(__file__).resolve()
    except NameError:
        return None


def get_script_source() -> str:
    """This script's own source text, embedded in the page so "Download .py File" works offline."""
    p = _script_path()
    if p is None:
        return ""
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _py_literal(val: str) -> str:
    """Render a value as a Python string literal for writing a setting back into the script."""
    # A JSON string is also a valid Python string literal (and JS builds it the same way).
    return json.dumps((val or "").strip(), ensure_ascii=False)


_RE_LOCAL = re.compile(r"^SCREENSHOT_DIR\s*=\s*[rRuU]?[\"'].*$", re.MULTILINE)
_RE_BACKUP = re.compile(r"^BACKUP_SCREENSHOT_DIR\s*=\s*[rRuU]?[\"'].*$", re.MULTILINE)


def apply_dir_placeholders(source: str, local_dir: str, backup_dir: str) -> tuple[str, bool]:
    """Return (new_source, ok). ok is False when a requested config line was not found."""
    out, ok = source, True
    if local_dir.strip():
        rep = f"SCREENSHOT_DIR = {_py_literal(local_dir)}"
        out, n = _RE_LOCAL.subn(lambda _m: rep, out, count=1)
        ok = ok and n == 1
    if backup_dir.strip():
        rep = f"BACKUP_SCREENSHOT_DIR = {_py_literal(backup_dir)}"
        out, n = _RE_BACKUP.subn(lambda _m: rep, out, count=1)
        ok = ok and n == 1
    return out, ok


# ==============================================================================
# Native folder dialog (must run on the MAIN thread)
# ==============================================================================

def open_native_folder_dialog(initial_dir: str = "") -> tuple[str, str]:
    """Return (folder, error). Cancelling returns ("", "") - it never opens a second dialog."""
    start = initial_dir if (initial_dir and _is_dir(Path(initial_dir))) else os.path.expanduser("~")

    if sys.platform == "darwin":
        # Native Finder dialog through AppleScript: no tkinter needed (Apple's bundled Tk can crash on new macOS).
        import subprocess

        esc = start.replace("\\", "\\\\").replace('"', '\\"')
        lines = [
            'tell application "System Events"',
            "activate",
            f'set f to choose folder with prompt "Select FFXIV screenshot folder" default location (POSIX file "{esc}" as alias)',
            "return POSIX path of f",
            "end tell",
        ]
        cmd = ["osascript"]
        for ln in lines:
            cmd += ["-e", ln]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        except Exception as exc:
            return "", f"No folder dialog available ({exc}). Type the path instead."
        out = proc.stdout.strip()
        if proc.returncode == 0 and out:
            return (out.rstrip("/") or "/"), ""
        if "-128" in proc.stderr or "canceled" in proc.stderr.lower():  # user pressed Cancel
            return "", ""
        return "", "The macOS folder dialog could not open. Type the path instead."

    tk_error = ""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
            root.update()
            root.lift()
            root.focus_force()
        except Exception:  # window-focus tricks are cosmetic; the dialog works without them
            pass
        try:
            chosen = filedialog.askdirectory(parent=root, initialdir=start, title="Select FFXIV screenshot folder")
        finally:
            root.destroy()
        return (os.path.normpath(chosen), "") if chosen else ("", "")
    except Exception as exc:  # tkinter missing / no display -> try the OS fallback below
        tk_error = str(exc)

    if os.name == "nt":
        import subprocess

        init_esc = str(start).replace("'", "''")
        ps = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$o=New-Object System.Windows.Forms.Form;$o.TopMost=$true;$o.ShowInTaskbar=$false;"
            "$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
            "$d.Description='Select FFXIV screenshot folder';$d.ShowNewFolderButton=$false;"
            f"$d.SelectedPath='{init_esc}';"
            "if($d.ShowDialog($o) -eq [System.Windows.Forms.DialogResult]::OK){[Console]::Write($d.SelectedPath)}"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-STA", "-Command", ps],
                capture_output=True, text=True, encoding="utf-8", timeout=180,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return (os.path.normpath(proc.stdout.strip()), "") if proc.stdout.strip() else ("", "")
        except Exception as exc:
            return "", f"No folder dialog available ({exc}). Type the path instead."

    if sys.platform.startswith("linux"):
        import subprocess

        for cmd in (["zenity", "--file-selection", "--directory", "--title=Select FFXIV screenshot folder", f"--filename={start}/"],
                    ["kdialog", "--getexistingdirectory", start]):
            if shutil.which(cmd[0]):
                try:
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                    return (os.path.normpath(proc.stdout.strip()), "") if proc.stdout.strip() else ("", "")
                except Exception:  # this dialog program failed: try the next one
                    continue

    return "", f"No folder dialog available ({tk_error or 'tkinter missing'}). Type the path instead."


# ==============================================================================
# CSS  (FFXIV-style UI: dark glass windows, parchment text, bevelled gold frames)
# ==============================================================================


# ==============================================================================
# THEMES  - "Dawn" is the original look; the other eight imitate the game's own UI themes
# (Dark, Light, Classic FF, Clear Blue / White / Green / Grey / Pink). Everything is drawn with
# CSS only: no images, no network. Each theme is just a set of CSS variables (see CSS_BASE).
# To tweak a colour, edit the value here and re-run the script.
# ==============================================================================

_TAB_H = 36   # every tab / button row is 36px tall in every theme


def _px(v: float) -> str:
    """Format a number as a CSS pixel length, dropping needless decimals."""
    return f"{v:g}px"


def _x(side: str, off: float) -> str:
    """CSS x-coordinate measured from the left or right edge of a theme tab shape (side "L" or "R")."""
    if side == "L":
        return _px(off) if off else "0"
    return f"calc(100% - {_px(off)})" if off else "100%"


def _y(v: float) -> str:
    """CSS y-coordinate on a theme tab shape, snapping the bottom edge to 100% so rounding never leaves a gap."""
    if v <= 0:
        return "0"
    if v >= _TAB_H - 4:                       # bottom edge: stay glued to the bottom whatever the rounding
        return "100%" if v >= _TAB_H else f"calc(100% - {_px(_TAB_H - v)})"
    return _px(v)


def _poly(pts) -> str:
    """CSS clip-path polygon() built from (side, x, y) points."""
    return "polygon(" + ",".join(f"{_x(s, x)} {_y(y)}" for s, x, y in pts) + ")"


# The game's tab outline, measured from the reference screenshots: a slanted hexagon. The left tip sits low
# (~68% down), the right tip high (~26% down), and the top-left corner is cut much deeper than the bottom-left.
_TAB_OUT = [("L", 19, 0), ("R", 9, 0), ("R", 0, 9), ("R", 16, _TAB_H), ("L", 11, _TAB_H), ("L", 0, 25)]
_TAB_IN = [("L", 20.5, 1.5), ("R", 9.8, 1.5), ("R", 1.6, 9.4), ("R", 16.6, _TAB_H - 1.5), ("L", 11.8, _TAB_H - 1.5), ("L", 1.7, 25)]
_TAB_OUT_PX = [("L", 19, 0), ("R", 9, 0), ("R", 0, 9), ("R", 16, _TAB_H), ("L", 11, _TAB_H), ("L", 0, 25)]
_TAB_IN_PX = [("L", 22, 3), ("R", 12, 3), ("R", 3, 10), ("R", 19, _TAB_H - 3), ("L", 14, _TAB_H - 3), ("L", 3, 25)]


def _stairs(pts, step: int = 3):
    """Turn every diagonal edge of the outline into a pixel staircase (Classic FF)."""
    out = []
    n = len(pts)
    for i in range(n):
        s0, x0, y0 = pts[i]
        s1, x1, y1 = pts[(i + 1) % n]
        out.append((s0, x0, y0))
        if s0 == s1 and x0 != x1 and y0 != y1:
            k = max(1, round(abs(y1 - y0) / step))
            y_prev = y0
            for j in range(1, k + 1):
                xj = round(x0 + (x1 - x0) * j / k)
                yj = round(y0 + (y1 - y0) * j / k)
                out.append((s0, xj, y_prev))          # across ...
                if j < k:
                    out.append((s0, xj, yj))          # ... then down
                y_prev = yj
    return out


_TAB = _poly(_TAB_OUT)
_TAB_INNER = _poly(_TAB_IN)
_TAB_PX = _poly(_stairs(_TAB_OUT_PX))
_TAB_PX_INNER = _poly(_stairs(_TAB_IN_PX))
_RECT = "polygon(0 0,100% 0,100% 100%,0 100%)"
_RECT_IN = "polygon(1px 1px,calc(100% - 1px) 1px,calc(100% - 1px) calc(100% - 1px),1px calc(100% - 1px))"


def _uri(svg: str) -> str:
    """Wrap SVG markup in a CSS url("data:image/svg+xml,...") value."""
    return 'url("data:image/svg+xml,' + urllib.parse.quote(svg, safe="/:=' ,.()-;") + '")'


def _gem(face_top: str, face_bot: str, rim: str, shine: str, glow: str, glow_op: str) -> str:
    """The tab gem: a short fat capsule tilted like a backslash, amber rim + soft glow when lit."""
    return _uri(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'><defs>"
        f"<linearGradient id='g' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='{face_top}'/><stop offset='1' stop-color='{face_bot}'/></linearGradient>"
        "<filter id='b' x='-60%' y='-60%' width='220%' height='220%'><feGaussianBlur stdDeviation='1.15'/></filter></defs>"
        "<g transform='rotate(42 9 9)'>"
        f"<rect x='1.2' y='3.6' width='15.6' height='10.8' rx='5.4' fill='{glow}' opacity='{glow_op}' filter='url(#b)'/>"
        f"<rect x='2.8' y='5' width='12.4' height='8' rx='4' fill='url(#g)' stroke='{rim}' stroke-width='1'/>"
        f"<rect x='4.6' y='6.1' width='6.4' height='1.8' rx='.9' fill='{shine}' opacity='.75'/>"
        "</g></svg>"
    )


def _pix_gem(a: str, b: str, edge: str) -> str:
    """Classic FF gem: a little pixel staircase tilted like a backslash."""
    return _uri(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18' shape-rendering='crispEdges'>"
        f"<rect x='2' y='5' width='9' height='6' fill='{edge}'/><rect x='6' y='9' width='9' height='6' fill='{edge}'/>"
        f"<rect x='3' y='6' width='7' height='4' fill='{a}'/><rect x='7' y='10' width='7' height='4' fill='{b}'/>"
        "</svg>"
    )


GEM_ON = _gem("#fff7a6", "#ffb81c", "#a35f06", "#fffde0", "#ff9a14", ".95")
GEM_OFF = _gem("#a9a9a9", "#656565", "#262626", "#e2e2e2", "#000000", ".28")
GEM_ON_PX = _pix_gem("#c4c4d8", "#ffffff", "#00002e")
GEM_OFF_PX = _pix_gem("#1a1a80", "#2c2cb0", "#00002e")


# ---------------------------------------------------------------------------------------------------------
# Classic FF pixel art. Every sprite below is drawn cell by cell (1 cell = 3 screen pixels) and encoded as a
# tiny PNG with the standard library: no image generator, no smoothing. They are used as 9-slice border images
# and shown with image-rendering:pixelated, so the edges are as hard as the game's own windows.
# ---------------------------------------------------------------------------------------------------------
import base64
import struct
import zlib

_PX = 3   # screen pixels per art cell


def _rgba(h: str):
    """Convert a #rrggbb colour into an (r, g, b, 255) tuple."""
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16), 255)


def _png_uri(rows, pal) -> str:
    """Build a tiny pixel-art PNG from rows of palette indices and return it as a CSS data: URL (no image files needed)."""
    h, w = len(rows), len(rows[0])
    raw = b"".join(b"\x00" + b"".join(bytes(pal[c]) for c in r) for r in rows)

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    return 'url("data:image/png;base64,' + base64.b64encode(png).decode() + '")'


def _px_frame(rings=("#000000", "#868385", "#ffffff", "#868385", "#000000"), radius=5) -> str:
    """Window frame (black / grey / white / grey / black) with the game's stair-stepped corners. 9-slice, 5 cells."""
    n = 2 * len(rings) + 1
    pal = {".": (0, 0, 0, 0), **{str(i): _rgba(c) for i, c in enumerate(rings)}}

    def inside(x, y, k):
        x0 = y0 = k
        x1 = y1 = n - k
        rr = max(radius - k, 0)
        cx, cy = x + .5, y + .5
        if cx < x0 or cx > x1 or cy < y0 or cy > y1:
            return False
        if rr:
            for ox, oy in ((x0 + rr, y0 + rr), (x1 - rr, y0 + rr), (x0 + rr, y1 - rr), (x1 - rr, y1 - rr)):
                in_x = cx < ox if ox == x0 + rr else cx > ox
                in_y = cy < oy if oy == y0 + rr else cy > oy
                if in_x and in_y and (cx - ox) ** 2 + (cy - oy) ** 2 > rr * rr:
                    return False
        return True

    rows = []
    for y in range(n):
        row = ""
        for x in range(n):
            ch = "."
            for k in range(len(rings)):
                if inside(x, y, k) and not inside(x, y, k + 1):
                    ch = str(k)
                    break
            row += ch
        rows.append(row)
    return _png_uri(rows, pal)


def _px_button(body: str, hi: str, lo: str, edge: str = "#000000") -> str:
    """Button: flat body, one highlight row on top, one darker row at the bottom, black outline, notched corners."""
    pal = {".": (0, 0, 0, 0), "K": _rgba(edge), "h": _rgba(hi), "b": _rgba(body), "l": _rgba(lo)}
    rows = [".KKK.",
            "KhhhK",
            "KbbbK",
            "KlllK",
            ".KKK."]
    return _png_uri(rows, pal)


def _in_poly(px, py, pts) -> bool:
    """Point-in-polygon test (ray casting); used to draw the pixel-art theme frames."""
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _px_tab(stripe: str, upper: str, lower: str, gem_a: str, gem_b: str) -> str:
    """Tab sprite: 14 x 12 cells. Left cap 7 cells, right cap 6 cells, one stretchable column between.
    The outline follows the game's slanted tab; a lighter step runs inside the left diagonal."""
    w, h = 14, 12
    poly = [(6, 0), (11, 0), (14, 3), (9, 12), (4, 12), (0, 8)]
    inside = [[_in_poly(x + .5, y + .5, poly) for x in range(w)] for y in range(h)]

    def solid(x, y):
        return 0 <= x < w and 0 <= y < h and inside[y][x]

    pal = {".": (0, 0, 0, 0), "K": _rgba("#000000"), "S": _rgba(stripe), "A": _rgba(upper), "B": _rgba(lower),
           "g": _rgba(gem_a), "w": _rgba(gem_b)}
    g = [["." for _ in range(w)] for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if not inside[y][x]:
                continue
            edge = not (solid(x - 1, y) and solid(x + 1, y) and solid(x, y - 1) and solid(x, y + 1))
            if edge or y >= h - 1:
                g[y][x] = "K"
            elif y == 1:
                g[y][x] = "S"
            elif solid(x - 1, y) and g[y][x - 1] == "K" and y <= 8 and x < 7:
                g[y][x] = "S"                      # the lighter step inside the left diagonal
            elif y < 6:
                g[y][x] = "A"
            else:
                g[y][x] = "B"
    gem = ["KKK..",
           "KggK.",
           ".KwwK",
           "..KKK"]
    for dy, line in enumerate(gem):
        for dx, c in enumerate(line):
            if c != ".":
                g[6 + dy][2 + dx] = c
    return _png_uri(["".join(r) for r in g], pal)


PX_FRAME = _px_frame()
PX_FRAME_SMALL = _px_frame(("#000000", "#ffffff", "#000000"), 1)
PX_BTN = _px_button("#6482ff", "#e6ebff", "#4a5fe0")
PX_BTN_HOVER = _px_button("#8097ff", "#ffffff", "#5c72ee")
PX_BTN_SEL = _px_button("#e6ebff", "#ffffff", "#a9b6f0")
PX_TAB_ON = _px_tab("#3a30dc", "#1a1093", "#0b0565", "#c2c2c8", "#ffffff")
PX_TAB_OFF = _px_tab("#6f66f4", "#3a30dc", "#2d23c6", "#1a1093", "#2d23c6")

CLASSIC_CSS = """
/* ---- Classic FF: hard pixels only (sprites above, flat fills, no blur, no radius) ---- */
html[data-theme='classic'] *:not(.cbtn.icon-only):not(.fbadge):not(.crystal-mark):not(.crystal-mark *):not(.tf-sp):not(.tf-ring){border-radius:0}
html[data-theme='classic'] .atlas-head,html[data-theme='classic'] .cmd-bar,html[data-theme='classic'] .min,
html[data-theme='classic'] .fpop,html[data-theme='classic'] .dp-pop,html[data-theme='classic'] #im-menu,
html[data-theme='classic'] #toast,html[data-theme='classic'] #shield-pill{
  border-image:@FRAME@ 5 / 15px / 9px stretch;image-rendering:pixelated;
}
html[data-theme='classic'] .seg>button::before,html[data-theme='classic'] .seg .ind::before{
  clip-path:none;background:none;border:solid transparent;border-width:0 18px 0 21px;image-rendering:pixelated;
}
html[data-theme='classic'] .seg>button::before{border-image:@TAB_OFF@ 0 6 0 7 fill / 0 18px 0 21px stretch}
html[data-theme='classic'] .seg .ind::before{border-image:@TAB_ON@ 0 6 0 7 fill / 0 18px 0 21px stretch}
html[data-theme='classic'] .seg>button::after,html[data-theme='classic'] .seg .ind::after{display:none}
html[data-theme='classic'] .seg>button:hover::before{filter:brightness(1.18)}
html[data-theme='classic'] .seg>button{text-shadow:1px 1px 0 #000}
html[data-theme='classic'] .cbtn:not(.icon-only),html[data-theme='classic'] .sbtn,
html[data-theme='classic'] .mbtn,html[data-theme='classic'] .hud-pill{
  background:none;box-shadow:none;border:1px solid transparent;border-image:@BTN@ 2 fill / 6px / 0 stretch;
  image-rendering:pixelated;transition:none;text-shadow:1px 1px 0 #000;
}
html[data-theme='classic'] .cbtn:not(.icon-only):hover,html[data-theme='classic'] .sbtn:hover,
html[data-theme='classic'] .mbtn:hover,html[data-theme='classic'] .hud-pill:hover{border-image-source:@BTN_H@;box-shadow:none}
html[data-theme='classic'] .cbtn.act:not(.icon-only),html[data-theme='classic'] .hud-pill.act,
html[data-theme='classic'] .sbtn.act,html[data-theme='classic'] .mbtn.pri,html[data-theme='classic'] .mbtn.on{
  border-image-source:@BTN_S@;color:#0b0565;text-shadow:none;box-shadow:none;
}
html[data-theme='classic'] .hud-pill.act b,html[data-theme='classic'] .sbtn.act,html[data-theme='classic'] .mbtn.pri{color:#0b0565}
html[data-theme='classic'] .hud-pill.static:hover{border-image-source:@BTN@}
html[data-theme='classic'] .brand-eyebrow::before,html[data-theme='classic'] .brand-eyebrow::after,
html[data-theme='classic'] .orn i,html[data-theme='classic'] #toast::before,
html[data-theme='classic'] .switch input:checked+i::after,html[data-theme='classic'] .dp-d.edge,
html[data-theme='classic'] .filmstrip button.active,html[data-theme='classic'] .crystal-mark,
html[data-theme='classic'] .fbadge,html[data-theme='classic'] .tchip.act{box-shadow:none}
html[data-theme='classic'] .crystal-mark::before{border-color:rgba(255,255,255,.5);animation:none}
html[data-theme='classic'] .orn span,html[data-theme='classic'] .orn span+i+span{background:#8a8ee0;height:2px}
html[data-theme='classic'] .ss-card{box-shadow:0 0 0 1px #868385,0 0 0 4px #000;border:1px solid #fff}
html[data-theme='classic'] .tchip{transition:none}
html[data-theme='classic'] .tchip:hover{transform:none;border-color:#fff}
html[data-theme='classic'] .tchip.act .tc-name{background:#6482ff}
html[data-theme='classic'] .atlas-head::before{display:none}
html[data-theme='classic'] .brand-title{text-shadow:none}
html[data-theme='classic'] .ss-sep .sep-dia{box-shadow:none}
html[data-theme='classic'] .ss-sep .sep-lbl{text-shadow:1px 1px 0 #000}
html[data-theme='classic'] .ss-sep .sep-line{border-image:none;border-top:2px solid #5a5fd8}
html[data-theme='classic'] .ss-sep.year .sep-line{border-top-color:#8c96f4}
html[data-theme='classic'] .mtitle,html[data-theme='classic'] .brand-eyebrow,html[data-theme='classic'] .source-lbl,
html[data-theme='classic'] .m-counter,html[data-theme='classic'] .dp-title{text-shadow:1px 1px 0 #000}
"""
CLASSIC_CSS = (CLASSIC_CSS.replace("@FRAME@", PX_FRAME).replace("@TAB_OFF@", PX_TAB_OFF).replace("@TAB_ON@", PX_TAB_ON)
               .replace("@BTN_H@", PX_BTN_HOVER).replace("@BTN_S@", PX_BTN_SEL).replace("@BTN@", PX_BTN))


_DAWN = {
    "_label": "Dawn", "_meta": "#080a10", "scheme": "dark", "fx": "block",
    "page_bg": ("radial-gradient(ellipse 70% 38% at 50% -8%, rgba(134,189,219,.13), transparent 70%), "
                "radial-gradient(ellipse 45% 26% at 92% 2%, rgba(220,188,108,.09), transparent 70%), #080a10"),
    "page_txt": "#ece6d4", "page_mut": "#a39f8c", "page_soft": "#d2cab0", "page_faint": "#7d7a6b",
    "page_line": "rgba(196,184,150,.17)",
    "page_ac": "#dcbc6c", "page_ac2": "#f4e2a8", "page_ac3": "#a8884a", "page_ac_rgb": "220,188,108",
    "txt": "#ece6d4", "txt_hi": "#ffffff", "mut": "#a39f8c", "faint": "#7d7a6b",
    "gold": "#dcbc6c", "gold_2": "#f4e2a8", "gold_3": "#a8884a", "ac": "220,188,108",
    "on_ac": "#16110a", "sel_txt": "#ffffff",
    "ae": "134,189,219", "aether": "#86bddb",
    "fav": "#ff3b4e", "fav_rgb": "255,59,78", "err": "#ff9aa6", "ok": "#8fe0b4",
    "win": "linear-gradient(180deg,rgba(36,39,54,.95),rgba(16,18,27,.97))",
    "win_solid": "linear-gradient(180deg,#242736,#12141d)",
    "win_border": "2px solid rgba(196,184,150,.34)",
    "win_edge": "inset 0 0 0 1px rgba(0,0,0,.6),inset 0 0 0 2px rgba(255,255,255,.045)",
    "win_shadow": "0 14px 38px rgba(0,0,0,.55)", "r_win": "6px",
    "line": "rgba(196,184,150,.17)", "bdr": "rgba(196,184,150,.17)", "bdr_hi": "rgba(224,198,128,.62)",
    "frame": "rgba(196,184,150,.42)",
    "panel": "rgba(0,0,0,.3)", "panel_bdr": "rgba(196,184,150,.17)",
    "inset": "#0b0d14", "inset_bdr": "rgba(196,184,150,.17)", "inset_sh": "inset 0 1px 3px rgba(0,0,0,.5)",
    "code_bg": "rgba(0,0,0,.4)", "code_txt": "#cfc8b0",
    "btn": "linear-gradient(180deg,#2d3142,#191b26)", "btn_bw": "1px", "btn_bdr": "rgba(196,184,150,.34)",
    "btn_sh": "inset 0 1px 0 rgba(255,255,255,.07)",
    "btn_sh_hover": "inset 0 1px 0 rgba(255,255,255,.1),0 0 12px rgba(220,188,108,.16)",
    "btn_txt": "#ece6d4", "btn_txt2": "#a39f8c", "btn_ac": "#dcbc6c", "btn_hover_bdr": "#dcbc6c",
    "btn_hover_txt": "#f4e2a8", "r_btn": "4px",
    "sact": "linear-gradient(180deg,#f3e0a6,#c9a458)", "sact_bdr": "#ecd48c", "sact_txt": "#1c1508",
    "tab_on_fill": "linear-gradient(180deg,#43391f,#262012 calc(100% - 3px),#dcbc6c calc(100% - 3px))", "tab_on_edge": "#8a7440",
    "tab_off_fill": "transparent", "tab_off_edge": "transparent",
    "tab_txt": "#ece6d4", "tab_clip": _TAB, "tab_clip_in": _TAB_INNER,
    "gem_on": GEM_ON, "gem_off": GEM_OFF,
    "card_bg": "#0f1118", "card_bdr": "rgba(196,184,150,.26)",
    "card_foot": "linear-gradient(180deg,#191c27,#10121a)", "card_foot_bdr": "rgba(196,184,150,.2)",
    "media_bg": "radial-gradient(ellipse at 50% 40%,#10152a,#05070d)", "rad": "5px",
    "brand_grad": "linear-gradient(180deg,#fff7de 0%,#dcbc6c 62%,#a8884a 100%)",
    "scr_thumb": "linear-gradient(90deg,#cdb98a,#8e7a4a)", "hl": "220,188,108",
}

# Dawn: same boxes as every other theme, but plain rectangles in its own gold, and no gem.
_DAWN_LOOK = {**_DAWN, "tab_clip": _RECT, "tab_clip_in": _RECT_IN, "gem_on": "none", "gem_off": "none"}

# Warning boxes and the "Filtering by" strip on the three light themes. The strip sits on the dark page, so it keeps the dark themes' look.
_LIGHT_NOTES = {
    "warn_bdr": "rgba(224,160,74,.5)", "warn_bg": "rgba(88,62,36,.86)", "warn_fix": "rgba(224,160,74,.18)", "warn_fix_h": "rgba(224,160,74,.34)", "warn_txt": "#f6ecd8", "warn_mut": "#dcc59a", "neg": "#a02c2a",
    "strip_bg": "rgba(0,0,0,.28)", "strip_line": "var(--page-line)", "strip_txt": "var(--page-txt)", "strip_mut": "var(--page-mut)", "strip_gold": "var(--page-ac2)", "strip_neg": "#e08a88",
}

# Missing keys fall back to the game-style defaults above, so a theme only lists what is different.
THEMES = {
    "dawn": _DAWN_LOOK,

    # ---- Dark: charcoal leather, gold frame, grey pill buttons -------------------------------
    "dark": {**_DAWN,
        "_label": "Dark", "_meta": "#101012", "fx": "none",
        "page_bg": ("radial-gradient(ellipse 80% 45% at 50% -8%,rgba(120,120,126,.22),transparent 70%),"
                    "radial-gradient(ellipse 45% 26% at 92% 2%,rgba(181,156,99,.08),transparent 70%),#101012"),
        "page_txt": "#ececec", "page_mut": "#a4a4a4", "page_soft": "#cfcfcf", "page_faint": "#7a7a7a",
        "page_line": "rgba(255,255,255,.14)",
        "page_ac": "#d9c08a", "page_ac2": "#f1dfae", "page_ac3": "#a8905c", "page_ac_rgb": "217,192,138",
        "txt": "#f2f2f2", "mut": "#aaaaaa", "faint": "#808080",
        "gold": "#d9c08a", "gold_2": "#f1dfae", "gold_3": "#a8905c", "ac": "217,192,138", "on_ac": "#1a140a",
        "win": "linear-gradient(180deg,#393939 0%,#2e2e2e 45%,#262626 100%)",
        "win_solid": "linear-gradient(180deg,#393939 0%,#2e2e2e 45%,#262626 100%)",
        "win_border": "2px solid #b59c63",
        "win_edge": "inset 0 0 0 1px #000,inset 0 0 0 2px rgba(255,255,255,.05)",
        "win_shadow": "0 0 0 1px #000,0 14px 34px rgba(0,0,0,.6)", "r_win": "9px",
        "line": "rgba(255,255,255,.2)", "bdr": "rgba(255,255,255,.13)", "bdr_hi": "rgba(217,192,138,.7)",
        "frame": "#b59c63",
        "panel": "rgba(0,0,0,.28)", "panel_bdr": "rgba(255,255,255,.1)",
        "inset": "#1d1d1d", "inset_bdr": "#4a4a4a", "inset_sh": "inset 0 1px 3px rgba(0,0,0,.6)",
        "code_bg": "rgba(0,0,0,.35)", "code_txt": "#d8d8d8",
        "btn": "linear-gradient(180deg,#6a6a6a 0%,#484848 48%,#323232 100%)", "btn_bdr": "#101010",
        "btn_sh": "inset 0 1px 0 rgba(255,255,255,.3),0 1px 2px rgba(0,0,0,.6)",
        "btn_sh_hover": "inset 0 1px 0 rgba(255,255,255,.4),0 0 10px rgba(217,192,138,.3)",
        "btn_txt": "#ffffff", "btn_txt2": "#ededed", "btn_ac": "#f1dfae", "btn_hover_bdr": "#d9c08a",
        "btn_hover_txt": "#ffffff", "r_btn": "999px",
        "sact": "linear-gradient(180deg,#ecd69e,#b8985a)", "sact_bdr": "#f3e2b0", "sact_txt": "#1a140a",
        "tab_on_fill": "linear-gradient(180deg,#575757 0%,#3a3a3a 44%,#202020 45%,#141414 100%)", "tab_on_edge": "#6e6e6e",
        "tab_off_fill": "linear-gradient(180deg,#7a7a7a 0%,#5c5c5c 46%,#4a4a4a 47%,#404040 100%)", "tab_off_edge": "#8e8e8e",
        "tab_txt": "#ffffff",
        "card_bg": "#222222", "card_bdr": "rgba(181,156,99,.6)",
        "card_foot": "linear-gradient(180deg,#3a3a3a,#2c2c2c)", "card_foot_bdr": "rgba(255,255,255,.1)",
        "media_bg": "radial-gradient(ellipse at 50% 40%,#222,#090909)", "rad": "7px",
        "brand_grad": "linear-gradient(180deg,#ffffff 0%,#e8dec4 60%,#b9a678 100%)",
        "scr_thumb": "linear-gradient(90deg,#d9c08a,#8e7a4a)", "hl": "190,150,90",
    },

    # ---- Light: warm parchment, bronze frame, brown pill buttons -----------------------------
    "light": {**_DAWN,
        "_label": "Light", "_meta": "#17120d", "scheme": "light", "fx": "none",
        "page_bg": ("radial-gradient(ellipse 80% 45% at 50% -8%,rgba(190,140,80,.2),transparent 70%),"
                    "radial-gradient(ellipse 45% 26% at 92% 2%,rgba(240,180,90,.08),transparent 70%),#17120d"),
        "page_txt": "#efe6d8", "page_mut": "#b3a48e", "page_soft": "#dccfb8", "page_faint": "#8a7c68",
        "page_line": "rgba(240,200,140,.2)",
        "page_ac": "#f0b45a", "page_ac2": "#ffd994", "page_ac3": "#b8843c", "page_ac_rgb": "240,180,90",
        "txt": "#4d3322", "txt_hi": "#2a1608", "mut": "#7d634c", "faint": "#9a8068", "sel_txt": "#ffffff", "sel_bg": "rgba(var(--ac),.9)",
        "gold": "#a05a12", "gold_2": "#6e3a06", "gold_3": "#c88a42", "ac": "170,100,30", "on_ac": "#fff8ea",
        "ae": "47,111,168", "aether": "#2f6fa8",
        "fav": "#d0112b", "fav_rgb": "208,17,43", "err": "#b3203c", "ok": "#1e7a46",
        **_LIGHT_NOTES,
        "win": "linear-gradient(180deg,#fae9cd 0%,#f3dab5 55%,#ecd0a6 100%)",
        "win_solid": "linear-gradient(180deg,#fae9cd 0%,#f3dab5 55%,#ecd0a6 100%)",
        "win_border": "2px solid #8a6b4b",
        "win_edge": "inset 0 0 0 1px #f6e9d2,inset 0 0 0 2px rgba(60,35,15,.3)",
        "win_shadow": "0 0 0 1px #2c1c10,0 14px 34px rgba(0,0,0,.55)", "r_win": "9px",
        "line": "rgba(110,70,35,.4)", "bdr": "rgba(110,70,35,.28)", "bdr_hi": "rgba(160,90,18,.7)",
        "frame": "#8a6b4b",
        "panel": "rgba(120,80,40,.12)", "panel_bdr": "rgba(110,70,35,.25)",
        "inset": "#fcf1de", "inset_bdr": "#b89a78", "inset_sh": "inset 0 1px 3px rgba(90,55,20,.25)",
        "code_bg": "rgba(120,80,40,.14)", "code_txt": "#5a3c28",
        "btn": "linear-gradient(180deg,#917760 0%,#6a4f38 52%,#5b432e 100%)", "btn_bdr": "#2e1e12",
        "btn_sh": "inset 0 1px 0 rgba(255,235,210,.38),0 1px 2px rgba(60,30,10,.5)",
        "btn_sh_hover": "inset 0 1px 0 rgba(255,240,220,.5),0 0 10px rgba(240,170,70,.4)",
        "btn_txt": "#ffffff", "btn_txt2": "#fbeede", "btn_ac": "#ffdc94", "btn_hover_bdr": "#f0b45a",
        "btn_hover_txt": "#ffffff", "r_btn": "999px",
        "sact": "linear-gradient(180deg,#fcc96e,#e8962c)", "sact_bdr": "#a8620f", "sact_txt": "#2a1608",
        "tab_on_fill": "linear-gradient(180deg,#76573a 0%,#5e4328 44%,#33200c 45%,#27160a 100%)", "tab_on_edge": "#8a6b4b",
        "tab_off_fill": "linear-gradient(180deg,#b49c82 0%,#9a8268 46%,#8c745b 47%,#80694f 100%)", "tab_off_edge": "#cdb594",
        "tab_txt": "#ffffff",
        "card_bg": "#e6cca2", "card_bdr": "#8a6b4b",
        "card_foot": "linear-gradient(180deg,#f8e6c6,#efd5ab)", "card_foot_bdr": "rgba(90,60,30,.3)",
        "media_bg": "radial-gradient(ellipse at 50% 40%,#2a2218,#0c0a06)", "rad": "7px",
        "brand_grad": "linear-gradient(180deg,#8a5a2c 0%,#5a3818 60%,#3c230e 100%)",
        "scr_thumb": "linear-gradient(90deg,#e0bf92,#8a6a48)", "hl": "246,172,70",
    },

    # ---- Classic FF: royal blue, pixel borders ---------------------------------------------------
    "classic": {**_DAWN,
        "_label": "Classic FF", "_meta": "#02000e", "fx": "none",
        "page_bg": "#02000e",
        "page_txt": "#ffffff", "page_mut": "#a9b4ff", "page_soft": "#d6dcff", "page_faint": "#6f78d0",
        "page_line": "#3a3fb0",
        "page_ac": "#c8d4ff", "page_ac2": "#ffffff", "page_ac3": "#7c8cf0", "page_ac_rgb": "200,212,255",
        "txt": "#ffffff", "mut": "#b4bcff", "faint": "#8c96e8",
        "gold": "#cfd9ff", "gold_2": "#ffffff", "gold_3": "#8c9cf4", "ac": "200,212,255", "on_ac": "#000050",
        "sel_txt": "#ffffff",
        "ae": "154,208,255", "aether": "#9ad0ff",
        "fav": "#ff2d3f", "fav_rgb": "255,45,63",
        "win": "#26009f", "win_solid": "#26009f",
        "win_border": "2px solid #26009f",
        "win_edge": "0 0 0 0 transparent",
        "win_shadow": "0 0 0 0 transparent", "r_win": "0",
        "line": "#6a70e8", "bdr": "#5a5fd8", "bdr_hi": "#ffffff", "frame": "#ffffff",
        "panel": "#1a0072", "panel_bdr": "#5a5fd8",
        "inset": "#12004f", "inset_bdr": "#868385", "inset_sh": "inset 0 3px 0 #000",
        "code_bg": "#12004f", "code_txt": "#e0e6ff",
        "btn": "#6482ff", "btn_bdr": "#000000",
        "btn_sh": "0 0 0 0 transparent", "btn_sh_hover": "0 0 0 0 transparent",
        "btn_txt": "#ffffff", "btn_txt2": "#ffffff", "btn_ac": "#ffffff", "btn_hover_bdr": "#ffffff",
        "btn_hover_txt": "#ffffff", "r_btn": "0",
        "sact": "#e6ebff", "sact_bdr": "#000000", "sact_txt": "#0b0565",
        "tab_on_fill": "#1a1093", "tab_on_edge": "#000000",
        "tab_off_fill": "#3a30dc", "tab_off_edge": "#000000",
        "tab_txt": "#ffffff", "tab_clip": _RECT, "tab_clip_in": _RECT_IN,
        "gem_on": "none", "gem_off": "none",
        "card_bg": "#12004f", "card_bdr": "#ffffff",
        "card_foot": "#26009f", "card_foot_bdr": "#000000",
        "media_bg": "#000024", "rad": "0",
        "brand_grad": "linear-gradient(180deg,#ffffff 0 50%,#c8d4ff 50% 100%)",
        "scr_thumb": "#c8d4ff", "hl": "100,130,255",
    },

    # ---- Clear Blue ----------------------------------------------------------------------------------
    "blue": {**_DAWN,
        "_label": "Clear Blue", "_meta": "#050c20", "fx": "none",
        "page_bg": ("radial-gradient(ellipse 80% 45% at 50% -8%,rgba(60,110,230,.26),transparent 70%),"
                    "radial-gradient(ellipse 45% 26% at 92% 2%,rgba(127,180,255,.1),transparent 70%),#050c20"),
        "page_txt": "#eaf2ff", "page_mut": "#9db8ea", "page_soft": "#c8dcff", "page_faint": "#6f8cc4",
        "page_line": "rgba(120,170,255,.25)",
        "page_ac": "#7fb4ff", "page_ac2": "#c4dcff", "page_ac3": "#4d84d8", "page_ac_rgb": "127,180,255",
        "txt": "#f4f8ff", "mut": "#a9c0ee", "faint": "#7f9bd0",
        "gold": "#8cbcff", "gold_2": "#c8deff", "gold_3": "#4d84d8", "ac": "127,180,255", "on_ac": "#06163c",
        "ae": "168,208,255", "aether": "#a8d0ff",
        "fav": "#ff4757", "fav_rgb": "255,71,87",
        "win": "radial-gradient(ellipse 85% 90% at 50% 45%,#1c3070 0%,#233f8a 55%,#2f5cb4 100%)",
        "win_solid": "radial-gradient(ellipse 85% 90% at 50% 45%,#1c3070 0%,#233f8a 55%,#2f5cb4 100%)",
        "win_border": "2px solid #4c88e0",
        "win_edge": "inset 0 0 18px rgba(110,160,255,.35),inset 0 0 0 1px rgba(10,30,90,.8)",
        "win_shadow": "0 0 0 1px #0a1840,0 14px 34px rgba(0,0,0,.55)", "r_win": "2px",
        "line": "rgba(150,190,255,.55)", "bdr": "rgba(150,190,255,.3)", "bdr_hi": "#8cbcff", "frame": "#4c88e0",
        "panel": "rgba(5,20,70,.4)", "panel_bdr": "rgba(140,180,255,.28)",
        "inset": "#10215a", "inset_bdr": "#3c64b4", "inset_sh": "inset 0 1px 3px rgba(0,0,20,.55)",
        "code_bg": "rgba(5,15,60,.5)", "code_txt": "#d4e4ff",
        "btn": ("radial-gradient(ellipse 55% 110% at 50% 55%,rgba(8,24,90,.45),transparent 70%),"
                "linear-gradient(180deg,#2d5ecc 0%,#1d44a8 70%,#2c5ccc 100%)"),
        "btn_bdr": "#0c1e5c",
        "btn_sh": "inset 0 1px 0 rgba(170,200,255,.55),inset 0 -2px 0 #5c92f0,0 2px 3px rgba(0,0,0,.45)",
        "btn_sh_hover": "inset 0 1px 0 rgba(200,222,255,.7),inset 0 -2px 0 #7aa8f8,0 0 10px rgba(127,180,255,.4)",
        "btn_txt": "#ffffff", "btn_txt2": "#e8f0ff", "btn_ac": "#bcd8ff", "btn_hover_bdr": "#8cbcff",
        "btn_hover_txt": "#ffffff", "r_btn": "1px",
        "sact": "linear-gradient(180deg,#a4ccff,#5a94ec)", "sact_bdr": "#d4e6ff", "sact_txt": "#06163c",
        "tab_on_fill": "linear-gradient(90deg,#0b2476 0%,#14308a 100%)", "tab_on_edge": "#2c4aa0",
        "tab_off_fill": "linear-gradient(90deg,#3f5ea8 0%,#5674ba 100%)", "tab_off_edge": "#88a6e0",
        "tab_txt": "#ffffff",
        "card_bg": "#142456", "card_bdr": "#4c88e0",
        "card_foot": "linear-gradient(180deg,#2a4a9a,#1e3a82)", "card_foot_bdr": "rgba(140,180,255,.4)",
        "media_bg": "radial-gradient(ellipse at 50% 40%,#101c40,#040818)", "rad": "2px",
        "brand_grad": "linear-gradient(180deg,#ffffff 0%,#b8d2ff 100%)",
        "scr_thumb": "linear-gradient(90deg,#9cc4ff,#4d84d8)", "hl": "200,160,110",
    },

    # ---- Clear White (light silver, brown text) ------------------------------------------------------
    "white": {**_DAWN,
        "_label": "Clear White", "_meta": "#16181a", "scheme": "light", "fx": "none",
        "page_bg": ("radial-gradient(ellipse 80% 45% at 50% -8%,rgba(210,214,220,.2),transparent 70%),"
                    "#16181a"),
        "page_txt": "#ecedee", "page_mut": "#a8abae", "page_soft": "#d0d2d4", "page_faint": "#7a7d80",
        "page_line": "rgba(220,224,228,.2)",
        "page_ac": "#e6e8ec", "page_ac2": "#ffffff", "page_ac3": "#9c9fa4", "page_ac_rgb": "230,232,236",
        "txt": "#5a392f", "txt_hi": "#3a2018", "mut": "#7c6a62", "faint": "#948480", "sel_txt": "#ffffff", "sel_bg": "rgba(var(--ac),.9)",
        "gold": "#a65a1c", "gold_2": "#74360a", "gold_3": "#c88040", "ac": "170,98,36", "on_ac": "#ffffff",
        "ae": "47,111,168", "aether": "#2f6fa8",
        "fav": "#c4102c", "fav_rgb": "196,16,44", "err": "#b3203c", "ok": "#1e7a46",
        **_LIGHT_NOTES,
        "win": "radial-gradient(ellipse 85% 90% at 50% 45%,#b1b4b7 0%,#c2c5c8 55%,#d6d9dc 100%)",
        "win_solid": "radial-gradient(ellipse 85% 90% at 50% 45%,#b1b4b7 0%,#c2c5c8 55%,#d6d9dc 100%)",
        "win_border": "2px solid #e2e4e6",
        "win_edge": "inset 0 0 16px rgba(255,255,255,.55),inset 0 0 0 1px rgba(80,80,84,.7)",
        "win_shadow": "0 0 0 1px #3a3b3d,0 14px 34px rgba(0,0,0,.5)", "r_win": "2px",
        "line": "rgba(80,70,70,.4)", "bdr": "rgba(70,60,60,.28)", "bdr_hi": "rgba(166,90,28,.8)", "frame": "#e2e4e6",
        "sw_bdr": "#8a8c90",
        "panel": "rgba(255,255,255,.35)", "panel_bdr": "rgba(80,70,70,.25)",
        "inset": "#e6e8ea", "inset_bdr": "#9a9ca0", "inset_sh": "inset 0 1px 3px rgba(60,60,64,.3)",
        "code_bg": "rgba(60,50,50,.12)", "code_txt": "#5a392f",
        "btn": ("radial-gradient(ellipse 55% 110% at 50% 55%,rgba(70,70,70,.38),transparent 70%),"
                "linear-gradient(180deg,#b8b8b8,#979797)"),
        "btn_bdr": "#6c6c6c",
        "btn_sh": "inset 0 1px 0 rgba(255,255,255,.7),inset 0 -2px 0 #d4d4d4,0 2px 3px rgba(0,0,0,.35)",
        "btn_sh_hover": "inset 0 1px 0 #fff,inset 0 -2px 0 #e6e6e6,0 0 8px rgba(255,255,255,.5)",
        "btn_txt": "#ffffff", "btn_txt2": "#ffffff", "btn_ac": "#ffffff", "btn_hover_bdr": "#ffffff",
        "btn_hover_txt": "#ffffff", "r_btn": "1px",
        "sact": "linear-gradient(180deg,#ffffff,#cfd2d7)", "sact_bdr": "#ffffff", "sact_txt": "#1c1d20",
        "tab_on_fill": "linear-gradient(180deg,#6c6c6c,#5a5a5a)", "tab_on_edge": "#3e3e3e",
        "tab_off_fill": "linear-gradient(180deg,#a8a8a8,#bababa)", "tab_off_edge": "#dedede",
        "tab_txt": "#ffffff",
        "card_bg": "#a8abae", "card_bdr": "#d4d6d8",
        "card_foot": "linear-gradient(180deg,#cbced1,#b2b5b8)", "card_foot_bdr": "rgba(60,60,64,.3)",
        "media_bg": "radial-gradient(ellipse at 50% 40%,#2a2c30,#0c0d0f)", "rad": "2px",
        "brand_grad": "linear-gradient(180deg,#7c4c3a 0%,#4c2a22 100%)",
        "scr_thumb": "linear-gradient(90deg,#f0f2f4,#9c9fa4)", "hl": "244,176,96",
    },

    # ---- Clear Green --------------------------------------------------------------------------------------
    "green": {**_DAWN,
        "_label": "Clear Green", "_meta": "#07140a", "fx": "none",
        "page_bg": "radial-gradient(ellipse 80% 45% at 50% -8%,rgba(90,180,50,.24),transparent 70%),#07140a",
        "page_txt": "#eaf6e2", "page_mut": "#a8cf90", "page_soft": "#cfe8bc", "page_faint": "#6f9a58",
        "page_line": "rgba(140,220,90,.22)",
        "page_ac": "#b8ec70", "page_ac2": "#e0ffb4", "page_ac3": "#7cc040", "page_ac_rgb": "184,236,112",
        "txt": "#f6fff0", "mut": "#bde0a0", "faint": "#8cb870",
        "gold": "#b8ec70", "gold_2": "#e0ffb4", "gold_3": "#7cc040", "ac": "184,236,112", "on_ac": "#0c2404",
        "ae": "224,255,180", "aether": "#e0ffb4",
        "fav": "#ff4545", "fav_rgb": "255,69,69",
        "win": "radial-gradient(ellipse 85% 90% at 50% 45%,#2f6c1a 0%,#3b7f22 55%,#4f9a2c 100%)",
        "win_solid": "radial-gradient(ellipse 85% 90% at 50% 45%,#2f6c1a 0%,#3b7f22 55%,#4f9a2c 100%)",
        "win_border": "2px solid #72c042",
        "win_edge": "inset 0 0 18px rgba(150,230,90,.35),inset 0 0 0 1px rgba(10,50,5,.8)",
        "win_shadow": "0 0 0 1px #143008,0 14px 34px rgba(0,0,0,.55)", "r_win": "2px",
        "line": "rgba(190,250,140,.5)", "bdr": "rgba(190,240,150,.3)", "bdr_hi": "#b8ec70", "frame": "#72c042",
        "panel": "rgba(10,50,5,.35)", "panel_bdr": "rgba(170,240,120,.28)",
        "inset": "#1b440c", "inset_bdr": "#5aa032", "inset_sh": "inset 0 1px 3px rgba(0,20,0,.55)",
        "code_bg": "rgba(5,40,0,.5)", "code_txt": "#e0f6cc",
        "btn": ("radial-gradient(ellipse 55% 110% at 50% 55%,rgba(20,60,5,.42),transparent 70%),"
                "linear-gradient(180deg,#3f8a1e 0%,#4a9a26 60%,#70c22e 100%)"),
        "btn_bdr": "#1c4a08",
        "btn_sh": "inset 0 1px 0 rgba(200,255,150,.5),inset 0 -2px 0 #88da3c,0 2px 3px rgba(0,0,0,.4)",
        "btn_sh_hover": "inset 0 1px 0 rgba(220,255,180,.7),inset 0 -2px 0 #a4ee58,0 0 10px rgba(184,236,112,.45)",
        "btn_txt": "#ffffff", "btn_txt2": "#f2ffe6", "btn_ac": "#e0ffb4", "btn_hover_bdr": "#b8ec70",
        "btn_hover_txt": "#ffffff", "r_btn": "1px",
        "sact": "linear-gradient(180deg,#d8fa9e,#86d03c)", "sact_bdr": "#eaffc8", "sact_txt": "#0c2404",
        "warn_mut": "#e4f6cf",
        "tab_on_fill": "linear-gradient(180deg,#134606,#1c580a)", "tab_on_edge": "#0a2a02",
        "tab_off_fill": "linear-gradient(180deg,#3e7f25,#4e9030)", "tab_off_edge": "#84c25c",
        "tab_txt": "#ffffff",
        "card_bg": "#1e4a0e", "card_bdr": "#72c042",
        "card_foot": "linear-gradient(180deg,#408c22,#316f18)", "card_foot_bdr": "rgba(170,240,110,.4)",
        "media_bg": "radial-gradient(ellipse at 50% 40%,#12280a,#040a02)", "rad": "2px",
        "brand_grad": "linear-gradient(180deg,#ffffff 0%,#d4f2b0 100%)",
        "scr_thumb": "linear-gradient(90deg,#c8f488,#6cb038)", "hl": "190,170,70",
    },

    # ---- Clear Grey ----------------------------------------------------------------------------------------
    "grey": {**_DAWN,
        "_label": "Clear Grey", "_meta": "#101113", "fx": "none",
        "page_bg": "radial-gradient(ellipse 80% 45% at 50% -8%,rgba(150,154,160,.2),transparent 70%),#101113",
        "page_txt": "#ececee", "page_mut": "#a6a8ac", "page_soft": "#cfd0d3", "page_faint": "#7a7c80",
        "page_line": "rgba(200,204,210,.18)",
        "page_ac": "#e0c48e", "page_ac2": "#f4e2b8", "page_ac3": "#a8905c", "page_ac_rgb": "224,196,142",
        "txt": "#f4f4f6", "mut": "#b2b4b8", "faint": "#85878b",
        "gold": "#e0c48e", "gold_2": "#f4e2b8", "gold_3": "#a8905c", "ac": "224,196,142", "on_ac": "#1a140a",
        "fav": "#ff4d5c", "fav_rgb": "255,77,92",
        "win": "radial-gradient(ellipse 85% 90% at 50% 45%,#44464a 0%,#505256 55%,#616367 100%)",
        "win_solid": "radial-gradient(ellipse 85% 90% at 50% 45%,#44464a 0%,#505256 55%,#616367 100%)",
        "win_border": "2px solid #8c8e92",
        "win_edge": "inset 0 0 16px rgba(190,194,200,.3),inset 0 0 0 1px rgba(20,20,22,.8)",
        "win_shadow": "0 0 0 1px #18191b,0 14px 34px rgba(0,0,0,.55)", "r_win": "2px",
        "line": "rgba(200,204,210,.4)", "bdr": "rgba(200,204,210,.22)", "bdr_hi": "#e0c48e", "frame": "#8c8e92",
        "panel": "rgba(0,0,0,.28)", "panel_bdr": "rgba(200,204,210,.2)",
        "inset": "#2b2d31", "inset_bdr": "#6a6c70", "inset_sh": "inset 0 1px 3px rgba(0,0,0,.55)",
        "code_bg": "rgba(0,0,0,.35)", "code_txt": "#dcdde0",
        "btn": ("radial-gradient(ellipse 55% 110% at 50% 55%,rgba(20,20,20,.4),transparent 70%),"
                "linear-gradient(180deg,#6a6c70,#4e5054)"),
        "btn_bdr": "#2a2b2e",
        "btn_sh": "inset 0 1px 0 rgba(255,255,255,.4),inset 0 -2px 0 #888a8e,0 2px 3px rgba(0,0,0,.4)",
        "btn_sh_hover": "inset 0 1px 0 rgba(255,255,255,.55),inset 0 -2px 0 #a4a6aa,0 0 8px rgba(224,196,142,.35)",
        "btn_txt": "#ffffff", "btn_txt2": "#f0f0f2", "btn_ac": "#f4e2b8", "btn_hover_bdr": "#e0c48e",
        "btn_hover_txt": "#ffffff", "r_btn": "1px",
        "sact": "linear-gradient(180deg,#f4f5f7,#b9bcc3)", "sact_bdr": "#ffffff", "sact_txt": "#1c1d20",
        "tab_on_fill": "linear-gradient(180deg,#202020,#323232)", "tab_on_edge": "#101010",
        "tab_off_fill": "linear-gradient(180deg,#5a5a5a,#727272)", "tab_off_edge": "#9c9c9c",
        "tab_txt": "#ffffff",
        "card_bg": "#2e3034", "card_bdr": "#8c8e92",
        "card_foot": "linear-gradient(180deg,#585a5e,#46484c)", "card_foot_bdr": "rgba(200,204,210,.3)",
        "media_bg": "radial-gradient(ellipse at 50% 40%,#1c1e22,#08090a)", "rad": "2px",
        "brand_grad": "linear-gradient(180deg,#ffffff 0%,#d0d2d6 100%)",
        "scr_thumb": "linear-gradient(90deg,#d8dadf,#808286)", "hl": "196,156,104",
    },

    # ---- Clear Pink -------------------------------------------------------------------------------------------
    "pink": {**_DAWN,
        "_label": "Clear Pink", "_meta": "#1c0f1a", "scheme": "light", "fx": "none",
        "page_bg": "radial-gradient(ellipse 80% 45% at 50% -8%,rgba(245,150,225,.22),transparent 70%),#1c0f1a",
        "page_txt": "#f6e6f2", "page_mut": "#c8a0bc", "page_soft": "#e6c8dc", "page_faint": "#9a6e88",
        "page_line": "rgba(255,160,230,.22)",
        "page_ac": "#ff9ae0", "page_ac2": "#ffd0f2", "page_ac3": "#d060b0", "page_ac_rgb": "255,154,224",
        "txt": "#5c2f40", "txt_hi": "#3a1424", "mut": "#86566a", "faint": "#a07688", "sel_txt": "#ffffff", "sel_bg": "rgba(var(--ac),.9)",
        "gold": "#b02a8a", "gold_2": "#7e1a62", "gold_3": "#d060b0", "ac": "176,42,138", "on_ac": "#ffffff",
        "ae": "122,58,176", "aether": "#7a3ab0",
        "fav": "#b8062a", "fav_rgb": "184,6,42", "err": "#b3203c", "ok": "#1e7a46",
        **_LIGHT_NOTES,
        "win": "radial-gradient(ellipse 85% 90% at 50% 45%,#e5aada 0%,#ebb8e2 55%,#f3c9ec 100%)",
        "win_solid": "radial-gradient(ellipse 85% 90% at 50% 45%,#e5aada 0%,#ebb8e2 55%,#f3c9ec 100%)",
        "win_border": "2px solid #f8d4f2",
        "win_edge": "inset 0 0 18px rgba(255,255,255,.4),inset 0 0 0 1px rgba(120,50,100,.55)",
        "win_shadow": "0 0 0 1px #4a2040,0 14px 34px rgba(0,0,0,.5)", "r_win": "2px",
        "line": "rgba(150,60,120,.45)", "bdr": "rgba(120,50,100,.3)", "bdr_hi": "rgba(176,42,138,.8)", "frame": "#f8d4f2",
        "sw_bdr": "#b8559f",
        "panel": "rgba(255,255,255,.3)", "panel_bdr": "rgba(120,50,100,.25)",
        "inset": "#f8dcf2", "inset_bdr": "#c78cb8", "inset_sh": "inset 0 1px 3px rgba(110,40,90,.25)",
        "code_bg": "rgba(120,50,100,.12)", "code_txt": "#5c2f40",
        "btn": ("radial-gradient(ellipse 55% 110% at 50% 55%,rgba(160,30,120,.3),transparent 70%),"
                "linear-gradient(180deg,#dc58be 0%,#ec72d4 60%,#fc92e8 100%)"),
        "btn_bdr": "#9a3a84",
        "btn_sh": "inset 0 1px 0 rgba(255,222,250,.7),inset 0 -2px 0 #ffb2ee,0 2px 3px rgba(0,0,0,.3)",
        "btn_sh_hover": "inset 0 1px 0 rgba(255,235,252,.85),inset 0 -2px 0 #ffc6f4,0 0 10px rgba(255,140,230,.55)",
        "btn_txt": "#ffffff", "btn_txt2": "#ffffff", "btn_ac": "#ffffff", "btn_hover_bdr": "#ffffff",
        "btn_hover_txt": "#ffffff", "r_btn": "1px",
        "sact": "linear-gradient(180deg,#ffd3f3,#ee74d2)", "sact_bdr": "#ffe9fa", "sact_txt": "#3f0a33",
        "tab_on_fill": "linear-gradient(180deg,#c84aa8,#d85cb8)", "tab_on_edge": "#9a2e80",
        "tab_off_fill": "linear-gradient(180deg,#ff80dc,#ff9ae6)", "tab_off_edge": "#ffc8f2",
        "tab_txt": "#ffffff",
        "card_bg": "#c98cbc", "card_bdr": "#f8d4f2",
        "card_foot": "linear-gradient(180deg,#f4c8ec,#e6aedb)", "card_foot_bdr": "rgba(120,50,100,.3)",
        "media_bg": "radial-gradient(ellipse at 50% 40%,#2a1226,#0c050a)", "rad": "2px",
        "brand_grad": "linear-gradient(180deg,#8e3a56 0%,#5c2236 100%)",
        "scr_thumb": "linear-gradient(90deg,#ffb4ea,#c8509e)", "hl": "255,200,150",
    },
}


def _theme_css() -> str:
    """One block of CSS variables per theme (Dawn also answers to :root, so it is the default)."""
    blocks = []
    for name, vals in THEMES.items():
        sel = ":root,[data-theme='dawn']" if name == "dawn" else f"[data-theme='{name}']"
        decl = []
        for key, val in vals.items():
            if key.startswith("_"):
                continue
            decl.append(f"color-scheme:{val}" if key == "scheme" else f"--{key.replace('_', '-')}:{val}")
        blocks.append(sel + "{" + ";".join(decl) + "}")
    return "\n".join(blocks)


THEME_LIST = [[name, v["_label"], v["_meta"]] for name, v in THEMES.items()]   # picker order


# ==============================================================================
# Embedded display font (so the page makes ZERO network requests)
# Cinzel (c) 2020 The Cinzel Project Authors (https://github.com/NDISCOVER/Cinzel)
# Licensed under the SIL Open Font License 1.1 - https://scripts.sil.org/OFL
# Subset to basic Latin; weight 600.
# ==============================================================================


# ==============================================================================
# JavaScript (runs inside the generated HTML)
# ==============================================================================


# ==============================================================================
# Privacy helper + optional thumbnails
# ==============================================================================

_MASK_WIN = re.compile(r"^([A-Za-z]:[\\/]+Users[\\/]+)[^\\/]+", re.IGNORECASE)
_MASK_NIX = re.compile(r"^(/(?:home|Users)/)[^/]+")


def mask_path(p: str) -> str:
    """Hide the OS user name in text that ends up on screen."""
    p = _MASK_WIN.sub(lambda m: m.group(1) + "\u2022\u2022\u2022", p or "")
    return _MASK_NIX.sub(lambda m: m.group(1) + "\u2022\u2022\u2022", p)


THUMB_PX = 720  # longest side of a preview image


def _pillow():
    """Import Pillow's Image module if it is installed, else None; previews are an optional extra."""
    try:
        from PIL import Image  # optional: only used for previews
        return Image
    except Exception:  # Pillow missing or broken: previews are optional
        return None


def thumb_fresh(src: Path, dst: Path) -> bool:
    """True if a preview image exists and is newer than its source screenshot."""
    try:
        return dst.stat().st_mtime >= src.stat().st_mtime
    except OSError:
        return False


def make_thumb(src: Path, dst: Path, Image=None) -> bool:
    """Write a small JPEG preview of one screenshot; returns False if Pillow is missing or the image cannot be read."""
    Image = Image or _pillow()
    if Image is None:
        return False
    tmp = dst.with_name(f"{dst.name}.{threading.get_ident()}.tmp")
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            try:
                im.draft("RGB", (THUMB_PX * 2, THUMB_PX * 2))  # JPEG: decode at reduced size
            except Exception:  # not every image format supports draft(); a full decode still works
                pass
            im = im.convert("RGB")
            im.thumbnail((THUMB_PX, THUMB_PX))
            im.save(tmp, "JPEG", quality=80)
        os.replace(tmp, dst)
        return True
    except Exception:  # unreadable or unusual image: skip its preview, never abort the scan
        try:
            tmp.unlink()
        except OSError:
            pass
        return False


def existing_thumb_keys(items: list, thumb_dir: Path) -> set:
    """Keys of the screenshots that already have an up-to-date preview image."""
    return {it["key"] for it in items if thumb_fresh(it["full"], thumb_dir / f"{it['key']}.jpg")}


def ensure_thumbs(items: list, thumb_dir: Path) -> None:
    """Create any missing previews for the given screenshots, printing progress."""
    Image = _pillow()
    made = skipped = failed = 0
    total = len(items)
    for i, it in enumerate(items, 1):
        dst = thumb_dir / f"{it['key']}.jpg"
        if thumb_fresh(it["full"], dst):
            skipped += 1
            continue
        if make_thumb(it["full"], dst, Image):
            made += 1
        else:
            failed += 1
        if (made + failed) % 25 == 0:
            print(f"\r  building previews {i}/{total} ...", end="", flush=True)
    print(f"\r  previews: {made} new, {skipped} already cached, {failed} failed" + " " * 20)
# ==============================================================================
# HTML shell
# ==============================================================================

def _svg(size: int, body: str, sw: str = "2.1", extra: str = "") -> str:
    """Wrap icon path data in a standard 24x24 stroked <svg> element."""
    return (
        f"<svg width='{size}' height='{size}' viewBox='0 0 24 24' fill='none' stroke='currentColor' "
        f"stroke-width='{sw}' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true' {extra}>{body}</svg>"
    )


ICONS = {
    "ICO_X": _svg(15, "<line x1='18' y1='6' x2='6' y2='18'/><line x1='6' y1='6' x2='18' y2='18'/>", "2.3"),
    "ICO_LAPTOP": _svg(14, "<path d='M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'/>"),
    "ICO_HDD": _svg(14, "<rect x='2' y='6' width='20' height='12' rx='2'/><circle cx='18' cy='12' r='1'/><line x1='6' y1='12' x2='13' y2='12'/>"),
    "ICO_FILTER": _svg(16, "<polygon points='22 3 2 3 10 12.5 10 19 14 21 14 12.5 22 3'/>"),
    "ICO_IM": _svg(16, "<rect x='3' y='3' width='8' height='8' rx='1.5'/><rect x='13' y='3' width='8' height='8' rx='1.5'/><rect x='3' y='13' width='8' height='8' rx='1.5'/><rect x='13' y='13' width='8' height='8' rx='1.5'/>"),
    "ICO_EYE": _svg(16, "<path d='M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z'/><circle cx='12' cy='12' r='3'/>"),
    "ICO_INFO": _svg(16, "<circle cx='12' cy='12' r='10'/><line x1='12' y1='16' x2='12' y2='12'/><line x1='12' y1='8' x2='12.01' y2='8'/>"),
    "ICO_SL": _svg(17, "<line x1='4' y1='6' x2='20' y2='6'/><line x1='4' y1='12' x2='20' y2='12'/><line x1='4' y1='18' x2='20' y2='18'/><circle cx='9' cy='6' r='2' fill='#090d16'/><circle cx='15' cy='12' r='2' fill='#090d16'/><circle cx='8' cy='18' r='2' fill='#090d16'/>"),
    "ICO_FS": _svg(15, "<polyline points='15 3 21 3 21 9'/><polyline points='9 21 3 21 3 15'/><line x1='21' y1='3' x2='14' y2='10'/><line x1='3' y1='21' x2='10' y2='14'/>", "2.3"),
    "ICO_UP": _svg(18, "<line x1='12' y1='19' x2='12' y2='5'/><polyline points='5 12 12 5 19 12'/>", "2.4"),
    "ICO_CAL": _svg(15, "<rect x='3' y='5' width='18' height='16' rx='2.5'/><line x1='3' y1='10' x2='21' y2='10'/><line x1='8' y1='3' x2='8' y2='7'/><line x1='16' y1='3' x2='16' y2='7'/>", "2"),
    "ICO_REFRESH": _svg(13, "<polyline points='23 4 23 10 17 10'/><path d='M20.5 15a9 9 0 1 1-2.1-9.4L23 10'/>"),
    "ICO_THEME": _svg(17, "<path d='M12 3a9 9 0 1 0 0 18c1.1 0 1.7-.8 1.7-1.7 0-.5-.3-.9-.5-1.3-.3-.4-.5-.8-.5-1.3 0-.9.7-1.6 1.6-1.6H17a4 4 0 0 0 4-4c0-4-4.1-8.1-9-8.1z'/><circle cx='7.6' cy='11.2' r='1.15' fill='currentColor'/><circle cx='10.6' cy='7.2' r='1.15' fill='currentColor'/><circle cx='15.4' cy='7.2' r='1.15' fill='currentColor'/>"),
    "ICO_PLAY": _svg(13, "<polygon points='6 4 20 12 6 20 6 4' fill='currentColor'/>"),
}

CRYSTAL_MARK = (
    "<svg width='34' height='34' viewBox='0 0 48 48' aria-hidden='true'>"
    "<defs>"
    "<linearGradient id='cgA' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='#fff4d9'/><stop offset='.55' stop-color='#e0bd7a'/><stop offset='1' stop-color='#b98f4a'/></linearGradient>"
    "<linearGradient id='cgB' x1='.2' y1='0' x2='.8' y2='1'><stop offset='0' stop-color='#d8f3ff'/><stop offset='.5' stop-color='#6cc8f0'/><stop offset='1' stop-color='#2a6fa3'/></linearGradient>"
    "</defs>"
    "<polygon points='24,3 36,17 24,45 12,17' fill='url(#cgB)'/>"
    "<polygon points='24,3 36,17 24,24' fill='#fff' opacity='.38'/>"
    "<polygon points='24,3 12,17 24,24' fill='#fff' opacity='.16'/>"
    "<polygon points='12,17 24,24 24,45' fill='#06263f' opacity='.38'/>"
    "<polygon points='36,17 24,24 24,45' fill='#06263f' opacity='.12'/>"
    "<polygon points='24,3 36,17 24,45 12,17' fill='none' stroke='url(#cgA)' stroke-width='1.7' stroke-linejoin='round'/>"
    "<path d='M12 17H36M24 3V45' stroke='url(#cgA)' stroke-width='.8' opacity='.7'/>"
    "</svg>"
)

FAVICON_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'>"
    "<defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='#f6deaa'/><stop offset='1' stop-color='#6cc8f0'/></linearGradient></defs>"
    "<polygon points='16,2 26,12 21,30 11,30 6,12' fill='url(#g)' stroke='#b98f4a' stroke-width='1.2' stroke-linejoin='round'/></svg>"
)

# (left %, size px, duration s, delay s, drift px, gold?)
_MOTES = [
    (6, 3, 19, -2, 30, 0), (13, 2, 24, -11, -22, 1), (21, 3, 21, -6, 26, 0), (29, 2, 27, -16, -18, 0),
    (37, 4, 23, -9, 34, 1), (45, 2, 26, -3, -30, 0), (53, 3, 20, -14, 22, 0), (61, 2, 25, -7, -26, 1),
    (69, 3, 22, -18, 28, 0), (76, 2, 28, -5, -20, 0), (83, 4, 24, -12, 32, 1), (90, 2, 21, -8, -24, 0),
    (95, 3, 26, -20, 18, 0), (50, 2, 30, -24, -34, 1),
]


def _motes_html() -> str:
    """The slowly drifting light specks in the page header, as HTML."""
    return "".join(
        f"<i class='{'g' if g else ''}' style='--x:{x}%;--s:{s}px;--d:{d}s;--dl:{dl}s;--dx:{dx}px'></i>"
        for x, s, d, dl, dx, g in _MOTES
    )


def _theme_chips_html() -> str:
    """One clickable chip per theme for the theme picker."""
    chips = []
    for tid, label, _meta in THEME_LIST:
        chips.append(
            f"<button type='button' class='tchip' data-t='{tid}' aria-pressed='false' onclick=\"pickTheme('{tid}',event)\">"
            f"<span class='tc-win' data-theme='{tid}'><i class='tc-t1'></i><i class='tc-t2'></i>"
            f"<i class='tc-l1'></i><i class='tc-l2'></i><i class='tc-b'></i></span>"
            f"<span class='tc-name'>{html.escape(label)}</span></button>"
        )
    return "".join(chips)


def _dp(k: str, label: str, extra: str = "") -> str:
    """Markup for one custom date-picker field (the From / To dates in Filter & Sort)."""
    return (
        f"<div class='dp{extra}' id='dp-{k}'>"
        f"<span class='dp-lbl'>{label}</span>"
        f"<input id='f{k}' type='hidden' value=''>"
        f"<button type='button' class='dp-btn' id='dp-{k}-btn' onclick=\"toggleDatePicker('{k}')\">{ICONS['ICO_CAL']}<span id='dp-{k}-txt' class='dp-txt'>Any date</span></button>"
        f"<div class='dp-pop hid' id='dp-{k}-pop' onclick='event.stopPropagation()'></div>"
        f"</div>"
    )


_TOKEN = re.compile(r"__([A-Z0-9_]+)__")


def _fill(template: str, mapping: dict[str, str]) -> str:
    """Single-pass token replacement: inserted text is never re-scanned."""
    return _TOKEN.sub(lambda m: mapping.get(m.group(1), m.group(0)), template)


def _js_json(obj) -> str:
    """JSON that is safe inside a <script> element (no raw '<' ever)."""
    return json.dumps(obj, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")


def build_viewer_html(
    local_folder: Path | None,
    local_items: list,
    backup_folder: Path | None,
    backup_items: list,
    is_served: bool = False,
    thumb_keys: set | None = None,
    thumb_dir_name: str = "",
) -> str:
    """Assemble the whole viewer page: fills the HTML template with the scanned screenshots, settings, patch timeline, logos and this script's source."""
    keys = thumb_keys or set()
    raw = []
    locator = _PatchLocator() if SHOW_PATCHES else None
    used_exp: set = set()   # expansions that appear in your screenshots (only their logos are embedded)
    for src_idx, items in ((0, local_items), (1, backup_items)):
        for it in items:
            row = [it["key"], it["rel"], it["ts"], src_idx]
            flags = (1 if it["key"] in keys else 0) | (2 if it.get("ftime") else 0)  # 1 = preview exists, 2 = date from file
            pidx = locator.index(it["ts"]) if locator else -1                          # row in PATCH_TABLE
            if flags or pidx >= 0:
                row.append(flags)
            if pidx >= 0:
                row.append(pidx)
                used_exp.add(PATCH_TABLE[pidx][2])
            raw.append(row)

    meta = {
        "local": {"folder": str(local_folder) if local_folder else "", "count": len(local_items), "days": day_count(local_items)},
        "backup": {
            "folder": str(backup_folder) if backup_folder else "",
            "count": len(backup_items),
            "days": day_count(backup_items),
        },
    }
    prefixes = [folder_uri_prefix(local_folder), folder_uri_prefix(backup_folder)]

    sp = _script_path()
    script_info = {
        "name": sp.name if sp else "",
        "stem": _unversioned(sp.stem) if sp else "ffxiv_screenshot_viewer",
        "version": __version__,
    }
    py = "python" if os.name == "nt" else "python3"   # macOS / Linux have no plain `python`
    cmd = f'{py} "{sp}" --serve' if sp else f"{py} ffxiv_screenshot_viewer.py --serve"
    cmd_shown = f'{py} "{mask_path(str(sp))}" --serve' if sp else cmd

    head_js = (
        "'use strict';"
        f"const RAW={_js_json(raw)};"
        f"const PATCHES={_js_json(patch_rows_for_js() if SHOW_PATCHES else [])};"
        f"const XLOGOS={_js_json(logos_for_js(used_exp))};"
        f"const META={_js_json(meta)};"
        f"const LABELS={_js_json([LABEL_LOCAL, LABEL_BACKUP])};"
        f"const PFX={_js_json(prefixes)};"
        f"const IS_SERVED={'true' if is_served else 'false'};"
        f"const THUMB_DIR={_js_json(urllib.parse.quote(thumb_dir_name))};"
        f"const SCRIPT_INFO={_js_json(script_info)};"
        f"const FAV_FILE={_js_json(find_favourites_file())};"
        f"const THEMES_META={_js_json(THEME_LIST)};"
        f"const PY_SRC={_js_json(get_script_source())};\n"
    )
    # Served mode: the path modal gets "Apply Now" and hides the --serve hint.
    extra_js = ""
    if is_served:
        extra_js = "document.getElementById('papply').classList.remove('hid');\n"

    mapping = {
        "TITLE": html.escape(PAGE_TITLE),
        "FAVICON": "data:image/svg+xml," + urllib.parse.quote(FAVICON_SVG),
        "CSS": CSS.strip(),
        "JS": head_js + extra_js + JS.strip(),
        "MOTES": _motes_html(),
        "CRYSTAL": CRYSTAL_MARK,
        "BRAND_EYEBROW": html.escape(BRAND_EYEBROW),
        "BRAND_TITLE": html.escape(BRAND_TITLE),
        "BRAND_SUB_HTML": (f"<div class='brand-sub'>{html.escape(BRAND_SUB)}</div>" if BRAND_SUB.strip() else ""),
        "VERSION": html.escape(__version__),
        "RELEASE_DATE": html.escape(RELEASE_DATE),
        "CREDIT_AUTHOR": html.escape(CREDIT_AUTHOR),
        "CREDIT_SERVER": html.escape(CREDIT_SERVER),
        "LOCAL_COUNT": str(len(local_items)),
        "LOCAL_DAYS": str(meta["local"]["days"]),
        "BACKUP_COUNT": str(len(backup_items)),
        "LOCAL_FOLDER": html.escape(mask_path(str(local_folder))) if local_folder else "No folder set yet",
        "LABEL_LOCAL": html.escape(LABEL_LOCAL),
        "LABEL_BACKUP": html.escape(LABEL_BACKUP),
        "BACKUP_FOLDER": html.escape(mask_path(str(backup_folder))) if backup_folder else "Not set / not connected",
        "GEN": html.escape(datetime.now().strftime("%d %b %Y \u00b7 %H:%M")),
        "DP_FROM": _dp("from", "From date"),
        "DP_TO": _dp("to", "To date", " right"),
        "SCRIPT_CMD": html.escape(cmd_shown),
        "SCRIPT_CMD_FULL": html.escape(cmd),
        "FONT_FACE": FONT_FACE_CSS,
        "CMD_CLASS": "hid" if is_served else "",
        "THEME_IDS": _js_json([t[0] for t in THEME_LIST]),
        "THEME_CHIPS": _theme_chips_html(),
    }
    mapping.update(ICONS)
    return _fill(HTML_TEMPLATE, mapping)


# ==============================================================================
# Live server (--serve)
# ==============================================================================

def _write_atomic(path: Path, text: str) -> None:
    """Write a file via a temporary name and rename it, so a crash never leaves a half-written page."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class _QuietServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):  # aborted lazy-loads are normal; stay silent
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def run_server(local_folder, backup_folder, local_items, backup_items, out_path, port, open_browser, thumb_dir):
    """Live mode (--serve): a local-only web server that serves the page and adds the folder picker, Apply Now, rescan and copy-image features."""
    lock = threading.Lock()
    gen_sem = threading.Semaphore(2)  # at most 2 previews generated at once: gentle on old CPUs
    dialog_queue: queue.Queue = queue.Queue()
    dialog_busy = threading.Event()
    state = {
        "local_folder": local_folder, "backup_folder": backup_folder,
        "local_items": local_items, "backup_items": backup_items,
        "lookup": {}, "html": b"",
    }

    def rebuild():
        everything = state["local_items"] + state["backup_items"]
        state["lookup"] = {it["key"]: it["full"] for it in everything}
        # With Pillow installed every card gets an on-demand preview; otherwise only already-cached ones.
        keys = set(state["lookup"]) if _pillow() else existing_thumb_keys(everything, thumb_dir)
        state["html"] = build_viewer_html(
            state["local_folder"], state["local_items"], state["backup_folder"], state["backup_items"],
            is_served=True, thumb_keys=keys, thumb_dir_name=thumb_dir.name,
        ).encode("utf-8")

    rebuild()

    httpd = None
    chosen_port = port
    for candidate in range(port, port + 20):
        try:
            httpd = _QuietServer(("127.0.0.1", candidate), None)  # handler assigned below
            chosen_port = candidate
            break
        except OSError:
            continue
    if httpd is None:
        print(f"  ! Could not open a local port in {port}-{port + 19}. Close the other viewer and try again.")
        return
    allowed_hosts = {f"127.0.0.1:{chosen_port}", f"localhost:{chosen_port}"}
    allowed_origins = {f"http://{h}" for h in allowed_hosts}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"  # keep-alive: much faster for hundreds of thumbnails

        def log_message(self, fmt, *args):
            pass

        def _send(self, code: int, body: bytes = b"", ctype: str = "text/plain; charset=utf-8", extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if body and self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code: int, payload: dict):
            self._send(code, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8", {"Cache-Control": "no-store"})

        def _host_ok(self) -> bool:
            return self.headers.get("Host", "").lower() in allowed_hosts

        def do_GET(self):
            if not self._host_ok():
                self._send(403, b"Forbidden")
                return
            path = urllib.parse.urlparse(self.path).path
            if path in ("/", f"/{out_path.name}"):
                with lock:
                    body = state["html"]
                self._send(200, body, "text/html; charset=utf-8", {"Cache-Control": "no-store"})
                return
            if path.startswith("/img/"):
                with lock:
                    img = state["lookup"].get(path[5:])
                if not img:
                    self._send(404, b"Not found")
                    return
                try:
                    st = img.stat()
                    etag = f'W/"{st.st_size:x}-{int(st.st_mtime):x}"'
                    if self.headers.get("If-None-Match") == etag:
                        self._send(304, b"", "text/plain", {"ETag": etag})
                        return
                    ctype = mimetypes.guess_type(str(img))[0] or "application/octet-stream"
                    with open(img, "rb") as fh:
                        self.send_response(200)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Length", str(st.st_size))
                        self.send_header("ETag", etag)
                        self.send_header("Cache-Control", "private, max-age=86400")
                        self.end_headers()
                        shutil.copyfileobj(fh, self.wfile, 256 * 1024)
                except OSError:
                    self._send(404, b"Not found")
                return
            if path.startswith("/thumb/"):
                key = path[7:]
                with lock:
                    src = state["lookup"].get(key)
                if not src:
                    self._send(404, b"Not found")
                    return
                dst = thumb_dir / f"{key}.jpg"
                try:
                    if not thumb_fresh(src, dst):
                        with gen_sem:
                            if not thumb_fresh(src, dst) and not make_thumb(src, dst):
                                self._send(404, b"No preview")
                                return
                    st = dst.stat()
                    etag = f'W/"{st.st_size:x}-{int(st.st_mtime):x}"'
                    if self.headers.get("If-None-Match") == etag:
                        self._send(304, b"", "text/plain", {"ETag": etag})
                        return
                    with open(dst, "rb") as fh:
                        self.send_response(200)
                        self.send_header("Content-Type", "image/jpeg")
                        self.send_header("Content-Length", str(st.st_size))
                        self.send_header("ETag", etag)
                        self.send_header("Cache-Control", "private, max-age=86400")
                        self.end_headers()
                        shutil.copyfileobj(fh, self.wfile, 256 * 1024)
                except OSError:
                    self._send(404, b"Not found")
                return
            self._send(404, b"Not found")

        def do_POST(self):
            # Anti-CSRF / DNS-rebinding: right Host, same Origin, and a header no foreign page can send.
            origin = self.headers.get("Origin")
            if not self._host_ok() or (origin and origin not in allowed_origins) or self.headers.get("X-Viewer") != "1":
                self._json(403, {"ok": False, "error": "Forbidden"})
                return
            path = urllib.parse.urlparse(self.path).path
            try:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}") if length else {}
            except Exception as exc:
                self._json(400, {"ok": False, "error": f"Invalid request: {exc}"})
                return

            if path == "/api/browse":
                if dialog_busy.is_set():
                    self._json(200, {"ok": False, "error": "A folder dialog is already open - check your taskbar."})
                    return
                reply: queue.Queue = queue.Queue(maxsize=1)
                dialog_queue.put((str(body.get("initial") or ""), reply))
                try:
                    folder, err = reply.get(timeout=300)
                except queue.Empty:
                    folder, err = "", "The folder dialog timed out."
                self._json(200, {"ok": bool(folder), "folder": folder, "error": err})
                return

            if path == "/api/rescan":
                with lock:
                    lf, bf = state["local_folder"], state["backup_folder"]
                li, bi = scan_screenshots(lf, "local", (thumb_dir,)), scan_screenshots(bf, "backup", (thumb_dir,))
                with lock:
                    state["local_items"], state["backup_items"] = li, bi
                    rebuild()
                self._json(200, {"ok": True, "local": len(li), "backup": len(bi)})
                return

            if path == "/api/set-folder":
                slot = body.get("slot")
                folder_str = _clean(str(body.get("folder") or ""))
                if slot not in ("local", "backup"):
                    self._json(400, {"ok": False, "error": "Invalid folder target."})
                    return
                if not folder_str:
                    self._json(400, {"ok": False, "error": "The folder path is empty."})
                    return
                target = _as_path(folder_str)
                if not _is_dir(target):
                    self._json(200, {"ok": False, "error": f"That folder does not exist: {folder_str}"})
                    return
                target = _resolve(target)
                items = scan_screenshots(target, slot, (thumb_dir,))
                with lock:
                    if slot == "local":
                        state["local_folder"], state["local_items"] = target, items
                    else:
                        state["backup_folder"], state["backup_items"] = target, items
                    rebuild()
                    cur_l = str(state["local_folder"]) if state["local_folder"] else ""
                    cur_b = str(state["backup_folder"]) if state["backup_folder"] else ""
                saved = False
                sp = _script_path()
                if sp is not None:
                    try:
                        src = sp.read_text(encoding="utf-8-sig")
                        new_src, ok = apply_dir_placeholders(src, cur_l if slot == "local" else "", cur_b if slot == "backup" else "")
                        if ok and new_src != src:
                            _write_atomic(sp, new_src)
                        saved = ok
                    except OSError:
                        saved = False
                self._json(200, {"ok": True, "count": len(items), "saved": saved})
                return

            self._json(404, {"ok": False, "error": "Not found"})

    httpd.RequestHandlerClass = Handler
    url = f"http://127.0.0.1:{chosen_port}/"
    print(f"Serving viewer              : {url}   (Ctrl+C to stop)")
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    thread.start()
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # no usable browser: the page can still be opened by hand
            pass
    try:
        # Native dialogs must run on the main thread, so the main thread serves them.
        while thread.is_alive():
            try:
                initial, reply = dialog_queue.get(timeout=0.25)
            except queue.Empty:
                continue
            dialog_busy.set()
            try:
                result = open_native_folder_dialog(initial)
            except Exception as exc:
                result = ("", f"Folder dialog failed: {exc}")
            finally:
                dialog_busy.clear()
            try:
                reply.put_nowait(result)
            except queue.Full:
                pass
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.shutdown()
        httpd.server_close()


# ==============================================================================
# main
# ==============================================================================

def _own_console() -> bool:
    """True when this script was launched by double-clicking it in Windows Explorer.

    Looks at the real parent process (Explorer, directly or through the `py` launcher), so running
    it from a terminal is never mistaken for a double-click. Any problem -> False (safe default).
    """
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class _PE(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        k32 = ctypes.windll.kernel32
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PE)]
        k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PE)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        if not snap or snap == wintypes.HANDLE(-1).value:
            return False
        procs: dict[int, tuple[int, str]] = {}
        try:
            entry = _PE()
            entry.dwSize = ctypes.sizeof(_PE)
            ok = k32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                procs[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile.lower())
                ok = k32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            k32.CloseHandle(snap)
        pid = os.getpid()
        for _ in range(4):
            parent = procs.get(pid, (0, ""))[0]
            name = procs.get(parent, (0, ""))[1]
            if name == "explorer.exe":
                return True
            if name in ("py.exe", "pyw.exe", "python.exe", "pythonw.exe"):  # launcher / venv shim: look one level up
                pid = parent
                continue
            return False
        return False
    except Exception:  # could not inspect the process list: assume it was started from a terminal
        return False


def pick_output_path(notes: list[str]) -> Path | None:
    """First writable place for the generated page: the preferred path, then next to the script, the home folder, or the temp folder."""
    name = output_name()
    first = resolve_output_path()
    sp = _script_path()
    candidates = [first]
    for base in ((sp.parent if sp else Path.cwd()), Path.home(), Path(tempfile.gettempdir())):
        c = base / name
        if c not in candidates:
            candidates.append(c)
    for c in candidates:
        try:
            c.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=str(c.parent), prefix=".ffxiv_"):
                pass
            if c != first:
                notes.append(f"Could not write to {first.parent}; using {c.parent} instead.")
            return c
        except OSError:
            continue
    return None


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point: reads the options, finds the folders, scans, builds the page and opens it (or starts live mode). Returns an exit code."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:  # output stream cannot change its error mode: harmless
            pass

    ap = argparse.ArgumentParser(description="Build the FFXIV screenshot viewer (standalone HTML).")
    ap.add_argument("local", nargs="?", help="main screenshot folder (overrides SCREENSHOT_DIR)")
    ap.add_argument("backup", nargs="?", help="backup folder, e.g. on an external drive (overrides BACKUP_SCREENSHOT_DIR)")
    ap.add_argument("--serve", action="store_true", help="serve the viewer locally (native folder picker, Apply Now, Rescan)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port for --serve (default {DEFAULT_PORT})")
    ap.add_argument("--no-open", action="store_true", help="do not open the browser automatically")
    ap.add_argument("--open", action="store_true", help="open the generated HTML in your browser")
    ap.add_argument("--thumbs", action="store_true", help="build small preview images (needs Pillow): much lighter on old computers")
    ap.add_argument("--no-subfolders", action="store_true", help="only scan the folder itself, not its sub-folders")
    ap.add_argument("--version", action="version", version=f"FFXIV Screenshot Viewer {__version__} ({RELEASE_DATE})")
    args = ap.parse_args(argv)
    if args.no_subfolders:
        global SCAN_SUBFOLDERS
        SCAN_SUBFOLDERS = False
    double_clicked = _own_console()

    notes: list[str] = []
    local_folder = resolve_screenshot_dir(args.local, notes)
    backup_folder = resolve_backup_dir(local_folder, args.backup, notes)
    out_path = pick_output_path(notes)
    if out_path is None:
        print("  ! Could not write the viewer anywhere. Set OUTPUT_HTML to a writable folder.")
        return 1
    thumb_dir = out_path.with_name(_unversioned(out_path.stem) + "_thumbs")
    local_items = scan_screenshots(local_folder, "local", (thumb_dir,))
    backup_items = scan_screenshots(backup_folder, "backup", (thumb_dir,))
    everything = local_items + backup_items

    if args.thumbs:
        if _pillow() is None:
            notes.append("--thumbs needs the Pillow package:  python -m pip install pillow   (continuing without previews)")
        else:
            ensure_thumbs(everything, thumb_dir)
    cached = existing_thumb_keys(everything, thumb_dir)

    html_out = build_viewer_html(local_folder, local_items, backup_folder, backup_items,
                                 thumb_keys=cached, thumb_dir_name=thumb_dir.name)
    try:
        _write_atomic(out_path, html_out)
    except OSError as exc:
        print(f"  ! Could not write {out_path}: {exc}")
        return 1

    for n in notes:
        print(f"  ! {n}")
    print(f"FFXIV Screenshot Viewer v{__version__}")
    print(f"{LABEL_LOCAL:<28}: {local_folder or 'Not set'} ({len(local_items)} images)")
    print(f"{LABEL_BACKUP:<28}: {backup_folder or 'Not set / not connected'} ({len(backup_items)} images)")
    print(f"{'Viewer written to':<28}: {out_path}")
    if cached:
        print(f"{'Preview images':<28}: {len(cached)} cached in {thumb_dir.name}")

    if args.serve:
        run_server(local_folder, backup_folder, local_items, backup_items, out_path, args.port, not args.no_open, thumb_dir)
    elif (args.open or double_clicked) and not args.no_open:
        try:
            webbrowser.open(out_path.as_uri())
        except Exception:  # no usable browser: the page can still be opened by hand
            pass
    return 0


def _entry() -> None:
    """Run main() and always report errors; when double-clicked on Windows, wait for Enter so the window does not vanish."""
    code = 0
    try:
        code = main()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    except KeyboardInterrupt:
        code = 0
    except Exception:
        traceback.print_exc()
        code = 1
    if _own_console():  # double-clicked: keep the window open so messages can be read
        try:
            input("\nPress Enter to close...")
        except Exception:  # no console to wait on (for example no stdin): just exit
            pass
    sys.exit(code)


# ##############################################################################
#  EMBEDDED DATA AND PAGE TEMPLATES
#  Everything above this line is code. Everything below is data that the code uses
#  when it builds the page: the patch timeline, expansion logos, the stylesheet,
#  the display font, the page's JavaScript and the HTML skeleton. No program logic
#  lives down here, so it is safe to scroll past.
# ##############################################################################

PATCH_TABLE = (
    ('1.X', '2010-03-11', 'Legacy', 'The Original Release', 0),
    ('2.0b', '2012-11-12', 'A Realm Reborn', 'Alpha & Beta Testing', 0),
    ('2.0', '2013-08-24', 'A Realm Reborn', 'A Realm Reborn', 1),
    ('2.05', '2013-10-15', 'A Realm Reborn', 'A Realm Reborn', 0),
    ('2.1', '2013-12-17', 'A Realm Reborn', 'A Realm Awoken', 0),
    ('2.15', '2014-01-21', 'A Realm Reborn', 'A Realm Awoken', 0),
    ('2.16', '2014-02-20', 'A Realm Reborn', 'A Realm Awoken', 0),
    ('2.2', '2014-03-27', 'A Realm Reborn', 'Through the Maelstrom', 0),
    ('2.21', '2014-04-09', 'A Realm Reborn', 'Through the Maelstrom', 0),
    ('2.25', '2014-04-24', 'A Realm Reborn', 'Through the Maelstrom', 0),
    ('2.28', '2014-06-05', 'A Realm Reborn', 'Through the Maelstrom', 0),
    ('2.3', '2014-07-08', 'A Realm Reborn', 'Defenders of Eorzea', 0),
    ('2.35', '2014-08-19', 'A Realm Reborn', 'Defenders of Eorzea', 0),
    ('2.38', '2014-09-16', 'A Realm Reborn', 'Defenders of Eorzea', 0),
    ('2.4', '2014-10-28', 'A Realm Reborn', 'Dreams of Ice', 0),
    ('2.41', '2014-11-18', 'A Realm Reborn', 'Dreams of Ice', 0),
    ('2.45', '2014-12-09', 'A Realm Reborn', 'Dreams of Ice', 0),
    ('2.5', '2015-01-20', 'A Realm Reborn', 'Before the Fall', 0),
    ('2.51', '2015-02-24', 'A Realm Reborn', 'Before the Fall', 0),
    ('2.55', '2015-03-31', 'A Realm Reborn', 'Before the Fall', 0),
    ('2.56', '2015-04-21', 'A Realm Reborn', 'Before the Fall', 0),
    ('2.57', '2015-05-12', 'A Realm Reborn', 'Before the Fall', 0),
    ('3.0', '2015-06-19', 'Heavensward', 'Heavensward', 1),
    ('3.01', '2015-07-07', 'Heavensward', 'Heavensward', 0),
    ('3.05', '2015-07-21', 'Heavensward', 'Heavensward', 0),
    ('3.07', '2015-08-25', 'Heavensward', 'Heavensward', 0),
    ('3.1', '2015-11-10', 'Heavensward', 'As Goes Light, So Goes Darkness', 0),
    ('3.15', '2015-12-15', 'Heavensward', 'As Goes Light, So Goes Darkness', 0),
    ('3.2', '2016-02-23', 'Heavensward', 'The Gears of Change', 0),
    ('3.21', '2016-03-10', 'Heavensward', 'The Gears of Change', 0),
    ('3.22', '2016-03-17', 'Heavensward', 'The Gears of Change', 0),
    ('3.25', '2016-03-29', 'Heavensward', 'The Gears of Change', 0),
    ('3.26', '2016-04-14', 'Heavensward', 'The Gears of Change', 0),
    ('3.3', '2016-06-07', 'Heavensward', 'Revenge of the Horde', 0),
    ('3.35', '2016-07-19', 'Heavensward', 'Revenge of the Horde', 0),
    ('3.38', '2016-08-23', 'Heavensward', 'Revenge of the Horde', 0),
    ('3.4', '2016-09-27', 'Heavensward', 'Soul Surrender', 0),
    ('3.41', '2016-10-18', 'Heavensward', 'Soul Surrender', 0),
    ('3.45', '2016-11-01', 'Heavensward', 'Soul Surrender', 0),
    ('3.5', '2017-01-17', 'Heavensward', 'The Far Edge of Fate', 0),
    ('3.51', '2017-01-25', 'Heavensward', 'The Far Edge of Fate', 0),
    ('3.55a', '2017-02-28', 'Heavensward', 'The Far Edge of Fate', 0),
    ('3.55b', '2017-03-08', 'Heavensward', 'The Far Edge of Fate', 0),
    ('3.56', '2017-03-28', 'Heavensward', 'The Far Edge of Fate', 0),
    ('3.57', '2017-04-18', 'Heavensward', 'The Far Edge of Fate', 0),
    ('4.0', '2017-06-16', 'Stormblood', 'Stormblood', 1),
    ('4.01', '2017-07-04', 'Stormblood', 'Stormblood', 0),
    ('4.05', '2017-07-18', 'Stormblood', 'Stormblood', 0),
    ('4.06', '2017-08-08', 'Stormblood', 'Stormblood', 0),
    ('4.06a', '2017-08-29', 'Stormblood', 'Stormblood', 0),
    ('4.1', '2017-10-10', 'Stormblood', 'The Legend Returns', 0),
    ('4.11', '2017-10-24', 'Stormblood', 'The Legend Returns', 0),
    ('4.15', '2017-11-21', 'Stormblood', 'The Legend Returns', 0),
    ('4.18', '2017-12-12', 'Stormblood', 'The Legend Returns', 0),
    ('4.2', '2018-01-30', 'Stormblood', 'Rise of a New Sun', 0),
    ('4.21', '2018-02-13', 'Stormblood', 'Rise of a New Sun', 0),
    ('4.25', '2018-03-13', 'Stormblood', 'Rise of a New Sun', 0),
    ('4.3', '2018-05-22', 'Stormblood', 'Under the Moonlight', 0),
    ('4.31', '2018-06-05', 'Stormblood', 'Under the Moonlight', 0),
    ('4.35', '2018-07-03', 'Stormblood', 'Under the Moonlight', 0),
    ('4.36', '2018-08-07', 'Stormblood', 'Under the Moonlight', 0),
    ('4.4', '2018-09-18', 'Stormblood', 'Prelude in Violet', 0),
    ('4.41', '2018-10-02', 'Stormblood', 'Prelude in Violet', 0),
    ('4.45', '2018-11-06', 'Stormblood', 'Prelude in Violet', 0),
    ('4.5', '2019-01-08', 'Stormblood', 'A Requiem for Heroes', 0),
    ('4.55', '2019-02-12', 'Stormblood', 'A Requiem for Heroes', 0),
    ('4.56', '2019-03-26', 'Stormblood', 'A Requiem for Heroes', 0),
    ('4.57', '2019-04-23', 'Stormblood', 'A Requiem for Heroes', 0),
    ('4.58', '2019-05-14', 'Stormblood', 'A Requiem for Heroes', 0),
    ('5.0', '2019-06-28', 'Shadowbringers', 'Shadowbringers', 1),
    ('5.01', '2019-07-16', 'Shadowbringers', 'Shadowbringers', 0),
    ('5.05', '2019-07-30', 'Shadowbringers', 'Shadowbringers', 0),
    ('5.08', '2019-08-29', 'Shadowbringers', 'Shadowbringers', 0),
    ('5.1', '2019-10-29', 'Shadowbringers', 'Vows of Virtue, Deeds of Cruelty', 0),
    ('5.11', '2019-11-12', 'Shadowbringers', 'Vows of Virtue, Deeds of Cruelty', 0),
    ('5.15', '2019-12-10', 'Shadowbringers', 'Vows of Virtue, Deeds of Cruelty', 0),
    ('5.18', '2019-12-24', 'Shadowbringers', 'Vows of Virtue, Deeds of Cruelty', 0),
    ('5.2', '2020-02-18', 'Shadowbringers', 'Echoes of a Fallen Star', 0),
    ('5.21', '2020-03-10', 'Shadowbringers', 'Echoes of a Fallen Star', 0),
    ('5.25', '2020-04-07', 'Shadowbringers', 'Echoes of a Fallen Star', 0),
    ('5.3', '2020-08-11', 'Shadowbringers', 'Reflections in Crystal', 0),
    ('5.31', '2020-09-08', 'Shadowbringers', 'Reflections in Crystal', 0),
    ('5.35', '2020-10-13', 'Shadowbringers', 'Reflections in Crystal', 0),
    ('5.4', '2020-12-08', 'Shadowbringers', 'Futures Rewritten', 0),
    ('5.41', '2021-01-12', 'Shadowbringers', 'Futures Rewritten', 0),
    ('5.45', '2021-02-02', 'Shadowbringers', 'Futures Rewritten', 0),
    ('5.5', '2021-04-13', 'Shadowbringers', 'Death Unto Dawn', 0),
    ('5.55', '2021-05-25', 'Shadowbringers', 'Death Unto Dawn', 0),
    ('5.57', '2021-06-22', 'Shadowbringers', 'Death Unto Dawn', 0),
    ('5.58', '2021-07-20', 'Shadowbringers', 'Death Unto Dawn', 0),
    ('6.0', '2021-12-03', 'Endwalker', 'Endwalker', 1),
    ('6.01', '2021-12-21', 'Endwalker', 'Endwalker', 0),
    ('6.05', '2022-01-04', 'Endwalker', 'Endwalker', 0),
    ('6.08', '2022-01-25', 'Endwalker', 'Endwalker', 0),
    ('6.1', '2022-04-12', 'Endwalker', 'Newfound Adventure', 0),
    ('6.11', '2022-04-26', 'Endwalker', 'Newfound Adventure', 0),
    ('6.11a', '2022-05-24', 'Endwalker', 'Newfound Adventure', 0),
    ('6.15', '2022-06-07', 'Endwalker', 'Newfound Adventure', 0),
    ('6.18', '2022-07-05', 'Endwalker', 'Newfound Adventure', 0),
    ('6.2', '2022-08-23', 'Endwalker', 'Buried Memory', 0),
    ('6.21', '2022-09-13', 'Endwalker', 'Buried Memory', 0),
    ('6.25', '2022-10-18', 'Endwalker', 'Buried Memory', 0),
    ('6.28', '2022-11-01', 'Endwalker', 'Buried Memory', 0),
    ('6.3', '2023-01-10', 'Endwalker', 'Gods Revel, Lands Tremble', 0),
    ('6.31', '2023-01-24', 'Endwalker', 'Gods Revel, Lands Tremble', 0),
    ('6.35', '2023-03-07', 'Endwalker', 'Gods Revel, Lands Tremble', 0),
    ('6.38', '2023-04-04', 'Endwalker', 'Gods Revel, Lands Tremble', 0),
    ('6.4', '2023-05-23', 'Endwalker', 'The Dark Throne', 0),
    ('6.41', '2023-06-20', 'Endwalker', 'The Dark Throne', 0),
    ('6.45', '2023-07-18', 'Endwalker', 'The Dark Throne', 0),
    ('6.48', '2023-08-08', 'Endwalker', 'The Dark Throne', 0),
    ('6.5', '2023-10-03', 'Endwalker', 'Growing Light', 0),
    ('6.51', '2023-10-31', 'Endwalker', 'Growing Light', 0),
    ('6.55', '2024-01-16', 'Endwalker', 'Growing Light', 0),
    ('6.57', '2024-02-13', 'Endwalker', 'Growing Light', 0),
    ('6.58', '2024-03-19', 'Endwalker', 'Growing Light', 0),
    ('7.0', '2024-06-28', 'Dawntrail', 'Dawntrail', 1),
    ('7.01', '2024-07-16', 'Dawntrail', 'Dawntrail', 0),
    ('7.05', '2024-07-30', 'Dawntrail', 'Dawntrail', 0),
    ('7.1', '2024-11-12', 'Dawntrail', 'Crossroads', 0),
    ('7.11', '2024-11-26', 'Dawntrail', 'Crossroads', 0),
    ('7.15', '2024-12-17', 'Dawntrail', 'Crossroads', 0),
    ('7.16', '2025-01-21', 'Dawntrail', 'Crossroads', 0),
    ('7.18', '2025-02-25', 'Dawntrail', 'Crossroads', 0),
    ('7.2', '2025-03-25', 'Dawntrail', 'Seekers of Eternity', 0),
    ('7.21', '2025-04-22', 'Dawntrail', 'Seekers of Eternity', 0),
    ('7.25', '2025-05-27', 'Dawntrail', 'Seekers of Eternity', 0),
    ('7.3', '2025-08-05', 'Dawntrail', 'The Promise of Tomorrow', 0),
    ('7.31', '2025-09-02', 'Dawntrail', 'The Promise of Tomorrow', 0),
    ('7.35', '2025-10-07', 'Dawntrail', 'The Promise of Tomorrow', 0),
    ('7.38', '2025-11-11', 'Dawntrail', 'The Promise of Tomorrow', 0),
    ('7.4', '2025-12-16', 'Dawntrail', 'Into the Mist', 0),
    ('7.41', '2026-01-27', 'Dawntrail', 'Into the Mist', 0),
    ('7.45', '2026-03-03', 'Dawntrail', 'Into the Mist', 0),
    ('7.5', '2026-04-28', 'Dawntrail', 'Trail to the Heavens', 0),
    ('7.51', '2026-06-02', 'Dawntrail', 'Trail to the Heavens', 0),
    ('7.55', '2026-07-28', 'Dawntrail', 'Trail to the Heavens', 0),
    ('7.56', '2026-09-08', 'Dawntrail', 'Trail to the Heavens', 0),
    ('7.57', '2026-10-13', 'Dawntrail', 'Trail to the Heavens', 0),
    ('7.58', '2026-11-10', 'Dawntrail', 'Trail to the Heavens', 0),
    ('8.0', '2027-02-19', 'Evercold', 'Evercold', 1),
)


_LOGOS_B64 = {
    'A Realm Reborn': (
        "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"
    ),
    'Heavensward': (
        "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"
    ),
    'Stormblood': (
        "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"
    ),
    'Shadowbringers': (
        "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"
    ),
    'Endwalker': (
        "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"
        "9ad7Wba784NzP8Z98Omz5lfonpiWqSesPoczJ6uTZZONJ4vOBtS7Rq+yOv/Y+f1y6dXf0rN//saleOnJD/WKZ+8iny7rwuEFH398"
        "D+vudFR2Xz1ezGY53Gsq6+KFDIEEktejqrj06niixv037L6EyxeGT//+12xf2X56SPq0WBdeNz+nv1BuvXinW4w+ig9gtFoMWbwB"
        "N1PkfJU2Ntiir3vq8vH/u3N2nqPtC88cLCbj4ZM/2/7i8OTk8O4LnFZr/r29sHN3NXvUj1/TvekfrZ6ceGf3NbcVTRR5c59iW2CJ"
        "vgYo9cx0ezjcPmTHq2k72n9hWByQ3Vj12q58yijnb35ZL/ui9o9+lk/osU/n73x9n9lj38OfevToj73oiZf/61ZqnvTDZz6OzlKl"
        "gtch4up0/+7e3t79yQP9Fnpt3VutSjGWqrqOozM6ZXG3LF/3F/7/o4eriD/25firefLHedXD//DJ/a1XPfiMKm4et+e751ZVSQrR"
        "3yKy7t29vzdZumV29vrdyysvS6E3U7Xu1KvP4FOTbSFTkMuIcvT5fBave+r5z+MvfzMfwd7OR/PSW13z8M7Tdq+TqErcTza7B9sn"
        "sufTh3G42Lt/OCmlhHGIzKzZjafTfdKnoHaVFAkqgYN/9SV8PNeOPrPtf/WGC5ff8RA1jLi0W8dSVa+1Rhw8iCEZk3ox92dduxwu"
        "o7jYBiFSamt7cOFs4ZFnRYAAwjZwPHztn/u3N1/+bfyBd3rHP/Jyq1nYuZjjtoOsSPS3dqd7I8IcHzx/5eKDdjghIsAgC4TUZW1n"
        "J09tPzKhfgbbQGr5/Ll8/b/9v3/wo3sYr/gJ5lZzyMcP3HWpJLMKud+DJ4aIUo8X+6iL4VIApq8skVmzdovF4uxlZK1D2FIiiR56"
        "U4r9/3pucuYPfWl/71/8mw+ppUF1lFm7JGuKTNH3t7hShJGvjHZjtFpA2AZsG5CVyqx1PpnNTi4XLNxjdwCZICEF/TNrzcXzT34V"
        "f/k7eXR//3k1RnCkzOxqZiJJ7mfTW4M7yzh+AkyvTV8JCVKZbdtNu917N+zs88qn6oXZwZCDroj1iqC21Vd+oX/y/bzyle90F9wI"
        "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"
    ),
    'Dawntrail': (
        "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"
    ),
    'Evercold': (
        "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"
        "NVEffgAMD7CgAAAAAA=="
    ),
}


CSS_BASE = r"""
:root{
  --ease:cubic-bezier(.22,.8,.2,1);
  --gem-pos:5px 16px;--gem-size:18px 18px;
  --font-display:'Cinzel','Trajan Pro 3','Trajan Pro',Georgia,'Times New Roman',serif;
  --font-ui:'Helvetica Neue',Helvetica,Arial,'Segoe UI',sans-serif;
  --heart-o:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linejoin='round'%3E%3Cpath d='M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z'/%3E%3C/svg%3E");
  --heart-f:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='black'%3E%3Cpath d='M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z'/%3E%3C/svg%3E");
  --noise-d:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='140' height='140'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 .2 0 0 0 -.05'/%3E%3C/filter%3E%3Crect width='140' height='140' filter='url(%23n)'/%3E%3C/svg%3E");
  --noise-l:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='140' height='140'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 .36 0 0 0 0 .22 0 0 0 0 .1 .22 0 0 0 -.05'/%3E%3C/filter%3E%3Crect width='140' height='140' filter='url(%23n)'/%3E%3C/svg%3E");
}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scrollbar-width:none}
html.dragging{scroll-behavior:auto}
html::-webkit-scrollbar,body::-webkit-scrollbar{display:none}
::selection{background:var(--sel-bg,rgba(var(--ac),.34));color:var(--sel-txt)}   /* the light themes use a deeper fill so the light text stays readable */
button,input,select{font-family:inherit}
button{-webkit-tap-highlight-color:transparent}
:focus-visible{outline:2px solid var(--gold);outline-offset:2px;border-radius:4px}
.hid{display:none!important}

body{
  margin:0;padding:0 20px 40px;min-height:100vh;
  font-family:var(--font-ui);color:var(--page-txt);-webkit-font-smoothing:antialiased;
  background:var(--page-bg);background-attachment:fixed;
}
body.lock{overflow:hidden}
body::before{ /* faint starfield (Dawn only) */
  content:"";position:fixed;inset:0;pointer-events:none;z-index:-1;display:var(--fx);
  background-image:
    radial-gradient(1.2px 1.2px at 8% 14%, rgba(255,255,255,.65), transparent),
    radial-gradient(1px 1px at 19% 62%, rgba(190,220,240,.55), transparent),
    radial-gradient(1.4px 1.4px at 31% 28%, rgba(255,240,205,.6), transparent),
    radial-gradient(1px 1px at 44% 81%, rgba(255,255,255,.45), transparent),
    radial-gradient(1.2px 1.2px at 57% 12%, rgba(190,220,240,.55), transparent),
    radial-gradient(1px 1px at 68% 47%, rgba(255,255,255,.5), transparent),
    radial-gradient(1.4px 1.4px at 79% 73%, rgba(255,240,205,.55), transparent),
    radial-gradient(1px 1px at 91% 33%, rgba(255,255,255,.55), transparent),
    radial-gradient(1px 1px at 95% 90%, rgba(190,220,240,.45), transparent),
    radial-gradient(1px 1px at 3% 88%, rgba(255,255,255,.45), transparent);
  animation:twinkle 7s ease-in-out infinite alternate;
}

@keyframes twinkle{from{opacity:.35}to{opacity:.8}}
@keyframes crystal{0%,100%{transform:translateY(0)}50%{transform:translateY(-2px)}}
@keyframes glow{0%,100%{opacity:.5}50%{opacity:1}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes headIn{from{opacity:0;transform:translateY(-12px)}to{opacity:1;transform:none}}
@keyframes riseIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@keyframes sepIn{from{opacity:0;transform:translateX(-10px)}to{opacity:1;transform:none}}
@keyframes dpIn{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
@keyframes heartOff{0%{-webkit-mask-image:var(--heart-f);mask-image:var(--heart-f);color:var(--fav);transform:scale(1);opacity:1}45%{-webkit-mask-image:var(--heart-f);mask-image:var(--heart-f);color:var(--fav);transform:scale(.4);opacity:.2}46%{-webkit-mask-image:var(--heart-o);mask-image:var(--heart-o);color:var(--mut);transform:scale(.7);opacity:.4}100%{-webkit-mask-image:var(--heart-o);mask-image:var(--heart-o);color:var(--mut);transform:scale(1);opacity:1}}
@keyframes markPop{0%{transform:scale(0)}60%{transform:scale(1.8)}100%{transform:scale(1)}}
@keyframes statusIn{from{opacity:0}to{opacity:1}}
@keyframes heart{0%{transform:scale(1)}35%{transform:scale(1.55)}100%{transform:scale(1)}}
@keyframes ping{0%{transform:scale(.4);opacity:.9}100%{transform:scale(2.4);opacity:0}}
@keyframes sheen{0%{transform:translateX(-130%) skewX(-18deg);opacity:0}15%{opacity:1}85%{opacity:1}100%{transform:translateX(330%) skewX(-18deg);opacity:0}}
@keyframes sweep{0%,55%{transform:translateX(-120%)}100%{transform:translateX(420%)}}
@keyframes rise{0%{transform:translate3d(0,0,0);opacity:0}12%{opacity:.85}88%{opacity:.5}100%{transform:translate3d(var(--dx,24px),-112vh,0);opacity:0}}
@keyframes load{to{opacity:1}}
@keyframes prog{from{transform:scaleX(0)}to{transform:scaleX(1)}}

/* ---------- drifting aether motes (Dawn only; transform/opacity only) ---------- */
#aether{position:fixed;inset:0;pointer-events:none;z-index:0;overflow:hidden;display:var(--fx)}
#aether i{
  position:absolute;bottom:-12px;left:var(--x);width:var(--s);height:var(--s);border-radius:50%;
  background:#e6f4fb;box-shadow:0 0 9px 2px rgba(134,189,219,.5);opacity:0;
  animation:rise var(--d) linear var(--dl) infinite;
}
#aether i.g{background:#fff4d9;box-shadow:0 0 9px 2px rgba(220,188,108,.5)}
body.lock #aether{display:none}

/* ---------- privacy shield ---------- */
#shield{
  position:fixed;inset:0;z-index:500;display:flex;align-items:center;justify-content:center;cursor:pointer;
  background:rgba(5,7,12,.55);-webkit-backdrop-filter:blur(26px) saturate(.75);backdrop-filter:blur(26px) saturate(.75);
}
#shield-pill{padding:11px 18px;font-size:13px;font-weight:700;display:flex;align-items:center;gap:8px}
#shield-pill b{color:var(--gold)}
body.blurred #shell{pointer-events:none;user-select:none}
body.blurred #cscroll,body.blurred #btt{opacity:0;pointer-events:none}

/* ---------- scrollbar ---------- */
#cscroll{
  position:fixed;top:12px;right:6px;bottom:12px;width:11px;z-index:180;cursor:pointer;
  background:rgba(0,0,0,.35);border:1px solid var(--page-line);border-radius:3px;
  opacity:0;visibility:hidden;pointer-events:none;transition:opacity .25s var(--ease),visibility .25s;
}
#cscroll.visible{opacity:1;visibility:visible;pointer-events:auto}
#cthumb{
  position:absolute;left:1px;right:1px;top:0;min-height:44px;border-radius:2px;cursor:grab;
  background:var(--scr-thumb);box-shadow:inset 0 0 0 1px rgba(255,255,255,.18);will-change:transform;touch-action:none;
}
#cthumb.drag{cursor:grabbing;filter:brightness(1.15)}

.shell{position:relative;z-index:1;max-width:1280px;margin:0 auto}

/* ---------- shared window frame (every theme paints its windows through these variables) ---------- */
.atlas-head,.cmd-bar,.min,.fpop,.dp-pop,#im-menu,#toast,#shield-pill{
  background:var(--win);border:var(--win-border);border-radius:var(--r-win);color:var(--txt);
  box-shadow:var(--win-edge),var(--win-shadow);
}
.fpop,.dp-pop,#im-menu,#toast,#shield-pill{background:var(--win-solid)}  /* floating windows are fully opaque: nothing ghosts through */

/* ================= HEADER ================= */
.atlas-head{
  position:relative;overflow:hidden;margin-top:18px;padding:20px 24px 16px;
  animation:headIn .8s var(--ease) backwards;
}
.atlas-head::before{ /* slow light sweep */
  content:"";position:absolute;top:0;bottom:0;left:0;width:24%;pointer-events:none;
  background:linear-gradient(100deg,transparent,rgba(var(--ac),.07),transparent);
  animation:sweep 12s ease-in-out 1.2s infinite;
}
.atlas-top{position:relative;z-index:1;display:flex;justify-content:space-between;align-items:center;gap:18px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:16px;min-width:0}
.crystal-mark{
  position:relative;width:56px;height:56px;flex:0 0 auto;display:flex;align-items:center;justify-content:center;
  border-radius:50%;background:radial-gradient(circle at 50% 40%,rgba(134,189,219,.2),rgba(8,10,16,.2) 70%);
  border:1px solid rgba(var(--ac),.5);box-shadow:0 0 22px rgba(134,189,219,.18);
  animation:crystal 5.5s ease-in-out infinite;
}
.crystal-mark::before{content:"";position:absolute;inset:-5px;border-radius:50%;pointer-events:none;border:1px dashed rgba(var(--ac),.4);animation:spin 28s linear infinite}
.crystal-mark::after{content:"";position:absolute;inset:-14px;border-radius:50%;pointer-events:none;background:radial-gradient(circle,rgba(134,189,219,.22),transparent 68%);animation:glow 4.5s ease-in-out infinite}
.crystal-mark svg{position:relative;z-index:1;filter:drop-shadow(0 0 6px rgba(134,189,219,.5))}
.brand-text{min-width:0}
.brand-eyebrow{
  display:flex;align-items:center;gap:9px;margin-bottom:3px;font-family:var(--font-display);
  font-size:11px;font-weight:600;letter-spacing:.34em;text-transform:uppercase;color:var(--gold);
}
.brand-eyebrow::before,.brand-eyebrow::after{content:"";width:5px;height:5px;transform:rotate(45deg);background:var(--gold);box-shadow:0 0 8px rgba(var(--ac),.8);flex:0 0 auto}
.brand-title{
  margin:0;font-family:var(--font-display);font-weight:600;font-size:27px;line-height:1.12;letter-spacing:.12em;text-transform:uppercase;
  color:var(--gold-2);background:var(--brand-grad);
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;
}
.brand-sub{margin-top:5px;font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--mut)}

.hud-pills{display:flex;gap:6px;flex-wrap:wrap;align-items:center;justify-content:flex-end}
.hud-pill{
  display:inline-flex;align-items:center;gap:7px;height:36px;padding:0 14px;border-radius:var(--r-btn);cursor:pointer;
  background:var(--btn);border:var(--btn-bw) solid var(--btn-bdr);color:var(--btn-txt2);font-size:12px;line-height:1;
  box-shadow:var(--btn-sh);transition:border-color .25s var(--ease),color .25s var(--ease),box-shadow .25s var(--ease);
}
.hud-pill:hover{border-color:var(--btn-hover-bdr);color:var(--btn-hover-txt)}
.hud-pill.act{border-color:var(--btn-hover-bdr);color:var(--btn-hover-txt);box-shadow:inset 0 -2px 0 var(--btn-hover-bdr)}
.hud-pill b{color:var(--btn-ac);font-variant-numeric:tabular-nums}
.hud-pill.static{cursor:default}
.hud-pill.static:hover{border-color:var(--btn-bdr);color:var(--btn-txt2)}
.et-pill{gap:8px;color:var(--btn-txt)}
.et-pill .lbl{font-size:10px;font-weight:700;letter-spacing:.16em;color:var(--btn-txt2)}
.et-pill b{color:var(--btn-ac)}
.et-time{display:inline-flex;align-items:center;font-family:var(--font-display);font-size:13px;line-height:1;letter-spacing:0;color:var(--btn-ac)}
.et-time i{display:inline-block;width:.78em;text-align:center;font-style:normal} /* fixed-width digit cells: the box can never resize */
.et-time i.c{width:.4em}
.et-ico{position:relative;width:14px;height:14px;flex:0 0 auto}
.et-ico::before{content:"";position:absolute;inset:2px;border-radius:50%;background:#e8c46a;box-shadow:0 0 0 2px rgba(232,196,106,.25),0 0 10px rgba(232,196,106,.9);transition:all .6s var(--ease)}
.et-pill.night .et-ico::before{background:transparent;box-shadow:inset -3.5px -1px 0 0 #c4d8f2,0 0 9px rgba(150,190,255,.55);transform:rotate(-20deg)}

.orn{position:relative;z-index:1;display:flex;align-items:center;gap:10px;margin:15px 0 13px}
.orn span{flex:1;height:1px;background:linear-gradient(90deg,transparent,rgba(var(--ac),.55))}
.orn span+i+span{background:linear-gradient(270deg,transparent,rgba(var(--ac),.55))}
.orn i{width:7px;height:7px;transform:rotate(45deg);background:var(--gold);box-shadow:0 0 10px rgba(var(--ac),.8)}

.source-banner{
  position:relative;z-index:1;padding:9px 12px;border-radius:4px;
  background:var(--panel);border:1px solid var(--panel-bdr);
  display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;
}
.source-banner-left{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.source-lbl{font-family:var(--font-display);font-size:11px;font-weight:600;letter-spacing:.16em;text-transform:uppercase;color:var(--gold)}

/* tab bars: ONE geometry for every theme (same size, same position, same overlap).
   Only colours and the edge shape come from the theme variables, so switching themes never moves anything. */
.seg{position:relative;display:inline-flex;align-items:center;gap:0;padding:0;border:none;border-radius:0;background:none;isolation:isolate}
.seg .ind{position:absolute;left:0;top:0;width:0;height:0;pointer-events:none;opacity:0;z-index:1}
.seg .ind.ready{opacity:1;transition:transform .5s var(--ease),width .5s var(--ease),height .5s var(--ease)}
.seg>button{
  position:relative;display:inline-flex;align-items:center;justify-content:center;gap:7px;height:36px;padding:0 24px 0 32px;
  border:none;border-radius:0;background:transparent;color:var(--tab-txt);cursor:pointer;white-space:nowrap;
  font-family:var(--font-ui);font-size:12.5px;font-weight:500;letter-spacing:.06em;
  text-shadow:0 1px 2px rgba(0,0,0,.7),0 0 1px rgba(0,0,0,.5);transition:color .3s var(--ease);
}
.seg>button+button{margin-left:-7px}   /* the game's tabs interlock: each point nearly touches its neighbour */
.seg>button>*{position:relative;z-index:3}
.seg>button::before,.seg>button::after,.seg .ind::before,.seg .ind::after{content:"";position:absolute;inset:0;z-index:0}
.seg>button::before,.seg .ind::before{clip-path:var(--tab-clip)}
.seg>button::after,.seg .ind::after{clip-path:var(--tab-clip-in)}
.seg>button::before{background:var(--tab-off-edge)}
.seg>button::after{background:var(--gem-off) no-repeat var(--gem-pos)/var(--gem-size),var(--tab-off-fill)}
.seg>button:hover::after{filter:brightness(1.14)}
.seg .ind::before{background:var(--tab-on-edge)}
.seg .ind::after{background:var(--gem-on) no-repeat var(--gem-pos)/var(--gem-size),var(--tab-on-fill)}
/* Dawn keeps its own colours (gold / aether / rose) inside the same boxes */
html:not(.ff) .seg>button{text-shadow:none;color:var(--mut)}
html:not(.ff) .seg>button:hover,html:not(.ff) .seg>button.act{color:var(--txt)}
html:not(.ff) .seg[data-mode='backup']{--tab-on-fill:linear-gradient(180deg,#26384a,#18222d calc(100% - 3px),#86bddb calc(100% - 3px));--tab-on-edge:#4f7488}
html:not(.ff) .seg[data-mode='fav']{--tab-on-fill:linear-gradient(180deg,#43262e,#271b1f calc(100% - 3px),#e4697b calc(100% - 3px));--tab-on-edge:#8a4a56}
html:not(.ff) .seg[data-mode='backup']>button.act{color:var(--aether)}
html:not(.ff) .seg[data-mode='fav']>button.act{color:var(--fav)}
.src-cnt,.tcnt{
  background:rgba(var(--ac),.12);color:var(--mut);font-size:10.5px;font-weight:700;padding:1px 6px;border-radius:3px;
  font-variant-numeric:tabular-nums;transition:all .3s var(--ease);
}
.seg>button .src-cnt,.seg>button.act .src-cnt{background:rgba(255,255,255,.16);color:#fff;text-shadow:none}
html:not(.ff) .seg>button .src-cnt{background:rgba(var(--ac),.12);color:var(--mut)}
html:not(.ff) .seg>button.act .src-cnt{background:rgba(var(--ac),.2);color:var(--gold)}
html:not(.ff) .seg[data-mode='backup']>button.act .src-cnt{background:rgba(var(--ae),.2);color:var(--aether)}

.source-path{display:flex;align-items:center;gap:8px;min-width:0;max-width:100%;font-size:11.5px;color:var(--mut)}
.source-path code{
  display:block;min-width:0;max-width:440px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
  padding:4px 9px;border-radius:3px;background:var(--code-bg);border:1px solid var(--panel-bdr);color:var(--code-txt);font-size:11px;
}
.source-path code.dim{color:var(--mut);font-style:italic}

/* ================= COMMAND BAR ================= */
.cmd-bar{
  position:sticky;top:10px;z-index:110;margin-top:12px;padding:6px 10px;
  display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;
  animation:headIn .8s .1s var(--ease) backwards;
}

.cmd-actions{display:flex;gap:6px;align-items:center;position:relative}
.cbtn,.sbtn,.mbtn{
  background:var(--btn);border:var(--btn-bw) solid var(--btn-bdr);border-radius:var(--r-btn);color:var(--btn-txt);
  box-shadow:var(--btn-sh);cursor:pointer;
  transition:border-color .25s var(--ease),color .25s var(--ease),box-shadow .25s var(--ease),transform .25s var(--ease),filter .25s;
}
.cbtn:hover,.sbtn:hover,.mbtn:hover{border-color:var(--btn-hover-bdr);color:var(--btn-hover-txt);box-shadow:var(--btn-sh-hover)}
.cbtn:active,.sbtn:active,.mbtn:active{transform:translateY(1px)}
.cbtn{position:relative;height:36px;padding:0 12px;display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:700}
.cbtn.icon-only{width:36px;padding:0;justify-content:center}
.cbtn.act{color:var(--btn-ac);border-color:var(--btn-hover-bdr);box-shadow:inset 0 -2px 0 var(--btn-hover-bdr)}
.fbadge{position:absolute;top:5px;right:5px;width:7px;height:7px;border-radius:50%;pointer-events:none;background:var(--btn-ac);box-shadow:0 0 8px var(--btn-ac);transition:opacity .3s var(--ease),transform .3s var(--ease)}
.fbadge.hid{display:block!important;opacity:0;transform:scale(0)}

/* ---------- filter + theme popovers ---------- */
.fpop{position:absolute;right:0;top:calc(100% + 8px);z-index:140;width:min(540px,calc(100vw - 40px));padding:14px;transform-origin:top right}
.fgrid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.fgrid .full{grid-column:1/-1}
.fpop label{display:flex;flex-direction:column;gap:5px;font-size:11px;color:var(--mut);font-weight:700;letter-spacing:.04em}
.fpop input[type='search'],.fpop select{
  min-width:0;padding:8px 10px;border-radius:3px;font-size:12.5px;
  background:var(--inset);color:var(--txt);border:1px solid var(--inset-bdr);box-shadow:var(--inset-sh);
  transition:border-color .25s var(--ease),box-shadow .25s var(--ease);
}
.drop{position:relative}
.drop-btn{position:relative;width:100%;padding:8px 26px 8px 10px;border-radius:3px;font-size:12.5px;text-align:left;cursor:pointer;background:var(--inset);color:var(--txt);border:1px solid var(--inset-bdr);box-shadow:var(--inset-sh);transition:border-color .25s var(--ease),box-shadow .25s var(--ease)}
.drop-btn::after{content:"";position:absolute;right:11px;top:50%;width:5px;height:5px;margin-top:-4px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:rotate(45deg);transition:transform .25s var(--ease)}
.drop.open .drop-btn::after{transform:translateY(3px) rotate(-135deg)}
.drop-btn:focus-visible,.drop.open .drop-btn{outline:none;border-color:var(--gold);box-shadow:var(--inset-sh),0 0 0 2px rgba(var(--ac),.16)}
.drop-list{position:absolute;left:0;right:0;top:calc(100% + 4px);z-index:6;margin:0;padding:4px;list-style:none;border-radius:3px;background:var(--win-solid);border:1px solid var(--inset-bdr);box-shadow:0 10px 24px rgba(0,0,0,.4);transform-origin:top;transition:opacity .22s var(--ease),transform .22s var(--ease),visibility 0s}
.drop-list.hid{display:block!important;opacity:0;visibility:hidden;pointer-events:none;transform:translateY(-8px);transition:opacity .22s var(--ease),transform .22s var(--ease),visibility 0s .22s}
.drop-list li{padding:7px 10px;border-radius:2px;font-size:12.5px;color:var(--txt);cursor:pointer;transition:background .15s var(--ease)}
.drop-list li:hover{background:rgba(var(--ac),.16)}
.drop-list li.sel{color:var(--gold);font-weight:700}
.fpop input:focus,.fpop select:focus{outline:none;border-color:var(--gold);box-shadow:var(--inset-sh),0 0 0 2px rgba(var(--ac),.16)}
.slider-row{display:flex;align-items:center;gap:10px;padding:7px 10px;border-radius:3px;background:var(--inset);border:1px solid var(--inset-bdr)}
.slider-row input[type='range']{flex:1;padding:0;border:none;background:transparent;accent-color:var(--gold);cursor:pointer}
.slider-val{font-size:12px;font-weight:700;color:var(--gold);font-variant-numeric:tabular-nums;white-space:nowrap;min-width:48px;text-align:right}
.fpop-foot{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-top:12px;padding-top:10px;border-top:1px solid var(--line)}
.sub-pills{display:flex;gap:6px;flex-wrap:wrap}
.sbtn{padding:6px 13px;font-size:12px;font-weight:700;white-space:nowrap;color:var(--btn-txt2)}
.sbtn.act{
  color:var(--sact-txt);border-color:var(--sact-bdr);text-shadow:0 1px 0 rgba(255,255,255,.3);
  background:var(--sact);box-shadow:inset 0 1px 0 rgba(255,255,255,.55),0 3px 12px rgba(var(--ac),.2);
}
.sbtn.act:hover{color:var(--sact-txt);filter:brightness(1.07)}
.sbtn:disabled{opacity:.55;cursor:wait;transform:none}
.fpop label.tgl-row{
  flex-direction:row;align-items:center;justify-content:space-between;gap:12px;padding:9px 12px;border-radius:3px;cursor:pointer;
  background:var(--inset);border:1px solid var(--inset-bdr);color:var(--txt);font-size:12.5px;letter-spacing:0;transition:border-color .25s var(--ease);
}
.fpop label.tgl-row:hover{border-color:var(--bdr-hi)}
.fpop .fsec{display:block}
.fsec-t{margin-bottom:6px;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--mut)}
.fsec-t small{display:block;margin-top:2px;font-size:11px;font-weight:400;letter-spacing:0;text-transform:none}
.fsec-row{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.tgl-row small{display:block;margin-top:2px;font-size:11px;font-weight:400;color:var(--mut)}
.switch{position:relative;width:40px;height:20px;flex:0 0 auto}
.fpop .switch input{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;border:none;background:transparent;opacity:0;cursor:pointer;z-index:2}
.switch i{position:absolute;inset:0;border-radius:3px;background:var(--inset);border:1px solid var(--sw-bdr,var(--frame));transition:all .3s var(--ease)}
.switch i::after{content:"";position:absolute;top:2px;left:2px;width:14px;height:14px;border-radius:2px;background:var(--mut);transition:transform .3s var(--ease),background .3s var(--ease),box-shadow .3s var(--ease)}
.switch input:checked+i{background:rgba(var(--ac),.14);border-color:var(--gold)}
.switch input:checked+i::after{transform:translateX(20px);background:var(--gold);box-shadow:0 0 8px rgba(var(--ac),.7)}
.switch input:focus-visible+i{outline:2px solid var(--gold);outline-offset:2px}

/* ---------- theme picker ---------- */
.tpop{width:min(560px,calc(100vw - 40px))}
.tgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.tchip{
  display:flex;flex-direction:column;gap:7px;padding:7px;border-radius:5px;cursor:pointer;text-align:center;
  background:var(--inset);border:1px solid var(--inset-bdr);color:var(--txt);
  transition:border-color .25s var(--ease),transform .25s var(--ease);
}
.tchip:hover{border-color:var(--gold);transform:translateY(-2px)}
.tchip.act{border-color:var(--gold);box-shadow:inset 0 -2px 0 var(--gold)}
.tc-win{ /* mini window: carries its own data-theme, so it paints with THAT theme's variables */
  position:relative;display:block;height:58px;overflow:hidden;border-radius:var(--r-win);
  background:var(--win);border:1px solid var(--frame);box-shadow:inset 0 0 0 1px rgba(0,0,0,.35);
}
.tc-win i{position:absolute;display:block}
.tc-t1,.tc-t2{top:6px;height:13px;clip-path:polygon(6px 0,calc(100% - 6px) 0,100% 50%,calc(100% - 6px) 100%,6px 100%,0 50%)}
.tc-t1{left:6px;width:42%;background:var(--tab-on-fill)}
.tc-t2{left:calc(6px + 42% - 4px);width:42%;background:var(--tab-off-fill)}
.tc-l1,.tc-l2{left:9px;height:3px;border-radius:2px;background:var(--txt);opacity:.6}
.tc-l1{top:27px;width:58%}
.tc-l2{top:34px;width:36%}
.tc-b{left:16%;right:16%;bottom:6px;height:11px;border-radius:5px;background:var(--btn);border:1px solid var(--btn-bdr)}
.tc-name{display:block;font-size:12px;font-weight:700;letter-spacing:.04em;padding:3px 0;border-radius:3px}
.tchip.act .tc-name{background:linear-gradient(90deg,transparent,rgba(var(--hl),.55) 22%,rgba(var(--hl),.55) 78%,transparent)}

/* ---------- custom date picker ---------- */
.dp{position:relative;display:flex;flex-direction:column;gap:5px;font-size:11px;color:var(--mut);font-weight:700;letter-spacing:.04em}
.dp-btn{
  display:flex;align-items:center;gap:9px;width:100%;padding:8px 10px;border-radius:3px;cursor:pointer;text-align:left;
  background:var(--inset);border:1px solid var(--inset-bdr);color:var(--txt);font-size:12.5px;font-weight:400;letter-spacing:0;
  box-shadow:var(--inset-sh);transition:border-color .25s var(--ease);
}
.dp-btn svg{color:var(--gold);flex:0 0 auto}
.dp-btn:hover,.dp-btn.open{border-color:var(--gold)}
.dp-btn:not(.set) .dp-txt{color:var(--mut)}
.dp-pop{position:absolute;top:calc(100% + 6px);left:0;width:272px;z-index:30;padding:12px;font-weight:400;letter-spacing:0}
.dp.right .dp-pop{left:auto;right:0}
.dp-body{animation:dpIn .24s var(--ease)}
.dp-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}
.dp-nav{
  width:28px;height:28px;padding:0;border-radius:3px;border:1px solid var(--btn-bdr);background:var(--btn);color:var(--btn-ac);
  cursor:pointer;font-size:17px;line-height:1;display:flex;align-items:center;justify-content:center;transition:all .22s var(--ease);
}
.dp-nav:hover{background:var(--gold);color:var(--on-ac);border-color:var(--gold)}
.dp-title{
  padding:5px 10px;border-radius:3px;cursor:pointer;background:none;border:1px solid transparent;color:var(--gold-2);
  font-family:var(--font-display);font-weight:600;letter-spacing:.14em;font-size:13px;text-transform:uppercase;transition:all .22s var(--ease);
}
.dp-title:hover{background:rgba(var(--ac),.13);border-color:rgba(var(--ac),.3)}
.dp-wd{display:grid;grid-template-columns:repeat(7,1fr);text-align:center;font-size:10px;letter-spacing:.1em;color:var(--mut);margin-bottom:4px;text-transform:uppercase}
.dp-days{display:grid;grid-template-columns:repeat(7,1fr);gap:2px}
.dp-d{
  position:relative;aspect-ratio:1;padding:0;border-radius:3px;cursor:pointer;background:transparent;border:1px solid transparent;color:var(--txt);font-size:12px;
  transition:background .2s var(--ease),color .2s var(--ease),border-color .2s var(--ease);
}
.dp-d:hover{background:rgba(var(--ac),.13);color:var(--txt-hi);border-color:rgba(var(--ac),.4)}
.dp-d.has::after,.dp-mo.has::after{content:"";position:absolute;bottom:4px;left:50%;width:4px;height:4px;margin-left:-2px;border-radius:50%;background:var(--aether);box-shadow:0 0 6px rgba(var(--ae),.8)}
.dp-d.today{border-color:rgba(var(--ae),.6)}
.dp-d.in{background:rgba(var(--ac),.13);color:var(--gold-2)}
.dp-d.edge{background:var(--gold);color:var(--on-ac);font-weight:700;box-shadow:0 0 12px rgba(var(--ac),.4)}
.dp-d.edge.has::after{background:var(--on-ac);box-shadow:none}
.dp-months{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
.dp-mo{position:relative;padding:13px 0;border-radius:3px;cursor:pointer;background:var(--btn);border:1px solid var(--btn-bdr);color:var(--btn-txt);font-size:12.5px;transition:all .22s var(--ease)}
.dp-mo:hover{border-color:var(--btn-hover-bdr);color:var(--btn-hover-txt)}
.dp-mo.cur{border-color:var(--btn-hover-bdr);color:var(--btn-ac);box-shadow:inset 0 -2px 0 var(--btn-hover-bdr)}
.dp-mo.has::after{bottom:5px}
.dp-foot{display:flex;justify-content:space-between;margin-top:10px;padding-top:9px;border-top:1px solid var(--line)}
.dp-link{padding:3px 6px;border-radius:3px;background:none;border:none;color:var(--aether);font-size:12px;font-weight:700;cursor:pointer;transition:color .2s,background .2s}
.dp-link:hover{color:var(--txt-hi);background:rgba(var(--ae),.14)}

/* ================= STATUS + GRID ================= */
.status-strip{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin:14px 2px 12px;min-height:29px;font-size:12.5px;color:var(--page-mut);letter-spacing:.02em}   /* as tall as the favourites buttons, so the page doesn't jump between tabs */
.status-strip strong{color:var(--page-ac2);font-variant-numeric:tabular-nums}
.status-right{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.fav-tools{display:flex;align-items:center;gap:8px;white-space:nowrap}
.tab-fade{transition:opacity .45s var(--ease)}
.tab-fade.fade{opacity:0;pointer-events:none}
.tab-fade.off{display:none}
#sort-fav{display:inline-block;vertical-align:bottom;overflow:hidden;white-space:pre;max-width:140px;transition:opacity .45s var(--ease),max-width .45s var(--ease)}   /* closes up as it fades, so the text beside it glides instead of jumping */
#sort-fav.fade{max-width:0}
#sort-fav.off{display:none}
.status-strip .bump{animation:statusIn .5s var(--ease)}
.fav-unsaved{font-size:12px;font-weight:700;color:var(--page-ac2)}
.vtab.unsaved>span::after{content:'';display:inline-block;width:6px;height:6px;margin-left:8px;border-radius:50%;background:var(--page-ac2);vertical-align:calc(.36em - 3px);animation:markPop .4s var(--ease)}

.ss-grid{display:grid;grid-template-columns:repeat(var(--cols,3),minmax(0,1fr));gap:14px}
.ss-card{
  position:relative;display:flex;flex-direction:column;overflow:hidden;border-radius:var(--rad);contain:layout style paint;color:var(--txt);
  content-visibility:auto;contain-intrinsic-size:auto 300px auto var(--ch,300px); /* off-screen cards cost ~nothing to lay out */
  background:var(--card-bg);border:1px solid var(--card-bdr);box-shadow:inset 0 0 0 1px rgba(0,0,0,.55),0 6px 18px rgba(0,0,0,.42);
  transition:border-color .3s var(--ease),transform .3s var(--ease),box-shadow .3s var(--ease);
}
.ss-card:empty{min-height:var(--ch,300px)}    /* a card not filled in yet takes the same room it will need */
.ss-card:hover{transform:translateY(-3px);border-color:var(--page-ac);box-shadow:inset 0 0 0 1px rgba(0,0,0,.55),0 14px 34px rgba(0,0,0,.55),0 0 18px rgba(var(--page-ac-rgb),.2)}
.ss-card::before,.ss-card::after{content:"";position:absolute;width:15px;height:15px;z-index:3;pointer-events:none;opacity:0;transition:opacity .3s var(--ease),transform .3s var(--ease)}
.ss-card::before{top:6px;left:6px;border-top:2px solid var(--page-ac2);border-left:2px solid var(--page-ac2);transform:translate(4px,4px)}
.ss-card::after{right:6px;bottom:var(--foot,42px);border-bottom:2px solid var(--page-ac2);border-right:2px solid var(--page-ac2);transform:translate(-4px,-4px)}
.ss-card:hover::before,.ss-card:hover::after{opacity:.95;transform:none}
.ss-med{position:relative;aspect-ratio:16/10;overflow:hidden;cursor:pointer;background:var(--media-bg)}
@supports not (aspect-ratio:1/1){.ss-med{height:0;padding-top:62.5%}.ss-med img{position:absolute;top:0;left:0}}
.ss-med::after{content:"";position:absolute;top:0;bottom:0;left:0;width:34%;pointer-events:none;z-index:2;opacity:0;background:linear-gradient(100deg,transparent,rgba(255,244,217,.15),transparent)}
.ss-card:hover .ss-med::after{animation:sheen .9s var(--ease)}   /* resting state is opacity:0, so nothing is left behind when it ends */
.ss-med img{display:block;width:100%;height:100%;object-fit:cover;opacity:0;transition:opacity .5s var(--ease),transform .6s var(--ease)}
.ss-med img.ld{opacity:1}
.ss-med img.bad{opacity:0}
.ss-card:hover .ss-med img{transform:scale(1.04)}
.ss-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 12px;background:var(--card-foot);border-top:1px solid var(--card-foot-bdr)}
.ss-patch{margin-left:auto;margin-right:2px;flex:0 0 auto;padding:1px 7px;border:1px solid var(--line);border-radius:999px;font-size:10.5px;letter-spacing:.04em;color:var(--gold);font-variant-numeric:tabular-nums;white-space:nowrap;cursor:default}
.m-patch{color:var(--gold-2);font-size:12px}
.m-id{display:flex;align-items:center;gap:12px;min-width:0}
.m-xlogo{flex:0 0 auto;display:block;width:96px;height:38px;object-fit:contain;filter:drop-shadow(0 0 3px rgba(255,255,255,.65))}   /* fixed box: the text beside it never shifts; soft halo keeps dark logos readable on dark themes */
.m-xlogo[hidden]{display:none}
.mfav-lbl{display:inline-grid;text-align:left}   /* both words share one cell, so the button never changes size */
.mfav-lbl>span{grid-area:1/1}
.mfav-lbl>.on,.mfav-lbl.is-on>.off{visibility:hidden}
.mfav-lbl.is-on>.on{visibility:visible}
html:not(.ff) .seg>button{padding:0 28px}   /* Dawn's tabs are plain rectangles: equal padding keeps the text centred (the slanted game-style tabs need the lopsided padding) */
.ss-subdate.fd{font-style:italic}
/* the ? inside the search box, and the list of everything you can type that it opens */
.qfield{position:relative}
.qwrap{position:relative;display:block}
.fpop .qwrap input[type='search']{width:100%;padding-right:42px}
.qhelp{position:absolute;right:9px;top:50%;width:24px;height:24px;margin-top:-12px;padding:0;border-radius:50%;font:700 13px/1 inherit;color:var(--mut);background:transparent;border:1px solid var(--inset-bdr);cursor:pointer;transition:color .25s var(--ease),border-color .25s var(--ease),background .25s var(--ease)}
.qhelp:hover,.qhelp[aria-expanded='true']{color:var(--gold);border-color:var(--gold);background:rgba(var(--ac),.14)}
.qhelp:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.qpanel{position:absolute;left:0;right:0;top:calc(100% + 2px);z-index:7;max-height:min(520px,70vh);overflow:auto;padding:12px 14px;border-radius:4px;background:var(--win-solid);border:1px solid var(--inset-bdr);box-shadow:0 12px 28px rgba(0,0,0,.45);font-size:12px;font-weight:400;letter-spacing:0;line-height:1.5;color:var(--txt);transition:opacity .22s var(--ease),transform .22s var(--ease),visibility 0s}
.qpanel.hid{display:block!important;opacity:0;visibility:hidden;pointer-events:none;transform:translateY(-8px);transition:opacity .22s var(--ease),transform .22s var(--ease),visibility 0s .22s}
.qpanel p{margin:0 0 8px;color:var(--mut)}
.qpanel h4{margin:14px 0 4px;font-size:12px;font-weight:700;letter-spacing:0;color:var(--txt-hi,var(--txt))}
.qrow{display:grid;grid-template-columns:200px 1fr;gap:3px 14px;padding:5px 0;border-top:1px solid var(--bdr)}
.qrow:first-of-type{border-top:none}
.qrow span{color:var(--mut)}
.qrow span code{color:var(--gold)}
.qpanel code{font-family:inherit;padding:0 4px;margin:0 3px 3px 0;border-radius:3px;background:var(--inset);border:1px solid var(--inset-bdr);color:var(--gold);white-space:nowrap}
@media(max-width:520px){.qrow{grid-template-columns:1fr}}
.qchips{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.qchips:empty{display:none}
.qstrip{margin:-4px 2px 12px}
.qlbl{font-size:11.5px;color:var(--page-mut);margin-right:2px}
.qchip{display:inline-flex;align-items:center;gap:6px;max-width:100%;padding:2px 3px 2px 9px;border:1px solid var(--line);border-radius:999px;font-size:11.5px;color:var(--txt);background:var(--inset)}
.qchip b{font-size:9px;letter-spacing:.09em;text-transform:uppercase;color:var(--gold);font-weight:700;white-space:nowrap}
.qchip .ql{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:240px}
.qchip i{font-style:normal;font-size:10.5px;color:var(--mut);font-variant-numeric:tabular-nums}
.qchip.neg{border-style:dashed;border-color:#c0615f}
.qchip.neg b{color:var(--neg,#e08a88)}
.qchip{flex-wrap:wrap;row-gap:2px}
.qseg{white-space:nowrap}
.qseg em{font-style:normal;font-size:9px;letter-spacing:.08em;text-transform:uppercase;color:var(--mut);margin-right:4px}
.qor{font-size:10.5px;color:var(--mut)}
.qwarn{display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;width:14px;height:14px;border-radius:50%;background:#c0615f;color:#fff;font:700 10px/1 sans-serif;text-decoration:none}
.qchip.clash{border-color:#e0a04a;box-shadow:0 0 0 1px rgba(224,160,74,.35)}
.qchip.clash .qwarn{background:#e0a04a;color:#1a1204}
.qnote{flex:1 1 100%;display:flex;align-items:flex-start;gap:7px;padding:6px 9px;border:1px solid var(--warn-bdr,rgba(224,160,74,.55));border-radius:6px;background:var(--warn-bg,rgba(224,160,74,.1));font-size:11.5px;line-height:1.45;color:var(--warn-txt,var(--txt))}   /* the light themes set their own warning colours, so the text stays readable */
.qnote .qwarn{margin-top:1px;background:#e0a04a;color:#1a1204}
.qfixes{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:5px}
.qfixes em{font-style:normal;font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--warn-mut,var(--mut))}
.qfix{padding:2px 9px;border:1px solid var(--warn-bdr,rgba(224,160,74,.7));border-radius:999px;background:var(--warn-fix,rgba(224,160,74,.14));color:var(--warn-txt,var(--txt));font-size:11px;cursor:pointer}
.qfix:hover{background:var(--warn-fix-h,rgba(224,160,74,.3))}
.qchip.zero{border-color:#c0615f}
.qchip.zero i{color:var(--neg,#e08a88);font-weight:700}
.qchip button{flex:0 0 auto;width:18px;height:18px;padding:0;border:0;border-radius:50%;background:none;color:var(--mut);font-size:14px;line-height:1;cursor:pointer}
.qchip button:hover{background:rgba(255,255,255,.12);color:var(--txt)}
.qstrip .qchip{background:var(--strip-bg,var(--inset));border-color:var(--strip-line,var(--line));color:var(--strip-txt,var(--txt))}   /* the strip sits on the page, so the light themes give it dark chips */
.qstrip .qchip b{color:var(--strip-gold,var(--gold))}
.qstrip .qchip i,.qstrip .qchip button{color:var(--strip-mut,var(--mut))}
.qstrip .qchip.neg{border-color:#c0615f}
.qstrip .qchip.neg b,.qstrip .qchip.zero i{color:var(--strip-neg,var(--neg,#e08a88))}
.qstrip .qchip.zero{border-color:#c0615f}
.qstrip .qchip.clash{border-color:#e0a04a}
.qstrip .qnote{border-color:rgba(224,160,74,.55);background:rgba(224,160,74,.1);color:#efe6d8}   /* on the page itself the note is the same quiet tint in every theme */
.qstrip .qfixes em{color:#b3a48e}
.qstrip .qfix{border-color:rgba(224,160,74,.7);background:rgba(224,160,74,.14);color:#efe6d8}
.qstrip .qfix:hover{background:rgba(224,160,74,.3)}
.qclear{margin-left:4px;padding:2px 6px;border:0;background:none;color:var(--page-mut);font-size:11.5px;text-decoration:underline;cursor:pointer}
.qclear:hover{color:var(--page-ac2)}
/* compact footers: the more columns, the smaller (and less wordy) the bar, so nothing is ever cut off */
.ss-grid[data-dens='2'] .ss-foot{padding:4px 8px;gap:5px}
.ss-grid[data-dens='2'] .tt{display:none}
.ss-grid[data-dens='2'] .ss-subdate{font-size:10.5px}
.ss-grid[data-dens='2'] .ss-patch{margin-right:0;padding:0 6px;font-size:9.5px}
.ss-grid[data-dens='2'] .fav-btn{width:22px;height:22px}
.ss-grid[data-dens='2'] .fav-btn::before{width:14px;height:14px}
.ss-grid[data-dens='3'] .ss-foot{padding:3px 6px;gap:4px}
.ss-grid[data-dens='3'] .ss-subdate{display:none}
.ss-grid[data-dens='3'] .ss-patch{margin:0 auto 0 0;padding:0 5px;font-size:9px;letter-spacing:.02em}
.ss-grid[data-dens='3'] .fav-btn{width:20px;height:20px;margin-left:auto}
.ss-grid[data-dens='3'] .fav-btn::before{width:12px;height:12px}
.ss-grid[data-dens='2'] .fav-btn::after,.ss-grid[data-dens='3'] .fav-btn::after{inset:3px}   /* date taken from the file, not from its name */
.ss-subdate{font-size:11.5px;color:var(--mut);font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}

/* heart = CSS mask, so thousands of cards need no icon markup */
.fav-btn,.heart{color:var(--mut)}
.mbtn .heart{color:var(--btn-txt2)}   /* the lightbox button is dark in the light themes: the heart must stay visible */
.fav-btn{position:relative;flex:0 0 auto;width:28px;height:28px;padding:0;display:flex;align-items:center;justify-content:center;background:none;border:none;cursor:pointer;transition:color .25s var(--ease),transform .25s var(--ease)}
.fav-btn::before,.heart::before{content:"";display:block;width:17px;height:17px;background:currentColor;-webkit-mask:var(--heart-o) center/contain no-repeat;mask:var(--heart-o) center/contain no-repeat}
.fav-btn:hover{color:var(--fav);transform:scale(1.15)}
.fav-btn.fav,.fav-on .heart{color:var(--fav)}
.fav-btn.fav::before,.fav-on .heart::before{-webkit-mask-image:var(--heart-f);mask-image:var(--heart-f);filter:drop-shadow(0 0 6px rgba(var(--fav-rgb),.55))}
.fav-mark{display:none;position:absolute;top:17%;right:12%;box-sizing:border-box;width:5px;height:5px;border-radius:50%;pointer-events:none}
.fav-btn.unsaved-add .fav-mark{display:block;background:var(--txt);animation:markPop .4s var(--ease)}
.fav-btn.unsaved-rm .fav-mark{display:block;border:1.5px solid var(--txt);animation:markPop .4s var(--ease)}
.fav-btn.pop::before{animation:heart .5s var(--ease)}
.fav-btn.unpop::before{animation:heartOff .4s var(--ease)}      /* shrinks away, then the outline grows back */
.fav-btn.pop::after{content:"";position:absolute;inset:6px;border-radius:50%;border:1.5px solid var(--fav);animation:ping .6s var(--ease) forwards;pointer-events:none}
.heart{display:inline-flex;vertical-align:-3px;margin-right:6px}
.heart::before{width:15px;height:15px}

/* ---------- month / year separators ---------- */
.ss-sep{grid-column:1/-1;display:flex;align-items:center;gap:14px;margin:6px 2px 0;color:var(--page-mut);user-select:none;animation:sepIn .6s var(--ease) both}
.ss-sep.still{animation:none}
.ss-sep.year{margin-top:20px}
.ss-sep:first-child{margin-top:2px}
.sep-dia{width:6px;height:6px;flex:0 0 auto;transform:rotate(45deg);background:var(--page-ac3);box-shadow:0 0 8px rgba(var(--page-ac-rgb),.45)}
.ss-sep.year .sep-dia{width:9px;height:9px;background:var(--page-ac);box-shadow:0 0 14px rgba(var(--page-ac-rgb),.75)}
.sep-lbl{font-family:var(--font-display);font-weight:600;white-space:nowrap;font-size:11.5px;letter-spacing:.22em;text-transform:uppercase;color:var(--page-soft)}
.ss-sep.year .sep-lbl{font-size:23px;letter-spacing:.2em;color:var(--page-ac2);text-shadow:0 0 22px rgba(var(--page-ac-rgb),.28)}
/* the line is a border, so it is always exactly one device pixel thick, whatever the zoom or row it lands on */
.sep-line{position:relative;flex:1;height:0;border-top:1px solid;border-image:linear-gradient(90deg,rgba(var(--page-ac-rgb),.4),rgba(var(--page-ac-rgb),.08) 60%,transparent) 1}
.ss-sep.year .sep-line{border-image:linear-gradient(90deg,rgba(var(--page-ac-rgb),.6),rgba(var(--page-ac-rgb),.12) 65%,transparent) 1}
.sep-keep{text-transform:none}                /* patch numbers such as 2.0b keep their lower-case letter */
.sep-logo{flex:0 0 auto;display:block;width:96px;height:38px;object-fit:contain;filter:drop-shadow(0 0 3px rgba(255,255,255,.65))}
.sep-cnt{font-size:11px;font-variant-numeric:tabular-nums;color:var(--page-mut);letter-spacing:.04em}

.empty-box{
  display:flex;flex-direction:column;align-items:center;gap:14px;padding:50px 20px;border-radius:6px;text-align:center;
  background:rgba(0,0,0,.28);border:1px dashed rgba(var(--page-ac-rgb),.3);color:var(--page-mut);font-size:13.5px;line-height:1.65;animation:riseIn .5s var(--ease) both;
}
.empty-box .e-ico{color:var(--page-ac);opacity:.8;animation:crystal 5s ease-in-out infinite}
.empty-box code{color:var(--page-ac);background:rgba(0,0,0,.4);padding:2px 6px;border-radius:3px}
.empty-box b{color:var(--page-txt)}
.empty-box small{font-size:12px}

.lode-foot{margin:38px 0 0;padding-top:4px;text-align:center;font-size:11px;line-height:1.7;color:var(--page-faint);letter-spacing:.02em}
.lode-foot .orn{margin:0 0 14px}
.lode-foot b{color:var(--page-mut);font-weight:700}
.lode-foot .credit{margin-top:8px;color:var(--page-mut)}
.lode-foot .credit b{color:var(--page-ac)}

/* ================= OVERLAYS (fade, never display-flip) ================= */
.mod,#immersion,#shield,#btt,.fpop,.dp-pop,#im-menu{transition:opacity .3s var(--ease),transform .3s var(--ease),visibility 0s linear 0s}
.mod.hid,#immersion.hid,#shield.hid,#btt.hid,.fpop.hid,.dp-pop.hid,#im-menu.hid{opacity:0;visibility:hidden;pointer-events:none;transition:opacity .3s var(--ease),transform .3s var(--ease),visibility 0s linear .3s}
.mod.hid,#immersion.hid,#shield.hid,#btt.hid,#im-menu.hid{display:flex!important}
.fpop.hid,.dp-pop.hid{display:block!important}
#shield{transition:none}   /* the privacy blur must appear INSTANTLY, even on slow machines... */
#shield.hid{transition:opacity .12s linear,visibility 0s linear .12s}   /* ...only the fade-out is animated */
.fpop.hid,.dp-pop.hid,#im-menu.hid{transform:translateY(-8px) scale(.98)}
#btt.hid{transform:translateY(12px)}

.mod{position:fixed;inset:0;z-index:220;display:flex;align-items:center;justify-content:center;padding:14px;background:rgba(3,5,10,.9);-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px)}
#mod.from-imm{z-index:290}
.min{
  position:relative;display:flex;flex-direction:column;overflow:hidden;width:100%;max-width:1120px;
  height:calc(100vh - 28px);height:calc(100dvh - 28px);max-height:calc(100vh - 28px);max-height:calc(100dvh - 28px);padding:12px 16px 14px;
  box-shadow:var(--win-edge),0 28px 72px rgba(0,0,0,.85);transition:transform .45s var(--ease);
}
.mod.hid .min{transform:scale(.95) translateY(14px)}
.mbar{display:flex;flex:0 0 auto;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;padding-bottom:10px;border-bottom:1px solid var(--line)}
.mtitle{font-family:var(--font-display);font-weight:600;letter-spacing:.16em;text-transform:uppercase;font-size:13px;color:var(--gold-2);line-height:20px}
.m-info{display:flex;flex-direction:column;min-width:0}
.m-counter{font-family:var(--font-display);font-size:13px;font-weight:600;letter-spacing:.08em;color:var(--gold);font-variant-numeric:tabular-nums;line-height:20px}
.m-file{max-width:420px;font-size:11.5px;color:var(--mut);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.m-controls{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.mbtn{display:inline-flex;align-items:center;padding:6px 12px;text-decoration:none;white-space:nowrap;font-size:12px;font-weight:700}
.mbtn.on{border-color:var(--btn-ac);color:var(--btn-ac)}
.mbtn.pri{background:var(--sact);border-color:var(--sact-bdr);color:var(--sact-txt)}
.mbtn.pri:hover{filter:brightness(1.07);color:var(--sact-txt)}
.mbtn.fav-on{border-color:var(--fav);color:#fff;background:linear-gradient(180deg,rgba(var(--fav-rgb),.55),rgba(var(--fav-rgb),.3)),var(--btn)}
.xbtn{
  display:flex;align-items:center;justify-content:center;flex:0 0 auto;width:30px;height:30px;border-radius:4px;cursor:pointer;
  background:var(--btn);color:var(--btn-txt2);border:1px solid var(--btn-bdr);transition:all .25s var(--ease);
}
.xbtn:hover{background:rgba(var(--fav-rgb),.2);color:var(--fav);border-color:rgba(var(--fav-rgb),.5)}

/* ---------- lightbox ---------- */
.mmed{flex:1 1 auto;min-height:0;min-width:0;position:relative;overflow:hidden;background:#04050a;border:1px solid var(--frame);border-radius:4px;box-shadow:inset 0 0 0 1px rgba(0,0,0,.7)}
#mp{position:absolute;inset:8px;display:flex;align-items:center;justify-content:center;overflow:hidden}
#mp img{
  position:absolute;inset:0;margin:auto;max-width:100%;max-height:100%;width:auto;height:auto;object-fit:contain;display:block;cursor:zoom-in;
  opacity:0;transform:scale(.985);transition:opacity .35s var(--ease),transform .35s var(--ease);
}
#mp img.in{opacity:1;transform:none}
#mp img.out{opacity:0;pointer-events:none}
#mp img.zoomed{cursor:none!important;transition:opacity .35s var(--ease),transform .08s ease-out}
#mp::after{content:"";position:absolute;left:50%;top:50%;width:30px;height:30px;margin:-15px 0 0 -15px;border-radius:50%;pointer-events:none;border:2px solid rgba(var(--page-ac-rgb),.25);border-top-color:var(--page-ac);opacity:0}
#mp.loading::after{animation:spin .8s linear infinite,load .3s .3s forwards}
#mprog{position:absolute;left:0;right:0;bottom:0;height:2px;z-index:11;transform-origin:left;transform:scaleX(0);background:linear-gradient(90deg,var(--page-ac),var(--page-ac2));pointer-events:none}
#mprog.run{animation:prog linear forwards}
.arr{
  position:absolute;top:50%;z-index:10;width:40px;height:56px;margin-top:-28px;border-radius:4px;cursor:pointer;
  display:flex;align-items:center;justify-content:center;font-size:15px;
  background:rgba(14,16,24,.8);color:var(--page-ac2);border:1px solid var(--frame);transition:all .25s var(--ease);
}
.arr:hover{background:var(--page-ac);color:#16110a;border-color:var(--page-ac)}
.arr.l{left:10px}.arr.r{right:10px}
.fs-ov{
  position:absolute;bottom:12px;right:12px;z-index:12;width:34px;height:34px;border-radius:4px;cursor:pointer;
  display:flex;align-items:center;justify-content:center;background:rgba(14,16,24,.85);color:var(--page-ac);border:1px solid var(--frame);transition:all .25s var(--ease);
}
.fs-ov:hover,.fs-ov.on{background:var(--page-ac);color:#16110a}
.filmstrip{position:relative;display:flex;flex:0 0 auto;gap:6px;overflow-x:auto;padding:9px 2px 2px;scrollbar-width:thin;scrollbar-color:var(--frame) transparent}
.filmstrip button{
  flex:0 0 84px;width:84px;height:54px;padding:0;overflow:hidden;border-radius:3px;cursor:pointer;
  background:#05070d;border:2px solid transparent;opacity:.55;transition:opacity .3s var(--ease),border-color .3s var(--ease),transform .3s var(--ease);
}
.filmstrip button:hover{opacity:.9;transform:translateY(-2px)}
.filmstrip button.active{border-color:var(--gold);opacity:1;box-shadow:0 0 14px rgba(var(--ac),.3)}
.filmstrip img{width:100%;height:100%;object-fit:cover;display:block}

/* ---------- immersion ---------- */
#immersion{position:fixed;inset:0;z-index:260;display:flex;flex-direction:column;overflow:hidden;background:#04050a;color:#fff}
.im-wall{display:grid;flex:1 1 auto;min-height:0;min-width:0;grid-template-columns:repeat(4,minmax(0,1fr));grid-auto-rows:minmax(0,1fr);gap:5px;padding:5px}
.im-wall[data-cols='1']{grid-template-columns:minmax(0,1fr)}
.im-wall[data-cols='2']{grid-template-columns:repeat(2,minmax(0,1fr))}
.im-wall[data-cols='3']{grid-template-columns:repeat(3,minmax(0,1fr))}
.im-wall[data-cols='4']{grid-template-columns:repeat(4,minmax(0,1fr))}
.im-panel{position:relative;min-width:0;min-height:0;overflow:hidden;border-radius:4px;background:#090b12;border:1px solid var(--page-line);transition:border-color .3s var(--ease)}
.im-panel.inspectable{cursor:pointer}
.im-panel.inspectable:hover{border-color:var(--page-ac)}
.im-panel img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;object-position:center;display:block;background:#04050a;opacity:0;transition:opacity 1s var(--ease)}
.im-panel img.in{opacity:1}
.im-panel img.out{opacity:0}
#im-bar{position:fixed;top:12px;right:12px;z-index:10;display:flex;gap:6px;transition:opacity .35s}
#im-bar button{
  display:flex;align-items:center;justify-content:center;width:38px;height:38px;border-radius:4px;cursor:pointer;
  background:var(--btn);color:var(--btn-txt);border:1px solid var(--btn-bdr);transition:all .25s var(--ease);
}
#im-bar button:hover,#im-bar button.on{background:var(--sact);color:var(--sact-txt);border-color:var(--sact-bdr)}
#immersion.im-idle #im-bar{opacity:0;pointer-events:none}
#immersion.im-idle{cursor:none}
#im-menu{position:fixed;top:58px;right:12px;z-index:10;display:flex;flex-direction:column;gap:8px;width:min(290px,calc(100vw - 24px));padding:12px}
#im-menu label{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--mut)}
#im-menu button,#im-menu select{padding:7px 10px;border-radius:3px;cursor:pointer;text-align:left;background:var(--btn);color:var(--btn-txt);border:1px solid var(--btn-bdr);font-size:12px;transition:border-color .25s var(--ease)}
#im-menu button:hover,#im-menu select:hover{border-color:var(--btn-hover-bdr)}

/* ---------- path + info modals ---------- */
.path-card,.guide-card{max-width:580px;height:auto;max-height:88vh;max-height:88dvh;overflow:auto}
.path-card{max-width:560px}
.path-form{display:flex;flex-direction:column;gap:12px;margin-top:2px}
.path-field{display:flex;flex-direction:column;gap:6px;font-size:12px;color:var(--mut);font-weight:700}
.path-row{display:flex;gap:8px;align-items:center}
.path-row input[type='text']{
  flex:1;min-width:0;padding:9px 12px;border-radius:3px;font-size:12.5px;background:var(--inset);color:var(--txt);border:1px solid var(--inset-bdr);
  box-shadow:var(--inset-sh);transition:border-color .25s var(--ease),box-shadow .25s var(--ease);
}
.path-row input[type='text']:focus{outline:none;border-color:var(--gold);box-shadow:var(--inset-sh),0 0 0 2px rgba(var(--ac),.16)}
.path-note{margin:0;font-size:11.5px;line-height:1.6;color:var(--mut)}
.path-note code,.guide-box code{color:var(--gold);word-break:break-all}
.cmd-copy{display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:3px;background:var(--inset);border:1px solid var(--inset-bdr)}
.cmd-copy code{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11.5px;color:var(--code-txt)}
.path-err{min-height:18px;font-size:12px;font-weight:700;color:var(--err)}
.path-ok{color:var(--ok)}
.path-actions{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-top:4px}
.path-actions .grp{display:flex;gap:8px;flex-wrap:wrap}
.guide-box{margin:4px 0 10px;padding:12px 14px;border-radius:3px;font-size:12px;line-height:1.7;color:var(--mut);background:var(--panel);border:1px solid var(--panel-bdr)}
.guide-box b{color:var(--txt)}
.guide-list{margin:10px 0 2px;padding-left:18px;font-size:13px;line-height:1.65;color:var(--txt)}
.guide-list li{margin-bottom:7px}
.guide-list code,kbd{padding:2px 6px;border-radius:3px;background:var(--code-bg);color:var(--gold);font-size:12px;font-family:inherit;border:1px solid var(--bdr)}
.guide-note{margin:12px 0 0;font-size:11px;line-height:1.6;color:var(--faint)}

#toast{
  position:fixed;left:50%;bottom:28px;z-index:600;display:flex;align-items:center;gap:10px;max-width:min(520px,calc(100vw - 32px));
  padding:10px 16px;font-size:13px;opacity:0;pointer-events:none;
  transform:translate(-50%,16px);transition:opacity .35s var(--ease),transform .35s var(--ease);
}
#toast::before{content:"";flex:0 0 auto;width:7px;height:7px;transform:rotate(45deg);background:var(--gold);box-shadow:0 0 10px var(--gold)}
#toast.show{opacity:1;transform:translate(-50%,0)}
#toast.bad{border-color:rgba(var(--fav-rgb),.7)}
#toast.bad::before{background:var(--fav);box-shadow:0 0 10px var(--fav)}

#btt{
  position:fixed;bottom:22px;right:26px;z-index:150;width:40px;height:40px;border-radius:4px;cursor:pointer;
  display:flex;align-items:center;justify-content:center;background:var(--btn);color:var(--btn-ac);border:1px solid var(--frame);box-shadow:0 10px 26px rgba(0,0,0,.55);
  transition:opacity .3s var(--ease),transform .3s var(--ease),visibility 0s,background .25s,color .25s;
}
#btt:hover{background:var(--gold);color:var(--on-ac);transform:translateY(-3px)}

/* ==========================================================================
   IN-GAME THEMES (everything except Dawn) - shapes that the variables cannot express
   ========================================================================== */

/* window title bar, like "Actions & Traits" */
html.ff .mtitle{font-family:var(--font-ui);font-weight:400;font-size:13px;letter-spacing:.02em;text-transform:none;color:var(--txt)}
html.ff .m-counter{font-family:var(--font-ui);font-weight:400;letter-spacing:.02em}
html.ff .brand-eyebrow,html.ff .source-lbl{font-weight:600}
html.ff .xbtn{background:transparent;border-color:transparent;box-shadow:none;color:var(--txt)}
html.ff .xbtn:hover{background:rgba(var(--fav-rgb),.2);color:var(--fav)}
html.ff .dp-title{font-family:var(--font-display)}

/* the game's red menu icons (same in every theme): glossy red tile, thin dark outline, gold bevelled glyph.
   "Selected" = thick cream border + a wide soft yellow glow, face lit from the rim (like the person icon). */
html.ff .cbtn.icon-only{
  border-radius:7px;color:#e8c46a;border:1px solid #121212;
  background:
    linear-gradient(180deg,rgba(255,236,230,.55) 0,rgba(255,236,230,.14) 10%,rgba(255,236,230,0) 24%),
    radial-gradient(ellipse 78% 72% at 50% 52%,#86222a 0%,#932b30 55%,#a73c40 100%),#9a2f34;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.7),inset 0 -2px 3px rgba(255,170,160,.32),0 1px 2px rgba(0,0,0,.7);
}
html.ff .cbtn.icon-only svg{
  width:22px;height:22px;stroke:url(#icoGold);stroke-width:2.4;
  filter:drop-shadow(0 1px 0 rgba(255,228,160,.35)) drop-shadow(0 1px 1.5px rgba(50,6,10,.85));
}
html.ff .cbtn.icon-only svg [fill='currentColor']{fill:url(#icoGold)}
html.ff .cbtn.icon-only:hover{
  filter:brightness(1.1);border-color:#121212;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.75),inset 0 -2px 3px rgba(255,190,180,.4),0 0 10px 2px rgba(255,236,160,.45),0 1px 2px rgba(0,0,0,.7);
}
html.ff .cbtn.icon-only.act,html.ff .cbtn.icon-only:focus-visible{
  outline:none;border-color:#fff6cf;
  background:radial-gradient(ellipse 80% 78% at 50% 48%,#842028 0%,#97292f 52%,#c46b6c 100%),#9a2f34;
  box-shadow:0 0 0 3px #fdf1c2,0 0 0 4px rgba(255,250,225,.5),inset 0 0 6px 1px rgba(255,235,170,.55),
    0 0 9px 4px rgba(255,238,160,.85),0 0 22px 9px rgba(255,224,120,.42);
}
html.ff .cbtn.icon-only.act svg,html.ff .cbtn.icon-only:focus-visible svg{
  filter:brightness(1.14) drop-shadow(0 1px 0 rgba(255,240,190,.5)) drop-shadow(0 1px 1.5px rgba(50,6,10,.8));
}

/* ---------- theme change: the new theme is revealed through a soft-edged circle growing from the chip you clicked
   (View Transitions API), with a ring of crystal light riding the edge. Browsers without it get a full-screen flash. ---------- */
@property --fxr{syntax:'<length>';inherits:false;initial-value:0px}
#tfx{position:fixed;inset:0;z-index:700;pointer-events:none;overflow:hidden;visibility:hidden;view-transition-name:tfx}
#tfx.go{visibility:visible}
#tfx i{position:absolute;display:block;opacity:0}
.tf-cover{inset:0;background:radial-gradient(circle at var(--fx-x) var(--fx-y),#fffdf0 0,#fff4cc 55%,#ffe9a8 100%)}
.tf-flash{inset:0;background:radial-gradient(circle at var(--fx-x) var(--fx-y),rgba(255,251,230,.95) 0,rgba(255,232,160,.45) 9%,rgba(255,226,150,0) 26%)}
.tf-pillar{top:0;bottom:0;left:var(--fx-x);width:150px;margin-left:-75px;
  background:linear-gradient(90deg,rgba(255,244,200,0),rgba(255,247,214,.85) 50%,rgba(255,244,200,0))}
.tf-ring{left:var(--fx-x);top:var(--fx-y);width:calc(var(--fx-R,1000px)*2);height:calc(var(--fx-R,1000px)*2);margin:calc(var(--fx-R,1000px)*-1) 0 0 calc(var(--fx-R,1000px)*-1);border-radius:50%;
  background:radial-gradient(circle closest-side,transparent calc(100% - 180px),rgba(255,236,170,0) calc(100% - 150px),rgba(255,246,206,.9) calc(100% - 70px),rgba(255,224,140,0) 100%)}
#tfx.go .tf-flash{animation:tfFlash .83s ease-in-out both}
#tfx.go .tf-pillar{animation:tfPillar 1.5s cubic-bezier(.2,.7,.2,1) both}
#tfx.go .tf-ring,#tfx.go .tf-pillar{display:none}
#tfx.go .tf-ring.r2{animation-delay:.1s;filter:hue-rotate(-24deg);opacity:.0}
#tfx.go:not(.vt) .tf-cover{animation:tfCover .83s ease-in-out both}
#tfx.vt .tf-ring.r2{display:none}
:root{--fx-ease:cubic-bezier(.37,0,.63,1)}
@keyframes tfFlash{0%{opacity:0}45%{opacity:.7}100%{opacity:0}}
@keyframes tfPillar{0%{opacity:0;transform:scaleX(.1)}22%{opacity:1;transform:scaleX(1)}100%{opacity:0;transform:scaleX(2.2)}}
@keyframes tfRing{0%{opacity:1;transform:scale(0)}78%{opacity:1}100%{opacity:0;transform:scale(1)}}
@keyframes tfCover{0%{opacity:0}28%{opacity:1}100%{opacity:0}}
@keyframes tfNew{from{opacity:0}to{opacity:1}}   /* a straight cross-dissolve: every colour and shape melts into its counterpart */
.tf-sp{position:absolute;width:9px;height:9px;margin:-4px 0 0 -4px;opacity:0;transform:rotate(45deg);
  background:linear-gradient(135deg,#fff,#ffe9a0);box-shadow:0 0 10px 3px rgba(255,236,160,.85)}
@keyframes tfReveal{from{--fxr:0px}to{--fxr:var(--fx-R)}}
::view-transition,::view-transition-group(*),::view-transition-image-pair(*),::view-transition-old(*),::view-transition-new(*){pointer-events:none}
::view-transition-group(root){animation:none}
/* both pictures sit pixel for pixel at the top left; left alone the browser may scale one of them by a hair, which shows as everything moving 1px */
::view-transition-old(root),::view-transition-new(root){inset:0 auto auto 0;width:100%;height:100%;object-fit:none;object-position:top left}
::view-transition-old(root){mix-blend-mode:normal;animation:none}
::view-transition-new(root){mix-blend-mode:normal;animation:tfNew .75s cubic-bezier(.45,0,.55,1) both}
::view-transition-old(tfx){display:none}
::view-transition-group(tfx),::view-transition-new(tfx){animation:none;mix-blend-mode:normal}

/* ================= LITE MODE (old / slow computers): no blur, no motion ================= */
body.lite *,body.lite *::before,body.lite *::after{animation:none!important;transition:none!important;-webkit-backdrop-filter:none!important;backdrop-filter:none!important}
body.lite #aether{display:none}
body.lite .mod{background:rgba(3,5,10,.97)}
body.lite #shield{background:rgba(5,7,12,.93)}
body.lite .ss-card:hover{transform:none}
body.lite .ss-med img{opacity:1}
body.lite .atlas-head::before{display:none}

/* ================= RESPONSIVE ================= */
@media(max-width:860px){
  .im-wall[data-cols='4']{grid-template-columns:repeat(3,minmax(0,1fr))}
  .source-path code{max-width:260px}
  .brand-title{font-size:22px}
}
@media(max-width:580px){
  body{padding:0 10px 34px}
  .atlas-head{padding:16px 16px 13px}
  .crystal-mark{width:46px;height:46px}
  .crystal-mark svg{width:28px;height:28px}
  .brand-title{font-size:17px;letter-spacing:.08em}
  .brand-eyebrow{font-size:9.5px;letter-spacing:.24em}
  .brand-sub{font-size:10px}
  .ss-grid{gap:9px}
  .ss-sep.year .sep-lbl{font-size:18px}
  .fgrid{grid-template-columns:1fr}
  .cmd-actions{flex-wrap:wrap}
  .cbtn{white-space:nowrap}
  .tgrid{grid-template-columns:repeat(2,minmax(0,1fr))}
  .m-file{max-width:210px}
  .im-wall[data-cols='4'],.im-wall[data-cols='3']{grid-template-columns:repeat(2,minmax(0,1fr))}
  .source-path code{max-width:180px}
  .dp-pop{width:min(272px,calc(100vw - 52px))}
  .arr{width:34px;height:48px;margin-top:-24px}
  html.ff .seg>button{padding:0 18px 0 24px}
}
@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:.01ms!important;animation-iteration-count:1!important;transition-duration:.01ms!important;scroll-behavior:auto!important}
  #aether{display:none}
}
"""


# The finished stylesheet: base rules + the theme colour variables + the Classic-theme shapes
CSS = CSS_BASE.strip() + "\n" + _theme_css() + "\n" + CLASSIC_CSS.strip()


FONT_CINZEL_B64 = (
    "d09GMgABAAAAACWwABAAAAAAUwQAACVTAAEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGmQbszAcKgZgP1NUQVQcAIFKEQgK4zzPJgE2AiQDgxQLgUwABCAFgygHIAwHGw5HsxERbBwAANUDElHFSc7+DwfckAl9cCsFTUzoxDXp3Lm9gyxtDCGykzeY7LU8YDHfYDi4Pq/wSX4YpEgUBK0mEs2h2HIKnhfLEHOExj7JhYh0VtWjsTwra22ZWCZYQDii6B4pBIyiSz9FyAkoBDqen9P7P5DwX36CxQiFBCKIB5O4kyAeKHgLVKEtFYN2VWNU125eZ92o6IwaE9GuMm1LUN32rsZLpACzKOG3qOKkmTzQmBPLn8ePA31JQApY0krFC7sB2sim/UdTh64HFEqhBfaxie3e2ZOd0e67e2GgYCltCJf7MxwYJYg2No1lY1N1++Pcp3CGNjd1cqSOGUqQElzzfkoF8P9/ufk/gx16L/AsUKg9M9/NJHgqnm+yJdtmW1VN/k9n2c6XzIfevRA4DP3uhrlLU9B4NI6kHckyLGmJ79i3R2A5Bi29tw4RaoPMJXB7XYoyXZryujLQp8KiK1PnvW8TSHrc6aM+1NjRSPH43Lbb66ftu7FzY5biWyJBQggSQhBv8n/Lcrm0cGozqcGVFPHpS28EAlwAoITJ6Z+wlgAR5BJhESImSaSliaw8UVQmKmpEQ5No6xB9I8SYMWLCJCHAUTdOLW+LB5j7p78bmDTg/5wA2X56uyEECBCaYihOs5G4UxCY9bIPY2g4fO1Xf/jDf3E6tenMUOZnKM9kd8ZyOjfyRf6sxhEu7NBwPLkFY41VVS0tb2tnd6hDfaa7e6jH+0bv9Kv+MUUJoTAprPFnmG22eVYJN0gooA1SIhJcKQUxJR1ZPZMa5swZsWDRqFVKMhvUcmzTybXLIM8hi3yWlftFUZc5lEhZOc4uQFkx4LBylBUzHmU3EIUCSSqgA4GAHTCBgUAo4AbCAS8QCxQCpUA54AeqgVqgEWgGuoF+QFnlOlRnSdSPEHulBucQti0Sh6l0cslu4jx7BZssIg9y+2kBKxJWJWxy7Mo4zNBWZKzyFLjabQ7EwAOPN2QbwSDdR5vlIkZkooUaXOSqsuhppjtifbE4gdCKCub7zlMUe9nlU/IIaokpvqsOoahKcshKvlEAekgFpnF8lnxe8CNGOjgo1gWJT9Q0A+YVgs1cvlC2GyhQkmpRKJZYKXGeUU3m5lomQ7ECk4rkmTMfZFqIKBiUk8qX4comyPO1ZAzHGU0xLmVCPt9sOvkJdYlFRoh0KcFIaUvry6jKysh3aFTcmKRx+BOlnlkaz3+yblEPBchsoyQgC0QSQCEQ0+TjY5DdFKTzsj+qsx4CkPbzI8BVguJs5cEhKfpdjZDTv4esEvyOsnodRgS6DIYMGuz9nlibQd6qviHfXaDQ7elf3U6WU4gKz+o4nDjicp8vepp4Nb1r98ZAoKUfjCQzbf4Olxjb+AUa4XY51Hl2O9P5mZLNPMWqg4Vi7l4u2XuLZndIoLkr1BeVaFzud/OyYpq9s4Rguqtdz75670CtKYCV9Y5loh8eJzXM6/pPmrah5aX241bNx7PTKrc7t/Nb6InPKlFYEs3wF1auglmzSEvYPDs6gQZfsiQLzeGhmrKaEz20ny8CDR7dUJjWfW3te9mxMy68q+19/Wv47//QxOnjTQZUjZg7S0tR09Bu0AWnI+IsDuIqzQ5SUajEE8t2kFyxKYmxuhHJt/NkbVQFZre2cNML0RI00vfJUu7MMPBFWFXZKQaO7BAmtNpvZLdCVEdlKwN4bV34VaVbZThxD6fKce37rL7o8jR7UYp9QHBE9NHQ+M4qsJhvzlv/MO0BIwR647EDRSaFCJz36zRrN/wOJtVfVSmXOnK1Dfua9oMu67b6iMEHMJnuJhMMOG2OJUQBBIXAqfMhyBMgnKfr/j6MCtw9UZuiUlISV3nVbeWrNE7yrbZ4mn8u6liKy83jTMmzIwrUoAnM0LWzLFFUjQiGH/FFO8U+N6gY3ARLquPCgCFNmGYp4w4yOnQV0Mxw9gq0/Cwj0ZPUzgvDX56zUwvi0+4mHeyKmcWITfnGd1INq6ZLSwlZCaKlA9jlp+OHJfR6Ovn0bbTZ0Q3HhbvNBNceQT/YEhrS+vi1hBF2IrRUGw5r6DqVnxX3JjwDB1X3jK6NHkJJiYvPrH2r2V0MZvIw9ZvrepiRT09ntzxfhRtQSXlbeWXGdRDj4BEkWiEzPZiKqn4+cDZ7+PYFCvQXHUE4adWv6Ym5XZdf3XjqWfELg9FaCc8y1KkSy8t/mklnSpJTPRW9RtEoHeipAT4ybZ90UnZ5gLecMwvkYe0z+Tvz08zkE1ATCQ0xoy8hTHLI6b5ppusWdPLWyYzdtNL4YT5xRKsaYEyveNfi3InW5Q0ekNSgEA2xZ9gYe1zkjoFc+ARbAO3P63YZzeRLIRW5R74xGvrslhgI7XOpKGZvbPHyzxZqWMRbHInKNfS/USTCk+Zx6Yb9VUuUGAez7/PsTJaM6+HpPmd8fTG75himDUbIGQ9XfdxXnUjoEPaIRsX70vsNBSqgqzszW5O2TEyIhi/qGfLW9ZhRXOTvHN6tIoirdjJiAEmaUp6NInfwjkEpGROVIMLMJBDkg4lIfi2agxHa4/Gz6mft4GRn31l1n8pf4r4fpTRMrWoqjblmiijEhuyKplGuTDequzNxSEseDuJAYw6NFxxkDq6xgwMxdIDxStz8fsG6faNBBrakxd9tmD6wOqydi2cvro1aVa3R+n+CBDkpNrEM1qmV2aajYGSm5OGjUaeOAUZcRNUVI7SeHICaupC+QaJB5IUFDRgSNyyhwBiRZAkYVaIoSpurKsIyxVLmSXPMyZiX5VswadaMcWM6prVMAICmFIAUgKioJmDFk41GoVXoVykWBfpKCbHymj5eeUhEQJaR43EE+dYIeWXV0+EZLp0+nINiBrTFdSSkdNW1NFX4ihoKagAgT4tOcnjduDz45EbDUNN/1Wy0qe3kacTedJrqFwz1yCDg4ISlkCUVbP1+sJD/7mIJE/xn1Zr8rsH4FKcfIAD5+yzwKUIYAhIAQJ2/rf0YDgAKWCDBOvws0h4HMjwWY8ScVZXqzbfQKT/hZ/3q/znwjZq3pkqDAaf8+M7f+wD+38f/m/B/PXw+f15GZMAkWAbbgH0AwHkaRloVatUzcXGTu0itnI6FilmNKtUMGjgoODWxCrBpZFfJywMj9akIgKsB8CJkBd4LSPwBBeADgABNaCEOERJgMWxGkFp5AxTJkW0NwbTna+pvQE3uVZumLAavKxWVJDMzSjlF8MSSXh9wWNAxsLhuByE4JwyyyZYEdma7oaMw3EQVSqFAzopTQYzCf8LfThQHaLVYASeXPa78eFgMlbzCFcv3PkNGmBVP+5DLhWFLXFN3zOI6FiULlbkAHiW7iad6sLjuiJKXn89a8K21tds5u92eI4RNm1MI4xU5HxR0EjfCAZPDdQXHSZ4kI5juOJPM0VylbRbvsCRHkFTL/A7HOZKOe6sbqSEhAisoyHYyOxQmYixzONwj7suvpxexwv4nUMmDqL+014RIEKaKVKtPKzwMSsmgpyY+QEgsDatKXCxSQmKoaTJdwyPC8s0LS5excAhIHajFy+cGXUzbOmCaNzFAVXM93r5+OVrAGiEI00TUskQZylMoEIDi37zzNWkqhejiER8vBp9y0AnrxRCGR3ykWurQeEdSRjYKXeIYXixQCVCuRFwCSMXFOuqh19WXm3eTxEIEYTmExLIYvH5t8GmRIMwOU4kqWjJ66VU/Hx2xfORvpJULX85TNYtDp4GO6zaF9x/BsgRVEQnqI0fkDB9drIz0SneuS2oDKBI0/BYEVsdZ9zmJ+VnKwd7YYYEWxN48D6chyqlOsFF+MZPVlTI/0iwUgzTdI3qKGzSYzzTOaP6crLbg4g0fdpfXrxWr8/p8N5aT+SFHImi4uCJW9GXp3GH5pM5GbaZm2KqzVCE13vAS/ue5qtzrhfJ0udsmfowxcv/OhT+DjDwMch7L/z0CQamnunIkaJxcouq7PIv/F2aPEGspZhZqiroFWJRHwKoS7bLEZlUURKuswwADJCg08Etl2KBKBMSFECBlZ+sgWerP6OLVyMaMoGTgsXY8HHjV7FFIXUPKCQyTfL2OhvHavZtFmXiDsLvRc7Ktysv5cPDqK1Lm5nxtyRgSb932rWI1XJSnPL1ER1bxLfUCmkP86ZBdEKNaRCuTdmg/S0NsBupssqTS5CofwyQct2H9WvmiIRFH8ejzVU4Xm8/EcTpdww3O60EZNYMwsV8Jp9hJGmkauuiNaSfHY0JCsCJnCT2yKYZHCaWagqbh4nsDQYv3bsCcFnFtieZ87MTLTMvHCBMVzC3sVlYKcoWlwmisIimdVVftJVRflkwPMJmH1WGtF8pl9xuRaMYdIO3ZfK0uNHob5EcKe21iC+50JefroZd+yOBlR6QTcmBFWhTLBZa6xfITIHrM/6rKDsMOV1hJH+0lywEWzDKBOQf9j6qeEKqLvKktqIyKHLEMlWWPXekcldFcoIqDOjVvxJIUNqFEbhWWWn5FgoiJ8/GVPAj6S3e53RMlopCjZkBZwEvSXDW3vnphSKSueiHXnF5GPR0T6BIN/Q8UVs/fcU0IjglHS9ASQ1Ae2iifTEoC6LZ9gb/UkZaYK3luHCmUmHS2z+rJtizxRmhhNCwtLANGJ+If4CqHeqnKcaRO5Oqe7uGFtYaqIa2rzJhuiXYQJOlKnzgqRJSUFLmGPZrqvNwoTUmE4PT7tCC3MoEfeG0hSevcLnxFkKh2CHgYgGrsGcsJpPSc+emj9lD+ElCjUaLweTQOEttLzbCTKdUUQkMH5QrG+p9nqtvOlA4qivTC3sXWJpo1i2VDwFE4G2kZTIJ+TSn0JVrkmMCMTFDWw8z7FKONFIRSSmgyFCVj5L5xE2um9UYnIxBwE0nDXS0g7j1+Jud8+3M4K+R0mOuz+2DY1NW23RBB1wixhR5vprVaHR++RFlQjCkPAg04R60b1WlBoOg22iEp1mu7SJVayl9Cuwfi1fuqUGdBWI3TQ5Lo0qwWOIcfIiUlOFJi27kqkfeiwEZD6KeOrTh8zViE/KpHAPzgCmZgv+TD7NCdNv1/Y2JCLy1VyMAoUQKxwDIk+yJUDb/67/mi4mC8rEKdYS3OOD9PCIGgFqed7sAWmez1Kb5w+i8kY6K+nbzIPng08mEgCr1zi8mJQUFIrdBaLC5eIPSRHdFDWwChSuxIwdT9LA+v4Eg0cxs9DjoDwlj6gOW8zqhq1jdXL32EwFT5jXv5xcdCB+4IN85Vm+sPFoEjsYMrPrSAfDbg1Dbx6HHRtFiASBCXPhJRJZUZmNxnDn36o/iDfJLzDaQzTpWUL8Id7kMisrRXWd+NlHqaljYXVzzHzm+wrQ9NEqt0XVpMk8j0igidrLSp5M2ESV1iKFU+Lvp8dSj1Dy4d+0I3OZy8EGZsPR2LsgC5e6dVa2Zj4/LD00AAP544D2CqOr3+aJz2dc6R+y7sw/DlkMxwStJUX3cfORzq2zqd4ob0vgJevzk55ee4Rs5u+b67hR7xtvclSyNKDz13kKycJ3k+eeQ+5mazWFsF6sG43Lq8J+1S4VPzur08ofi5YtDRcrnksWnVVuYrYkJpt7VR2uaN+apgdvWR57BWnVDcr+HDKVUz1BJyfywiMYh+GcOgsC9ESCzNUGkO3Ybll/5SYjFpMl3hlcJtzCec/Txdoc3MDND6pLIn0qhpeMm+sunh7AXPvkWD5IvdxD9zUUph6zNgAFlVMn/Tvhz28fyQMOg8faEp6DvqGuvOPRScbsoGTvHaQ7dtZJe6qFp20cpNNi+FwpnqB3NOZQ2GJ2Zg/HJz2O2+7jT/SEbiCeIEddiASlaRKqNwyO+m2Z8KN2igOMXrPtfFX1ZhAlj+hTNuAlwcYg6HMAvTJTl9PJI/UOGN+bqUd8RrxeMa+YNpZdHJo+gMYiI046l6AWwND4b4cO4jH9RbO5e1cmuM3hTVJOCzsArD1fb6peY4xCCkJixoGqnHMpKnp56+osYGWUPmW0yKPBe7U3hKxNZwXkdj8c5nrdYvJIw4Y2MXm+oJ7kV/TdtXboQwbvWa0aRYkbWrqKPbEMQ3ij933Ls6hUcP3cdBf9V+256W7ut62I6R9Sy8egj0CqyZiY3LVzdvO2t9dbjHERklt8o/dtR3/7+LvZI3EIlzUwwlhsWpHzeAvQxHfXTtfLBwXVKlnngUNql7MEi67U8XGOCh6IayHRaIVIjlP5hSQigAQRltIKHEUQRFOETb1yq0y23XvYx3XleaU5db/v/e5VW/kCTQLQQEXPIeb1lQ698NGswR+S7tOLHgtjRNqn15/T2SCyGgMiIiJ2H3+FZDp7jEVJSaof4m15aVas8pVZTPSXW2QFAS9BnaeKk+L1Og0CpD4wnu/wtXJGc+OZfcjynVla/Pfx3vNToQjjC+hsCTKISGjyEcOeAdEXaoxVzWKTb2wUu++rGZPXVjL/nn2QbiD9NGCV7twnKva7ZNsb6pqWxjr8OCmbtlulmMRtg43nvEU7Wno6Nq9xFv73fBkYWluXFg7baUjtTVlY70WCwgylcUs6TefgcBg8XyPXwgIcKPovKPbslmakzCtxrpd1KWPYGd4HycdW48L9soztL837C6HNEFOwS4a065G/9ihwAVvN+KmNI/ZuANuTHzECd426Ihri5CMwsDVFJtZ7gz3/Yx2cYbEEP8toRSFe3rnblJeUF8xT3Y5S9eIHV0wWF/9diM7qr9z/ln5jeGuvjv0UaJcIXO1iApdPc7Sjc2Nxat77aZIVHPPsqA0bTsMPQ/Cs2BSZHkej51vrJI+6SdkvPJfZYHI4sbk25KPHzlMakndhDZULl3G7yX7+cEf0dHsqUuVZE35iuiJ1sV5U07iBtGJgN9ZPv2kjWVP32BtPRba/ZUiX/4KFNxeD80BVLq+yICW6lEUNzqPBP28mMWIj6+gmA2jI75czIQ7wg9nFvNv/Pj/TKYDF1eN09KWm1UGESEU1GsLZNu7EFYKESvL30Pw/Gw9rBQorQwaj2KKVf0KhqvF+amHRTxui5UXV+e/Z/7He0QxzoUDaGCejoKaIWlRGh4ZRiOw8wb7U2ov72RytC7EURgUdlRPXw7sQhAp/SdS7vngrPHlod0sIBpElcogbhl0Hru1KgQJSMo+nG7Difi+cECTlzve95fs7+nJ2Cp6us/douOTfCKudtesiEQIExmczHDhp/HB+wtmdneEExsV+Q6eD60CsGzJ4P2HirJYIJSbSvzgkrF0KyL79kIwojHAJ5j/HnBSTpZ/piA9NrfS7gD1C7pAXVurqE6fyF3B8efVBgoaSpoSEr8tO+ov3Z/T09oPubv7S86Oiqiw8L1POHL0xzsT+N1WakSr7HAfQT+emgMV05WKNZHI3eOgz3u8Hv2DGPS/91OhDsmRxte3sUrZuJapT5OuF5AwdT4k/QOMpS3AB3QMaC/EJmt29pHW4iyDcVFRZpixGO+NvHMsMQiwKsWdnRJLOS/8W7eJ5sJWZLLkV5/06TMif0j8viqT6WetIwMW3naz0RQKxuWnD4z/8xMirRD2h7ftp6R8LTeqs+J+wHNi7U55PFm7qDUP20x1rflblrJZs9D8MP4aX1mW0VhiaIqT9aouSw/71DPXqj0NQ4r9LMdFyglFM7PHAgDpBGEQa7BS3Y9dr5wd6AnXH110+cJ6fuCW7EGLXJEfvbXceLu8nOfs94ITpgz7d4JWA95/8l+D9JOrDxyP+3m5x8zq98JhVfGCILb+Vv30Ac06a2fsi5sGi+HTUt4BKfxhcYI5YJ9LAK9iyAEbvXo6ZUTJTz45Jvr3fHzZze8ebazb+1gIwMYoN8RU5hNfSdh9vsa25huA+WRS8BEOQhI2IdfW42AhHFF54L1+CO1kImGfm/0Xy3ciJgCNdWCrx10MYEE8ebZ6zM7WT+vqJ+rmq8SzjX8tebD48ULBlUV8g/OG9T0XQ++Bp9yC5koAwEDTmupXN0eUoidPUA+rJ7rQLBrYiWxaG2v9BjrouRZ723p403xZw698L7c4wxXXvuk/mmLidoa6nMs8ueFplvYOnJhcv3GY+fCQ9BlBCGwz36GJeMtnwTpfvqb8tbDC0TbXjFFHDOy6rOzLAgBGRQSfg5GfFtEVqSMHcmMfxh7/IIhKVmVmpmoUEvLw9ObAYuBQfqzVZZ44o9PRUTUT6aaeJUiN28OlpVZ7u/34zy5HmEI4z3h4B9SuI95GMKQHpb9S9ngMuQEYuQdsMfoGWlsdI/sMXWp5kSvoG0L4Vb1mxzmFnXOgNuTOxhQazFDS1pJgHDAXF/bFr1jeW2tY/kWfdvHkabaNGjuXzMw0LemBTIabWKXf7Yf4ygNCBjw/gjGpnAagwckaBe+8vln+dtl39Akk1zJTckTvuSpJOeFlOcOPUhXCMffr+yxIWIa+wvc1GU14wL2NCL/hVo6XTwgofiy+B1EjBI1irptCBhwnwRjH+LUx1xggI4yHUXLl9yWwHYwmORWKROom3NQSvEvOfK4vlXSbWdMjTAGtDnWysODnwj6GB+F/kC6n25lT9C2hTwuM/gE+YZmVe6g3yMbqFWqRffzGTAY2cRhEj8SjDQaDJk9+f1ifWCT2TnS2MD1W0wwJNCdTfbP9h+JFpeKW/+X6xDQhfuE00fhMLlAB21HPZ4dLoM7J/cxFyvax6OT8H4L7qUEP+Eiie4ASKQLHs9J/ZUHYfj+68S2hVYp9KgyjneCdD7QBVmj9GIJoMNPoy6GWxqFkfBihK996jSx6YEj6hVk/ZdrTlAFKSjUdD6doCGSV0bFFVDV/ktq1OoJQoGetVgqxBvqN9k6QS4j0t33ZGuoRFCMmGKAFz+IIIhrO/2z/BiiS0TCZQb3UjhMHkbI4yFUJU5lyEiNM02b7AFNkrss1dalu9sN2TDzQ7l+wIEOgP267MC5QEgFnITQMJuINfGoygACJlHVhXvp/ymYRHEWTxYS4y4LK6sNCO+kjKLTBa9XBIbydrqva0SswmoehIKubs2iZhUTzPqPob5ZHkx0yqnU10tNCMKA+z+nPZhkQzig/dLpiW2zf2+/l00owcX4NV5rB+KGgR9bSkrNCMKBQ57r+z/HEpYGLItSapyyXoOBseAsW/b2aqi2MluVTeqCQY+3YIBkJS0mf8DryR98cGDK12JpTpaZQ/kyjyethcIgYGbzWMX+1FQyRKssU4BSSSrV1W01kS4+EKNjxDPDv/Hul0FYYSBgHkypdGb2GgyMBWfdbB7YQxZkYbQyWeV16rxBjzdvIFjIy+rVuQNeT+6gvMkuCsaMSBdu5nkFmmU9rLagGqFVFp+ucmR1s5azzOKp8jyPzC2Gj329qZbwQ4xUiUD3x8OVoilxYyyn8EkaB6nyjJFJtvbmuTlJvy4SEljmF/U/+3YkJDCx6qiBsImXgyFLhvyz/Tiv2+Lu7DcJlvMrB6cDOmxbgBrDBvTS/SXAjX+oa6TNJFJvl2Q+oYTf2MY/1h8p0ZGReba6ZLlUTy8PdUZeXoJSxXpDomx0Kol/HR/tOSKyFKWmqSzi90OgLhyaPN45Xh9FUigpiKulk/iwIlkslnVcb5PKtRw90hcUcoAew//yKIphEYlqZb35xyPbCbjpm19T0W731Ab8y4uHOpbMm7NyZG77EjwHx7ZHQijEbwSEEnEkQkn1DRYB0GPzM4k8gj1yoCYFtWvevJKyLajpk8e6H36LePvBq/xXBc+/EEFDlxCEwDr7+7xVvx/N5yjsiU5zLlm3IfHG9ZkM/6mX4aWXaAS35QM0dP45yZXbb29ad+ABrF9HJTjV25/21rSHh6CzCGjwzw03whDs3BPNBPhvshMula/xDg97m3jnN0QAHfQRImM+/fPNf8RXmDqsr2gYv8WIIVEsApKImRtTEdCJWPzKavw2OY2B1NjtjMnDT1ZhiDGNvGPAxxoigQTxWvm4roX1WZXNTJ+DSIvum7ozB7ljShaQoHcQI/rx7XJsFf7tR9NIxEVAhx2X94tcjzA6cJmc/pT12MYGIITO6mHCl2ISL2JdlOBlTcfEXy1Pf+5o5BdKwccfkGsqcMWImE5fv0R3SdhFQMl192x/2diMnrL9YuF2z/LL9/fMkI/JqC6JynBkzx7WVWo9Yvx3CBgRm8PkjKBMqSUxC8Xyz8bSOE+5bAJq/pKMzNLG2sMSDN0ZZRVyWXKd1u+0W1UfTsU+mwRo5vJV1Opv8LUbulLaMsxGz1cq3FwOTrj3p8EaEnL0mQlPiiZOCtWscyK9rDCz2qvulgxSvoya6BC65Rn+/KI8gz8+NyrNlZRlEYV9aVKcL3HhBhQ3+EldAljyujei6/O6r21StXVP61qLolro6LWjnFAOHT0hEJfJhSMmWkT8InPEEFlTkFmbgRvVrS3KWbEdYI0aMobZRbqCDFu8TW9eyLTHLLOX/BYhLD6IYPLTPC+/01s8kzPssHFn1qSliDguRhBHe+nPMRHeantkJPVhb0ic0WRue5fKDnboV8tXQVOlbDQwf4ceOFz0QkxskuHEu2Jnck1KjdT5WffCKE9snbAm2rqiT3wRA094frazOm1ifU1iviUnPVVjSvrr2j0fUzEtV6ZMmwxNFSyp2SazStVZibqcsjJ/b4Y108dRpYq1oaIVqxiSFvaU3KMDrdZ5fv3o98LYqiXdoZgiqUWgg7XiPC+vw1Pcy11td3L7zGkpWWxXJoWju3Tv1chwvfyRkW4Mf0/kKAJtQWtXiRnmYat3bvdnjTYv2KED0Ye7U1ynm6KV6o/jlyjUKe4jKa7mSxs9iVu5W6pDd+/ZQ1b3EwFG9ZUmelXoFu5Wd9JCe3wQ5gYcNc4Wguyd1kuHWq/AhY8ePNj2a/y7q+vqVr8b9+v2hw+3/xr+2erE0KK5n0b8AsWNn/U3bvuSpsrtxJO2u4z3nn9DCAtpfA0/Ws2Pzo7m54RcF8VMhBYNhRXB7fHU+ZGpprG//ZE8mbz/15gF0+vuCQLCew8g/bbWqoyylp5KV7y35swx4kVm/KVmPDeC2FmQOkfKyNdk55fYzGg0PLoFbgW4zLLxWga+lqNY8f/xt45R14lC/8gF2ZD7wi8NzHjnQOuVQ1DyQPoAlrstO0iDqDi1vrbQwv14NuHMzqbqBYzDh0IjqOrUBEz9TU4i11JZlFhfKKbrV1dbTk2gyYsQ94m1tjClvlhEGnZYTF9PoJevWizz6HpxYUJ9ZZGVm5jzDaZOSKWqIwRbt8UIqPrsbMI5+2OYc/MrNF3wQbsAfQvkG6nfovYeTb/voOv2HW2XZC80YK0JR1Vz9/i/bfBo+0WrwABG8TJtW5P+f4i57ftFcMb7VhMYxKue4edld/17Tr5wE49CKzRI92q6oFiYKYTiB5kPIEGROrggdQFQvoqcvHxwe3CIsf09WcqZ2dWUF26J4GnJbdLNXkpbSGQbikslA4/pdMarE8+0S01hePWC9naQd8Yea/oCdsGiBKcjrWDoc1ZczJfiixW4M+JkVk/KT/drptsRpJ7ngoqp3KF19X9Er2l5Eqlg3ziXdz5a+W58dHU5wzGKIGH3xtyN83lUSLhVuOH17GhROOc4A87cmvsa40ofWcOn1zXKGrqL7myqMQ5Pbh3pZjgaq1TRwkwb0iIN2yaATCvSIA3HLh9n1O3cu/TP+ybu+Yq4T1nChvMRpx+9hTerVTV0F3IGWnsZbnLYf8IMG5244rLcWmIiSLBvzN34wgvbn01Qf12qD32XFrOMSJ9m2p2Wo9bllXjb7DqnfcOW7x1aQwaXwCqxAO/PqfPr/hZsrKjJbipOESn/c3LaZ2lDm5P8RlWHxCCrD/XEKXLFJpmkteMXiibozGDey7EgNt928jNybSnZWp6H4sIPfccORZ8hJvdn6H6pg7GhXbuPVkf16UcXDbys+hQtyyucnniaurNoVrduO62KqMx4pqXSTCqIxexZiobOOHMfu5Hi+EMYrSbeTVz4PCw4UEh9b/XFdJWxSpMxY1KbKfXjs6JVAnPn7PW2o7Gsq7vOHQtvT/SGYlTgvEGlkT+wpZuUlwOxldA0njsjF+JfMY3tGNthfOuSHIJ/a/lRyb83sfLVanU4LS9BjbaB3Ki2gRpsAIK2gbwAAP8BAHQOPCAPda6Zh1U4AQq3fvHOxUjJv7EoPwBeKuMMwEfTuH763XfNqd4ksCkAgm85hnVvICF5ZNzcnqvjgfG+dXqXG10wjC/XaJtlVjlCAbK60huTTijvlKC891cvXwXRGhR0tt3aJKd3xF3h7R/mLUm3n5y+907pxbP6yqFuNN7hM+ss9/6qVv/QbrpOI1n+bD/4V51U4WATPDfYvcfpLHDpQpBbiE+WBxmX27/KcO4ZrQOZbyp3xZmbcXaXnNt7Tm8dDZ4vJ3PtwR6yCjC2TkR5qmHivEZI1yQt37msLNPIfiaaFXtdx3t6AVZTJnH/xryomXPcqJLseSre02ka+wBy8LJPmOVu97Uz4sLQ0oSourEXoa/0/AXVGc6vCvlSG9CP9b0lezsD6j2FfaTrX1elQC1/W4OBq3ULcxuGvW6eRQHjGhTSEgCXABYWJZcWVsKeXdgy6UWzrl44IOe/hWyl8O4khoMbeTb0mGGeXm2ma9VPaNzoXvedVtAcu6FNt/lB7mwWf1yvHu2sqam+ZpbIrbptrz5CbR5X1m+GPkVGjLhWW+UPP0ujdFfq0SXDURpGbmp25bRcMnrpKKlP+ZTIXUpX6am9AS59ull58ga9ZIaNbgcvOMrOe9Yq7lxwGpQTvCfUpkc34TKVLsgn6kqj/LfAzo3bjP6kPF3+oF4L"
)


FONT_FACE_CSS = (
    "@font-face{font-family:'Cinzel';font-style:normal;font-weight:600;font-display:swap;"
    "src:url(data:font/woff2;base64," + FONT_CINZEL_B64 + ") format('woff2')}"
)


JS = r"""
const $=id=>document.getElementById(id);
const FAV_KEY='ffxiv_ss_favs_v1',FAV_FILES_KEY='ffxiv_ss_favfiles_v1',FAV_SAVED_KEY='ffxiv_ss_favsaved_v1',PREFS_KEY='ffxiv_ss_prefs_v3';
const MONTHS=['January','February','March','April','May','June','July','August','September','October','November','December'];
const WEEKDAYS=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
const MON3=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const SRCS=['local','backup'];
const SRC_LABEL={local:LABELS[0],backup:LABELS[1]};
const MEDIA_REDUCE=!!(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches);
const HAS_ANIM=!!(window.Element&&Element.prototype.animate);
let REDUCE=MEDIA_REDUCE||!HAS_ANIM,LITE=false;
function setLite(enabled){
  LITE=!!enabled;
  REDUCE=MEDIA_REDUCE||LITE||!HAS_ANIM;
  document.body.classList.toggle('lite',LITE);
  const checkbox=$('flite');if(checkbox)checkbox.checked=LITE;
}
const IS_MAC=/Mac|iPhone|iPad|iPod/.test(navigator.platform||navigator.userAgent||'');
const getFullscreenElement=()=>document.fullscreenElement||document.webkitFullscreenElement;
/* censor the user-name part of file names like "USERNAME 02_06_2021 17_10_26.png" (never the game's own names) */
function maskName(name){
  const match=/^(.+?)( \d{2}_\d{2}_\d{4} \d{2}_\d{2}_\d{2}(?: \(\d+\))?\.\w+)$/.exec(name)||/^(.+?)([ _T-]+\d{4}-\d{2}-\d{2}[ _T-]\d{2}[-_.]\d{2}[-_.]\d{2}.*)$/.exec(name);
  if(!match||/^(final\s*fantasy|ffxiv)/i.test(match[1]))return name;
  return '\u2022\u2022\u2022'+match[2];
}
/* accent- and case-insensitive text for searching (macOS stores \u00ea as two characters, keyboards type one) */
const fold=text=>String(text).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
function clearElement(element){while(element.firstChild)element.removeChild(element.firstChild);}
/* hide the OS user name in anything shown on screen (screenshots you share stay private) */
function maskPath(path){
  return String(path||'').replace(/^([A-Za-z]:[\\\/]+Users[\\\/]+)[^\\\/]+/i,'$1\u2022\u2022\u2022').replace(/^(\/(?:home|Users)\/)[^\/]+/,'$1\u2022\u2022\u2022');
}
const EASE='cubic-bezier(.22,.8,.2,1)';
const pad2=num=>num<10?'0'+num:''+num;
const esc=text=>String(text).replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const clamp=(value,min,max)=>Math.min(max,Math.max(min,value));
function getStored(key){try{return localStorage.getItem(key);}catch(e){return null;}}
function setStored(key,value){try{localStorage.setItem(key,value);}catch(e){}}

/* ---------- data ---------- */
/* One entry per screenshot. Fields:
   k  key used for favourites      rel  path inside its folder      n  file name      sub  sub-folder
   t  time taken (ms, or null)     d  date as YYYY-MM-DD           h  label shown on the card, e.g. "03 May 2022 \u00b7 16:04"
   s  0 = main folder, 1 = backup  fd 1 if the date came from the file's modified date     th  1 if a small preview exists
   pt [patch, expansion, patch name] it was taken in, or null       p  lower-case text the search looks in */
const SHOTS=RAW.map((row,i)=>{
  const time=row[2],rel=row[1],slash=rel.lastIndexOf('/'),name=rel.slice(slash+1),flags=row[4]|0;
  let isoDate='',label=maskName(name);
  if(time){
    const date=new Date(time);
    isoDate=date.getUTCFullYear()+'-'+pad2(date.getUTCMonth()+1)+'-'+pad2(date.getUTCDate());
    label=pad2(date.getUTCDate())+' '+MON3[date.getUTCMonth()]+' '+date.getUTCFullYear()+' \u00b7 '+pad2(date.getUTCHours())+':'+pad2(date.getUTCMinutes());
  }
  return {k:row[0],rel:rel,n:name,sub:slash>=0?rel.slice(0,slash):'',t:time,s:row[3],d:isoDate,h:label,p:null,th:flags&1,fd:(flags&2)?1:0,pt:(row[5]!==undefined&&PATCHES[row[5]])||null};
});
/* patch the screenshot was taken in: pt = [patch number, expansion, patch name] */
function patchLine(shot){const patch=shot.pt;return patch?'Patch '+patch[0]+' \u00b7 '+patch[2]+(patch[1]!==patch[2]?' \u00b7 '+patch[1]:''):'';}
const HAS_XLOGOS=Object.keys(XLOGOS).length>0,HAS_PATCHES=PATCHES.length>0;
const DAYSET=[new Set(),new Set()];
SHOTS.forEach(shot=>{if(shot.d)DAYSET[shot.s].add(shot.d);});
function imgSrc(shot){return IS_SERVED?'/img/'+shot.k:PFX[shot.s]+shot.rel.split('/').map(encodeURIComponent).join('/');}
function thumbSrc(shot){return IS_SERVED?'/thumb/'+shot.k:THUMB_DIR+'/'+shot.k+'.jpg';}
function cardSrc(shot){return shot.th?thumbSrc(shot):imgSrc(shot);}   /* small cached preview when available, original otherwise */
function searchText(shot){
  if(shot.p===null){
    let hms='';
    if(shot.t){const date=new Date(shot.t);hms=' '+pad2(date.getUTCHours())+':'+pad2(date.getUTCMinutes())+':'+pad2(date.getUTCSeconds());}
    shot.p=fold(shot.rel+' '+shot.h+hms+' '+shot.d+(shot.pt?' patch '+shot.pt[0]+' '+shot.pt[0].split('.')[0]+'.x '+shot.pt[1]+' '+shot.pt[2]:''));
  }
  return shot.p;
}

/* ---------- state ---------- */
let curSource='local',curTab='all';
let curIndex=0,lightboxList=[],fromImm=false,isAuto=false,slideshowTimer=null,resetZoom=null,zoomLevel=1;
let FAV=new Set();
try{FAV=new Set(JSON.parse(getStored(FAV_KEY)||'[]'));}catch(e){}
let savedFavs=new Set();         // the favourites as they were when last saved to, or loaded from, a file
try{savedFavs=new Set(JSON.parse(getStored(FAV_SAVED_KEY)||'[]'));}catch(e){/* nothing saved yet */}
let immersionAutoRotate=true,immersionInspect=true,immersionSeconds=8,immersionCount=12,immersionSavedScroll=0;
let immersionPool=[],immersionQueue=[],immersionPanels=[],immersionErrors=0,immersionIdleTimer=null;

/* ---------- overlays ---------- */
const OVS=['mod','pmod','hmod','immersion'];
function syncLock(){document.body.classList.toggle('lock',OVS.some(id=>!$(id).classList.contains('hid')));}
function showOverlay(id){$(id).classList.remove('hid');syncLock();}
function hideOverlay(id){$(id).classList.add('hid');syncLock();}

function toast(msg,bad,ms){
  let box=$('toast');
  if(!box){box=document.createElement('div');box.id='toast';box.setAttribute('role','status');document.body.appendChild(box);}
  box.textContent=msg;
  box.className=bad?'bad':'';
  void box.offsetWidth;
  box.classList.add('show');
  clearTimeout(box._t);
  box._t=setTimeout(()=>box.classList.remove('show'),ms||(bad?5200:3000));
}

/* ---------- prefs ---------- */
function clampCols(value){const num=parseInt(value,10);return Number.isNaN(num)?3:clamp(num,1,10);}
function savePrefs(){
  setStored(PREFS_KEY,JSON.stringify({sort:$('fsort').value,cols:clampCols($('fsize').value),imgSecs:immersionSeconds,imInspect:immersionInspect,source:curSource,groups:{month:$('gmonth').checked,patch:$('gpatch').checked},lite:LITE}));
}

/* ---------- animated numbers ---------- */
let firstApply=true;
function setNum(element,target){
  if(!element)return;
  target=+target||0;
  const from=parseInt(element.textContent.replace(/\D/g,''),10);
  cancelAnimationFrame(element._r);
  if(REDUCE||firstApply||isNaN(from)||from===target){element.textContent=target.toLocaleString();return;}
  const startTime=performance.now(),dur=560;
  const step=now=>{
    const progress=Math.min(1,(now-startTime)/dur),eased=1-Math.pow(1-progress,3);
    element.textContent=Math.round(from+(target-from)*eased).toLocaleString();
    if(progress<1)element._r=requestAnimationFrame(step);
  };
  element._r=requestAnimationFrame(step);
}

/* ---------- sliding indicators for segmented controls ---------- */
function moveIndicator(wrap){
  const box=typeof wrap==='string'?$(wrap):wrap;
  if(!box)return;
  const ind=box.querySelector('.ind'),active=box.querySelector('button.act');
  if(!ind||!active||!active.offsetWidth)return;
  ind.style.width=active.offsetWidth+'px';
  ind.style.height=active.offsetHeight+'px';
  ind.style.transform='translate('+active.offsetLeft+'px,'+active.offsetTop+'px)';
  if(!ind.classList.contains('ready')){void ind.offsetWidth;ind.classList.add('ready');}
}
function moveAllIndicators(){['src-switch','view-tabs','pslot-sw'].forEach(moveIndicator);}

/* ---------- Eorzea time ---------- */
/* 1 Eorzean hour = 175 real seconds, so ET runs at 3600/175 = 144/7 times real time. One Eorzean MINUTE is only
   ~2.92 real seconds, so a 1-second poll could show the old minute for up to a third of one. Instead of polling,
   each tick schedules the next one for the exact moment the next Eorzean minute starts. */
const ET_RATE=144/7;
let etLast='',etTimer=0;
function tickEorzeaTime(){
  const now=Date.now()*ET_RATE;
  const eorzeaMs=now%86400000;
  const hour=Math.floor(eorzeaMs/3600000),minute=Math.floor(eorzeaMs%3600000/60000);
  const txt=pad2(hour)+':'+pad2(minute);
  if(txt!==etLast){
    etLast=txt;
    const cells=$('et-time').children;            /* 4 fixed-width digit cells + colon: the box never changes size */
    cells[0].textContent=txt.charAt(0);cells[1].textContent=txt.charAt(1);cells[3].textContent=txt.charAt(3);cells[4].textContent=txt.charAt(4);
    $('et-pill').classList.toggle('night',!(hour>=6&&hour<18));
  }
  clearTimeout(etTimer);
  const wait=(60000-now%60000)/ET_RATE;        /* real ms until the next Eorzean minute begins */
  etTimer=setTimeout(tickEorzeaTime,Math.max(20,Math.ceil(wait)+3));
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)tickEorzeaTime();});

/* ---------- themes ---------- */
const THEME_KEY='ffxiv_ss_theme_v1';
let curTheme='dawn';
function setTheme(id,quiet,noSave){
  const theme=THEMES_META.find(entry=>entry[0]===id)||THEMES_META[0];
  curTheme=theme[0];
  const root=document.documentElement;
  root.setAttribute('data-theme',curTheme);
  root.classList.toggle('ff',curTheme!=='dawn');
  const metaTag=document.querySelector("meta[name='theme-color']");
  if(metaTag)metaTag.setAttribute('content',theme[2]);
  document.querySelectorAll('.tchip').forEach(chip=>{
    const isActive=chip.getAttribute('data-t')===curTheme;
    chip.classList.toggle('act',isActive);
    chip.setAttribute('aria-pressed',isActive?'true':'false');
  });
  if(!noSave)setStored(THEME_KEY,curTheme);       /* booting must never overwrite what the user saved */
  requestAnimationFrame(()=>{moveAllIndicators();setTimeout(moveAllIndicators,60);});   /* tab widths differ between themes */
  if(!quiet)toast('Theme: '+theme[1]);
}
let themeEffectRunning=false,themeEffectPending=null,themeEffectToken=0;
/* choosing a theme: the new look is revealed by a soft circle of crystal light growing from the chip you clicked.
   Clicks made mid-effect are remembered (the last one wins) and played right after, so every click gets its own effect. */
function pickTheme(id,event){
  let x=innerWidth/2,y=innerHeight/2;
  const element=event&&event.currentTarget;
  if(element&&element.getBoundingClientRect){const rect=element.getBoundingClientRect();x=rect.left+rect.width/2;y=rect.top+rect.height/2;}
  if(REDUCE||LITE){if(id!==curTheme)setTheme(id);return;}
  const job={id:id,x:x,y:y};
  if(themeEffectRunning){themeEffectPending=job;return;}
  if(id===curTheme)return;
  startThemeEffect(job);
}
function startThemeEffect(job){
  themeEffectRunning=true;const tok=++themeEffectToken;
  const root=document.documentElement,fxLayer=$('tfx');
  const radius=Math.ceil(Math.hypot(Math.max(job.x,innerWidth-job.x),Math.max(job.y,innerHeight-job.y)))+300;
  root.style.setProperty('--fx-x',job.x+'px');root.style.setProperty('--fx-y',job.y+'px');root.style.setProperty('--fx-R',radius+'px');
  const useViewTransition=typeof document.startViewTransition==='function';
  fxLayer.classList.remove('go','vt');void fxLayer.offsetWidth;
  fxLayer.classList.add('go');if(useViewTransition)fxLayer.classList.add('vt');
  fxLayer.querySelectorAll('.tf-sp').forEach(spark=>spark.remove());
  for(let i=0;i<34;i++){                      /* motes of crystal light drifting up from the wave front */
    const spark=document.createElement('i');spark.className='tf-sp';
    const angle=Math.random()*6.283,distance=radius*(.12+Math.random()*.68);
    spark.style.left=(job.x+Math.cos(angle)*distance)+'px';spark.style.top=(job.y+Math.sin(angle)*distance)+'px';
    spark.style.width=spark.style.height=(5+Math.random()*7)+'px';
    fxLayer.appendChild(spark);
    spark.animate([{opacity:0,transform:'translateY(0) rotate(45deg) scale(.2)'},{opacity:1,transform:'translateY(-30px) rotate(45deg) scale(1)',offset:.3},
               {opacity:0,transform:'translateY(-'+(70+Math.random()*90)+'px) rotate(45deg) scale(.4)'}],
              {duration:675+Math.random()*375,delay:75+(distance/radius)*260+Math.random()*190,fill:'both',easing:'ease-out'});
  }
  const done=()=>{
    if(tok!==themeEffectToken)return;
    fxLayer.classList.remove('go','vt');fxLayer.querySelectorAll('.tf-sp').forEach(spark=>spark.remove());themeEffectRunning=false;
    const pending=themeEffectPending;themeEffectPending=null;
    if(pending&&pending.id!==curTheme)startThemeEffect(pending);
  };
  if(useViewTransition){
    let transition;
    try{
      transition=document.startViewTransition(()=>{setTheme(job.id);moveAllIndicators();});   /* sync: the page doesn't paint (or run rAF) until this returns */
    }catch(e){setTheme(job.id);setTimeout(done,900);return;}
    transition.finished.then(done,done);
    setTimeout(done,2200);
  }else{
    setTimeout(()=>{if(tok===themeEffectToken)setTheme(job.id);},225);
    setTimeout(done,900);
  }
}
/* while a view transition runs the browser treats the page as one flat picture, so clicks land on <html>, not on the chip.
   Catch those clicks and hand them to the chip under the pointer, so rapid-fire picks always register. */
document.addEventListener('click',e=>{
  if(!themeEffectRunning||(e.target.closest&&e.target.closest('.tchip')))return;
  const chip=[...document.querySelectorAll('.tchip')].find(candidate=>{const rect=candidate.getBoundingClientRect();return rect.width&&e.clientX>=rect.left&&e.clientX<=rect.right&&e.clientY>=rect.top&&e.clientY<=rect.bottom;});
  if(chip){e.stopPropagation();e.preventDefault();pickTheme(chip.getAttribute('data-t'),{currentTarget:chip});}
},true);
function openThemePop(){
  closeFilterPop();
  $('tpop').classList.remove('hid');$('itheme').classList.add('act');
}
function closeThemePop(){
  if(!$('tpop').classList.contains('hid')){
    $('tpop').classList.add('hid');
    $('itheme').classList.remove('act');
  }
}
function toggleThemePop(e){
  if(e)e.stopPropagation();
  if($('tpop').classList.contains('hid'))openThemePop();else closeThemePop();
}

/* ---------- favourites ---------- */
let CARDS=[],KEYMAP=new Map();
function saveFav(){setStored(FAV_KEY,JSON.stringify([...FAV]));}
function favCount(){
  const sourceIdx=SRCS.indexOf(curSource);let count=0;
  for(let i=0;i<SHOTS.length;i++){if(SHOTS[i].s===sourceIdx&&FAV.has(SHOTS[i].k))count++;}
  return count;
}
function updateFavCount(){setNum($('fav-count'),favCount());updateSaveReminder();}
/* how many favourites were added or removed since the last save to a file (or load from one) */
function unsavedChanges(){
  let changes=0;
  FAV.forEach(key=>{if(!savedFavs.has(key))changes++;});
  savedFavs.forEach(key=>{if(!FAV.has(key))changes++;});
  return changes;
}
function rememberSaved(keys){
  savedFavs=new Set(keys);
  setStored(FAV_SAVED_KEY,JSON.stringify([...savedFavs]));
  KEYMAP.forEach((card,key)=>paintFav(card,FAV.has(key)));
  updateSaveReminder();
}
function updateSaveReminder(){
  const changes=unsavedChanges();
  $('fav-unsaved').textContent=changes?changes.toLocaleString()+' change'+(changes===1?'':'s')+' not saved to a file yet':'';
  $('fav-save').classList.toggle('act',changes>0);
  $('tab-fav').classList.toggle('unsaved',changes>0);
}
function paintFav(card,isFav){
  const button=card.querySelector('.fav-btn');
  if(!button)return;
  button.classList.toggle('fav',isFav);
  button.setAttribute('aria-pressed',isFav?'true':'false');
  /* a faint marker on the heart when it differs from the saved favourites file: filled dot = added since, ring = removed since */
  const differs=savedFavs.has(card.dataset.k)!==isFav;
  button.classList.toggle('unsaved-add',differs&&isFav);
  button.classList.toggle('unsaved-rm',differs&&!isFav);
  button.title=differs?(isFav?'Favourite (not in your saved file yet)':'Removed since you last saved'):'Favourite';
  return button;
}
function toggleFav(key){
  const isFav=!FAV.has(key);
  if(isFav)FAV.add(key);else FAV.delete(key);
  saveFav();
  const card=KEYMAP.get(key);
  if(card){
    const button=paintFav(card,isFav);
    if(button){
      const kind=isFav?'pop':'unpop';
      button.classList.remove('pop','unpop');void button.offsetWidth;button.classList.add(kind);
      setTimeout(()=>button.classList.remove(kind),700);
    }
  }
  updateFavCount();
  updateModalFavButton();
  if(curTab==='fav')applyFilters();
}
function toggleModalFav(){const shot=SHOTS[curIndex];if(shot)toggleFav(shot.k);}
function updateModalFavButton(){
  const shot=SHOTS[curIndex],favBtn=$('mfav');
  if(!shot||!favBtn)return;
  const isFav=FAV.has(shot.k);
  favBtn.classList.toggle('fav-on',isFav);
  $('mfav-lbl').classList.toggle('is-on',isFav);
}

/* ---------- back up and restore favourites ----------
   Favourites live in this browser only, so they can be saved to a small file and loaded back later
   (new browser, cleared site data, or screenshots moved to another folder).
   Each entry keeps the screenshot's id and its file name: on loading, the id is used if that screenshot
   is here, otherwise the file name, which is what lets favourites survive a folder move. */
function saveFavouritesFile(){
  const byKey=new Map(SHOTS.map(shot=>[shot.k,shot]));
  const list=[...FAV].map(key=>{const shot=byKey.get(key);return shot?{k:key,n:shot.n}:{k:key};});
  if(!list.length&&!unsavedChanges()){toast('No favourites to save yet');return;}
  const now=new Date(),stamp=now.getFullYear()+'-'+pad2(now.getMonth()+1)+'-'+pad2(now.getDate());
  downloadText(JSON.stringify({app:'ffxiv-screenshot-viewer',format:1,favourites:list},null,1),'ffxiv_favourites_'+stamp+'.json');
  rememberSaved(FAV);
  toast('Saved '+list.length.toLocaleString()+' favourite'+(list.length===1?'':'s'));
}
/* Adds a list of saved favourites to the current ones; returns how many were new and how many were found by file name. */
function mergeFavourites(entries){
  const byKey=new Set(SHOTS.map(shot=>shot.k)),byName=new Map();
  SHOTS.forEach(shot=>{if(!byName.has(shot.n))byName.set(shot.n,[]);byName.get(shot.n).push(shot.k);});
  const before=FAV.size,fromFile=new Set(savedFavs);
  let byFileName=0;
  entries.forEach(entry=>{
    if(!entry||typeof entry.k!=='string')return;
    if(byKey.has(entry.k)){FAV.add(entry.k);fromFile.add(entry.k);}
    else if(entry.n&&byName.has(entry.n)){byName.get(entry.n).forEach(key=>{FAV.add(key);fromFile.add(key);});byFileName++;}
    else{FAV.add(entry.k);fromFile.add(entry.k);}   // not found right now; kept in case the file comes back
  });
  saveFav();
  rememberSaved(fromFile);
  KEYMAP.forEach((card,key)=>paintFav(card,FAV.has(key)));
  updateFavCount();updateModalFavButton();
  if(curTab==='fav')applyFilters();
  return {added:FAV.size-before,byFileName:byFileName};
}
function favouritesSummary(total,result){
  return total.toLocaleString()+' favourite'+(total===1?'':'s')+' ('+result.added.toLocaleString()+' new'+(result.byFileName?', '+result.byFileName.toLocaleString()+' found by file name':'')+')';
}
function loadFavouritesFile(input){
  const file=input.files&&input.files[0];
  input.value='';
  if(!file)return;
  const reader=new FileReader();
  reader.onload=()=>{
    let entries=null;
    try{
      const data=JSON.parse(reader.result);
      if(data&&data.app==='ffxiv-screenshot-viewer'&&Array.isArray(data.favourites))entries=data.favourites;
    }catch(e){/* not JSON at all */}
    if(!entries){toast('That file is not a favourites file from this viewer',true);return;}
    toast('Loaded '+favouritesSummary(entries.length,mergeFavourites(entries)));
  };
  reader.onerror=()=>toast('Could not read that file',true);
  reader.readAsText(file);
}
/* The script looks for the newest saved favourites file each time it runs and puts it in FAV_FILE.
   Each file is added once per browser (its id is remembered), so favourites you remove later stay removed. */
function autoLoadFavourites(){
  if(!FAV_FILE)return;
  let done=[];
  try{done=JSON.parse(getStored(FAV_FILES_KEY)||'[]');}catch(e){/* no readable list: treat the file as new */}
  if(done.indexOf(FAV_FILE.id)>=0)return;
  const result=mergeFavourites(FAV_FILE.favourites);
  done.push(FAV_FILE.id);
  setStored(FAV_FILES_KEY,JSON.stringify(done.slice(-20)));
  toast('Loaded '+favouritesSummary(FAV_FILE.favourites.length,result)+' from '+FAV_FILE.name,false,8000);   // longer than usual, as nobody asked for this one
}

/* ---------- grid ---------- */
let domIdx=[],visIdx=[],visSet=new Set(),seps=[],shownSeps=new Set(),flipAnims=[],rndOrder=null;
const sortCache={};

/* the date shown in a card footer: "20 Dec 2026" + " · 12:00" (the time is hidden first when cards get narrow) */
function cardDateHtml(shot){
  const cut=shot.h.indexOf(' \u00b7 '),note=shot.fd?' fd" title="Date taken from the file\'s modified date':'';
  const text=cut<0?esc(shot.h):'<span class="dd">'+esc(shot.h.slice(0,cut))+'</span><span class="tt">'+esc(shot.h.slice(cut))+'</span>';
  return '<span class="ss-subdate'+note+'">'+text+'</span>';
}
function cardFootHtml(shot){
  const patch=shot.pt?'<span class="ss-patch" title="'+esc(patchLine(shot))+'">'+esc(shot.pt[0])+'</span>':'';
  const fav='<button type="button" class="fav-btn" aria-pressed="false" aria-label="Toggle favourite" title="Favourite"><i class="fav-mark"></i></button>';
  return '<div class="ss-foot" title="'+esc(shot.h)+'">'+cardDateHtml(shot)+patch+fav+'</div>';
}
function cardInnerHtml(shot){
  return '<div class="ss-med" role="button" tabindex="0" aria-label="Open '+esc(maskName(shot.n))+'"><img loading="lazy" decoding="async" alt="" src="'+cardSrc(shot)+'"></div>'
    +cardFootHtml(shot);
}
/* Cards start out empty and are filled in as they come near the screen (see fillNearViewport), so a folder
   of thousands of screenshots doesn't mean tens of thousands of page elements up front. */
function fillCard(card){
  if(card.firstChild)return;
  const shot=SHOTS[+card.dataset.i];
  card.innerHTML=cardInnerHtml(shot);
  if(FAV.has(shot.k)||savedFavs.has(shot.k))paintFav(card,FAV.has(shot.k));
}
function fillNearViewport(){
  cardsNearViewport(visIdx,window.innerHeight,800).forEach(pair=>fillCard(pair[0]));
}
function buildGrid(){
  const out=new Array(SHOTS.length);
  for(let i=0;i<SHOTS.length;i++)out[i]='<article class="ss-card" data-i="'+i+'" data-k="'+SHOTS[i].k+'"></article>';
  const grid=$('grid');
  grid.innerHTML=out.join('');
  CARDS=Array.from(grid.children);
  CARDS.forEach(card=>KEYMAP.set(card.dataset.k,card));
  domIdx=SHOTS.map((_,i)=>i);
  visIdx=domIdx.slice();
  visSet=new Set(visIdx);
}

$('grid').addEventListener('load',e=>{if(e.target.tagName==='IMG')e.target.classList.add('ld');},true);
$('grid').addEventListener('error',e=>{
  const img=e.target;
  if(img.tagName!=='IMG')return;
  const card=img.closest('.ss-card'),shot=card&&SHOTS[+card.dataset.i];
  if(shot&&shot.th&&!img.dataset.fb){img.dataset.fb='1';img.src=imgSrc(shot);return;}   /* preview missing -> fall back to the original */
  img.classList.add('ld','bad');
},true);
$('grid').addEventListener('click',e=>{
  const card=e.target.closest('.ss-card');
  if(!card)return;
  if(e.target.closest('.fav-btn')){toggleFav(card.dataset.k);return;}
  if(e.target.closest('.ss-med'))openFromGrid(+card.dataset.i);
});
$('grid').addEventListener('keydown',e=>{
  if((e.key==='Enter'||e.key===' ')&&e.target.classList&&e.target.classList.contains('ss-med')){
    e.preventDefault();
    const card=e.target.closest('.ss-card');
    if(card)openFromGrid(+card.dataset.i);
  }
});

function shuffle(arr){
  for(let i=arr.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[arr[i],arr[j]]=[arr[j],arr[i]];}
  return arr;
}
function sortedIndexes(mode){
  if(mode==='rnd'){
    if(!rndOrder||rndOrder.length!==SHOTS.length)rndOrder=shuffle(SHOTS.map((_,i)=>i));
    return rndOrder;
  }
  if(!sortCache[mode]){
    const order=SHOTS.map((_,i)=>i),old=mode==='old';
    order.sort((idxA,idxB)=>{
      const timeA=SHOTS[idxA].t,timeB=SHOTS[idxB].t;
      if(!timeA!==!timeB)return timeA?-1:1;          // undated captures always last
      const diff=timeB-timeA;
      return (old?-diff:diff)||idxA-idxB;
    });
    sortCache[mode]=order;
  }
  return sortCache[mode];
}
function reorderGrid(order){
  let same=order.length===domIdx.length;
  if(same){for(let pos=0;pos<order.length;pos++){if(order[pos]!==domIdx[pos]){same=false;break;}}}
  if(same)return;
  const frag=document.createDocumentFragment();
  for(let pos=0;pos<order.length;pos++)frag.appendChild(CARDS[order[pos]]);
  $('grid').appendChild(frag);
  domIdx=order.slice();
}
/* ---------- search ----------
   Every word is understood by what it looks like, so no special syntax is needed:
     7.58 / 2.0b -> that patch      6.x -> a whole expansion      7.5x -> every 7.5x patch
     december, dec, 2024, 20, sunday, 10:30 -> month, year, day of month, weekday, time
     anything else -> file name, expansion name, patch name
   ,  separates filters and ALL of them must match       "endwalker, december"
   or (or |) inside a filter means either                "heavensward or stormblood, 2019"
   -  (or "not") in front of a filter leaves it out      "-december"
   to / - between two patches or two years is a range    "6.0 to 6.5", "2019 to 2021", "EW to DT"
   after / before a patch or year                        "after 6.3", "before 2020"
   since / until: the same, but the patch or year counts "since 6.3", "until 2020"                    */
const MONTHS_L=MONTHS.map(text=>text.toLowerCase()),WEEKDAYS_L=WEEKDAYS.map(text=>text.toLowerCase());
/* common abbreviations of the expansion names */
const EXP_ALIAS=new Map([['arr','A Realm Reborn'],['hw','Heavensward'],['sb','Stormblood'],['stb','Stormblood'],['shb','Shadowbringers'],['ew','Endwalker'],['dt','Dawntrail'],['ec','Evercold']]);
const WORD_TYPES=new Map();       // a word's type never changes, so it is worked out once
function wordType(word){
  let kind=WORD_TYPES.get(word);
  if(kind===undefined){kind=classifyWord(word);WORD_TYPES.set(word,kind);}
  return kind;
}
function classifyWord(word){
  if(word.indexOf('pr:')===0)return 'prange';                // a patch range, made by collapseRanges()
  if(word.indexOf('yr:')===0)return 'yrange';                // a year range, made by collapseRanges()
  if(/^\d+\.x?$/.test(word))return 'exp';                    // 6.x  (or "6.")
  if(/^\d+\.\d+x$/.test(word))return 'prefix';               // 7.5x
  if(/^\d+\.\d+[a-z]?$/.test(word))return 'patch';           // 7.58, 2.0b
  if(EXP_ALIAS.has(word))return 'alias';                     // ARR, HW, StB, ShB, EW, DT, EC
  if(/^\d{1,2}:\d{2}(:\d{2})?$/.test(word))return 'time';
  if(/^(19|20)\d\d$/.test(word))return 'year';
  if(word.length>=3&&MONTHS_L.some(name=>name.indexOf(word)===0))return 'month';
  if(word.length>=3&&WEEKDAYS_L.some(name=>name.indexOf(word)===0))return 'weekday';
  if(/^(0?[1-9]|[12]\d|3[01])$/.test(word))return 'day';
  return 'text';
}
function shotDateParts(shot){
  if(!shot.qi){
    const date=shot.t?new Date(shot.t):null;
    shot.qi={mon:date?date.getUTCMonth():-1,wd:date?date.getUTCDay():-1,dom:date?date.getUTCDate():0,yr:shot.d?shot.d.slice(0,4):'',
      time:date?pad2(date.getUTCHours())+':'+pad2(date.getUTCMinutes())+':'+pad2(date.getUTCSeconds()):''};
  }
  return shot.qi;
}
/* ---- ranges: "6.0 to 6.5", "2022 to 2024", "after 6.3", "before 7.0" ----
   A range is turned into one internal word, "pr:<first>:<last>:<label>" for patches (positions in PATCHES)
   or "yr:<first>:<last>:<label>" for years, so everything after parsing treats it like any other word. */
const PATCH_POS=new Map(PATCHES.map((patch,pos)=>[String(patch[0]).toLowerCase(),pos]));
const patchPos=shot=>{if(shot.pi===undefined)shot.pi=shot.pt?PATCH_POS.get(String(shot.pt[0]).toLowerCase()):-1;return shot.pi;};
const rangeBounds=word=>{const parts=word.split(':');return [+parts[1],+parts[2]];};
const rangeLabel=word=>word.split(':').slice(3).join(':').replace(/_/g,' ');
function patchSpan(word){          // first and last position in PATCHES that a patch word covers, or null
  if(!/^(exp|prefix|patch|alias)$/.test(wordType(word)))return null;
  let first=-1,last=-1;
  PATCHES.forEach((patch,pos)=>{if(slotWord(word,{},{p:patch},'row')){if(first<0)first=pos;last=pos;}});
  return first<0?null:[first,last];
}
const yearSpan=word=>wordType(word)==='year'?[+word,+word]:null;
function makeRange(op,from,to){    // op is "to", "after", "before", "since" or "until"; returns an internal range word or null
  const patchFrom=patchSpan(from),yearFrom=yearSpan(from),patchTo=to&&patchSpan(to),yearTo=to&&yearSpan(to);
  const build=(prefix,first,last,label)=>prefix+':'+first+':'+last+':'+label.replace(/ /g,'_');
  if(op==='to'){
    const label=from+' to '+to;
    if(patchFrom&&patchTo){const first=Math.min(patchFrom[0],patchTo[0]),last=Math.max(patchFrom[1],patchTo[1]);return build('pr',first,last,label);}
    if(yearFrom&&yearTo)return build('yr',Math.min(yearFrom[0],yearTo[0]),Math.max(yearFrom[1],yearTo[1]),label);
    return null;
  }
  const label=op+' '+from;
  if(patchFrom){
    if(op==='after')return build('pr',patchFrom[1]+1,PATCHES.length-1,label);
    if(op==='before')return build('pr',0,patchFrom[0]-1,label);
    return op==='since'?build('pr',patchFrom[0],PATCHES.length-1,label):build('pr',0,patchFrom[1],label);     // since / until count the patch itself
  }
  if(yearFrom){
    if(op==='after')return build('yr',yearFrom[0]+1,9999,label);
    if(op==='before')return build('yr',0,yearFrom[0]-1,label);
    return op==='since'?build('yr',yearFrom[0],9999,label):build('yr',0,yearFrom[0],label);
  }
  return null;
}
function collapseRanges(words){    // swaps range wording inside one option for a single range word
  const out=[];
  for(let pos=0;pos<words.length;pos++){
    const word=words[pos],dash=/^([^-\u2013]+)[-\u2013]([^-\u2013]+)$/.exec(word);
    let made=null,used=0;
    if(/^(after|before|since|until)$/.test(word)&&pos+1<words.length){made=makeRange(word,words[pos+1]);used=1;}
    else if(words[pos+1]==='to'&&pos+2<words.length){made=makeRange('to',word,words[pos+2]);used=2;}
    else if(dash)made=makeRange('to',dash[1],dash[2]);
    if(made){out.push(made);pos+=used;}else out.push(word);
  }
  out.src=words.join(' ');         // keeps what was typed, for the "remove this option" fix
  return out;
}
function wordMatch(shot,word){
  const kind=wordType(word),info=shotDateParts(shot);
  switch(kind){
    case 'prange':{const bounds=rangeBounds(word),pos=patchPos(shot);return pos>=bounds[0]&&pos<=bounds[1];}
    case 'yrange':{const bounds=rangeBounds(word),year=+info.yr;return year>0&&year>=bounds[0]&&year<=bounds[1];}
    case 'exp':case 'prefix':case 'patch':{
      if(!shot.pt)return false;
      const patchNo=String(shot.pt[0]).toLowerCase();
      return kind==='exp'?patchNo.split('.')[0]===word.split('.')[0]:kind==='prefix'?patchNo.indexOf(word.slice(0,-1))===0:patchNo===word;
    }
    case 'alias':return !!shot.pt&&fold(shot.pt[1])===fold(EXP_ALIAS.get(word));
    case 'time':return info.time.indexOf(word.length===4||word.length===7?'0'+word:word)===0;   // 10:00 means 10:00, not 22:10
    case 'year':return info.yr===word;
    case 'month':return info.mon>=0&&MONTHS_L[info.mon].indexOf(word)===0;
    case 'weekday':return info.wd>=0&&WEEKDAYS_L[info.wd].indexOf(word)===0;
    case 'day':return info.dom===+word;
  }
  return searchText(shot).indexOf(word)>=0;
}
/* "7.58 or before 7.58" says the same as "until 7.58": join such a pair into the one range */
function mergeAlternatives(alts){
  for(let i=0;i<alts.length;i++)for(let j=0;j<alts.length;j++){
    if(i===j)continue;
    const merged=mergedRange({neg:false,alts:[alts[i]]},{neg:false,alts:[alts[j]]});
    if(!merged)continue;
    const words=collapseRanges(merged.split(' '));
    alts[Math.min(i,j)]=words;alts.splice(Math.max(i,j),1);
    return mergeAlternatives(alts);
  }
}
function parseQuery(raw){
  const terms=[];
  raw.split(',').forEach(piece=>{
    let txt=piece.trim();
    if(!txt)return;
    let neg=false,negMatch=/^(?:-|!|not\s+)\s*(.*)$/i.exec(txt);
    if(negMatch){neg=true;txt=negMatch[1].trim();}
    const alts=[];
    fold(txt).split(/\s*\|\s*|\s+or\s+/).forEach(alternative=>{
      const words=collapseRanges(alternative.trim().split(/\s+/).filter(Boolean));
      if(words.length)alts.push(words);
    });
    mergeAlternatives(alts);
    if(alts.length)terms.push({raw:piece.trim(),neg:neg,alts:alts});
  });
  return terms;
}
const termTest=(term,shot)=>term.alts.some(words=>words.every(word=>wordMatch(shot,word)))!==term.neg;
function compileQuery(raw){
  const terms=parseQuery(raw);
  if(!terms.length)return null;
  const matcher=shot=>terms.every(term=>termTest(term,shot));
  matcher.terms=terms;
  return matcher;
}
/* ---- the "what am I filtering?" chips ---- */
const ordinal=num=>num+(num%100>=11&&num%100<=13?'th':['th','st','nd','rd'][num%10]||'th');
/* a description is {t: what kind of filter it is, l: the label shown on the chip} */
function describeWord(word){
  switch(wordType(word)){
    case 'exp':{const expNo=word.split('.')[0],row=PATCHES.find(patch=>String(patch[0]).split('.')[0]===expNo);return {t:'Expansion',l:(row?row[1]+' ('+expNo+'.x)':expNo+'.x')};}
    case 'alias':return {t:'Expansion',l:EXP_ALIAS.get(word)};
    case 'prange':return {t:'Patch',l:rangeLabel(word)};
    case 'yrange':return {t:'Year',l:rangeLabel(word)};
    case 'prefix':return {t:'Patch',l:'all '+word.slice(0,-1)+'x patches'};
    case 'patch':{const row=PATCHES.find(patch=>String(patch[0]).toLowerCase()===word);return {t:'Patch',l:row?row[0]+' \u00b7 '+row[2]:word};}
    case 'time':return {t:'Time',l:word};
    case 'year':return {t:'Year',l:word};
    case 'month':return {t:'Month',l:MONTHS[MONTHS_L.findIndex(name=>name.indexOf(word)===0)]};
    case 'weekday':return {t:'Weekday',l:WEEKDAYS[WEEKDAYS_L.findIndex(name=>name.indexOf(word)===0)]+'s'};
    case 'day':return {t:'Day',l:'the '+ordinal(+word)};
  }
  if(word.length>=3){
    const expansions=[...new Set(PATCHES.filter(patch=>fold(patch[1]).indexOf(word)>=0).map(patch=>patch[1]))];
    if(expansions.length===1)return {t:'Expansion',l:expansions[0]};
    if(PATCHES.some(patch=>fold(patch[2]).indexOf(word)>=0))return {t:'Patch name',l:word};
  }
  return {t:'Text',l:word};
}
const joinDescs=descs=>descs.map((desc,i)=>(i?(desc.t===descs[i-1].t?' and ':' '):'')+desc.l).join('');
/* one alternative = one or more words: "december", "dec 20", "7.58" ... */
function describeAlt(words){
  const descs=words.map(describeWord),tags=[...new Set(descs.map(desc=>desc.t))];
  return {t:tags.length===1?tags[0]:tags.every(tag=>/^(Month|Day|Year|Weekday|Time)$/.test(tag))?'Date':'Text',l:joinDescs(descs)};
}

/* ---- conflicts: filters that can never be true together (e.g. patch 7.58 + March) ----
   Walks every day since 2009 with the patch(es) live on it, and asks whether ANY day satisfies the filters.
   Words that can't be reasoned about (file-name text, clock times) are ignored, so a warning is only shown when it is certain. */
let _days=null;
function dayTable(){
  if(_days)return _days;
  const rows=PATCHES.map(patch=>({p:patch,s:Date.parse(patch[3]+'T00:00:00Z')}));
  const first=Date.UTC(2000,0,1),last=Math.floor(Date.now()/864e5)*864e5,days=[];
  let rowIdx=-1;
  for(let time=first;time<=last;time+=864e5){
    while(rowIdx+1<rows.length&&rows[rowIdx+1].s<=time)rowIdx++;
    const date=new Date(time),cand=rowIdx<0?[null]:(rows[rowIdx].s===time&&rowIdx>0?[rows[rowIdx-1],rows[rowIdx]]:[rows[rowIdx]]);   // on a release day both patches have screenshots
    days.push({t:time,mon:date.getUTCMonth(),wd:date.getUTCDay(),dom:date.getUTCDate(),yr:String(date.getUTCFullYear()),cand:cand});
  }
  _days=days;return days;
}
const ROW_WORDS=new Map();
const isRowWord=word=>{
  let answer=ROW_WORDS.get(word);
  if(answer===undefined){
    const kind=wordType(word);
    answer=kind==='exp'||kind==='prange'||kind==='alias'||kind==='prefix'||kind==='patch'||(kind==='text'&&word.length>=3&&PATCHES.some(patch=>fold(patch[1]).indexOf(word)>=0||fold(patch[2]).indexOf(word)>=0));
    ROW_WORDS.set(word,answer);
  }
  return answer;
};
/* a patch row's number and names, lower-cased once instead of on every check */
function rowInfo(row){const patch=row.p;return patch.info||(patch.info={no:String(patch[0]).toLowerCase(),exp:fold(patch[1]),name:fold(patch[2])});}
const isDateWord=word=>/^(year|yrange|month|weekday|day)$/.test(wordType(word));
function slotWord(word,day,row,only){      // true / false for what we can judge, true for what we can't
  const kind=wordType(word);
  if(isRowWord(word)&&only!=='date'){
    if(!row)return false;
    const names=rowInfo(row),patchNo=names.no;
    if(kind==='prange'){const bounds=rangeBounds(word),pos=PATCH_POS.get(patchNo);return pos>=bounds[0]&&pos<=bounds[1];}
    if(kind==='exp')return patchNo.split('.')[0]===word.split('.')[0];
    if(kind==='prefix')return patchNo.indexOf(word.slice(0,-1))===0;
    if(kind==='patch')return patchNo===word;
    if(kind==='alias')return names.exp===fold(EXP_ALIAS.get(word));
    return names.exp.indexOf(word)>=0||names.name.indexOf(word)>=0;
  }
  if(isDateWord(word)&&only!=='row'){
    if(kind==='yrange'){const bounds=rangeBounds(word);return +day.yr>=bounds[0]&&+day.yr<=bounds[1];}
    return kind==='year'?day.yr===word:kind==='month'?MONTHS_L[day.mon].indexOf(word)===0:kind==='weekday'?WEEKDAYS_L[day.wd].indexOf(word)===0:day.dom===+word;
  }
  return true;
}
const termJudgeable=term=>!term.neg||term.alts.every(words=>words.every(word=>isRowWord(word)||isDateWord(word)));
function slotTerm(term,day,row,only){
  if(!termJudgeable(term))return true;
  return term.alts.some(words=>words.every(word=>slotWord(word,day,row,only)))!==term.neg;
}
function possible(terms,only){
  const days=dayTable();
  for(let i=0;i<days.length;i++){
    const day=days[i];
    for(let candIdx=0;candIdx<day.cand.length;candIdx++){const row=day.cand[candIdx];if(terms.every(term=>slotTerm(term,day,row,only)))return true;}
  }
  return false;
}
function liveSpan(terms){        // first and last day on which the patch/expansion part of these filters holds
  let first=null,last=null;const days=dayTable();
  days.forEach(day=>{if(day.cand.some(row=>row&&terms.every(term=>slotTerm(term,day,row,'row')))){if(first===null)first=day.t;last=day.t;}});
  return first===null?null:[first,last];
}
function formatDate(time){const date=new Date(time);return date.getUTCDate()+' '+MON3[date.getUTCMonth()]+' '+date.getUTCFullYear();}
function formatSpan(span){const days=dayTable();return formatDate(span[0])+' \u2013 '+(span[1]===days[days.length-1].t?'now':formatDate(span[1]));}
function conflictMessage(terms){
  const words=terms.flatMap(term=>term.alts.flat()),rowW=words.filter(isRowWord),dateW=words.filter(isDateWord);
  const plainTerms=terms.every(term=>!term.neg),quote=span=>'\u201c'+span+'\u201d';
  const lab=term=>quote(term.alts.map(words=>describeAlt(words).l).join(' or '));
  const uniq=list=>[...new Set(list)];
  if(plainTerms&&rowW.length&&dateW.length){
    const liveRange=liveSpan(terms.map(term=>({neg:false,alts:term.alts.map(words=>words.filter(isRowWord)).filter(words=>words.length)})).filter(term=>term.alts.length));
    const rowText=quote(joinDescs(uniq(rowW).map(describeWord))),dateText=quote(joinDescs(uniq(dateW).map(describeWord)));
    return liveRange?rowText+' was live '+formatSpan(liveRange)+', so it can\u2019t be combined with '+dateText+'.':rowText+' and '+dateText+' can\u2019t be combined.';
  }
  if(plainTerms&&rowW.length&&!dateW.length&&terms.length>1){
    return terms.map(term=>{const span=liveSpan([term]);return lab(term)+' was live '+(span?formatSpan(span):'never');}).join(' and ')+', so they can\u2019t be combined.';
  }
  if(terms.length===2&&terms.some(term=>term.neg&&term.alts.every(words=>words.every(isDateWord)))&&terms.some(term=>!term.neg&&term.alts.every(words=>words.every(isRowWord)))){
    const pos=terms.find(term=>!term.neg),negTerm=terms.find(term=>term.neg),span=liveSpan([pos]);
    return lab(pos)+' was live '+(span?formatSpan(span):'never')+', which is entirely inside '+lab(negTerm)+', so leaving that out removes everything.';
  }
  if(terms.length===1&&plainTerms&&rowW.length&&!dateW.length){
    const releaseDays=PATCHES.filter(patch=>terms[0].alts.some(words=>words.every(word=>slotWord(word,{},{p:patch},'row')))).map(patch=>Date.parse(patch[3]+'T00:00:00Z'));
    if(releaseDays.length&&Math.min(...releaseDays)>Date.now())return lab(terms[0])+' isn\u2019t out yet: it goes live on '+formatDate(Math.min(...releaseDays))+'.';
  }
  if(terms.length===1)return lab(terms[0])+' can\u2019t match any date.';
  return terms.map(term=>(term.neg?'not ':'')+lab(term)).join(' and ')+' can\u2019t be combined.';
}
const quoteText=text=>'\u201c'+text+'\u201d',qlab=term=>quoteText(term.alts.map(words=>describeAlt(words).l).join(' or '));
const rawOf=(neg,alts)=>(neg?'-':'')+alts.map(words=>words.src||words.join(' ')).join(' or ');
/* "7.58, before 7.58" -> "until 7.58": a plain value plus an after/before range that starts exactly at that value */
function mergedRange(plain,range){
  const single=term=>!term.neg&&term.alts.length===1&&term.alts[0].length===1?term.alts[0][0]:null;
  const value=single(plain),rangeWord=single(range);
  if(!value||!rangeWord||wordType(rangeWord)==='text'||!/^(pr|yr):/.test(rangeWord))return null;
  const label=rangeLabel(rangeWord),parts=/^(after|before) (.+)$/.exec(label);
  return parts&&parts[2]===value?(parts[1]==='after'?'since ':'until ')+value:null;
}
function findConflicts(terms){
  const out=[],bad=new Set();
  const removeFix=i=>({label:'Remove '+(terms[i].neg?'the leave-out ':'')+qlab(terms[i]),kind:'term',i:i});
  terms.forEach((term,i)=>{if(!possible([term])){out.push({idx:[i],msg:conflictMessage([term]),fixes:[removeFix(i)]});bad.add(i);}});
  for(let i=0;i<terms.length;i++){
    if(bad.has(i))continue;
    for(let j=i+1;j<terms.length;j++){
      if(bad.has(j))continue;
      if(!possible([terms[i],terms[j]])){
        const fixes=[removeFix(i),removeFix(j)],merged=mergedRange(terms[i],terms[j])||mergedRange(terms[j],terms[i]);
        if(merged)fixes.push({label:'Merge into '+quoteText(merged),kind:'merge',i:i,j:j,raw:merged});
        out.push({idx:[i,j],msg:conflictMessage([terms[i],terms[j]]),fixes:fixes});
      }
    }
  }
  /* an option inside an "either" that the other filters rule out, e.g. "dawntrail or endwalker, -ew" */
  terms.forEach((term,i)=>{
    if(bad.has(i)||term.neg||term.alts.length<2)return;
    const others=terms.filter((other,otherIdx)=>otherIdx!==i),alive=words=>possible([{neg:false,alts:[words]}].concat(others));
    if(!term.alts.some(alive))return;
    term.alts.forEach((words,altIdx)=>{
      if(alive(words))return;
      const blockerIdx=terms.findIndex((other,otherIdx)=>otherIdx!==i&&!possible([{neg:false,alts:[words]},other])),opt=quoteText(describeAlt(words).l);
      const why=blockerIdx<0?'your other filters rule it out':terms[blockerIdx].neg?qlab(terms[blockerIdx])+' is left out':'it can\u2019t be combined with '+qlab(terms[blockerIdx]);
      const rest=term.alts.filter((alt,pos)=>pos!==altIdx);
      out.push({idx:blockerIdx<0?[i]:[i,blockerIdx],msg:opt+' is one of the options in '+qlab(term)+', but '+why+', so it can never match.',
        fixes:[{label:'Remove '+opt+' from the either',kind:'alt',i:i,raw:rawOf(false,rest)}]});
    });
  });
  if(!out.length&&terms.length>2&&!possible(terms))out.push({idx:terms.map((term,i)=>i),msg:'These filters can\u2019t all be combined.',fixes:[]});
  return out;
}
/* how many screenshots in the current folder one filter matches on its own */
function termMatchCount(term){
  const sourceIdx=SRCS.indexOf(curSource);
  let count=0;
  for(let i=0;i<SHOTS.length;i++)if(SHOTS[i].s===sourceIdx&&termTest(term,SHOTS[i]))count++;
  return count;
}
/* the text inside a chip: a type label plus the value, or "Either"/"Leave out" with each option typed */
function chipBodyHtml(term){
  const alts=term.alts.map(describeAlt);
  if(!term.neg&&alts.length===1)return '<b>'+esc(alts[0].t)+'</b><span class="ql">'+esc(alts[0].l)+'</span>';
  const seg=alt=>'<span class="qseg"><em>'+esc(alt.t)+'</em>'+esc(alt.l)+'</span>';
  return '<b>'+(term.neg?'Leave out':'Either')+'</b>'+alts.map(seg).join('<span class="qor">or</span>');
}
function chipTip(count,clash){
  if(clash)return 'This filter can never match together with another one \u2013 see the warning below';
  if(!count)return 'Nothing matches this filter on its own';
  return count.toLocaleString()+' screenshot'+(count===1?'':'s')+' match this filter on its own';
}
function chipHtml(term,i,clash){
  const count=termMatchCount(term);
  const chipClasses='qchip'+(term.neg?' neg':'')+(count?'':' zero')+(clash?' clash':'');
  return '<span class="'+chipClasses+'" title="'+esc(chipTip(count,clash))+'">'
    +(clash?'<u class="qwarn">!</u>':'')+chipBodyHtml(term)+'<i>'+count.toLocaleString()+'</i>'
    +'<button type="button" class="qx" data-i="'+i+'" aria-label="Remove this filter">&times;</button></span>';
}
function filterChipsHtml(matcher,conf){
  const inC=new Set(conf.flatMap(conflict=>conflict.idx));
  return matcher.terms.map((term,i)=>chipHtml(term,i,inC.has(i))).join('');
}
/* a warning about filters that cannot work together, with one button per suggested fix */
function fixButtonHtml(fix){
  return '<button type="button" class="qfix" data-kind="'+fix.kind+'" data-i="'+fix.i+'"'+(fix.j!==undefined?' data-j="'+fix.j+'"':'')
    +(fix.raw!==undefined?' data-raw="'+esc(fix.raw)+'"':'')+'>'+esc(fix.label)+'</button>';
}
function noteHtml(conflict){
  const fixes=conflict.fixes.length?'<span class="qfixes"><em>Fix:</em>'+conflict.fixes.map(fixButtonHtml).join('')+'</span>':'';
  return '<div class="qnote"><u class="qwarn">!</u><span>'+esc(conflict.msg)+fixes+'</span></div>';
}
let conflictsFor='',conflictsFound=[];       // the warnings only depend on what was typed, so they are kept until it changes
function renderFilterChips(){
  const typed=$('fq').value,matcher=compileQuery(typed),strip=$('qstrip');
  let chipsHtml='',notes='';
  if(matcher){
    if(typed!==conflictsFor){conflictsFound=findConflicts(matcher.terms);conflictsFor=typed;}
    const conf=conflictsFound;
    chipsHtml=filterChipsHtml(matcher,conf);
    notes=conf.map(noteHtml).join('');
  }
  $('qchips').innerHTML=chipsHtml+notes;
  strip.innerHTML=chipsHtml?'<span class="qlbl">Filtering by</span>'+chipsHtml+'<button type="button" class="qclear" id="qclear">Clear all</button>'+notes:'';
  strip.classList.toggle('hid',!chipsHtml);
}
['qchips','qstrip'].forEach(id=>$(id).addEventListener('click',e=>{
  const removeBtn=e.target.closest('.qx'),clearBtn=e.target.closest('#qclear'),fixBtn=e.target.closest('.qfix');
  if(!removeBtn&&!clearBtn&&!fixBtn)return;
  const matcher=compileQuery($('fq').value);
  if(!matcher)return;
  let keep=[];
  if(removeBtn)keep=matcher.terms.filter((term,i)=>i!==+removeBtn.dataset.i).map(term=>term.raw);
  else if(fixBtn){
    const kind=fixBtn.dataset.kind,first=+fixBtn.dataset.i,second=+fixBtn.dataset.j;
    keep=matcher.terms.map((term,i)=>{
      if(i===first)return kind==='term'?null:fixBtn.dataset.raw;        // an "alt" or "merge" fix puts new text in place of this filter
      if(kind==='merge'&&i===second)return null;
      return term.raw;
    }).filter(rawText=>rawText!==null);
  }
  setTimeout(()=>{$('fq').value=keep.join(', ');applyFilters();},0);   // after the click has finished, so the filter pop-up stays open
}));
function computeVisible(order){
  const matcher=compileQuery($('fq').value);
  let fromDate=$('ffrom').value,toDate=$('fto').value;
  if(fromDate&&toDate&&fromDate>toDate){const swap=fromDate;fromDate=toDate;toDate=swap;}
  const sourceIdx=SRCS.indexOf(curSource),favOnly=curTab==='fav',out=[];
  for(let pos=0;pos<order.length;pos++){
    const i=order[pos],shot=SHOTS[i];
    if(shot.s!==sourceIdx)continue;
    if(favOnly&&!FAV.has(shot.k))continue;
    if(fromDate&&(!shot.d||shot.d<fromDate))continue;
    if(toDate&&(!shot.d||shot.d>toDate))continue;
    if(matcher&&!matcher(shot))continue;
    out.push(i);
  }
  return out;
}
function updateFilterBadge(){
  const active=!!$('fq').value.trim()||!!$('ffrom').value||!!$('fto').value||$('fsort').value!=='new';
  $('fbadge').classList.toggle('hid',!active);
}

/* ---------- FLIP animation (only ever touches cards near the viewport) ---------- */
function cardsNearViewport(list,band,limit){
  const viewHeight=window.innerHeight;
  if(band===undefined)band=viewHeight*.6;
  if(limit===undefined)limit=180;
  let low=0,high=list.length;
  while(low<high){
    const mid=(low+high)>>1;
    if(CARDS[list[mid]].getBoundingClientRect().bottom>-band)high=mid;else low=mid+1;
  }
  const out=[];
  for(let pos=low;pos<list.length&&out.length<limit;pos++){
    const card=CARDS[list[pos]],rect=card.getBoundingClientRect();
    if(rect.top>viewHeight+band)break;
    out.push([card,rect]);
  }
  return out;
}
function flipSnapshot(){
  const snap=new Map(cardsNearViewport(visIdx));         // measure what the user SEES, then cancel running animations
  flipAnims.forEach(anim=>{try{anim.cancel();}catch(e){}});
  flipAnims=[];
  return snap;
}
function flipPlay(before,visible,newSet){
  if(REDUCE)return;
  let staggerIdx=0;
  for(const [card,rect] of cardsNearViewport(visible)){
    const oldRect=before.get(card);
    if(oldRect){
      const moveX=oldRect.left-rect.left,moveY=oldRect.top-rect.top,scaleX=oldRect.width/(rect.width||1),scaleY=oldRect.height/(rect.height||1);
      if(Math.abs(moveX)<1&&Math.abs(moveY)<1&&Math.abs(scaleX-1)<.01&&Math.abs(scaleY-1)<.01)continue;
      flipAnims.push(card.animate(
        [{transformOrigin:'0 0',transform:'translate('+moveX+'px,'+moveY+'px) scale('+scaleX+','+scaleY+')'},{transformOrigin:'0 0',transform:'none'}],
        {duration:520,easing:EASE}
      ));
    }else{
      flipAnims.push(card.animate(
        [{opacity:0,transform:'translateY(16px) scale(.97)'},{opacity:1,transform:'none'}],
        {duration:460,delay:Math.min(staggerIdx++,14)*20,easing:EASE,fill:'backwards'}
      ));
    }
  }
  let ghostCount=0;
  before.forEach((oldRect,card)=>{
    if(ghostCount>=40||newSet.has(+card.dataset.i))return;
    ghostCount++;
    const ghost=card.cloneNode(true);
    ghost.removeAttribute('data-i');ghost.removeAttribute('data-k');
    ghost.classList.remove('hid');ghost.classList.add('ghost');
    Object.assign(ghost.style,{position:'fixed',left:oldRect.left+'px',top:oldRect.top+'px',width:oldRect.width+'px',height:oldRect.height+'px',margin:'0',pointerEvents:'none',zIndex:'5'});
    document.body.appendChild(ghost);
    const anim=ghost.animate([{opacity:1,transform:'scale(1)'},{opacity:0,transform:'scale(.93)'}],{duration:280,easing:'ease-out',fill:'forwards'});
    anim.onfinish=anim.oncancel=()=>ghost.remove();
    setTimeout(()=>ghost.remove(),900);
  });
}
function playIntroAnimation(){
  if(REDUCE)return;
  const viewHeight=window.innerHeight;let count=0;
  for(let pos=0;pos<visIdx.length&&count<28;pos++){
    const card=CARDS[visIdx[pos]];
    if(card.getBoundingClientRect().top>viewHeight)break;
    card.animate([{opacity:0,transform:'translateY(20px) scale(.97)'},{opacity:1,transform:'none'}],{duration:640,delay:count*40,easing:EASE,fill:'backwards'});
    count++;
  }
}

/* ---------- group headings: month / year, patch, or both ----------
   Sorted by date, the grid gets a small heading per month under a bigger one per year. The patch option adds the
   patch (7.58 - Trail to the Heavens) under its expansion, which shows the expansion logo. */
function makeSeparator(kind,label,count,still,logoSrc,lead){
  const sep=document.createElement('div');
  sep.className='ss-sep '+kind+(still?' still':'');
  sep.innerHTML='<span class="sep-dia"></span>'+(logoSrc?'<img class="sep-logo" alt="" src="'+logoSrc+'">':'')
    +'<span class="sep-lbl">'+(lead?'<span class="sep-keep">'+esc(lead)+'</span>':'')+esc(label)+'</span><span class="sep-line"></span><span class="sep-cnt">'+count.toLocaleString()+'</span>';
  return sep;
}
/* what a screenshot is grouped under: {key, top (year or expansion), label (month or patch)} */
function groupOf(shot,byPatch){
  if(byPatch)return shot.pt?{key:String(shot.pt[0]),top:shot.pt[1],lead:String(shot.pt[0]),label:' \u00b7 '+shot.pt[2]}:{key:'none',top:'',label:'No patch label'};
  return shot.d?{key:shot.d.slice(0,7),top:shot.d.slice(0,4),label:MONTHS[+shot.d.slice(5,7)-1]}:{key:'none',top:'',label:'Undated'};
}
/* consecutive screenshots that share a group, with their count, plus the total for each year or expansion */
function runsOf(visible,byPatch){
  const groups=[],topTotals={};
  for(let pos=0;pos<visible.length;pos++){
    const i=visible[pos],found=groupOf(SHOTS[i],byPatch);
    let group=groups[groups.length-1];
    if(!group||group.key!==found.key){group={key:found.key,top:found.top,lead:found.lead,label:found.label,first:i,count:0};groups.push(group);}
    group.count++;
  }
  groups.forEach(group=>{if(group.top)topTotals[group.top]=(topTotals[group.top]||0)+group.count;});
  return {groups:groups,topTotals:topTotals};
}
/* Month & year headings, patch headings, or both. Where several start at the same screenshot they go in this order:
   year, month, expansion, patch. */
function buildSeparators(visible){
  const dims=[];                                       // false = month and year, true = patch
  if($('gmonth').checked)dims.push(false);
  if($('gpatch').checked&&HAS_PATCHES)dims.push(true);
  if(!dims.length||$('fsort').value==='rnd'||!visible.length){shownSeps=new Set();return;}
  const runs=dims.map(byPatch=>runsOf(visible,byPatch));
  const nowShown=new Set();                            // headings already on screen don't fade in again
  const isStill=id=>{nowShown.add(id);return shownSeps.has(id);};
  const placed=new Map();                              // card index -> the headings that go in front of it
  const place=(index,order,sep)=>{if(!placed.has(index))placed.set(index,[]);placed.get(index).push({order:order,sep:sep});};
  dims.forEach((byPatch,n)=>{
    let prevTop=null;
    runs[n].groups.forEach(group=>{
      if(group.top&&group.top!==prevTop){
        place(group.first,byPatch?2:0,makeSeparator('year',group.top,runs[n].topTotals[group.top],isStill('y'+n+group.top),byPatch?XLOGOS[group.top]:''));
        prevTop=group.top;
      }
      place(group.first,byPatch?3:1,makeSeparator('month',group.label,group.count,isStill('m'+n+group.key),'',group.lead));
    });
  });
  shownSeps=nowShown;
  const grid=$('grid');
  placed.forEach((list,index)=>list.sort((a,b)=>a.order-b.order).forEach(item=>{grid.insertBefore(item.sep,CARDS[index]);seps.push(item.sep);}));
  snapSeps();
}
/* Card rows are rarely a whole number of pixels tall, so a heading's 1px line can land between two screen pixels and look
   thicker or fainter than the same line somewhere else. This nudges each line onto a whole screen pixel. */
function snapSeps(){
  const ratio=window.devicePixelRatio||1,lines=seps.map(sep=>sep.querySelector('.sep-line'));
  lines.forEach(line=>{line.style.top='';});
  const tops=lines.map(line=>line.getBoundingClientRect().top+window.pageYOffset);
  lines.forEach((line,n)=>{
    const device=tops[n]*ratio,nudge=(Math.round(device)-device)/ratio;
    if(Math.abs(nudge)>0.001)line.style.top=nudge+'px';
  });
}

const EMPTY_ICO='<svg class="e-ico" width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><polygon points="12 2 20 9 16 22 8 22 4 9"/><polyline points="12 2 15 9 12 22 9 9 12 2"/><line x1="4" y1="9" x2="20" y2="9"/></svg>';
function updateEmptyState(count){
  const box=$('empty');
  if(count){box.classList.add('hid');return;}
  const total=META[curSource].count;
  const filtered=!!$('fq').value.trim()||!!$('ffrom').value||!!$('fto').value;
  let html;
  if(total===0){
    const hasFolder=!!META[curSource].folder;
    html=EMPTY_ICO+'<div>'+(hasFolder?'No screenshots were found in your <b>'+esc(SRC_LABEL[curSource])+'</b>.':'No folder is set for your <b>'+esc(SRC_LABEL[curSource])+'</b> yet.')
      +'<br>Click <b>Choose Folder</b>, then '+(IS_SERVED?'<b>Apply Now</b>':'<b>Download .py File</b>, run it and refresh this page')+'.'
      +'<br><small>FFXIV saves screenshots in <code>Documents\\My Games\\FINAL FANTASY XIV - A Realm Reborn\\screenshots</code> by default.</small></div>'
      +'<button type="button" class="sbtn act" onclick="openPathModal()">Choose Folder</button>';
  }else if(curTab==='fav'&&!filtered){
    html=EMPTY_ICO+'<div>No favourites in this folder yet.<br>Tap the heart on any capture to keep it here.</div>';
  }else{
    html=EMPTY_ICO+'<div>No screenshots match your current search, date range, or filter.</div><button type="button" class="sbtn" onclick="clearFilters()">Reset filters</button>';
  }
  box.innerHTML=html;
  box.classList.remove('hid');
}

/* "12 screenshots" + "Newest first" line above the grid */
function updateStatus(count){
  const sortValue=$('fsort').value;
  setStatusText('status-count','<strong>'+count.toLocaleString()+'</strong> screenshot'+(count===1?'':'s'));
  showFavTools(curTab==='fav');
  setStatusText('sort-label',sortValue==='old'?'Oldest first':sortValue==='rnd'?'Random':'Newest first');
}
/* Save / Load favourites and the "Favourites only" note fade in and out together; once faded out they are taken out of
   the layout, so nothing else on the line moves while they fade */
let favToolsTimer=0;
function showFavTools(show){
  const boxes=[$('fav-tools'),$('sort-fav')];
  clearTimeout(favToolsTimer);
  if(show){boxes.forEach(box=>box.classList.remove('off'));void boxes[0].offsetWidth;boxes.forEach(box=>box.classList.remove('fade'));return;}
  if(boxes[0].classList.contains('off'))return;
  boxes.forEach(box=>box.classList.add('fade'));
  favToolsTimer=setTimeout(()=>boxes.forEach(box=>box.classList.add('off')),REDUCE?0:460);
}
/* changes a line of the status strip and lets it fade in, but only when its text really changed */
function setStatusText(id,html){
  const el=$(id);
  if(el.innerHTML===html)return;
  el.innerHTML=html;
  el.classList.remove('bump');void el.offsetWidth;el.classList.add('bump');
}

/* the one place that re-runs everything after a search, sort, tab, date or favourite change */
function applyFilters(){
  sortDrop.sync();
  const animate=!firstApply&&!REDUCE;
  const before=animate?flipSnapshot():null;
  seps.forEach(sep=>sep.remove());seps=[];
  const order=sortedIndexes($('fsort').value);
  reorderGrid(order);
  const visible=computeVisible(order),newSet=new Set(visible);
  for(let pos=0;pos<visIdx.length;pos++){const i=visIdx[pos];if(!newSet.has(i))CARDS[i].classList.add('hid');}
  for(let pos=0;pos<visible.length;pos++){const i=visible[pos];if(!visSet.has(i))CARDS[i].classList.remove('hid');}
  visIdx=visible;visSet=newSet;
  buildSeparators(visible);
  updateEmptyState(visible.length);
  updateStatus(visible.length);
  updateFilterBadge();
  renderFilterChips();
  if(animate)flipPlay(before,visible,newSet);else if(firstApply)playIntroAnimation();
  firstApply=false;
  fillNearViewport();
  setTimeout(updateScrollbar,40);
}

/* picks how much the card footer shows from the card width: 1 = date + time, 2 = date only, 3 = patch + heart only.
   returns true when the layout changed */
function setFootDensity(grid){
  const cols=clampCols($('fsize').value),gap=parseFloat(getComputedStyle(grid).columnGap)||14,cardWidth=(grid.clientWidth-(cols-1)*gap)/cols;
  const density=cardWidth>=215?'1':cardWidth>=150?'2':'3';
  if(cardWidth<=0||grid.dataset.dens===density)return false;
  grid.dataset.dens=density;
  return true;
}
/* tells content-visibility the true card height so scroll length + scrollbar stay exact */
let cardFoot=null;
function syncCardSize(){
  if(!visIdx.length)return;
  const grid=$('grid'),card=CARDS[visIdx[0]];
  fillCard(card);                            // measure a real card, not an empty one
  if(setFootDensity(grid))cardFoot=null;     // a different footer layout has a different height: measure again
  if(cardFoot===null){
    card.style.contentVisibility='visible';           // measure the REAL card, not its skipped placeholder
    const width=card.offsetWidth,height=card.offsetHeight;
    card.style.contentVisibility='';
    if(!width||!height)return;
    cardFoot=height-width*0.625;
  }
  grid.style.setProperty('--foot',Math.max(20,Math.round(cardFoot-1))+'px');
  const cols=clampCols($('fsize').value),gap=parseFloat(getComputedStyle(grid).columnGap)||14;
  const cardW=(grid.clientWidth-(cols-1)*gap)/cols;
  grid.style.setProperty('--ch',Math.round(cardW*0.625+cardFoot-2)+'px');
  snapSeps();
  fillNearViewport();
}

function applyCols(value,instant){
  const cols=clampCols(value);
  const apply=()=>{
    $('fsize').value=String(cols);
    $('fsize-val').textContent=cols+(cols===1?' col':' cols');
    $('grid').style.setProperty('--cols',String(cols));
    if(!firstApply)syncCardSize();       // while the page is starting up this is done once, after the first filter pass
  };
  if(instant||firstApply||REDUCE){apply();return;}
  const before=flipSnapshot();
  apply();
  flipPlay(before,visIdx,visSet);
}

/* ---------- source + tabs ---------- */
function updateSourceHeader(){
  const info=META[curSource];
  $('src-local').classList.toggle('act',curSource==='local');
  $('src-backup').classList.toggle('act',curSource==='backup');
  $('src-switch').dataset.mode=curSource;
  moveIndicator('src-switch');
  setNum($('pill-all-num'),info.count);
  setNum($('pill-days-num'),info.days);
  const pathEl=$('active-src-path');
  if(info.folder){pathEl.textContent=maskPath(info.folder);pathEl.title=maskPath(info.folder);pathEl.classList.remove('dim');}
  else{pathEl.textContent='No '+SRC_LABEL[curSource]+' set yet';pathEl.title='Click Change Folder to set one';pathEl.classList.add('dim');}
}
function setSource(src){
  if(src===curSource||SRCS.indexOf(src)<0)return;
  curSource=src;
  updateSourceHeader();
  updateFavCount();
  applyFilters();
  savePrefs();
}
function setTab(tab){
  curTab=tab;
  ['all','fav'].forEach(name=>{
    $('tab-'+name).classList.toggle('act',tab===name);
    $('pill-'+name).classList.toggle('act',tab===name);
  });
  $('view-tabs').dataset.mode=tab;
  moveIndicator('view-tabs');
  applyFilters();
}

/* ---------- custom scrollbar (pointer events: mouse + touch + pen) ---------- */
const scrollBox=$('cscroll'),scrollThumb=$('cthumb');
let isDrag=false,dragY=0,dragTop=0,scrollTimer=0,scrollFrame=0;
function showScroll(){
  scrollBox.classList.add('visible');
  clearTimeout(scrollTimer);
  scrollTimer=setTimeout(()=>{if(!isDrag)scrollBox.classList.remove('visible');},850);
}
function updateScrollbar(){
  const pageHeight=document.documentElement.scrollHeight,viewHeight=window.innerHeight;
  if(pageHeight<=viewHeight+4||getFullscreenElement()){scrollBox.classList.add('hid');return;}
  scrollBox.classList.remove('hid');
  const trk=scrollBox.clientHeight,thumbHeight=Math.max(44,trk*(viewHeight/pageHeight)),maxT=Math.max(0,trk-thumbHeight);
  const top=(pageHeight>viewHeight?window.scrollY/(pageHeight-viewHeight):0)*maxT;
  scrollThumb.style.height=thumbHeight+'px';
  scrollThumb.style.transform='translate3d(0,'+top+'px,0)';
  scrollThumb._top=top;
}
function thumbScrollTo(top){
  const maxT=scrollBox.clientHeight-scrollThumb.offsetHeight;
  if(maxT<=0)return;
  const scrollRange=document.documentElement.scrollHeight-window.innerHeight;
  window.scrollTo({top:clamp(top/maxT,0,1)*scrollRange,behavior:'auto'});
}
scrollThumb.addEventListener('pointerdown',e=>{
  e.preventDefault();e.stopPropagation();
  isDrag=true;dragY=e.clientY;dragTop=scrollThumb._top||0;
  try{scrollThumb.setPointerCapture(e.pointerId);}catch(x){}
  scrollThumb.classList.add('drag');
  document.documentElement.classList.add('dragging');
});
scrollThumb.addEventListener('pointermove',e=>{if(isDrag)thumbScrollTo(dragTop+(e.clientY-dragY));});
const endDrag=()=>{
  if(!isDrag)return;
  isDrag=false;scrollThumb.classList.remove('drag');
  document.documentElement.classList.remove('dragging');
  showScroll();
};
scrollThumb.addEventListener('pointerup',endDrag);
scrollThumb.addEventListener('pointercancel',endDrag);
scrollBox.addEventListener('pointerdown',e=>{
  if(e.target===scrollThumb)return;
  thumbScrollTo(e.clientY-scrollBox.getBoundingClientRect().top-scrollThumb.offsetHeight/2);
});
window.addEventListener('scroll',()=>{
  if(scrollFrame)return;
  scrollFrame=requestAnimationFrame(()=>{
    scrollFrame=0;
    showScroll();
    $('btt').classList.toggle('hid',window.scrollY<380);
    fillNearViewport();
    updateScrollbar();
  });
},{passive:true});
let resizeTimer=0;
window.addEventListener('resize',()=>{updateScrollbar();moveAllIndicators();clearTimeout(resizeTimer);resizeTimer=setTimeout(syncCardSize,150);});

/* ---------- privacy blur ---------- */
function togglePrivacyBlur(){
  const blurred=document.body.classList.toggle('blurred');
  $('shield').classList.toggle('hid',!blurred);
  $('ieye').classList.toggle('act',blurred);
}

/* ---------- filter popover ---------- */
function openFilterPop(){
  closeThemePop();
  $('fpop').classList.remove('hid');$('ifilter').classList.add('act');
  $('fq').focus({preventScroll:true});
}
function toggleFilterPop(e){
  if(e)e.stopPropagation();
  if($('fpop').classList.contains('hid'))openFilterPop();else closeFilterPop();
}
function closeFilterPop(){
  closeDatePickers();
  sortDrop.close();
  setSearchHelp(false);
  if(!$('fpop').classList.contains('hid')){
    $('fpop').classList.add('hid');
    $('ifilter').classList.remove('act');
  }
}
function clearFilters(){
  $('fq').value='';
  setDatePickerValue('from','');setDatePickerValue('to','');
  $('fsort').value='new';
  $('gmonth').checked=true;
  $('gpatch').checked=false;
  applyCols(3,true);
  savePrefs();
  setTab('all');
}
function shuffleNow(){
  $('fsort').value='rnd';
  rndOrder=null;
  savePrefs();
  applyFilters();
}
$('fq').addEventListener('input',()=>{clearTimeout(window._qT);window._qT=setTimeout(applyFilters,120);});
['ffrom','fto'].forEach(id=>$(id).addEventListener('change',applyFilters));
/* The sort list is drawn by the page so it can open with the same fade as the other popups; the real <select> stays
   hidden underneath and still holds the value. */
function makeDropdown(select){
  const box=document.createElement('div'),btn=document.createElement('button'),list=document.createElement('ul');
  box.className='drop';btn.type='button';btn.className='drop-btn';list.className='drop-list hid';list.setAttribute('role','listbox');
  btn.setAttribute('aria-haspopup','listbox');
  [...select.options].forEach(opt=>{const item=document.createElement('li');item.setAttribute('role','option');item.dataset.v=opt.value;item.textContent=opt.textContent;list.appendChild(item);});
  box.append(btn,list);select.classList.add('hid');select.after(box);
  const sync=()=>{btn.textContent=select.options[select.selectedIndex].textContent;[...list.children].forEach(item=>item.classList.toggle('sel',item.dataset.v===select.value));};
  const setOpen=open=>{list.classList.toggle('hid',!open);box.classList.toggle('open',open);btn.setAttribute('aria-expanded',open?'true':'false');};
  const choose=value=>{if(select.value!==value){select.value=value;sync();select.dispatchEvent(new Event('change'));}};
  btn.addEventListener('click',e=>{e.preventDefault();setOpen(list.classList.contains('hid'));});
  list.addEventListener('click',e=>{const item=e.target.closest('li');if(item){choose(item.dataset.v);setOpen(false);btn.focus();}});
  box.addEventListener('keydown',e=>{
    const at=select.selectedIndex,last=select.options.length-1;
    if(e.key==='Escape'&&!list.classList.contains('hid')){e.stopPropagation();setOpen(false);}
    else if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();choose(select.options[Math.max(0,Math.min(last,at+(e.key==='ArrowDown'?1:-1)))].value);}
  });
  document.addEventListener('pointerdown',e=>{if(!box.contains(e.target))setOpen(false);});
  sync();
  return {sync:sync,close:()=>setOpen(false)};
}
const sortDrop=makeDropdown($('fsort'));
/* the ? button next to the search box opens a list of everything that can be typed */
function setSearchHelp(open){
  $('qpanel').classList.toggle('hid',!open);
  $('qhelp').setAttribute('aria-expanded',open?'true':'false');
}
$('qhelp').addEventListener('click',()=>setSearchHelp($('qpanel').classList.contains('hid')));
$('qpanel').parentNode.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!$('qpanel').classList.contains('hid')){e.stopPropagation();setSearchHelp(false);$('qhelp').focus();}
});
document.addEventListener('pointerdown',e=>{if(!e.target.closest('.qfield'))setSearchHelp(false);});
$('fsort').addEventListener('change',()=>{if($('fsort').value==='rnd')rndOrder=null;savePrefs();applyFilters();});
['gmonth','gpatch'].forEach(id=>$(id).addEventListener('change',()=>{savePrefs();applyFilters();}));
if(!HAS_PATCHES)$('gpatch-row').classList.add('hid');          // no patch labels, nothing to group by
$('flite').addEventListener('change',()=>{setLite($('flite').checked);savePrefs();toast($('flite').checked?'Lite mode on - animations and blur are off.':'Lite mode off.');});
let colRaf=0;
$('fsize').addEventListener('input',()=>{
  cancelAnimationFrame(colRaf);
  colRaf=requestAnimationFrame(()=>{applyCols($('fsize').value);setTimeout(updateScrollbar,40);});
});
$('fsize').addEventListener('change',()=>{applyCols($('fsize').value);savePrefs();setTimeout(updateScrollbar,40);});
document.addEventListener('click',e=>{
  if(!e.target.closest('#fpop')&&!e.target.closest('#ifilter'))closeFilterPop();
  if(!e.target.closest('#tpop')&&!e.target.closest('#itheme'))closeThemePop();
});

/* ---------- custom date picker ---------- */
const datePicker={from:{open:false,y:0,m:0,view:'days'},to:{open:false,y:0,m:0,view:'days'}};
function toIso(year,month,day){return year+'-'+pad2(month+1)+'-'+pad2(day);}
function todayIso(){const today=new Date();return toIso(today.getFullYear(),today.getMonth(),today.getDate());}
function formatIsoDate(iso){
  if(!iso)return 'Any date';
  const parts=iso.split('-');
  return (+parts[2])+' '+MON3[+parts[1]-1]+' '+parts[0];
}
function filterPopClick(e){
  e.stopPropagation();
  if(!(e.target.closest&&e.target.closest('.dp')))closeDatePickers();
}
function anyDatePickerOpen(){return datePicker.from.open||datePicker.to.open;}
function closeDatePickers(){
  ['from','to'].forEach(side=>{
    if(!datePicker[side].open)return;
    datePicker[side].open=false;
    $('dp-'+side+'-pop').classList.add('hid');
    $('dp-'+side+'-btn').classList.remove('open');
  });
}
function toggleDatePicker(side){
  const was=datePicker[side].open;
  closeDatePickers();
  if(was)return;
  const state=datePicker[side];
  let base=$('f'+side).value;
  if(!base){
    const days=[...DAYSET[SRCS.indexOf(curSource)]].sort();
    base=days.length?days[days.length-1]:todayIso();
  }
  const parts=base.split('-');
  state.y=+parts[0];state.m=+parts[1]-1;state.view='days';state.open=true;
  renderDatePicker(side);
  $('dp-'+side+'-pop').classList.remove('hid');
  $('dp-'+side+'-btn').classList.add('open');
}
function renderDatePicker(side){
  const state=datePicker[side],pop=$('dp-'+side+'-pop'),days=DAYSET[SRCS.indexOf(curSource)];
  const vals=[$('ffrom').value,$('fto').value].filter(Boolean).sort();
  const quotedSide="'"+side+"'";
  let html='<div class="dp-body">';
  if(state.view==='months'){
    html+='<div class="dp-head"><button type="button" class="dp-nav" aria-label="Previous year" onclick="stepDatePicker('+quotedSide+',-12)">&#8249;</button>'
      +'<button type="button" class="dp-title" onclick="setDatePickerView('+quotedSide+',\'days\')">'+state.y+'</button>'
      +'<button type="button" class="dp-nav" aria-label="Next year" onclick="stepDatePicker('+quotedSide+',12)">&#8250;</button></div><div class="dp-months">';
    for(let i=0;i<12;i++){
      const key=state.y+'-'+pad2(i+1);
      let has=false;
      for(const day of days){if(day.startsWith(key)){has=true;break;}}
      html+='<button type="button" class="dp-mo'+(i===state.m?' cur':'')+(has?' has':'')+'" onclick="pickDatePickerMonth('+quotedSide+','+i+')">'+MON3[i]+'</button>';
    }
    html+='</div>';
  }else{
    const first=(new Date(state.y,state.m,1).getDay()+6)%7;
    const dim=new Date(state.y,state.m+1,0).getDate();
    const today=todayIso();
    html+='<div class="dp-head"><button type="button" class="dp-nav" aria-label="Previous month" onclick="stepDatePicker('+quotedSide+',-1)">&#8249;</button>'
      +'<button type="button" class="dp-title" onclick="setDatePickerView('+quotedSide+',\'months\')">'+MONTHS[state.m]+' '+state.y+'</button>'
      +'<button type="button" class="dp-nav" aria-label="Next month" onclick="stepDatePicker('+quotedSide+',1)">&#8250;</button></div>';
    html+='<div class="dp-wd"><span>Mo</span><span>Tu</span><span>We</span><span>Th</span><span>Fr</span><span>Sa</span><span>Su</span></div><div class="dp-days">';
    for(let i=0;i<first;i++)html+='<span></span>';
    for(let day=1;day<=dim;day++){
      const iso=toIso(state.y,state.m,day);
      let classes='dp-d';
      if(days.has(iso))classes+=' has';
      if(iso===today)classes+=' today';
      if(vals.length===2&&iso>vals[0]&&iso<vals[1])classes+=' in';
      if(vals.length&&(iso===vals[0]||iso===vals[vals.length-1]))classes+=' edge';
      html+='<button type="button" class="'+classes+'" onclick="pickDate('+quotedSide+',\''+iso+'\')">'+day+'</button>';
    }
    html+='</div>';
  }
  html+='<div class="dp-foot"><button type="button" class="dp-link" onclick="pickDate('+quotedSide+',\'\')">Clear</button>'
    +'<button type="button" class="dp-link" onclick="pickDate('+quotedSide+',\'TODAY\')">Today</button></div></div>';
  pop.innerHTML=html;
}
function stepDatePicker(side,delta){
  const state=datePicker[side];
  if(Math.abs(delta)===12){state.y+=delta/12;}
  else{
    state.m+=delta;
    if(state.m<0){state.m=11;state.y--;}
    if(state.m>11){state.m=0;state.y++;}
  }
  renderDatePicker(side);
}
function setDatePickerView(side,view){datePicker[side].view=view;renderDatePicker(side);}
function pickDatePickerMonth(side,i){datePicker[side].m=i;datePicker[side].view='days';renderDatePicker(side);}
function setDatePickerValue(side,iso){
  $('f'+side).value=iso||'';
  $('dp-'+side+'-txt').textContent=formatIsoDate(iso);
  $('dp-'+side+'-btn').classList.toggle('set',!!iso);
}
function pickDate(side,iso){
  if(iso==='TODAY')iso=todayIso();
  setDatePickerValue(side,iso);
  closeDatePickers();
  $('f'+side).dispatchEvent(new Event('change'));
}

/* ---------- lightbox ---------- */
function setFromImm(enabled){
  fromImm=!!enabled;
  $('mod').classList.toggle('from-imm',fromImm);
  $('miback').classList.toggle('hid',!fromImm);
}
function attachZoom(img){
  let zoom=1;zoomLevel=1;
  const resetBtn=$('mzrst');
  resetBtn.classList.add('hid');
  const setZ=(level,e)=>{
    zoom=clamp(level,1,20);zoomLevel=zoom;
    img.classList.toggle('zoomed',zoom>1);
    resetBtn.classList.toggle('hid',zoom<=1);
    if(zoom<=1){
      zoom=1;zoomLevel=1;img.style.transform='';img.style.transformOrigin='';
    }else{
      resetBtn.textContent='Reset ('+zoom.toFixed(1)+'x)';
      if(e){
        const rect=img.getBoundingClientRect();
        img.style.transformOrigin=((e.clientX-rect.left)/rect.width*100)+'% '+((e.clientY-rect.top)/rect.height*100)+'%';
      }
      img.style.transform='scale('+zoom+')';
    }
  };
  resetZoom=()=>setZ(1);
  img.addEventListener('wheel',event=>{event.preventDefault();setZ(zoom*(event.deltaY<0?1.35:0.74),event);},{passive:false});
  img.addEventListener('mousemove',event=>{
    if(zoom>1){
      const rect=img.getBoundingClientRect();
      img.style.transformOrigin=((event.clientX-rect.left)/rect.width*100)+'% '+((event.clientY-rect.top)/rect.height*100)+'%';
    }
  });
  img.addEventListener('click',event=>setZ(img.classList.contains('zoomed')?1:2,event));
}

let filmWindow={list:null,lo:0,hi:0},filmButtons=new Map(),filmActive=null;
const FILM_BUFFER=25;
function buildFilmstrip(){
  const strip=$('filmstrip');
  const pos=Math.max(0,lightboxList.indexOf(curIndex));
  const inWin=filmWindow.list===lightboxList&&filmButtons.has(curIndex)&&(pos-filmWindow.lo>=6||filmWindow.lo===0)&&(filmWindow.hi-pos>6||filmWindow.hi===lightboxList.length);
  if(!inWin){
    clearElement(strip);filmButtons=new Map();filmActive=null;
    const start=Math.max(0,pos-FILM_BUFFER),end=Math.min(lightboxList.length,pos+FILM_BUFFER+1);
    const frag=document.createDocumentFragment();
    for(let pos=start;pos<end;pos++){
      const idx=lightboxList[pos],button=document.createElement('button');
      button.type='button';button.dataset.i=idx;button.setAttribute('aria-label','Show '+maskName(SHOTS[idx].n));
      const img=document.createElement('img');
      img.loading='lazy';img.decoding='async';img.alt='';img.src=cardSrc(SHOTS[idx]);
      if(SHOTS[idx].th)img.onerror=()=>{if(!img.dataset.fb){img.dataset.fb='1';img.src=imgSrc(SHOTS[idx]);}};
      button.appendChild(img);frag.appendChild(button);filmButtons.set(idx,button);
    }
    strip.appendChild(frag);
    filmWindow={list:lightboxList,lo:start,hi:end};
  }
  if(filmActive)filmActive.classList.remove('active');
  filmActive=filmButtons.get(curIndex)||null;
  if(filmActive){
    filmActive.classList.add('active');
    strip.scrollTo({left:filmActive.offsetLeft-strip.clientWidth/2+filmActive.offsetWidth/2,behavior:REDUCE||!inWin?'auto':'smooth'});
  }
}
$('filmstrip').addEventListener('click',e=>{
  const button=e.target.closest('button');
  if(button&&button.dataset.i)showInLightbox(+button.dataset.i);
});

/* slideshow */
function scheduleSlideshow(){
  clearTimeout(slideshowTimer);
  const bar=$('mprog');
  bar.classList.remove('run');
  if(!isAuto||$('mod').classList.contains('hid'))return;
  void bar.offsetWidth;
  bar.style.animationDuration='4500ms';
  bar.classList.add('run');
  slideshowTimer=setTimeout(()=>stepLightbox(1),4500);
}
function toggleSlideshow(force){
  isAuto=force===undefined?!isAuto:!!force;
  $('mauto').classList.toggle('on',isAuto);
  $('mauto-lbl').textContent=isAuto?'Pause':'Slideshow';
  scheduleSlideshow();
}

let loadToken=0,navDir=1;
function preloadNeighbor(){
  const pos=lightboxList.indexOf(curIndex);
  if(pos<0||lightboxList.length<2)return;
  const next=SHOTS[lightboxList[(pos+navDir+lightboxList.length)%lightboxList.length]];
  if(next){const preloadImg=new Image();preloadImg.decoding='async';preloadImg.src=imgSrc(next);}
}
function showInLightbox(i){
  clearTimeout(slideshowTimer);
  const shot=SHOTS[i];
  if(!shot)return;
  curIndex=i;
  const pos=lightboxList.indexOf(i);
  $('mc').textContent=(pos>=0?(pos+1)+' / '+lightboxList.length:(i+1)+' / '+SHOTS.length)+' \u00b7 '+shot.h+(shot.fd?' \u00b7 file date':'');
  $('mfile').textContent=(shot.sub?shot.sub+'/':'')+maskName(shot.n)+'  \u00b7  '+SRC_LABEL[SRCS[shot.s]];
  const patchText=patchLine(shot),patchEl=$('mpatch');
  patchEl.hidden=!HAS_PATCHES;patchEl.textContent=patchText||'\u00a0';patchEl.title=patchText;patchEl.style.visibility=patchText?'visible':'hidden';   /* the line keeps its height, so nothing jumps between screenshots */
  const logoSrc=shot.pt&&XLOGOS[shot.pt[1]],logoEl=$('mlogo');
  logoEl.hidden=!HAS_XLOGOS;    /* the logo box has a fixed size, so the text next to it never moves between screenshots */
  if(logoSrc){if(logoEl.getAttribute('src')!==logoSrc)logoEl.src=logoSrc;logoEl.alt=shot.pt[1];logoEl.title=shot.pt[1];logoEl.style.visibility='visible';}
  else{logoEl.style.visibility='hidden';logoEl.title='';}
  updateModalFavButton();

  const tok=++loadToken,stage=$('mp');
  stage.classList.add('loading');
  const img=new Image();
  img.alt=maskName(shot.n);img.decoding='async';
  const done=loaded=>{
    if(tok!==loadToken)return;
    stage.classList.remove('loading');
    if(loaded){
      Array.from(stage.children).forEach(oldImg=>{oldImg.classList.remove('in');oldImg.classList.add('out');setTimeout(()=>oldImg.remove(),380);});
      stage.appendChild(img);
      attachZoom(img);
      requestAnimationFrame(()=>requestAnimationFrame(()=>img.classList.add('in')));
    }else{
      toast('Could not load '+maskName(shot.n)+' - the file may have moved.',true);
    }
    scheduleSlideshow();
    preloadNeighbor();
  };
  img.onload=()=>done(true);
  img.onerror=()=>done(false);
  img.src=imgSrc(shot);
  buildFilmstrip();
  showOverlay('mod');
}
function openFromGrid(i){
  setFromImm(false);
  lightboxList=visIdx;
  if(lightboxList.indexOf(i)<0)lightboxList=lightboxList.concat([i]);
  navDir=1;
  showInLightbox(i);
}
function stepLightbox(step){
  if(!lightboxList.length)lightboxList=visIdx;
  if(!lightboxList.length)return;
  navDir=step;
  const pos=lightboxList.indexOf(curIndex);
  showInLightbox(lightboxList[(Math.max(0,pos)+step+lightboxList.length)%lightboxList.length]);
}

/* copy image */
/* file:// URI -> the path as the OS writes it (Windows drive, network share, or macOS/Linux) */
function uriToPath(uri){
  let path=/^file:\/\/\//.test(uri)?uri.replace(/^file:\/\//,''):'//'+uri.replace(/^file:\/\//,'');
  try{path=decodeURIComponent(path);}catch(e){}
  if(/^\/[A-Za-z]:\//.test(path))return path.slice(1).replace(/\//g,'\\');   /* C:\... */
  if(path.slice(0,2)==='//')return path.replace(/\//g,'\\');                 /* \\server\share\... */
  return path;                                                              /* /Users/... or /home/... */
}
let copyBusy=false;
async function imgToPngBlob(url){
  const resp=await fetch(url);
  if(!resp.ok)throw new Error('fetch failed');
  const blob=await resp.blob();
  if(blob.type==='image/png')return blob;
  const bmp=await createImageBitmap(blob);
  const canvas=document.createElement('canvas');
  canvas.width=bmp.width;canvas.height=bmp.height;
  canvas.getContext('2d').drawImage(bmp,0,0);
  return await new Promise((res,rej)=>canvas.toBlob(pngBlob=>pngBlob?res(pngBlob):rej(new Error('toBlob failed')),'image/png'));
}
function copyText(text){
  if(navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text);
  return Promise.reject(new Error('no clipboard'));
}
async function copyImg(){
  const shot=SHOTS[curIndex];
  if(!shot||copyBusy)return;
  copyBusy=true;
  const btn=$('mcopy');
  btn.textContent='Copying\u2026';
  let copied=false;
  try{
    if(!navigator.clipboard||!window.ClipboardItem)throw new Error('no image clipboard');
    await navigator.clipboard.write([new ClipboardItem({'image/png':imgToPngBlob(imgSrc(shot))})]);
    copied=true;
    btn.classList.add('on');btn.textContent='Copied!';
    toast('Image copied \u2013 paste it anywhere');
  }catch(err){
    btn.textContent='Copy image';
    if(IS_SERVED){
      toast('Could not copy this image to the clipboard.',true);
    }else{
      const path=uriToPath(imgSrc(shot));
      copyText(path).then(
        ()=>toast('Browsers block image copy on file:// pages, so the file path was copied. Run the script with --serve to copy the image itself.',true),
        ()=>toast('Browsers block image copy on file:// pages. Run the script with --serve to enable it.',true)
      );
    }
  }
  setTimeout(()=>{btn.classList.remove('on');btn.textContent='Copy image';copyBusy=false;},copied?1800:600);
}

/* fullscreen */
function syncFullscreenButton(){
  const btn=$('mfsbtn');
  if(!btn)return;
  const active=!!getFullscreenElement();
  btn.classList.toggle('on',active);
  btn.title=active?'Exit Fullscreen (F)':'Fullscreen (F)';
}
function leaveFullscreen(){
  const ext=document.exitFullscreen||document.webkitExitFullscreen;
  if(ext){try{const result=ext.call(document);if(result&&result.catch)result.catch(()=>{});}catch(e){}}
}
function toggleFullscreen(){
  if(getFullscreenElement()){leaveFullscreen();return;}
  const stage=$('mstage'),req=stage.requestFullscreen||stage.webkitRequestFullscreen;
  if(req){try{const result=req.call(stage);if(result&&result.catch)result.catch(syncFullscreenButton);}catch(e){syncFullscreenButton();}}
}
function closeLightbox(){
  if(getFullscreenElement())leaveFullscreen();
  clearTimeout(slideshowTimer);
  loadToken++;
  toggleSlideshow(false);
  hideOverlay('mod');
  setTimeout(()=>{
    if(!$('mod').classList.contains('hid'))return;
    clearElement($('mp'));clearElement($('filmstrip'));
    filmWindow={list:null,lo:0,hi:0};filmButtons=new Map();filmActive=null;
  },380);
  syncFullscreenButton();
  if(fromImm){setFromImm(false);resumeImmersion();}
}
document.addEventListener('fullscreenchange',()=>{syncFullscreenButton();updateScrollbar();});
document.addEventListener('webkitfullscreenchange',()=>{syncFullscreenButton();updateScrollbar();});

/* touch swipe in the lightbox */
(function(){
  const stage=$('mstage');let startX=0,startY=0,startTime=0;
  stage.addEventListener('touchstart',e=>{if(e.touches.length!==1)return;startX=e.touches[0].clientX;startY=e.touches[0].clientY;startTime=Date.now();},{passive:true});
  stage.addEventListener('touchend',e=>{
    if(zoomLevel>1||!e.changedTouches.length)return;
    const deltaX=e.changedTouches[0].clientX-startX,deltaY=e.changedTouches[0].clientY-startY;
    if(Date.now()-startTime<700&&Math.abs(deltaX)>60&&Math.abs(deltaX)>Math.abs(deltaY)*1.5)stepLightbox(deltaX<0?1:-1);
  },{passive:true});
})();

/* ---------- change-folder modal ---------- */
let folderSlot='local';
function setHint(html){$('ppath-hint').innerHTML=html;}
function setErr(msg,good){const errBox=$('perr');errBox.textContent=msg||'';errBox.classList.toggle('path-ok',!!good);}
function normPath(raw){
  let path=String(raw||'').trim().replace(/^["']+|["']+$/g,'').trim();
  if(path.length>3)path=path.replace(/[\\\/]+$/,'');
  return path;
}
function isAbsPath(path){return /^[A-Za-z]:[\\\/]/.test(path)||/^\\\\[^\\]/.test(path)||path.charAt(0)==='/'||path.charAt(0)==='~';}
function validatePath(path){
  if(!path){setErr('Please type or paste a folder path (or use Browse Folder) first.');return false;}
  if(!isAbsPath(path)){setErr('That is only a folder name. Add the drive / parent folder, e.g. D:\\Screenshots or /home/you/Pictures/FFXIV');$('ppath').focus();return false;}
  setErr('');
  return true;
}
function idleHint(){
  setHint(IS_SERVED
    ?'Click <b>Browse Folder</b> for a native folder dialog, or type a full path. <b>Apply Now</b> switches instantly; <b>Download .py File</b> saves a copy of this script with the new path.'
    :'Type or paste the full folder path, then click <b>Download .py File</b>, run the downloaded script and refresh this page. (Browsers cannot reveal a folder\u2019s full path, so <b>Browse Folder</b> only fills in its name.)');
}
function setFolderSlot(slot,keepPath){
  folderSlot=slot;
  $('pslot-local').classList.toggle('act',slot==='local');
  $('pslot-backup').classList.toggle('act',slot==='backup');
  $('pslot-sw').dataset.mode=slot;
  moveIndicator('pslot-sw');
  if(!keepPath)$('ppath').value=(META[slot]&&META[slot].folder)||'';
  setErr('');idleHint();
}
function openPathModal(slot){
  setFolderSlot(slot||curSource);
  showOverlay('pmod');
  setTimeout(()=>{const i=$('ppath');i.focus();i.select();moveIndicator('pslot-sw');},60);
}
function closePathModal(){hideOverlay('pmod');setErr('');}

async function api(path,body){
  const resp=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Viewer':'1'},body:JSON.stringify(body||{})});
  let data=null;
  try{data=await resp.json();}catch(e){}
  if(!data)throw new Error('server answered HTTP '+resp.status);
  return data;
}

function afterBrowserPick(name,stats){
  const inp=$('ppath');
  inp.value=name;
  setErr('');
  let info='';
  if(stats){
    info=' It contains <b>'+stats.images.toLocaleString()+(stats.capped?'+':'')+'</b> image'+(stats.images===1?'':'s')+(stats.ffxiv?' ('+stats.ffxiv.toLocaleString()+(stats.capped?'+':'')+' FFXIV captures)':'')+'.';
  }
  setHint('Picked <b>'+esc(name)+'</b>.'+info+' Browsers hide the rest of the location, so put the drive / parent folder in front of the name (for example <code>D:\\</code> + the name). For a real folder dialog run the script with <code>--serve</code>.');
  inp.focus();
  try{inp.setSelectionRange(0,0);}catch(e){}
}
const IMG_RE=/\.(png|jpe?g|webp|bmp)$/i,FFXIV_RE=/^(ffxiv_\d{8}_\d{6}_\d{3}|FINAL FANTASY XIV Online_\d{14})\.(png|jpe?g|webp|bmp)$/i;
async function countImagesInHandle(handle){
  const stats={images:0,ffxiv:0,capped:false};
  let seen=0;
  async function walk(dir,depth){
    for await(const entry of dir.values()){
      if(++seen>6000){stats.capped=true;return;}
      if(entry.kind==='file'){if(IMG_RE.test(entry.name)){stats.images++;if(FFXIV_RE.test(entry.name))stats.ffxiv++;}}
      else if(depth<3&&!/^[.@$]/.test(entry.name)){await walk(entry,depth+1);if(stats.capped)return;}
    }
  }
  try{await walk(handle,0);}catch(e){return null;}
  return stats;
}
function handleDirPicked(files){
  if(!files||!files.length)return;
  const rel=files[0].webkitRelativePath||'';
  const name=rel.indexOf('/')>0?rel.split('/')[0]:'';
  if(!name){setErr('Could not read the folder name; type or paste the full path instead.');return;}
  const stats={images:0,ffxiv:0,capped:false};
  for(let i=0;i<files.length;i++){
    const parts=(files[i].webkitRelativePath||'').split('/');
    if(parts.length<2)continue;
    const fileName=parts[parts.length-1];                      // files in sub-folders count too
    if(IMG_RE.test(fileName)){stats.images++;if(FFXIV_RE.test(fileName))stats.ffxiv++;}
  }
  afterBrowserPick(name,stats);
}
async function browseFolder(){
  setErr('');
  const btn=$('pbrowse-btn');
  if(IS_SERVED){
    const old=btn.textContent;
    btn.disabled=true;btn.textContent='Opening\u2026';
    try{
      const reply=await api('/api/browse',{initial:$('ppath').value.trim()});
      if(reply.ok&&reply.folder){
        $('ppath').value=reply.folder;
        setHint('Selected <code>'+esc(maskPath(reply.folder))+'</code>. Click <b>Apply Now</b> to switch instantly, or <b>Download .py File</b>.');
      }else if(reply.error){setErr(reply.error);}
    }catch(e){setErr('Could not reach the viewer server: '+(e&&e.message||e));}
    finally{btn.disabled=false;btn.textContent=old;}
    return;
  }
  if(window.showDirectoryPicker){
    try{
      const dirHandle=await window.showDirectoryPicker({mode:'read'});
      afterBrowserPick(dirHandle.name,await countImagesInHandle(dirHandle));
      return;
    }catch(e){if(e&&e.name==='AbortError')return;}      // anything else: fall back to the classic picker
  }
  const inp=$('dir-picker');
  inp.value='';
  inp.click();
}

function buildUpdatedPy(slot,folder){
  if(!PY_SRC)return '';
  const cur={local:(META.local&&META.local.folder)||'',backup:(META.backup&&META.backup.folder)||''};
  cur[slot]=folder;
  let out=PY_SRC;
  if(cur.local.trim())out=out.replace(/^SCREENSHOT_DIR\s*=\s*[rRuU]?["'].*$/m,()=>'SCREENSHOT_DIR = '+JSON.stringify(cur.local.trim()));
  if(cur.backup.trim())out=out.replace(/^BACKUP_SCREENSHOT_DIR\s*=\s*[rRuU]?["'].*$/m,()=>'BACKUP_SCREENSHOT_DIR = '+JSON.stringify(cur.backup.trim()));
  return out;
}
function downloadText(text,name){
  const blob=new Blob([text],{type:'application/octet-stream'});
  const url=URL.createObjectURL(blob);
  const link=document.createElement('a');
  link.href=url;link.download=name;link.rel='noopener';link.style.display='none';
  document.body.appendChild(link);link.click();link.remove();
  setTimeout(()=>{try{URL.revokeObjectURL(url);}catch(e){}},5000);
}
function downloadPy(){
  const folder=normPath($('ppath').value);
  if(!validatePath(folder))return;
  const source=buildUpdatedPy(folderSlot,folder);
  if(!source){setErr('This page has no copy of the script source, so no file could be made. Re-run the .py to regenerate the page.');return;}
  const marker='\n'+(folderSlot==='local'?'SCREENSHOT_DIR = ':'BACKUP_SCREENSHOT_DIR = ')+JSON.stringify(folder);
  if(!source.includes(marker)){setErr('Could not find the folder setting inside the script, so nothing was downloaded.');return;}
  const name=(SCRIPT_INFO.stem||'ffxiv_screenshot_viewer')+'_v'+SCRIPT_INFO.version+'_updated.py';
  downloadText(source,name);
  setErr('');
  setHint('Downloaded <code>'+esc(name)+'</code> with <code>'+esc(maskPath(folder))+'</code> as the '+SRC_LABEL[folderSlot]+'. Run it, then refresh this page.');
  toast('Downloaded '+name);
}
async function applyNow(){
  const folder=normPath($('ppath').value);
  if(!validatePath(folder))return;
  const btn=$('papply'),old=btn.textContent;
  btn.disabled=true;btn.textContent='Applying\u2026';
  try{
    const reply=await api('/api/set-folder',{slot:folderSlot,folder:folder});
    if(!reply.ok){setErr(reply.error||'Could not apply this folder.');return;}
    setErr('');
    toast(reply.saved?'Folder applied and saved into the script. Reloading\u2026':'Folder applied. Reloading\u2026');
    setTimeout(()=>location.reload(),700);
  }catch(e){setErr('Could not reach the viewer server: '+(e&&e.message||e));}
  finally{btn.disabled=false;btn.textContent=old;}
}
async function rescan(){
  const btn=$('btn-rescan');
  btn.disabled=true;
  try{
    const reply=await api('/api/rescan',{});
    if(reply.ok){toast('Library rescanned. Reloading\u2026');setTimeout(()=>location.reload(),500);}
    else toast(reply.error||'Rescan failed.',true);
  }catch(e){toast('Could not reach the viewer server.',true);}
  finally{btn.disabled=false;}
}
function copyCmd(){
  const text=$('pcmd').getAttribute('data-full')||$('pcmd').textContent;
  copyText(text).then(()=>toast('Command copied'),()=>toast('Could not copy - select the text and copy it manually.',true));
}
function toggleHelp(show){if(show)showOverlay('hmod');else hideOverlay('hmod');$('iinfo').classList.toggle('act',!!show);}

/* ---------- immersion wall ---------- */
function enterImmersion(){
  closeFilterPop();
  immersionPool=visIdx.slice();
  if(!immersionPool.length){toast('No screenshots match the current folder or filters.',true);return;}
  immersionSavedScroll=window.scrollY;
  immersionCount=+$('im-count').value||12;
  immersionSeconds=+$('im-secs').value||8;
  immersionErrors=0;
  showOverlay('immersion');
  toggleImMenu(false);
  wakeImmersion();
  buildImmersion();
}
function pauseImmersionWall(){immersionPanels.forEach(panel=>clearTimeout(panel._t));}
function resumeImmersion(){
  if($('immersion').classList.contains('hid'))return;
  wakeImmersion();
  immersionPanels.forEach(panel=>schedulePanelSwap(panel,true));
}
function openImmersionItem(idx){
  if(!immersionInspect||idx<0||!SHOTS[idx])return;
  pauseImmersionWall();
  lightboxList=immersionPool.length?immersionPool:SHOTS.map((_,i)=>i);
  if(lightboxList.indexOf(idx)<0)lightboxList=[idx].concat(lightboxList);
  setFromImm(true);
  showInLightbox(idx);
}
function releasePanel(panel){
  clearTimeout(panel._t);
  panel.querySelectorAll('.im-media').forEach(media=>media.remove());
}
function clearPanels(){immersionPanels.forEach(releasePanel);}
function exitImmersion(){
  clearTimeout(immersionIdleTimer);
  setFromImm(false);
  toggleImMenu(false);
  clearPanels();
  immersionPanels=[];
  hideOverlay('immersion');
  setTimeout(()=>{if($('immersion').classList.contains('hid'))clearElement($('im-wall'));},360);
  window.scrollTo({top:immersionSavedScroll,behavior:'auto'});
}
function refillQueue(){immersionQueue=$('im-order').value==='rnd'?shuffle(immersionPool.slice()):immersionPool.slice();}
function nextImmersionShot(panel){
  const shown=new Set(immersionPanels.map(other=>other._idx));
  for(let pass=0;pass<2;pass++){
    while(immersionQueue.length){const i=immersionQueue.shift();if(!shown.has(i))return i;}
    refillQueue();
  }
  const cur=panel?panel._idx:-1;
  const others=immersionPool.filter(i=>i!==cur);
  return others.length?others[Math.floor(Math.random()*others.length)]:cur;
}
function schedulePanelSwap(panel,first){
  clearTimeout(panel._t);
  if(!immersionAutoRotate)return;
  const base=immersionSeconds*1000;
  const delay=first?base*(0.4+Math.random()*0.9):base*(0.8+Math.random()*0.4);
  panel._t=setTimeout(()=>{
    if(panel.matches(':hover')){schedulePanelSwap(panel);return;}
    swapPanel(panel);
  },delay);
}
function swapPanel(panel){
  if(!panel.isConnected||!immersionPool.length)return;
  panel._idx=nextImmersionShot(panel);
  renderPanel(panel);
}
function handlePanelError(panel){
  if(!immersionAutoRotate)return;
  if(++immersionErrors>25){immersionAutoRotate=false;updateImmersionLabels();immersionPanels.forEach(other=>clearTimeout(other._t));return;}
  clearTimeout(panel._t);
  panel._t=setTimeout(()=>swapPanel(panel),600);
}
function renderPanel(panel,first){
  clearTimeout(panel._t);
  const shot=SHOTS[panel._idx];
  if(!shot)return;
  const img=new Image();
  img.className='im-media';img.alt=maskName(shot.n);img.decoding='async';
  img.addEventListener('error',()=>{img.remove();handlePanelError(panel);});
  img.addEventListener('load',()=>{
    immersionErrors=0;
    if(!img.isConnected)return;
    requestAnimationFrame(()=>{
      img.classList.add('in');
      panel.querySelectorAll('.im-media').forEach(old=>{
        if(old===img)return;
        old.classList.remove('in');old.classList.add('out');
        setTimeout(()=>old.remove(),1100);
      });
    });
  });
  img.src=imgSrc(shot);
  panel.appendChild(img);
  schedulePanelSwap(panel,first);
}
function syncInspectCursor(){immersionPanels.forEach(panel=>panel.classList.toggle('inspectable',immersionInspect));}
function buildImmersion(){
  if($('immersion').classList.contains('hid'))return;
  clearPanels();
  const wall=$('im-wall');
  clearElement(wall);
  immersionPanels=[];
  const count=Math.min(immersionCount,immersionPool.length);
  wall.dataset.cols=count<=1?1:count<=4?2:count<=6?3:4;
  refillQueue();
  for(let pos=0;pos<count;pos++){
    const panel=document.createElement('div');
    panel.className='im-panel';panel._idx=-1;
    panel.addEventListener('click',()=>{if(immersionInspect)openImmersionItem(panel._idx);});
    wall.appendChild(panel);immersionPanels.push(panel);
  }
  immersionPanels.forEach(panel=>{panel._idx=nextImmersionShot(panel);renderPanel(panel,true);});
  syncInspectCursor();
  updateImmersionLabels();
}
function shuffleImmersionWall(){
  if($('im-order').value==='rnd')refillQueue();
  immersionPanels.forEach(panel=>{panel._idx=-1;});
  immersionPanels.forEach(panel=>{panel._idx=nextImmersionShot(panel);renderPanel(panel,true);});
}
function toggleImMenu(force){
  const menu=$('im-menu');
  const open=force===undefined?menu.classList.contains('hid'):force;
  menu.classList.toggle('hid',!open);
  $('im-gear').classList.toggle('on',open);
  wakeImmersion();
}
function wakeImmersion(){
  const overlay=$('immersion');
  overlay.classList.remove('im-idle');
  clearTimeout(immersionIdleTimer);
  immersionIdleTimer=setTimeout(()=>{
    if($('im-menu').classList.contains('hid')&&!overlay.classList.contains('hid'))overlay.classList.add('im-idle');
  },2500);
}
['mousemove','touchstart','click'].forEach(eventName=>$('immersion').addEventListener(eventName,wakeImmersion,{passive:true}));
$('im-wall').addEventListener('click',()=>toggleImMenu(false));
function updateImmersionLabels(){
  $('im-auto').textContent='Auto-rotate: '+(immersionAutoRotate?'On':'Off');
  $('im-inspect').textContent='Click to inspect: '+(immersionInspect?'On':'Off');
}
function toggleImAuto(){immersionAutoRotate=!immersionAutoRotate;immersionErrors=0;updateImmersionLabels();immersionPanels.forEach(panel=>schedulePanelSwap(panel,true));}
function toggleImInspect(){immersionInspect=!immersionInspect;syncInspectCursor();updateImmersionLabels();savePrefs();}
function setImCount(value){immersionCount=+value||12;buildImmersion();}
function setImSecs(value){immersionSeconds=+value||8;savePrefs();immersionPanels.forEach(panel=>schedulePanelSwap(panel));}

/* ---------- keyboard ---------- */
document.addEventListener('keydown',e=>{
  const tag=(document.activeElement&&document.activeElement.tagName||'').toLowerCase();
  const typing=tag==='input'||tag==='textarea'||tag==='select';
  if(typing&&e.key!=='Escape')return;
  const modOpen=!$('mod').classList.contains('hid');
  const imOpen=!$('immersion').classList.contains('hid');
  if((e.ctrlKey||e.metaKey)&&!e.altKey&&e.key.toLowerCase()==='c'&&modOpen&&!String(window.getSelection?window.getSelection():'')){
    e.preventDefault();copyImg();return;
  }
  if(e.ctrlKey||e.metaKey||e.altKey)return;
  const key=e.key,keyLower=key.length===1?key.toLowerCase():key;

  if(keyLower==='b'){e.preventDefault();togglePrivacyBlur();return;}
  if(key==='Escape'){
    if(document.body.classList.contains('blurred')){e.preventDefault();togglePrivacyBlur();return;}
    if(anyDatePickerOpen()){e.preventDefault();closeDatePickers();return;}
    if(getFullscreenElement())return;
    if(!$('pmod').classList.contains('hid')){closePathModal();return;}
    if(!$('hmod').classList.contains('hid')){toggleHelp(false);return;}
    if(modOpen){closeLightbox();return;}
    if(imOpen){if(!$('im-menu').classList.contains('hid'))toggleImMenu(false);else exitImmersion();return;}
    closeThemePop();
    closeFilterPop();
    return;
  }
  if(!$('pmod').classList.contains('hid')||!$('hmod').classList.contains('hid'))return;
  if(modOpen){
    if(key==='ArrowRight'||keyLower==='d'){e.preventDefault();stepLightbox(1);}
    else if(key==='ArrowLeft'||keyLower==='a'){e.preventDefault();stepLightbox(-1);}
    else if(keyLower==='r'&&resetZoom){e.preventDefault();resetZoom();}
    else if(keyLower==='f'){e.preventDefault();toggleFullscreen();}
    else if(key===' '&&tag!=='button'){e.preventDefault();toggleSlideshow();}
    return;
  }
  if(imOpen&&!fromImm){
    if(key==='ArrowRight'||keyLower==='d'||keyLower==='n'){e.preventDefault();shuffleImmersionWall();}
    return;
  }
  if(keyLower==='/'&&tag!=='button'){e.preventDefault();openFilterPop();}
});

/* ---------- boot ---------- */
(function boot(){
  let initCols=3,liteSaved=null;
  try{
    const prefs=JSON.parse(getStored(PREFS_KEY)||'{}');
    if(['new','old','rnd'].includes(prefs.sort))$('fsort').value=prefs.sort;
    if(typeof prefs.cols==='number')initCols=clampCols(prefs.cols);
    if([4,5,8,12,20,30,45,60].includes(prefs.imgSecs))immersionSeconds=prefs.imgSecs;
    if(typeof prefs.imInspect==='boolean')immersionInspect=prefs.imInspect;
    if(prefs.source==='local'||prefs.source==='backup')curSource=prefs.source;
    if(prefs.groups&&typeof prefs.groups==='object'){
      $('gmonth').checked=!!prefs.groups.month;$('gpatch').checked=!!prefs.groups.patch;
    }else if(typeof prefs.seps==='boolean'||prefs.group){        // saved by 1.1 or by an earlier 1.2 build
      const on=prefs.seps!==false;
      $('gmonth').checked=on&&prefs.group!=='patch';$('gpatch').checked=on&&prefs.group==='patch';
    }
    if(typeof prefs.lite==='boolean')liteSaved=prefs.lite;
  }catch(e){}
  /* first visit on a weak machine (<=2 CPU threads or <=2 GB RAM): start in Lite mode automatically */
  const weak=(navigator.deviceMemory&&navigator.deviceMemory<=2)||(navigator.hardwareConcurrency&&navigator.hardwareConcurrency<=2);
  setLite(liteSaved!==null?liteSaved:!!weak);
  $('im-secs').value=String(immersionSeconds);
  if(IS_MAC){document.querySelectorAll('.k-mod').forEach(e=>{e.textContent='\u2318';});$('mcopy').title='Copy image (\u2318C)';}
  buildGrid();
  applyCols(initCols,true);
  updateSourceHeader();
  setNum($('fav-count'),favCount());
  updateSaveReminder();
  syncFullscreenButton();
  if(IS_SERVED)$('btn-rescan').classList.remove('hid');
  $('view-tabs').dataset.mode='all';
  applyFilters();
  syncCardSize();
  moveAllIndicators();
  updateScrollbar();
  /* the <head> script already applied the saved theme; read the saved value once more (a very early read can miss it) */
  setTheme((function(){
    const saved=getStored(THEME_KEY);
    if(saved&&THEMES_META.some(theme=>theme[0]===saved))return saved;
    return document.documentElement.getAttribute('data-theme')||'dawn';
  })(),true,true);
  tickEorzeaTime();
  if(window.ResizeObserver){
    const resizeObserver=new ResizeObserver(moveAllIndicators);
    ['src-switch','view-tabs','pslot-sw'].forEach(id=>resizeObserver.observe($(id)));
  }
  if(document.fonts&&document.fonts.ready)document.fonts.ready.then(()=>{cardFoot=null;syncCardSize();moveAllIndicators();});
  autoLoadFavourites();
})();
"""


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang='en' data-theme='dawn'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<meta name='generator' content='FFXIV Screenshot Viewer __VERSION__'>
<meta name='color-scheme' content='dark light'><meta name='theme-color' content='#080a10'>
<script>(function(){try{var t=localStorage.getItem('ffxiv_ss_theme_v1'),ok=__THEME_IDS__;if(ok.indexOf(t)<0)t='dawn';var r=document.documentElement;r.setAttribute('data-theme',t);if(t!=='dawn')r.className+=' ff';}catch(e){}})();</script>
<title>__TITLE__</title>
<link rel='icon' href="__FAVICON__">
<style>__FONT_FACE__
__CSS__</style></head>
<body>
<svg width='0' height='0' style='position:absolute' aria-hidden='true' focusable='false'><defs><linearGradient id='icoGold' gradientUnits='userSpaceOnUse' x1='0' y1='2' x2='0' y2='22'><stop offset='0' stop-color='#fcecb4'/><stop offset='.5' stop-color='#e4c064'/><stop offset='1' stop-color='#b98a33'/></linearGradient></defs></svg>
<div id='tfx' aria-hidden='true'><i class='tf-cover'></i><i class='tf-flash'></i><i class='tf-pillar'></i><i class='tf-ring'></i><i class='tf-ring r2'></i></div>
<div id='aether' aria-hidden='true'>__MOTES__</div>
<div id='shield' class='hid' onclick='togglePrivacyBlur()'><div id='shield-pill'>__ICO_EYE__ <b>Privacy Blur Active</b> &mdash; Click or press B</div></div>
<div id='cscroll' aria-hidden='true'><div id='cthumb'></div></div>

<div id='shell' class='shell'>
<header class='atlas-head'>
  <div class='atlas-top'>
    <div class='brand'>
      <div class='crystal-mark'>__CRYSTAL__</div>
      <div class='brand-text'>
        <div class='brand-eyebrow'>__BRAND_EYEBROW__</div>
        <h1 class='brand-title'>__BRAND_TITLE__</h1>
        __BRAND_SUB_HTML__
      </div>
    </div>
    <div class='hud-pills'>
      <button type='button' class='hud-pill act' id='pill-all' onclick="setTab('all')"><b id='pill-all-num'>__LOCAL_COUNT__</b> Captures</button>
      <span class='hud-pill static'><b id='pill-days-num'>__LOCAL_DAYS__</b> Days</span>
      <button type='button' class='hud-pill' id='pill-fav' onclick="setTab('fav')"><b id='fav-count'>0</b> Favourites</button>
      <span class='hud-pill static et-pill' id='et-pill' title='Current Eorzea Time'><span class='et-ico'></span><span class='lbl'>ET</span><b class='et-time' id='et-time'><i>-</i><i>-</i><i class='c'>:</i><i>-</i><i>-</i></b></span>
    </div>
  </div>
  <div class='orn'><span></span><i></i><span></span></div>
  <div class='source-banner' role='region' aria-label='Screenshot source switcher'>
    <div class='source-banner-left'>
      <span class='source-lbl'>Source</span>
      <div class='seg' id='src-switch' data-mode='local'>
        <span class='ind'></span>
        <button type='button' class='act' id='src-local' onclick="setSource('local')">__ICO_LAPTOP__<span>__LABEL_LOCAL__</span><span class='src-cnt'>__LOCAL_COUNT__</span></button>
        <button type='button' id='src-backup' onclick="setSource('backup')">__ICO_HDD__<span>__LABEL_BACKUP__</span><span class='src-cnt'>__BACKUP_COUNT__</span></button>
      </div>
    </div>
    <div class='source-path'>
      <code id='active-src-path'>__LOCAL_FOLDER__</code>
      <button type='button' class='sbtn' id='btn-change-path' onclick='openPathModal()'>Change Folder</button>
      <button type='button' class='sbtn hid' id='btn-rescan' onclick='rescan()' title='Re-scan both folders for new screenshots'>__ICO_REFRESH__ Rescan</button>
      <input type='file' id='dir-picker' class='hid' webkitdirectory directory multiple onchange='handleDirPicked(this.files)'>
    </div>
  </div>
</header>

<nav class='cmd-bar' aria-label='Screenshot controls'>
  <div class='seg' id='view-tabs' data-mode='all'>
    <span class='ind'></span>
    <button type='button' class='vtab act' id='tab-all' onclick="setTab('all')"><span>ALL CAPTURES</span></button>
    <button type='button' class='vtab' id='tab-fav' onclick="setTab('fav')"><span>&#9829; FAVOURITES</span></button>
  </div>
  <div class='cmd-actions'>
    <button type='button' class='cbtn' id='ifilter' onclick='toggleFilterPop(event)'>__ICO_FILTER__<span>Filter &amp; Sort</span><span id='fbadge' class='fbadge hid'></span></button>
    <button type='button' class='cbtn' onclick='enterImmersion()'>__ICO_IM__<span>Immersion</span></button>
    <button type='button' class='cbtn icon-only' id='ieye' title='Privacy Blur (B)' aria-label='Privacy Blur' onclick='togglePrivacyBlur()'>__ICO_EYE__</button>
    <button type='button' class='cbtn icon-only' id='itheme' title='Theme' aria-label='Theme' onclick='toggleThemePop(event)'>__ICO_THEME__</button>
    <button type='button' class='cbtn icon-only' id='iinfo' title='Info &amp; Shortcuts' aria-label='Info' onclick='toggleHelp(true)'>__ICO_INFO__</button>
    <div id='tpop' class='fpop tpop hid' onclick='event.stopPropagation()'>
      <div class='tgrid'>__THEME_CHIPS__</div>
    </div>
    <div id='fpop' class='fpop hid' onclick='filterPopClick(event)'>
      <div class='fgrid'>
        <div class='full qfield'>
          <label>Search <span class='qwrap'><input id='fq' type='search' placeholder='Patch, expansion, month, year or file name' autocomplete='off' spellcheck='false'>
            <button type='button' id='qhelp' class='qhelp' aria-label='What can I search for?' aria-expanded='false' aria-controls='qpanel' title='What can I search for?'>?</button></span></label>
          <div id='qpanel' class='qpanel hid' role='region' aria-label='What you can search for'>
            <p>Each filter you type becomes a chip under the box. Capitals and accents don't matter.</p>
            <h4>Combining</h4>
            <div class='qrow'><div><code>endwalker, december</code></div><span>Screenshots that match both.</span></div>
            <div class='qrow'><div><code>heavensward or stormblood</code> <code>heavensward | stormblood</code></div><span>Screenshots that match either one.</span></div>
            <div class='qrow'><div><code>dt, -june</code> <code>dt, !june</code> <code>dt, not june</code></div><span>Screenshots that match the first but not the second.</span></div>
            <div class='qrow'><div><code>december 2024</code></div><span>Screenshots that match every word in the filter.</span></div>
            <h4>Patches</h4>
            <div class='qrow'><div><code>7.58</code> <code>2.0b</code></div><span>One patch.</span></div>
            <div class='qrow'><div><code>7.5x</code></div><span>Every patch in that series.</span></div>
            <div class='qrow'><div><code>7.x</code> <code>7.</code></div><span>The whole expansion with that number.</span></div>
            <div class='qrow'><div><code>endwalker</code> <code>end</code></div><span>An expansion, by its name or the first three or more letters.</span></div>
            <div class='qrow'><div><code>ARR</code> <code>HW</code> <code>SB</code> <code>StB</code> <code>ShB</code> <code>EW</code> <code>DT</code> <code>EC</code></div><span>Short names for the expansions.</span></div>
            <div class='qrow'><div><code>trail to the heavens</code></div><span>A patch, by its name or part of it.</span></div>
            <h4>Dates and times</h4>
            <div class='qrow'><div><code>december</code> <code>dec</code></div><span>A month, by its name or the first three letters.</span></div>
            <div class='qrow'><div><code>2024</code></div><span>A year.</span></div>
            <div class='qrow'><div><code>sunday</code> <code>sun</code></div><span>A weekday, by its name or the first three letters.</span></div>
            <div class='qrow'><div><code>20</code></div><span>The day of the month, from 1 to 31.</span></div>
            <div class='qrow'><div><code>10:30</code></div><span>A time of day.</span></div>
            <h4>Ranges</h4>
            <div class='qrow'><div><code>6.0 to 6.5</code> <code>6.0-6.5</code></div><span>Every patch from one to the other, both included.</span></div>
            <div class='qrow'><div><code>2019 to 2021</code> <code>2019-2021</code></div><span>Every year from one to the other, both included.</span></div>
            <div class='qrow'><div><code>EW to DT</code></div><span>Every expansion from one to the other, both included.</span></div>
            <div class='qrow'><div><code>after 6.3</code> <code>before 2020</code></div><span>Everything later or earlier than that patch or year, not including it.</span></div>
            <div class='qrow'><div><code>since 6.3</code> <code>until 2020</code></div><span>The same, including that patch or year.</span></div>
            <h4>File names</h4>
            <div class='qrow'><div>anything else</div><span>Part of a file name.</span></div>
            <p style='margin:12px 0 0'>If two filters can never match together, you get a warning and a one-click fix.</p>
          </div>
        </div>
        <div id='qchips' class='qchips full'></div>
        __DP_FROM__ __DP_TO__
        <label>Sort by timestamp <select id='fsort'><option value='new' selected>Newest first</option><option value='old'>Oldest first</option><option value='rnd'>Random</option></select></label>
        <label>Grid columns (1&ndash;10)<div class='slider-row'><input id='fsize' type='range' min='1' max='10' step='1' value='3'><span id='fsize-val' class='slider-val'>3 cols</span></div></label>
        <div class='full fsec'>
          <div class='fsec-t'>Group headings<small>Shown when sorted by date. Switch on both to see both.</small></div>
          <div class='fsec-row'>
            <label class='tgl-row'><span>Month &amp; year</span><span class='switch'><input id='gmonth' type='checkbox' checked><i></i></span></label>
            <label class='tgl-row' id='gpatch-row'><span>Patch<small>With the expansion logo</small></span><span class='switch'><input id='gpatch' type='checkbox'><i></i></span></label>
          </div>
        </div>
        <label class='full tgl-row'><span>Lite mode<small>For older computers: turns off animations and blur</small></span><span class='switch'><input id='flite' type='checkbox'><i></i></span></label>
      </div>
      <div class='fpop-foot'>
        <div class='sub-pills'>
          <button type='button' class='sbtn' onclick='shuffleNow()'>&#8635; Shuffle</button>
          <button type='button' class='sbtn' onclick='clearFilters()'>Reset All</button>
        </div>
        <button type='button' class='sbtn' onclick='closeFilterPop()'>Done</button>
      </div>
    </div>
  </div>
</nav>

<div class='status-strip'><span id='status-count'></span><span class='status-right'><span id='fav-tools' class='fav-tools tab-fade fade off'><span id='fav-unsaved' class='fav-unsaved'></span><button type='button' class='sbtn' id='fav-save' onclick='saveFavouritesFile()' title='Save your favourites as a small file you can keep'>Save favourites</button><button type='button' class='sbtn' onclick="$('fav-file').click()" title='Load favourites from a file saved earlier'>Load favourites</button><input type='file' id='fav-file' class='hid' accept='.json,application/json' onchange='loadFavouritesFile(this)'></span><span id='status-sort'><span id='sort-label'></span><span id='sort-fav' class='tab-fade fade off'> &middot; Favourites only</span></span></span></div>
<div id='qstrip' class='qchips qstrip hid'></div>
<main id='grid' class='ss-grid'></main>
<div id='empty' class='empty-box hid'></div>
<footer class='lode-foot'>
  <div class='orn'><span></span><i></i><span></span></div>
  <div><b>Unofficial fan-made tool.</b> Not affiliated with or endorsed by Square Enix. FINAL FANTASY is a registered trademark of Square Enix Holdings Co., Ltd. Expansion logos &copy; SQUARE ENIX CO., LTD. All Rights Reserved.<br>Everything runs on your computer &mdash; your screenshots are never uploaded.</div>
  <div class='credit'>Made by <b>__CREDIT_AUTHOR__</b> of <b>__CREDIT_SERVER__</b> &middot; Built with <b>Claude</b> by Anthropic &middot; v__VERSION__</div>
</footer>
</div>

<div id='hmod' class='mod hid' role='dialog' aria-modal='true' aria-label='Info and shortcuts' onclick='if(event.target===this)toggleHelp(false)'>
  <div class='min guide-card'>
    <div class='mbar'><span class='mtitle'>Archive Info</span><button type='button' class='xbtn' aria-label='Close' onclick='toggleHelp(false)'>__ICO_X__</button></div>
    <div class='guide-box'>
      <b>__LABEL_LOCAL__:</b> <code>__LOCAL_FOLDER__</code> (__LOCAL_COUNT__ images)<br>
      <b>__LABEL_BACKUP__:</b> <code>__BACKUP_FOLDER__</code> (__BACKUP_COUNT__ images)<br>
      <b>Generated:</b> __GEN__<br>
      <b>Version:</b> __VERSION__ (__RELEASE_DATE__)
    </div>
    <ol class='guide-list'>
      <li><b>Switch sources</b> with the pill at the top to flip between your two folders.</li>
      <li><b>Change Folder</b> &rarr; paste a full path &rarr; <b>Download .py File</b>, run it, refresh. With <code>--serve</code> you get a real folder dialog and an instant <b>Apply Now</b>.</li>
      <li><b>Sub-folders</b> are included. <b>Dates</b> come from the file name (<code>ffxiv_&hellip;</code>, <code>FINAL FANTASY XIV Online_&hellip;</code> and similar); a file with no date in its name uses its modified date, shown in <i>italics</i>.</li>
      <li><b>Favourites</b> are kept in this browser. On the Favourites tab, <b>Save favourites</b> writes them to a small file and <b>Load favourites</b> reads one back, for a new browser or after moving your screenshots. When you run the script, the newest saved file next to it or in your Downloads folder is loaded for you. A dot on the Favourites tab means some changes are not saved to a file yet.</li>
      <li><b>Shortcuts:</b> <kbd>&larr;</kbd> <kbd>&rarr;</kbd> (or <kbd>A</kbd> <kbd>D</kbd>) step through the lightbox (or shuffle the immersion wall), <kbd>Space</kbd> slideshow, <kbd>F</kbd> fullscreen, <kbd>R</kbd> reset zoom, <kbd class='k-mod'>Ctrl</kbd>+<kbd>C</kbd> copy image, <kbd>/</kbd> search, <kbd>B</kbd> privacy blur, <kbd>Esc</kbd> close.</li>
    </ol>
    <div class='guide-box'><b>Credits:</b> made by <b>__CREDIT_AUTHOR__</b> of <b>__CREDIT_SERVER__</b>, built with the help of <b>Claude</b> (Anthropic).</div>
    <p class='guide-note'><b>Privacy:</b> this page makes no network requests and never uploads anything. Your user name is hidden in on-screen paths, but the generated .html file does contain your folder paths and file names &mdash; share the .py script, not the .html.<br>Unofficial fan-made tool, not affiliated with Square Enix. FINAL FANTASY is a registered trademark of Square Enix Holdings Co., Ltd. Expansion logos &copy; SQUARE ENIX CO., LTD. All Rights Reserved.</p>
  </div>
</div>

<div id='pmod' class='mod hid' role='dialog' aria-modal='true' aria-label='Change screenshot folder' onclick='if(event.target===this)closePathModal()'>
  <div class='min path-card'>
    <div class='mbar'><span class='mtitle'>Change Screenshot Folder</span><button type='button' class='xbtn' aria-label='Close' onclick='closePathModal()'>__ICO_X__</button></div>
    <div class='path-form'>
      <div class='path-field'>Folder target
        <div class='seg' id='pslot-sw' data-mode='local' style='align-self:flex-start'>
          <span class='ind'></span>
          <button type='button' class='act' id='pslot-local' onclick="setFolderSlot('local')">__ICO_LAPTOP__<span>__LABEL_LOCAL__</span></button>
          <button type='button' id='pslot-backup' onclick="setFolderSlot('backup')">__ICO_HDD__<span>__LABEL_BACKUP__</span></button>
        </div>
      </div>
      <label class='path-field'>Folder path
        <div class='path-row'>
          <input id='ppath' type='text' spellcheck='false' autocomplete='off' placeholder='Full folder path, e.g. D:\FFXIV Screenshots'>
          <button type='button' class='sbtn' id='pbrowse-btn' onclick='browseFolder()'>Browse Folder</button>
        </div>
      </label>
      <p class='path-note' id='ppath-hint'></p>
      <p class='path-note __CMD_CLASS__'>Want a real folder dialog and instant apply? Run this in a terminal, then use the page it opens:</p>
      <div class='cmd-copy __CMD_CLASS__'><code id='pcmd' data-full="__SCRIPT_CMD_FULL__">__SCRIPT_CMD__</code><button type='button' class='sbtn' onclick='copyCmd()'>Copy</button></div>
      <div id='perr' class='path-err' role='alert'></div>
      <div class='path-actions'>
        <button type='button' class='sbtn' onclick='closePathModal()'>Cancel</button>
        <div class='grp'>
          <button type='button' class='sbtn act hid' id='papply' onclick='applyNow()'>Apply Now</button>
          <button type='button' class='sbtn act' id='psave' onclick='downloadPy()'>Download .py File</button>
        </div>
      </div>
    </div>
  </div>
</div>

<div id='mod' class='mod hid' role='dialog' aria-modal='true' aria-label='Screenshot viewer' onclick='if(event.target===this)closeLightbox()'>
  <div class='min'>
    <div class='mbar'>
      <div class='m-id'><img id='mlogo' class='m-xlogo' alt='' hidden src='data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==' style='visibility:hidden'><div class='m-info'><span id='mc' class='m-counter'></span><span id='mfile' class='m-file'></span><span id='mpatch' class='m-file m-patch' hidden></span></div></div>
      <div class='m-controls'>
        <button type='button' id='miback' class='mbtn pri hid' onclick='closeLightbox()'>Back to Immersion</button>
        <button type='button' id='mzrst' class='mbtn hid' onclick='resetZoom&&resetZoom()'>Reset (1x)</button>
        <button type='button' id='mauto' class='mbtn' title='Slideshow (Space)' onclick='toggleSlideshow()'>__ICO_PLAY__&nbsp;<span id='mauto-lbl'>Slideshow</span></button>
        <button type='button' id='mcopy' class='mbtn' title='Copy image (Ctrl+C)' onclick='copyImg()'>Copy image</button>
        <button type='button' id='mfav' class='mbtn' aria-label='Favourite screenshot' onclick='toggleModalFav()'><span class='heart'></span><span id='mfav-lbl' class='mfav-lbl'><span class='off'>Favourite</span><span class='on'>Favourited</span></span></button>
        <button type='button' class='xbtn' aria-label='Close' onclick='closeLightbox()'>__ICO_X__</button>
      </div>
    </div>
    <div id='mstage' class='mmed'>
      <button type='button' class='arr l' aria-label='Previous' onclick='stepLightbox(-1)'>&#10094;</button>
      <div id='mp'></div>
      <div id='mprog'></div>
      <button type='button' id='mfsbtn' class='fs-ov' title='Fullscreen (F)' aria-label='Toggle Fullscreen' onclick='toggleFullscreen()'>__ICO_FS__</button>
      <button type='button' class='arr r' aria-label='Next' onclick='stepLightbox(1)'>&#10095;</button>
    </div>
    <div id='filmstrip' class='filmstrip'></div>
  </div>
</div>

<div id='immersion' class='hid'>
  <div id='im-bar'>
    <button type='button' id='im-gear' title='Immersion Settings' aria-label='Immersion settings' onclick='toggleImMenu()'>__ICO_SL__</button>
    <button type='button' title='Exit Immersion (Esc)' aria-label='Exit immersion' onclick='exitImmersion()'>__ICO_X__</button>
  </div>
  <div id='im-menu' class='hid'>
    <button type='button' id='im-inspect' onclick='toggleImInspect()'>Click to inspect: On</button>
    <button type='button' id='im-auto' onclick='toggleImAuto()'>Auto-rotate: On</button>
    <label>Rotate every <select id='im-secs' onchange='setImSecs(this.value)'><option value='4'>4s</option><option value='5'>5s</option><option value='8' selected>8s</option><option value='12'>12s</option><option value='20'>20s</option><option value='30'>30s</option><option value='45'>45s</option><option value='60'>60s</option></select></label>
    <label>Panels <select id='im-count' onchange='setImCount(this.value)'><option value='12' selected>12 panels</option><option value='8'>8 panels</option><option value='6'>6 panels</option><option value='4'>4 panels</option></select></label>
    <label>Order <select id='im-order' onchange='buildImmersion()'><option value='rnd' selected>Random</option><option value='new'>Current sort</option></select></label>
    <button type='button' onclick='shuffleImmersionWall()' title='Shuffle all panels (Right arrow / N)'>Shuffle all panels</button>
  </div>
  <div id='im-wall' class='im-wall'></div>
</div>

<button type='button' id='btt' class='hid' title='Back to Top' aria-label='Back to Top' onclick="window.scrollTo({top:0,behavior:'smooth'})">__ICO_UP__</button>
<script>__JS__</script>
</body></html>
"""


if __name__ == "__main__":
    _entry()
