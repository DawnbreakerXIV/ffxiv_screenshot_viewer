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

Version history   (bump __version__ below and add a line here for every change)
-------------------------------------------------------------------------------
  1.0    2026-12-19  First public release. Standalone offline viewer for one or two
                     screenshot folders; FFXIV-style UI with Eorzea clock; favourites,
                     search, date filter, lightbox, slideshow and immersion wall;
                     auto-detects folders (Windows, macOS, Linux); sub-folders scanned;
                     several file-name date formats; nine interface themes (Dawn plus the
                     game's Dark, Light, Classic FF and Clear Blue / White / Green / Grey /
                     Pink); Lite mode and optional preview images for older computers;
                     privacy blur and masked paths; "Download .py File" / --serve folder
                     changing.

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
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

__version__ = "1.0"
RELEASE_DATE = "2026-12-19"

# ==============================================================================
# SETTINGS  (all optional - leave a value empty "" to auto-detect it)
# The "Download .py File" button and "Apply Now" rewrite the two folder lines.
# ==============================================================================

SCREENSHOT_DIR = ""          # your main screenshot folder
BACKUP_SCREENSHOT_DIR = ""   # optional second folder (external drive, NAS, backup...)
OUTPUT_HTML = ""             # where to write the viewer; empty = next to this script
SCAN_SUBFOLDERS = True       # also include screenshots that sit inside sub-folders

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
    return (raw or "").strip().strip('"').strip("'").strip()


def _as_path(raw: str) -> Path | None:
    raw = _clean(raw)
    if not raw:
        return None
    try:
        return Path(raw).expanduser()
    except (OSError, RuntimeError, ValueError):
        return None


def _is_dir(p: Path | None) -> bool:
    if p is None:
        return False
    try:
        return p.is_dir()
    except OSError:
        return False


def _resolve(p: Path) -> Path:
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
    except Exception:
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
    roots: list[Path] = []
    if os.name == "nt":
        system = (os.environ.get("SystemDrive") or "C:").upper()[:2]
        try:
            import ctypes
            drive_type = ctypes.windll.kernel32.GetDriveTypeW
        except Exception:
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
    return f"ffxiv_screenshots_v{__version__}.html"


def resolve_output_path() -> Path:
    name = output_name()
    p = _as_path(OUTPUT_HTML)
    if p is not None:
        return _resolve(p if p.suffix.lower() in (".html", ".htm") else p / name)
    sp = _script_path()
    return (sp.parent if sp else Path.cwd()) / name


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
    try:
        dt = datetime.fromtimestamp(mtime)  # local wall clock, same convention as file-name dates
        return _mk_ts(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)
    except (OverflowError, OSError, ValueError):
        return 0


def _md5_hex(text: str) -> str:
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
    if folder is None:
        return ""
    uri = _resolve(folder).as_uri()
    return uri if uri.endswith("/") else uri + "/"


def day_count(items: list[dict]) -> int:
    days = set()
    for it in items:
        if it["ts"]:
            days.add(it["ts"] // 86_400_000)
    return len(days)


# ==============================================================================
# Self-source (used by "Download .py File") + config rewriting
# ==============================================================================

def _script_path() -> Path | None:
    try:
        return Path(__file__).resolve()
    except NameError:
        return None


def get_script_source() -> str:
    p = _script_path()
    if p is None:
        return ""
    try:
        return p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _py_literal(val: str) -> str:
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
        except Exception:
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
                except Exception:
                    continue

    return "", f"No folder dialog available ({tk_error or 'tkinter missing'}). Type the path instead."


# ==============================================================================
# CSS  (FFXIV-style UI: dark glass windows, parchment text, bevelled gold frames)
# ==============================================================================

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
::selection{background:rgba(var(--ac),.34);color:var(--sel-txt)}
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
.tgl-row small{display:block;margin-top:2px;font-size:11px;font-weight:400;color:var(--mut)}
.switch{position:relative;width:40px;height:20px;flex:0 0 auto}
.fpop .switch input{position:absolute;inset:0;width:100%;height:100%;margin:0;padding:0;border:none;background:transparent;opacity:0;cursor:pointer;z-index:2}
.switch i{position:absolute;inset:0;border-radius:3px;background:var(--inset);border:1px solid var(--frame);transition:all .3s var(--ease)}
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
.status-strip{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin:14px 2px 12px;font-size:12.5px;color:var(--page-mut);letter-spacing:.02em}
.status-strip strong{color:var(--page-ac2);font-variant-numeric:tabular-nums}

.ss-grid{display:grid;grid-template-columns:repeat(var(--cols,3),minmax(0,1fr));gap:14px}
.ss-card{
  position:relative;display:flex;flex-direction:column;overflow:hidden;border-radius:var(--rad);contain:layout style paint;color:var(--txt);
  content-visibility:auto;contain-intrinsic-size:auto 300px auto var(--ch,300px); /* off-screen cards cost ~nothing to lay out */
  background:var(--card-bg);border:1px solid var(--card-bdr);box-shadow:inset 0 0 0 1px rgba(0,0,0,.55),0 6px 18px rgba(0,0,0,.42);
  transition:border-color .3s var(--ease),transform .3s var(--ease),box-shadow .3s var(--ease);
}
.ss-card:hover{transform:translateY(-3px);border-color:var(--page-ac);box-shadow:inset 0 0 0 1px rgba(0,0,0,.55),0 14px 34px rgba(0,0,0,.55),0 0 18px rgba(var(--page-ac-rgb),.2)}
.ss-card::before,.ss-card::after{content:"";position:absolute;width:15px;height:15px;z-index:3;pointer-events:none;opacity:0;transition:opacity .3s var(--ease),transform .3s var(--ease)}
.ss-card::before{top:6px;left:6px;border-top:2px solid var(--page-ac2);border-left:2px solid var(--page-ac2);transform:translate(4px,4px)}
.ss-card::after{right:6px;bottom:42px;border-bottom:2px solid var(--page-ac2);border-right:2px solid var(--page-ac2);transform:translate(-4px,-4px)}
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
.ss-subdate.fd{font-style:italic}   /* date taken from the file, not from its name */
.ss-subdate{font-size:11.5px;color:var(--mut);font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}

/* heart = CSS mask, so thousands of cards need no icon markup */
.fav-btn,.heart{color:var(--mut)}
.mbtn .heart{color:var(--btn-txt2)}   /* the lightbox button is dark in the light themes: the heart must stay visible */
.fav-btn{position:relative;flex:0 0 auto;width:28px;height:28px;padding:0;display:flex;align-items:center;justify-content:center;background:none;border:none;cursor:pointer;transition:color .25s var(--ease),transform .25s var(--ease)}
.fav-btn::before,.heart::before{content:"";display:block;width:17px;height:17px;background:currentColor;-webkit-mask:var(--heart-o) center/contain no-repeat;mask:var(--heart-o) center/contain no-repeat}
.fav-btn:hover{color:var(--fav);transform:scale(1.15)}
.fav-btn.fav,.fav-on .heart{color:var(--fav)}
.fav-btn.fav::before,.fav-on .heart::before{-webkit-mask-image:var(--heart-f);mask-image:var(--heart-f);filter:drop-shadow(0 0 6px rgba(var(--fav-rgb),.55))}
.fav-btn.pop::before{animation:heart .5s var(--ease)}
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
.sep-line{flex:1;height:1px;background:linear-gradient(90deg,rgba(var(--page-ac-rgb),.4),rgba(var(--page-ac-rgb),.08) 60%,transparent)}
.ss-sep.year .sep-line{background:linear-gradient(90deg,rgba(var(--page-ac-rgb),.6),rgba(var(--page-ac-rgb),.12) 65%,transparent)}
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


# ==============================================================================
# THEMES  - "Dawn" is the original look; the other eight imitate the game's own UI themes
# (Dark, Light, Classic FF, Clear Blue / White / Green / Grey / Pink). Everything is drawn with
# CSS only: no images, no network. Each theme is just a set of CSS variables (see CSS_BASE).
# To tweak a colour, edit the value here and re-run the script.
# ==============================================================================

_TAB_H = 36   # every tab / button row is 36px tall in every theme


def _px(v: float) -> str:
    return f"{v:g}px"


def _x(side: str, off: float) -> str:
    if side == "L":
        return _px(off) if off else "0"
    return f"calc(100% - {_px(off)})" if off else "100%"


def _y(v: float) -> str:
    if v <= 0:
        return "0"
    if v >= _TAB_H - 4:                       # bottom edge: stay glued to the bottom whatever the rounding
        return "100%" if v >= _TAB_H else f"calc(100% - {_px(_TAB_H - v)})"
    return _px(v)


def _poly(pts) -> str:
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
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16), 255)


def _png_uri(rows, pal) -> str:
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
html[data-theme='classic'] .ss-sep .sep-line{background:#5a5fd8;height:2px}
html[data-theme='classic'] .ss-sep.year .sep-line{background:#8c96f4}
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
    "fav": "#e4697b", "fav_rgb": "228,105,123", "err": "#ff9aa6", "ok": "#8fe0b4",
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
        "txt": "#4d3322", "txt_hi": "#2a1608", "mut": "#7d634c", "faint": "#9a8068", "sel_txt": "#2a1608",
        "gold": "#a05a12", "gold_2": "#6e3a06", "gold_3": "#c88a42", "ac": "170,100,30", "on_ac": "#fff8ea",
        "ae": "47,111,168", "aether": "#2f6fa8",
        "fav": "#d8485f", "fav_rgb": "216,72,95", "err": "#b3203c", "ok": "#1e7a46",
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
        "fav": "#ff8aa8", "fav_rgb": "255,138,168",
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
        "fav": "#ff8aa0", "fav_rgb": "255,138,160",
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
        "txt": "#5a392f", "txt_hi": "#3a2018", "mut": "#7c6a62", "faint": "#948480", "sel_txt": "#2a1208",
        "gold": "#a65a1c", "gold_2": "#74360a", "gold_3": "#c88040", "ac": "170,98,36", "on_ac": "#ffffff",
        "ae": "47,111,168", "aether": "#2f6fa8",
        "fav": "#c8324f", "fav_rgb": "200,50,79", "err": "#b3203c", "ok": "#1e7a46",
        "win": "radial-gradient(ellipse 85% 90% at 50% 45%,#b1b4b7 0%,#c2c5c8 55%,#d6d9dc 100%)",
        "win_solid": "radial-gradient(ellipse 85% 90% at 50% 45%,#b1b4b7 0%,#c2c5c8 55%,#d6d9dc 100%)",
        "win_border": "2px solid #e2e4e6",
        "win_edge": "inset 0 0 16px rgba(255,255,255,.55),inset 0 0 0 1px rgba(80,80,84,.7)",
        "win_shadow": "0 0 0 1px #3a3b3d,0 14px 34px rgba(0,0,0,.5)", "r_win": "2px",
        "line": "rgba(80,70,70,.4)", "bdr": "rgba(70,60,60,.28)", "bdr_hi": "rgba(166,90,28,.8)", "frame": "#e2e4e6",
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
        "sact": "linear-gradient(180deg,#f8c680,#e09a3c)", "sact_bdr": "#fff0d0", "sact_txt": "#2a1608",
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
        "fav": "#ff9aa8", "fav_rgb": "255,154,168",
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
        "fav": "#ee7088", "fav_rgb": "238,112,136",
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
        "sact": "linear-gradient(180deg,#f2dcae,#c8a468)", "sact_bdr": "#f8ead0", "sact_txt": "#1a140a",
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
        "txt": "#5c2f40", "txt_hi": "#3a1424", "mut": "#86566a", "faint": "#a07688", "sel_txt": "#3a1424",
        "gold": "#b02a8a", "gold_2": "#7e1a62", "gold_3": "#d060b0", "ac": "176,42,138", "on_ac": "#ffffff",
        "ae": "122,58,176", "aether": "#7a3ab0",
        "fav": "#c82a52", "fav_rgb": "200,42,82", "err": "#b3203c", "ok": "#1e7a46",
        "win": "radial-gradient(ellipse 85% 90% at 50% 45%,#e5aada 0%,#ebb8e2 55%,#f3c9ec 100%)",
        "win_solid": "radial-gradient(ellipse 85% 90% at 50% 45%,#e5aada 0%,#ebb8e2 55%,#f3c9ec 100%)",
        "win_border": "2px solid #f8d4f2",
        "win_edge": "inset 0 0 18px rgba(255,255,255,.4),inset 0 0 0 1px rgba(120,50,100,.55)",
        "win_shadow": "0 0 0 1px #4a2040,0 14px 34px rgba(0,0,0,.5)", "r_win": "2px",
        "line": "rgba(150,60,120,.45)", "bdr": "rgba(120,50,100,.3)", "bdr_hi": "rgba(176,42,138,.8)", "frame": "#f8d4f2",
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
        "sact": "linear-gradient(180deg,#ffe8a2,#f2b040)", "sact_bdr": "#fff4cc", "sact_txt": "#4a2208",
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
CSS = CSS_BASE.strip() + "\n" + _theme_css() + "\n" + CLASSIC_CSS.strip()


# ==============================================================================
# Embedded display font (so the page makes ZERO network requests)
# Cinzel (c) 2020 The Cinzel Project Authors (https://github.com/NDISCOVER/Cinzel)
# Licensed under the SIL Open Font License 1.1 - https://scripts.sil.org/OFL
# Subset to basic Latin; weight 600.
# ==============================================================================

FONT_CINZEL_B64 = (
    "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"
)

FONT_FACE_CSS = (
    "@font-face{font-family:'Cinzel';font-style:normal;font-weight:600;font-display:swap;"
    "src:url(data:font/woff2;base64," + FONT_CINZEL_B64 + ") format('woff2')}"
)


# ==============================================================================
# JavaScript (runs inside the generated HTML)
# ==============================================================================

JS = r"""
const $=id=>document.getElementById(id);
const SK='ffxiv_ss_favs_v1',PREFS_KEY='ffxiv_ss_prefs_v3';
const MONTHS=['January','February','March','April','May','June','July','August','September','October','November','December'];
const MON3=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const SRCS=['local','backup'];
const SRC_LABEL={local:LABELS[0],backup:LABELS[1]};
const MEDIA_REDUCE=!!(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches);
const HAS_ANIM=!!(window.Element&&Element.prototype.animate);
let REDUCE=MEDIA_REDUCE||!HAS_ANIM,LITE=false;
function setLite(on){
  LITE=!!on;
  REDUCE=MEDIA_REDUCE||LITE||!HAS_ANIM;
  document.body.classList.toggle('lite',LITE);
  const t=$('flite');if(t)t.checked=LITE;
}
const IS_MAC=/Mac|iPhone|iPad|iPod/.test(navigator.platform||navigator.userAgent||'');
const getFsEl=()=>document.fullscreenElement||document.webkitFullscreenElement;
/* censor the user-name part of file names like "USERNAME 02_06_2021 17_10_26.png" (never the game's own names) */
function maskName(n){
  const m=/^(.+?)( \d{2}_\d{2}_\d{4} \d{2}_\d{2}_\d{2}(?: \(\d+\))?\.\w+)$/.exec(n)||/^(.+?)([ _T-]+\d{4}-\d{2}-\d{2}[ _T-]\d{2}[-_.]\d{2}[-_.]\d{2}.*)$/.exec(n);
  if(!m||/^(final\s*fantasy|ffxiv)/i.test(m[1]))return n;
  return '\u2022\u2022\u2022'+m[2];
}
/* accent- and case-insensitive text for searching (macOS stores \u00ea as two characters, keyboards type one) */
const fold=t=>String(t).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
function clearEl(el){while(el.firstChild)el.removeChild(el.firstChild);}
/* hide the OS user name in anything shown on screen (screenshots you share stay private) */
function maskPath(p){
  return String(p||'').replace(/^([A-Za-z]:[\\\/]+Users[\\\/]+)[^\\\/]+/i,'$1\u2022\u2022\u2022').replace(/^(\/(?:home|Users)\/)[^\/]+/,'$1\u2022\u2022\u2022');
}
const EASE='cubic-bezier(.22,.8,.2,1)';
const pad2=n=>n<10?'0'+n:''+n;
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
function lsGet(k){try{return localStorage.getItem(k);}catch(e){return null;}}
function lsSet(k,v){try{localStorage.setItem(k,v);}catch(e){}}

/* ---------- data ---------- */
const D=RAW.map((r,i)=>{
  const t=r[2],rel=r[1],sl=rel.lastIndexOf('/'),n=rel.slice(sl+1),fl=r[4]|0;
  let d='',h=maskName(n);
  if(t){
    const dt=new Date(t);
    d=dt.getUTCFullYear()+'-'+pad2(dt.getUTCMonth()+1)+'-'+pad2(dt.getUTCDate());
    h=MON3[dt.getUTCMonth()]+' '+pad2(dt.getUTCDate())+', '+dt.getUTCFullYear()+' \u00b7 '+pad2(dt.getUTCHours())+':'+pad2(dt.getUTCMinutes());
  }
  return {k:r[0],rel:rel,n:n,sub:sl>=0?rel.slice(0,sl):'',t:t,s:r[3],d:d,h:h,p:null,th:fl&1,fd:(fl&2)?1:0};
});
const DAYSET=[new Set(),new Set()];
D.forEach(m=>{if(m.d)DAYSET[m.s].add(m.d);});
function imgSrc(m){return IS_SERVED?'/img/'+m.k:PFX[m.s]+m.rel.split('/').map(encodeURIComponent).join('/');}
function thumbSrc(m){return IS_SERVED?'/thumb/'+m.k:THUMB_DIR+'/'+m.k+'.jpg';}
function cardSrc(m){return m.th?thumbSrc(m):imgSrc(m);}   /* small cached preview when available, original otherwise */
function plain(m){
  if(m.p===null){
    let hms='';
    if(m.t){const dt=new Date(m.t);hms=' '+pad2(dt.getUTCHours())+':'+pad2(dt.getUTCMinutes())+':'+pad2(dt.getUTCSeconds());}
    m.p=fold(m.rel+' '+m.h+hms+' '+m.d);
  }
  return m.p;
}

/* ---------- state ---------- */
let curSource='local',curTab='all';
let ci=0,mList=[],fromImm=false,isAuto=false,tmr=null,rstZ=null,zoomLv=1;
let FAV=new Set();
try{FAV=new Set(JSON.parse(lsGet(SK)||'[]'));}catch(e){}
let imAuto=true,imInspect=true,imImgSecs=8,imCount=12,imOriginalScroll=0;
let imPool=[],imQueue=[],imPanels=[],imErrs=0,imIdleT=null;

/* ---------- overlays ---------- */
const OVS=['mod','pmod','hmod','immersion'];
function syncLock(){document.body.classList.toggle('lock',OVS.some(id=>!$(id).classList.contains('hid')));}
function showOv(id){$(id).classList.remove('hid');syncLock();}
function hideOv(id){$(id).classList.add('hid');syncLock();}

function toast(msg,bad){
  let t=$('toast');
  if(!t){t=document.createElement('div');t.id='toast';t.setAttribute('role','status');document.body.appendChild(t);}
  t.textContent=msg;
  t.className=bad?'bad':'';
  void t.offsetWidth;
  t.classList.add('show');
  clearTimeout(t._t);
  t._t=setTimeout(()=>t.classList.remove('show'),bad?5200:3000);
}

/* ---------- prefs ---------- */
function clampCols(v){const n=parseInt(v,10);return Number.isNaN(n)?3:clamp(n,1,10);}
function savePrefs(){
  lsSet(PREFS_KEY,JSON.stringify({sort:$('fsort').value,cols:clampCols($('fsize').value),imgSecs:imImgSecs,imInspect:imInspect,source:curSource,seps:$('fsep').checked,lite:LITE}));
}

/* ---------- animated numbers ---------- */
let firstApply=true;
function setNum(el,to){
  if(!el)return;
  to=+to||0;
  const from=parseInt(el.textContent.replace(/\D/g,''),10);
  cancelAnimationFrame(el._r);
  if(REDUCE||firstApply||isNaN(from)||from===to){el.textContent=to.toLocaleString();return;}
  const t0=performance.now(),dur=560;
  const step=t=>{
    const k=Math.min(1,(t-t0)/dur),e=1-Math.pow(1-k,3);
    el.textContent=Math.round(from+(to-from)*e).toLocaleString();
    if(k<1)el._r=requestAnimationFrame(step);
  };
  el._r=requestAnimationFrame(step);
}

/* ---------- sliding indicators for segmented controls ---------- */
function moveInd(wrap){
  const w=typeof wrap==='string'?$(wrap):wrap;
  if(!w)return;
  const ind=w.querySelector('.ind'),a=w.querySelector('button.act');
  if(!ind||!a||!a.offsetWidth)return;
  ind.style.width=a.offsetWidth+'px';
  ind.style.height=a.offsetHeight+'px';
  ind.style.transform='translate('+a.offsetLeft+'px,'+a.offsetTop+'px)';
  if(!ind.classList.contains('ready')){void ind.offsetWidth;ind.classList.add('ready');}
}
function moveAllInd(){['src-switch','view-tabs','pslot-sw'].forEach(moveInd);}

/* ---------- Eorzea time ---------- */
/* 1 Eorzean hour = 175 real seconds, so ET runs at 3600/175 = 144/7 times real time. One Eorzean MINUTE is only
   ~2.92 real seconds, so a 1-second poll could show the old minute for up to a third of one. Instead of polling,
   each tick schedules the next one for the exact moment the next Eorzean minute starts. */
const ET_RATE=144/7;
let etLast='',etTimer=0;
function tickET(){
  const now=Date.now()*ET_RATE;
  const et=now%86400000;
  const h=Math.floor(et/3600000),m=Math.floor(et%3600000/60000);
  const txt=pad2(h)+':'+pad2(m);
  if(txt!==etLast){
    etLast=txt;
    const c=$('et-time').children;            /* 4 fixed-width digit cells + colon: the box never changes size */
    c[0].textContent=txt.charAt(0);c[1].textContent=txt.charAt(1);c[3].textContent=txt.charAt(3);c[4].textContent=txt.charAt(4);
    $('et-pill').classList.toggle('night',!(h>=6&&h<18));
  }
  clearTimeout(etTimer);
  const wait=(60000-now%60000)/ET_RATE;        /* real ms until the next Eorzean minute begins */
  etTimer=setTimeout(tickET,Math.max(20,Math.ceil(wait)+3));
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)tickET();});

/* ---------- themes ---------- */
const THEME_KEY='ffxiv_ss_theme_v1';
let curTheme='dawn';
function setTheme(id,quiet,noSave){
  const t=THEMES_META.find(x=>x[0]===id)||THEMES_META[0];
  curTheme=t[0];
  const root=document.documentElement;
  root.setAttribute('data-theme',curTheme);
  root.classList.toggle('ff',curTheme!=='dawn');
  const mt=document.querySelector("meta[name='theme-color']");
  if(mt)mt.setAttribute('content',t[2]);
  document.querySelectorAll('.tchip').forEach(c=>{
    const on=c.getAttribute('data-t')===curTheme;
    c.classList.toggle('act',on);
    c.setAttribute('aria-pressed',on?'true':'false');
  });
  if(!noSave)lsSet(THEME_KEY,curTheme);       /* booting must never overwrite what the user saved */
  requestAnimationFrame(()=>{moveAllInd();setTimeout(moveAllInd,60);});   /* tab widths differ between themes */
  if(!quiet)toast('Theme: '+t[1]);
}
let fxRun=false,fxPend=null,fxToken=0;
/* choosing a theme: the new look is revealed by a soft circle of crystal light growing from the chip you clicked.
   Clicks made mid-effect are remembered (the last one wins) and played right after, so every click gets its own effect. */
function pickTheme(id,ev){
  let x=innerWidth/2,y=innerHeight/2;
  const el=ev&&ev.currentTarget;
  if(el&&el.getBoundingClientRect){const r=el.getBoundingClientRect();x=r.left+r.width/2;y=r.top+r.height/2;}
  if(REDUCE||LITE){if(id!==curTheme)setTheme(id);return;}
  const job={id:id,x:x,y:y};
  if(fxRun){fxPend=job;return;}
  if(id===curTheme)return;
  fxStart(job);
}
function fxStart(j){
  fxRun=true;const tok=++fxToken;
  const root=document.documentElement,fx=$('tfx');
  const R=Math.ceil(Math.hypot(Math.max(j.x,innerWidth-j.x),Math.max(j.y,innerHeight-j.y)))+300;
  root.style.setProperty('--fx-x',j.x+'px');root.style.setProperty('--fx-y',j.y+'px');root.style.setProperty('--fx-R',R+'px');
  const vt=typeof document.startViewTransition==='function';
  fx.classList.remove('go','vt');void fx.offsetWidth;
  fx.classList.add('go');if(vt)fx.classList.add('vt');
  fx.querySelectorAll('.tf-sp').forEach(s=>s.remove());
  for(let i=0;i<34;i++){                      /* motes of crystal light drifting up from the wave front */
    const s=document.createElement('i');s.className='tf-sp';
    const a=Math.random()*6.283,d=R*(.12+Math.random()*.68);
    s.style.left=(j.x+Math.cos(a)*d)+'px';s.style.top=(j.y+Math.sin(a)*d)+'px';
    s.style.width=s.style.height=(5+Math.random()*7)+'px';
    fx.appendChild(s);
    s.animate([{opacity:0,transform:'translateY(0) rotate(45deg) scale(.2)'},{opacity:1,transform:'translateY(-30px) rotate(45deg) scale(1)',offset:.3},
               {opacity:0,transform:'translateY(-'+(70+Math.random()*90)+'px) rotate(45deg) scale(.4)'}],
              {duration:675+Math.random()*375,delay:75+(d/R)*260+Math.random()*190,fill:'both',easing:'ease-out'});
  }
  const done=()=>{
    if(tok!==fxToken)return;
    fx.classList.remove('go','vt');fx.querySelectorAll('.tf-sp').forEach(s=>s.remove());fxRun=false;
    const p=fxPend;fxPend=null;
    if(p&&p.id!==curTheme)fxStart(p);
  };
  if(vt){
    let t;
    try{
      t=document.startViewTransition(()=>{setTheme(j.id);moveAllInd();});   /* sync: the page doesn't paint (or run rAF) until this returns */
    }catch(e){setTheme(j.id);setTimeout(done,900);return;}
    t.finished.then(done,done);
    setTimeout(done,2200);
  }else{
    setTimeout(()=>{if(tok===fxToken)setTheme(j.id);},225);
    setTimeout(done,900);
  }
}
/* while a view transition runs the browser treats the page as one flat picture, so clicks land on <html>, not on the chip.
   Catch those clicks and hand them to the chip under the pointer, so rapid-fire picks always register. */
document.addEventListener('click',e=>{
  if(!fxRun||(e.target.closest&&e.target.closest('.tchip')))return;
  const c=[...document.querySelectorAll('.tchip')].find(c=>{const r=c.getBoundingClientRect();return r.width&&e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom;});
  if(c){e.stopPropagation();e.preventDefault();pickTheme(c.getAttribute('data-t'),{currentTarget:c});}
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
function togThemePop(e){
  if(e)e.stopPropagation();
  if($('tpop').classList.contains('hid'))openThemePop();else closeThemePop();
}

/* ---------- favourites ---------- */
let CARDS=[],KEYMAP=new Map();
function saveFav(){lsSet(SK,JSON.stringify([...FAV]));}
function favCount(){
  const si=SRCS.indexOf(curSource);let n=0;
  for(let i=0;i<D.length;i++){if(D[i].s===si&&FAV.has(D[i].k))n++;}
  return n;
}
function updFavCount(){setNum($('fav-count'),favCount());}
function paintFav(card,on){
  const b=card.querySelector('.fav-btn');
  if(!b)return;
  b.classList.toggle('fav',on);
  b.setAttribute('aria-pressed',on?'true':'false');
  return b;
}
function togFav(k){
  const on=!FAV.has(k);
  if(on)FAV.add(k);else FAV.delete(k);
  saveFav();
  const card=KEYMAP.get(k);
  if(card){
    const b=paintFav(card,on);
    if(on&&b){b.classList.remove('pop');void b.offsetWidth;b.classList.add('pop');setTimeout(()=>b.classList.remove('pop'),700);}
  }
  updFavCount();
  updModalFavBtn();
  if(curTab==='fav')applyFilters();
}
function togM(){const m=D[ci];if(m)togFav(m.k);}
function updModalFavBtn(){
  const m=D[ci],fb=$('mfav');
  if(!m||!fb)return;
  const on=FAV.has(m.k);
  fb.classList.toggle('fav-on',on);
  $('mfav-lbl').textContent=on?'Favourited':'Favourite';
}

/* ---------- grid ---------- */
let domIdx=[],visIdx=[],visSet=new Set(),seps=[],lastSepSig='',flipAnims=[],rndOrder=null;
const sortCache={};

function buildGrid(){
  const out=new Array(D.length);
  for(let i=0;i<D.length;i++){
    const m=D[i];
    out[i]='<article class="ss-card" data-i="'+i+'" data-k="'+m.k+'"><div class="ss-med" role="button" tabindex="0" aria-label="Open '+esc(maskName(m.n))+'"><img loading="lazy" decoding="async" alt="" src="'+cardSrc(m)+'"></div>'
      +'<div class="ss-foot"><span class="ss-subdate'+(m.fd?' fd" title="Date taken from the file\'s modified date':'')+'">'+esc(m.h)+'</span><button type="button" class="fav-btn" aria-pressed="false" aria-label="Toggle favourite" title="Favourite"></button></div></article>';
  }
  const g=$('grid');
  g.innerHTML=out.join('');
  CARDS=Array.from(g.children);
  CARDS.forEach(c=>KEYMAP.set(c.dataset.k,c));
  domIdx=D.map((_,i)=>i);
  visIdx=domIdx.slice();
  visSet=new Set(visIdx);
  FAV.forEach(k=>{const c=KEYMAP.get(k);if(c)paintFav(c,true);});
}

$('grid').addEventListener('load',e=>{if(e.target.tagName==='IMG')e.target.classList.add('ld');},true);
$('grid').addEventListener('error',e=>{
  const t=e.target;
  if(t.tagName!=='IMG')return;
  const card=t.closest('.ss-card'),m=card&&D[+card.dataset.i];
  if(m&&m.th&&!t.dataset.fb){t.dataset.fb='1';t.src=imgSrc(m);return;}   /* preview missing -> fall back to the original */
  t.classList.add('ld','bad');
},true);
$('grid').addEventListener('click',e=>{
  const card=e.target.closest('.ss-card');
  if(!card)return;
  if(e.target.closest('.fav-btn')){togFav(card.dataset.k);return;}
  if(e.target.closest('.ss-med'))openGridM(+card.dataset.i);
});
$('grid').addEventListener('keydown',e=>{
  if((e.key==='Enter'||e.key===' ')&&e.target.classList&&e.target.classList.contains('ss-med')){
    e.preventDefault();
    const card=e.target.closest('.ss-card');
    if(card)openGridM(+card.dataset.i);
  }
});

function shuffle(arr){
  for(let i=arr.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[arr[i],arr[j]]=[arr[j],arr[i]];}
  return arr;
}
function sortedIdx(mode){
  if(mode==='rnd'){
    if(!rndOrder||rndOrder.length!==D.length)rndOrder=shuffle(D.map((_,i)=>i));
    return rndOrder;
  }
  if(!sortCache[mode]){
    const a=D.map((_,i)=>i),old=mode==='old';
    a.sort((x,y)=>{
      const tx=D[x].t,ty=D[y].t;
      if(!tx!==!ty)return tx?-1:1;          // undated captures always last
      const d=ty-tx;
      return (old?-d:d)||x-y;
    });
    sortCache[mode]=a;
  }
  return sortCache[mode];
}
function reorderGrid(order){
  let same=order.length===domIdx.length;
  if(same){for(let k=0;k<order.length;k++){if(order[k]!==domIdx[k]){same=false;break;}}}
  if(same)return;
  const frag=document.createDocumentFragment();
  for(let k=0;k<order.length;k++)frag.appendChild(CARDS[order[k]]);
  $('grid').appendChild(frag);
  domIdx=order.slice();
}
function computeVisible(order){
  const q=fold($('fq').value.trim());
  let from=$('ffrom').value,to=$('fto').value;
  if(from&&to&&from>to){const x=from;from=to;to=x;}
  const si=SRCS.indexOf(curSource),favOnly=curTab==='fav',out=[];
  for(let k=0;k<order.length;k++){
    const i=order[k],m=D[i];
    if(m.s!==si)continue;
    if(favOnly&&!FAV.has(m.k))continue;
    if(from&&(!m.d||m.d<from))continue;
    if(to&&(!m.d||m.d>to))continue;
    if(q&&plain(m).indexOf(q)<0)continue;
    out.push(i);
  }
  return out;
}
function updBadge(){
  const active=!!$('fq').value.trim()||!!$('ffrom').value||!!$('fto').value||$('fsort').value!=='new';
  $('fbadge').classList.toggle('hid',!active);
}

/* ---------- FLIP animation (only ever touches cards near the viewport) ---------- */
function nearList(list){
  const vh=window.innerHeight,band=vh*.6;
  let lo=0,hi=list.length;
  while(lo<hi){
    const mid=(lo+hi)>>1;
    if(CARDS[list[mid]].getBoundingClientRect().bottom>-band)hi=mid;else lo=mid+1;
  }
  const out=[];
  for(let k=lo;k<list.length&&out.length<180;k++){
    const el=CARDS[list[k]],r=el.getBoundingClientRect();
    if(r.top>vh+band)break;
    out.push([el,r]);
  }
  return out;
}
function flipSnapshot(){
  const snap=new Map(nearList(visIdx));         // measure what the user SEES, then cancel running animations
  flipAnims.forEach(a=>{try{a.cancel();}catch(e){}});
  flipAnims=[];
  return snap;
}
function flipPlay(before,visible,newSet){
  if(REDUCE)return;
  let n=0;
  for(const [el,r] of nearList(visible)){
    const b=before.get(el);
    if(b){
      const dx=b.left-r.left,dy=b.top-r.top,sx=b.width/(r.width||1),sy=b.height/(r.height||1);
      if(Math.abs(dx)<1&&Math.abs(dy)<1&&Math.abs(sx-1)<.01&&Math.abs(sy-1)<.01)continue;
      flipAnims.push(el.animate(
        [{transformOrigin:'0 0',transform:'translate('+dx+'px,'+dy+'px) scale('+sx+','+sy+')'},{transformOrigin:'0 0',transform:'none'}],
        {duration:520,easing:EASE}
      ));
    }else{
      flipAnims.push(el.animate(
        [{opacity:0,transform:'translateY(16px) scale(.97)'},{opacity:1,transform:'none'}],
        {duration:460,delay:Math.min(n++,14)*20,easing:EASE,fill:'backwards'}
      ));
    }
  }
  let g=0;
  before.forEach((b,el)=>{
    if(g>=40||newSet.has(+el.dataset.i))return;
    g++;
    const gh=el.cloneNode(true);
    gh.removeAttribute('data-i');gh.removeAttribute('data-k');
    gh.classList.remove('hid');gh.classList.add('ghost');
    Object.assign(gh.style,{position:'fixed',left:b.left+'px',top:b.top+'px',width:b.width+'px',height:b.height+'px',margin:'0',pointerEvents:'none',zIndex:'5'});
    document.body.appendChild(gh);
    const a=gh.animate([{opacity:1,transform:'scale(1)'},{opacity:0,transform:'scale(.93)'}],{duration:280,easing:'ease-out',fill:'forwards'});
    a.onfinish=a.oncancel=()=>gh.remove();
    setTimeout(()=>gh.remove(),900);
  });
}
function introAnim(){
  if(REDUCE)return;
  const vh=window.innerHeight;let n=0;
  for(let k=0;k<visIdx.length&&n<28;k++){
    const el=CARDS[visIdx[k]];
    if(el.getBoundingClientRect().top>vh)break;
    el.animate([{opacity:0,transform:'translateY(20px) scale(.97)'},{opacity:1,transform:'none'}],{duration:640,delay:n*40,easing:EASE,fill:'backwards'});
    n++;
  }
}

/* ---------- month / year separators ---------- */
function mkSep(kind,label,count,still){
  const el=document.createElement('div');
  el.className='ss-sep '+kind+(still?' still':'');
  el.innerHTML='<span class="sep-dia"></span><span class="sep-lbl">'+esc(label)+'</span><span class="sep-line"></span><span class="sep-cnt">'+count.toLocaleString()+'</span>';
  return el;
}
function buildSeps(visible){
  if(!$('fsep').checked||$('fsort').value==='rnd'||!visible.length){lastSepSig='';return;}
  const groups=[];
  for(let k=0;k<visible.length;k++){
    const i=visible[k],m=D[i],key=m.d?m.d.slice(0,7):'none';
    let g=groups[groups.length-1];
    if(!g||g.key!==key){g={key:key,y:m.d?m.d.slice(0,4):'',mo:m.d?+m.d.slice(5,7):0,first:i,count:0};groups.push(g);}
    g.count++;
  }
  const yt={};
  groups.forEach(g=>{if(g.y)yt[g.y]=(yt[g.y]||0)+g.count;});
  const sig=groups.map(g=>g.key+':'+g.count).join('|');
  const still=sig===lastSepSig;
  lastSepSig=sig;
  const grid=$('grid');let prevY=null;
  groups.forEach(g=>{
    const card=CARDS[g.first];
    if(g.y&&g.y!==prevY){const s=mkSep('year',g.y,yt[g.y],still);grid.insertBefore(s,card);seps.push(s);prevY=g.y;}
    const s=mkSep('month',g.mo?MONTHS[g.mo-1]:'Undated',g.count,still);
    grid.insertBefore(s,card);seps.push(s);
  });
}

const EMPTY_ICO='<svg class="e-ico" width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><polygon points="12 2 20 9 16 22 8 22 4 9"/><polyline points="12 2 15 9 12 22 9 9 12 2"/><line x1="4" y1="9" x2="20" y2="9"/></svg>';
function updEmpty(n){
  const el=$('empty');
  if(n){el.classList.add('hid');return;}
  const total=META[curSource].count;
  const filtered=!!$('fq').value.trim()||!!$('ffrom').value||!!$('fto').value;
  let h;
  if(total===0){
    const hasFolder=!!META[curSource].folder;
    h=EMPTY_ICO+'<div>'+(hasFolder?'No screenshots were found in your <b>'+esc(SRC_LABEL[curSource])+'</b>.':'No folder is set for your <b>'+esc(SRC_LABEL[curSource])+'</b> yet.')
      +'<br>Click <b>Choose Folder</b>, then '+(IS_SERVED?'<b>Apply Now</b>':'<b>Download .py File</b>, run it and refresh this page')+'.'
      +'<br><small>FFXIV saves screenshots in <code>Documents\\My Games\\FINAL FANTASY XIV - A Realm Reborn\\screenshots</code> by default.</small></div>'
      +'<button type="button" class="sbtn act" onclick="openPathModal()">Choose Folder</button>';
  }else if(curTab==='fav'&&!filtered){
    h=EMPTY_ICO+'<div>No favourites in this folder yet.<br>Tap the heart on any capture to keep it here.</div>';
  }else{
    h=EMPTY_ICO+'<div>No screenshots match your current search, date range, or filter.</div><button type="button" class="sbtn" onclick="clearFilters()">Reset filters</button>';
  }
  el.innerHTML=h;
  el.classList.remove('hid');
}

function applyFilters(){
  const animate=!firstApply&&!REDUCE;
  const before=animate?flipSnapshot():null;
  seps.forEach(s=>s.remove());seps=[];
  const order=sortedIdx($('fsort').value);
  reorderGrid(order);
  const visible=computeVisible(order),newSet=new Set(visible);
  for(let k=0;k<visIdx.length;k++){const i=visIdx[k];if(!newSet.has(i))CARDS[i].classList.add('hid');}
  for(let k=0;k<visible.length;k++){const i=visible[k];if(!visSet.has(i))CARDS[i].classList.remove('hid');}
  visIdx=visible;visSet=newSet;
  buildSeps(visible);
  updEmpty(visible.length);
  $('status-count').innerHTML='<strong>'+visible.length.toLocaleString()+'</strong> screenshot'+(visible.length===1?'':'s');
  const sv=$('fsort').value;
  $('status-sort').textContent=(sv==='old'?'Oldest first':sv==='rnd'?'Random':'Newest first')+(curTab==='fav'?' \u00b7 Favourites only':'');
  updBadge();
  if(animate)flipPlay(before,visible,newSet);else if(firstApply)introAnim();
  firstApply=false;
  setTimeout(updScroll,40);
}

/* tells content-visibility the true card height so scroll length + scrollbar stay exact */
let cardFoot=null;
function syncCardSize(){
  if(!visIdx.length)return;
  const g=$('grid'),el=CARDS[visIdx[0]];
  if(cardFoot===null){
    el.style.contentVisibility='visible';           // measure the REAL card, not its skipped placeholder
    const w=el.offsetWidth,h=el.offsetHeight;
    el.style.contentVisibility='';
    if(!w||!h)return;
    cardFoot=h-w*0.625;
  }
  const n=clampCols($('fsize').value),gap=parseFloat(getComputedStyle(g).columnGap)||14;
  const cw=(g.clientWidth-(n-1)*gap)/n;
  g.style.setProperty('--ch',Math.round(cw*0.625+cardFoot-2)+'px');
}

function applyCols(v,instant){
  const n=clampCols(v);
  const apply=()=>{
    $('fsize').value=String(n);
    $('fsize-val').textContent=n+(n===1?' col':' cols');
    $('grid').style.setProperty('--cols',String(n));
    syncCardSize();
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
  moveInd('src-switch');
  setNum($('pill-all-num'),info.count);
  setNum($('pill-days-num'),info.days);
  const pe=$('active-src-path');
  if(info.folder){pe.textContent=maskPath(info.folder);pe.title=maskPath(info.folder);pe.classList.remove('dim');}
  else{pe.textContent='No '+SRC_LABEL[curSource]+' set yet';pe.title='Click Change Folder to set one';pe.classList.add('dim');}
}
function setSource(src){
  if(src===curSource||SRCS.indexOf(src)<0)return;
  curSource=src;
  updateSourceHeader();
  updFavCount();
  applyFilters();
  savePrefs();
}
function setTab(t){
  curTab=t;
  ['all','fav'].forEach(x=>{
    $('tab-'+x).classList.toggle('act',t===x);
    $('pill-'+x).classList.toggle('act',t===x);
  });
  $('view-tabs').dataset.mode=t;
  moveInd('view-tabs');
  applyFilters();
}

/* ---------- custom scrollbar (pointer events: mouse + touch + pen) ---------- */
const cs=$('cscroll'),ct=$('cthumb');
let isDrag=false,dragY=0,dragTop=0,scrollTimer=0,scRaf=0;
function showScroll(){
  cs.classList.add('visible');
  clearTimeout(scrollTimer);
  scrollTimer=setTimeout(()=>{if(!isDrag)cs.classList.remove('visible');},850);
}
function updScroll(){
  const sh=document.documentElement.scrollHeight,ch=window.innerHeight;
  if(sh<=ch+4||getFsEl()){cs.classList.add('hid');return;}
  cs.classList.remove('hid');
  const trk=cs.clientHeight,th=Math.max(44,trk*(ch/sh)),maxT=Math.max(0,trk-th);
  const top=(sh>ch?window.scrollY/(sh-ch):0)*maxT;
  ct.style.height=th+'px';
  ct.style.transform='translate3d(0,'+top+'px,0)';
  ct._top=top;
}
function thumbScrollTo(top){
  const maxT=cs.clientHeight-ct.offsetHeight;
  if(maxT<=0)return;
  const sh=document.documentElement.scrollHeight-window.innerHeight;
  window.scrollTo({top:clamp(top/maxT,0,1)*sh,behavior:'auto'});
}
ct.addEventListener('pointerdown',e=>{
  e.preventDefault();e.stopPropagation();
  isDrag=true;dragY=e.clientY;dragTop=ct._top||0;
  try{ct.setPointerCapture(e.pointerId);}catch(x){}
  ct.classList.add('drag');
  document.documentElement.classList.add('dragging');
});
ct.addEventListener('pointermove',e=>{if(isDrag)thumbScrollTo(dragTop+(e.clientY-dragY));});
const endDrag=()=>{
  if(!isDrag)return;
  isDrag=false;ct.classList.remove('drag');
  document.documentElement.classList.remove('dragging');
  showScroll();
};
ct.addEventListener('pointerup',endDrag);
ct.addEventListener('pointercancel',endDrag);
cs.addEventListener('pointerdown',e=>{
  if(e.target===ct)return;
  thumbScrollTo(e.clientY-cs.getBoundingClientRect().top-ct.offsetHeight/2);
});
window.addEventListener('scroll',()=>{
  if(scRaf)return;
  scRaf=requestAnimationFrame(()=>{
    scRaf=0;
    showScroll();
    $('btt').classList.toggle('hid',window.scrollY<380);
    updScroll();
  });
},{passive:true});
let rzT=0;
window.addEventListener('resize',()=>{updScroll();moveAllInd();clearTimeout(rzT);rzT=setTimeout(syncCardSize,150);});

/* ---------- privacy blur ---------- */
function togBlur(){
  const on=document.body.classList.toggle('blurred');
  $('shield').classList.toggle('hid',!on);
  $('ieye').classList.toggle('act',on);
}

/* ---------- filter popover ---------- */
function openFilterPop(){
  closeThemePop();
  $('fpop').classList.remove('hid');$('ifilter').classList.add('act');
  $('fq').focus({preventScroll:true});
}
function togFilterPop(e){
  if(e)e.stopPropagation();
  if($('fpop').classList.contains('hid'))openFilterPop();else closeFilterPop();
}
function closeFilterPop(){
  dpCloseAll();
  if(!$('fpop').classList.contains('hid')){
    $('fpop').classList.add('hid');
    $('ifilter').classList.remove('act');
  }
}
function clearFilters(){
  $('fq').value='';
  dpSetVal('from','');dpSetVal('to','');
  $('fsort').value='new';
  $('fsep').checked=true;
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
$('fsort').addEventListener('change',()=>{if($('fsort').value==='rnd')rndOrder=null;savePrefs();applyFilters();});
$('fsep').addEventListener('change',()=>{savePrefs();applyFilters();});
$('flite').addEventListener('change',()=>{setLite($('flite').checked);savePrefs();toast($('flite').checked?'Lite mode on - animations and blur are off.':'Lite mode off.');});
let colRaf=0;
$('fsize').addEventListener('input',()=>{
  cancelAnimationFrame(colRaf);
  colRaf=requestAnimationFrame(()=>{applyCols($('fsize').value);setTimeout(updScroll,40);});
});
$('fsize').addEventListener('change',()=>{applyCols($('fsize').value);savePrefs();setTimeout(updScroll,40);});
document.addEventListener('click',e=>{
  if(!e.target.closest('#fpop')&&!e.target.closest('#ifilter'))closeFilterPop();
  if(!e.target.closest('#tpop')&&!e.target.closest('#itheme'))closeThemePop();
});

/* ---------- custom date picker ---------- */
const DP={from:{open:false,y:0,m:0,view:'days'},to:{open:false,y:0,m:0,view:'days'}};
function isoOf(y,m,d){return y+'-'+pad2(m+1)+'-'+pad2(d);}
function todayIso(){const t=new Date();return isoOf(t.getFullYear(),t.getMonth(),t.getDate());}
function fmtDay(iso){
  if(!iso)return 'Any date';
  const p=iso.split('-');
  return (+p[2])+' '+MON3[+p[1]-1]+' '+p[0];
}
function fpopClick(e){
  e.stopPropagation();
  if(!(e.target.closest&&e.target.closest('.dp')))dpCloseAll();
}
function dpAnyOpen(){return DP.from.open||DP.to.open;}
function dpCloseAll(){
  ['from','to'].forEach(k=>{
    if(!DP[k].open)return;
    DP[k].open=false;
    $('dp-'+k+'-pop').classList.add('hid');
    $('dp-'+k+'-btn').classList.remove('open');
  });
}
function dpToggle(k){
  const was=DP[k].open;
  dpCloseAll();
  if(was)return;
  const st=DP[k];
  let base=$('f'+k).value;
  if(!base){
    const days=[...DAYSET[SRCS.indexOf(curSource)]].sort();
    base=days.length?days[days.length-1]:todayIso();
  }
  const p=base.split('-');
  st.y=+p[0];st.m=+p[1]-1;st.view='days';st.open=true;
  dpRender(k);
  $('dp-'+k+'-pop').classList.remove('hid');
  $('dp-'+k+'-btn').classList.add('open');
}
function dpRender(k){
  const st=DP[k],pop=$('dp-'+k+'-pop'),days=DAYSET[SRCS.indexOf(curSource)];
  const vals=[$('ffrom').value,$('fto').value].filter(Boolean).sort();
  const q="'"+k+"'";
  let h='<div class="dp-body">';
  if(st.view==='months'){
    h+='<div class="dp-head"><button type="button" class="dp-nav" aria-label="Previous year" onclick="dpStep('+q+',-12)">&#8249;</button>'
      +'<button type="button" class="dp-title" onclick="dpView('+q+',\'days\')">'+st.y+'</button>'
      +'<button type="button" class="dp-nav" aria-label="Next year" onclick="dpStep('+q+',12)">&#8250;</button></div><div class="dp-months">';
    for(let i=0;i<12;i++){
      const key=st.y+'-'+pad2(i+1);
      let has=false;
      for(const d of days){if(d.startsWith(key)){has=true;break;}}
      h+='<button type="button" class="dp-mo'+(i===st.m?' cur':'')+(has?' has':'')+'" onclick="dpMonth('+q+','+i+')">'+MON3[i]+'</button>';
    }
    h+='</div>';
  }else{
    const first=(new Date(st.y,st.m,1).getDay()+6)%7;
    const dim=new Date(st.y,st.m+1,0).getDate();
    const today=todayIso();
    h+='<div class="dp-head"><button type="button" class="dp-nav" aria-label="Previous month" onclick="dpStep('+q+',-1)">&#8249;</button>'
      +'<button type="button" class="dp-title" onclick="dpView('+q+',\'months\')">'+MONTHS[st.m]+' '+st.y+'</button>'
      +'<button type="button" class="dp-nav" aria-label="Next month" onclick="dpStep('+q+',1)">&#8250;</button></div>';
    h+='<div class="dp-wd"><span>Mo</span><span>Tu</span><span>We</span><span>Th</span><span>Fr</span><span>Sa</span><span>Su</span></div><div class="dp-days">';
    for(let i=0;i<first;i++)h+='<span></span>';
    for(let d=1;d<=dim;d++){
      const iso=isoOf(st.y,st.m,d);
      let c='dp-d';
      if(days.has(iso))c+=' has';
      if(iso===today)c+=' today';
      if(vals.length===2&&iso>vals[0]&&iso<vals[1])c+=' in';
      if(vals.length&&(iso===vals[0]||iso===vals[vals.length-1]))c+=' edge';
      h+='<button type="button" class="'+c+'" onclick="dpPick('+q+',\''+iso+'\')">'+d+'</button>';
    }
    h+='</div>';
  }
  h+='<div class="dp-foot"><button type="button" class="dp-link" onclick="dpPick('+q+',\'\')">Clear</button>'
    +'<button type="button" class="dp-link" onclick="dpPick('+q+',\'TODAY\')">Today</button></div></div>';
  pop.innerHTML=h;
}
function dpStep(k,delta){
  const st=DP[k];
  if(Math.abs(delta)===12){st.y+=delta/12;}
  else{
    st.m+=delta;
    if(st.m<0){st.m=11;st.y--;}
    if(st.m>11){st.m=0;st.y++;}
  }
  dpRender(k);
}
function dpView(k,v){DP[k].view=v;dpRender(k);}
function dpMonth(k,i){DP[k].m=i;DP[k].view='days';dpRender(k);}
function dpSetVal(k,iso){
  $('f'+k).value=iso||'';
  $('dp-'+k+'-txt').textContent=fmtDay(iso);
  $('dp-'+k+'-btn').classList.toggle('set',!!iso);
}
function dpPick(k,iso){
  if(iso==='TODAY')iso=todayIso();
  dpSetVal(k,iso);
  dpCloseAll();
  $('f'+k).dispatchEvent(new Event('change'));
}

/* ---------- lightbox ---------- */
function setFromImm(on){
  fromImm=!!on;
  $('mod').classList.toggle('from-imm',fromImm);
  $('miback').classList.toggle('hid',!fromImm);
}
function attachZoom(el){
  let zm=1;zoomLv=1;
  const rb=$('mzrst');
  rb.classList.add('hid');
  const setZ=(z,e)=>{
    zm=clamp(z,1,20);zoomLv=zm;
    el.classList.toggle('zoomed',zm>1);
    rb.classList.toggle('hid',zm<=1);
    if(zm<=1){
      zm=1;zoomLv=1;el.style.transform='';el.style.transformOrigin='';
    }else{
      rb.textContent='Reset ('+zm.toFixed(1)+'x)';
      if(e){
        const r=el.getBoundingClientRect();
        el.style.transformOrigin=((e.clientX-r.left)/r.width*100)+'% '+((e.clientY-r.top)/r.height*100)+'%';
      }
      el.style.transform='scale('+zm+')';
    }
  };
  rstZ=()=>setZ(1);
  el.addEventListener('wheel',ev=>{ev.preventDefault();setZ(zm*(ev.deltaY<0?1.35:0.74),ev);},{passive:false});
  el.addEventListener('mousemove',ev=>{
    if(zm>1){
      const r=el.getBoundingClientRect();
      el.style.transformOrigin=((ev.clientX-r.left)/r.width*100)+'% '+((ev.clientY-r.top)/r.height*100)+'%';
    }
  });
  el.addEventListener('click',ev=>setZ(el.classList.contains('zoomed')?1:2,ev));
}

let fsWin={list:null,lo:0,hi:0},fsBtns=new Map(),fsActive=null;
const FS_BUF=25;
function buildFilmstrip(){
  const s=$('filmstrip');
  const pos=Math.max(0,mList.indexOf(ci));
  const inWin=fsWin.list===mList&&fsBtns.has(ci)&&(pos-fsWin.lo>=6||fsWin.lo===0)&&(fsWin.hi-pos>6||fsWin.hi===mList.length);
  if(!inWin){
    clearEl(s);fsBtns=new Map();fsActive=null;
    const lo=Math.max(0,pos-FS_BUF),hi=Math.min(mList.length,pos+FS_BUF+1);
    const frag=document.createDocumentFragment();
    for(let k=lo;k<hi;k++){
      const idx=mList[k],b=document.createElement('button');
      b.type='button';b.dataset.i=idx;b.setAttribute('aria-label','Show '+maskName(D[idx].n));
      const img=document.createElement('img');
      img.loading='lazy';img.decoding='async';img.alt='';img.src=cardSrc(D[idx]);
      if(D[idx].th)img.onerror=()=>{if(!img.dataset.fb){img.dataset.fb='1';img.src=imgSrc(D[idx]);}};
      b.appendChild(img);frag.appendChild(b);fsBtns.set(idx,b);
    }
    s.appendChild(frag);
    fsWin={list:mList,lo:lo,hi:hi};
  }
  if(fsActive)fsActive.classList.remove('active');
  fsActive=fsBtns.get(ci)||null;
  if(fsActive){
    fsActive.classList.add('active');
    s.scrollTo({left:fsActive.offsetLeft-s.clientWidth/2+fsActive.offsetWidth/2,behavior:REDUCE||!inWin?'auto':'smooth'});
  }
}
$('filmstrip').addEventListener('click',e=>{
  const b=e.target.closest('button');
  if(b&&b.dataset.i)showM(+b.dataset.i);
});

/* slideshow */
function scheduleAuto(){
  clearTimeout(tmr);
  const bar=$('mprog');
  bar.classList.remove('run');
  if(!isAuto||$('mod').classList.contains('hid'))return;
  void bar.offsetWidth;
  bar.style.animationDuration='4500ms';
  bar.classList.add('run');
  tmr=setTimeout(()=>stp(1),4500);
}
function togAuto(force){
  isAuto=force===undefined?!isAuto:!!force;
  $('mauto').classList.toggle('on',isAuto);
  $('mauto-lbl').textContent=isAuto?'Pause':'Slideshow';
  scheduleAuto();
}

let navTok=0,navDir=1;
function preloadNeighbor(){
  const pos=mList.indexOf(ci);
  if(pos<0||mList.length<2)return;
  const m=D[mList[(pos+navDir+mList.length)%mList.length]];
  if(m){const im=new Image();im.decoding='async';im.src=imgSrc(m);}
}
function showM(i){
  clearTimeout(tmr);
  const m=D[i];
  if(!m)return;
  ci=i;
  const pos=mList.indexOf(i);
  $('mc').textContent=(pos>=0?(pos+1)+' / '+mList.length:(i+1)+' / '+D.length)+' \u00b7 '+m.h+(m.fd?' \u00b7 file date':'');
  $('mfile').textContent=(m.sub?m.sub+'/':'')+maskName(m.n)+'  \u00b7  '+SRC_LABEL[SRCS[m.s]];
  updModalFavBtn();

  const tok=++navTok,p=$('mp');
  p.classList.add('loading');
  const img=new Image();
  img.alt=maskName(m.n);img.decoding='async';
  const done=ok=>{
    if(tok!==navTok)return;
    p.classList.remove('loading');
    if(ok){
      Array.from(p.children).forEach(o=>{o.classList.remove('in');o.classList.add('out');setTimeout(()=>o.remove(),380);});
      p.appendChild(img);
      attachZoom(img);
      requestAnimationFrame(()=>requestAnimationFrame(()=>img.classList.add('in')));
    }else{
      toast('Could not load '+maskName(m.n)+' - the file may have moved.',true);
    }
    scheduleAuto();
    preloadNeighbor();
  };
  img.onload=()=>done(true);
  img.onerror=()=>done(false);
  img.src=imgSrc(m);
  buildFilmstrip();
  showOv('mod');
}
function openGridM(i){
  setFromImm(false);
  mList=visIdx;
  if(mList.indexOf(i)<0)mList=mList.concat([i]);
  navDir=1;
  showM(i);
}
function stp(d){
  if(!mList.length)mList=visIdx;
  if(!mList.length)return;
  navDir=d;
  const pos=mList.indexOf(ci);
  showM(mList[(Math.max(0,pos)+d+mList.length)%mList.length]);
}

/* copy image */
/* file:// URI -> the path as the OS writes it (Windows drive, network share, or macOS/Linux) */
function uriToPath(u){
  let p=/^file:\/\/\//.test(u)?u.replace(/^file:\/\//,''):'//'+u.replace(/^file:\/\//,'');
  try{p=decodeURIComponent(p);}catch(e){}
  if(/^\/[A-Za-z]:\//.test(p))return p.slice(1).replace(/\//g,'\\');   /* C:\... */
  if(p.slice(0,2)==='//')return p.replace(/\//g,'\\');                 /* \\server\share\... */
  return p;                                                              /* /Users/... or /home/... */
}
let copyBusy=false;
async function imgToPngBlob(url){
  const resp=await fetch(url);
  if(!resp.ok)throw new Error('fetch failed');
  const blob=await resp.blob();
  if(blob.type==='image/png')return blob;
  const bmp=await createImageBitmap(blob);
  const c=document.createElement('canvas');
  c.width=bmp.width;c.height=bmp.height;
  c.getContext('2d').drawImage(bmp,0,0);
  return await new Promise((res,rej)=>c.toBlob(b=>b?res(b):rej(new Error('toBlob failed')),'image/png'));
}
function plainCopy(text){
  if(navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(text);
  return Promise.reject(new Error('no clipboard'));
}
async function copyImg(){
  const m=D[ci];
  if(!m||copyBusy)return;
  copyBusy=true;
  const btn=$('mcopy');
  btn.textContent='Copying\u2026';
  let ok=false;
  try{
    if(!navigator.clipboard||!window.ClipboardItem)throw new Error('no image clipboard');
    await navigator.clipboard.write([new ClipboardItem({'image/png':imgToPngBlob(imgSrc(m))})]);
    ok=true;
    btn.classList.add('on');btn.textContent='Copied!';
    toast('Image copied \u2013 paste it anywhere');
  }catch(err){
    btn.textContent='Copy image';
    if(IS_SERVED){
      toast('Could not copy this image to the clipboard.',true);
    }else{
      const p=uriToPath(imgSrc(m));
      plainCopy(p).then(
        ()=>toast('Browsers block image copy on file:// pages, so the file path was copied. Run the script with --serve to copy the image itself.',true),
        ()=>toast('Browsers block image copy on file:// pages. Run the script with --serve to enable it.',true)
      );
    }
  }
  setTimeout(()=>{btn.classList.remove('on');btn.textContent='Copy image';copyBusy=false;},ok?1800:600);
}

/* fullscreen */
function syncFsBtn(){
  const btn=$('mfsbtn');
  if(!btn)return;
  const active=!!getFsEl();
  btn.classList.toggle('on',active);
  btn.title=active?'Exit Fullscreen (F)':'Fullscreen (F)';
}
function exitFs(){
  const ext=document.exitFullscreen||document.webkitExitFullscreen;
  if(ext){try{const r=ext.call(document);if(r&&r.catch)r.catch(()=>{});}catch(e){}}
}
function togFS(){
  if(getFsEl()){exitFs();return;}
  const el=$('mstage'),req=el.requestFullscreen||el.webkitRequestFullscreen;
  if(req){try{const r=req.call(el);if(r&&r.catch)r.catch(syncFsBtn);}catch(e){syncFsBtn();}}
}
function cls(){
  if(getFsEl())exitFs();
  clearTimeout(tmr);
  navTok++;
  togAuto(false);
  hideOv('mod');
  setTimeout(()=>{
    if(!$('mod').classList.contains('hid'))return;
    clearEl($('mp'));clearEl($('filmstrip'));
    fsWin={list:null,lo:0,hi:0};fsBtns=new Map();fsActive=null;
  },380);
  syncFsBtn();
  if(fromImm){setFromImm(false);imResume();}
}
document.addEventListener('fullscreenchange',()=>{syncFsBtn();updScroll();});
document.addEventListener('webkitfullscreenchange',()=>{syncFsBtn();updScroll();});

/* touch swipe in the lightbox */
(function(){
  const st=$('mstage');let x0=0,y0=0,t0=0;
  st.addEventListener('touchstart',e=>{if(e.touches.length!==1)return;x0=e.touches[0].clientX;y0=e.touches[0].clientY;t0=Date.now();},{passive:true});
  st.addEventListener('touchend',e=>{
    if(zoomLv>1||!e.changedTouches.length)return;
    const dx=e.changedTouches[0].clientX-x0,dy=e.changedTouches[0].clientY-y0;
    if(Date.now()-t0<700&&Math.abs(dx)>60&&Math.abs(dx)>Math.abs(dy)*1.5)stp(dx<0?1:-1);
  },{passive:true});
})();

/* ---------- change-folder modal ---------- */
let pSlot='local';
function setHint(h){$('ppath-hint').innerHTML=h;}
function setErr(msg,good){const e=$('perr');e.textContent=msg||'';e.classList.toggle('path-ok',!!good);}
function normPath(raw){
  let p=String(raw||'').trim().replace(/^["']+|["']+$/g,'').trim();
  if(p.length>3)p=p.replace(/[\\\/]+$/,'');
  return p;
}
function isAbsPath(p){return /^[A-Za-z]:[\\\/]/.test(p)||/^\\\\[^\\]/.test(p)||p.charAt(0)==='/'||p.charAt(0)==='~';}
function validatePath(p){
  if(!p){setErr('Please type or paste a folder path (or use Browse Folder) first.');return false;}
  if(!isAbsPath(p)){setErr('That is only a folder name. Add the drive / parent folder, e.g. D:\\Screenshots or /home/you/Pictures/FFXIV');$('ppath').focus();return false;}
  setErr('');
  return true;
}
function idleHint(){
  setHint(IS_SERVED
    ?'Click <b>Browse Folder</b> for a native folder dialog, or type a full path. <b>Apply Now</b> switches instantly; <b>Download .py File</b> saves a copy of this script with the new path.'
    :'Type or paste the full folder path, then click <b>Download .py File</b>, run the downloaded script and refresh this page. (Browsers cannot reveal a folder\u2019s full path, so <b>Browse Folder</b> only fills in its name.)');
}
function setPSlot(slot,keepPath){
  pSlot=slot;
  $('pslot-local').classList.toggle('act',slot==='local');
  $('pslot-backup').classList.toggle('act',slot==='backup');
  $('pslot-sw').dataset.mode=slot;
  moveInd('pslot-sw');
  if(!keepPath)$('ppath').value=(META[slot]&&META[slot].folder)||'';
  setErr('');idleHint();
}
function openPathModal(slot){
  setPSlot(slot||curSource);
  showOv('pmod');
  setTimeout(()=>{const i=$('ppath');i.focus();i.select();moveInd('pslot-sw');},60);
}
function closePathModal(){hideOv('pmod');setErr('');}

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
async function countHandle(h){
  const st={images:0,ffxiv:0,capped:false};
  let seen=0;
  async function walk(dir,depth){
    for await(const entry of dir.values()){
      if(++seen>6000){st.capped=true;return;}
      if(entry.kind==='file'){if(IMG_RE.test(entry.name)){st.images++;if(FFXIV_RE.test(entry.name))st.ffxiv++;}}
      else if(depth<3&&!/^[.@$]/.test(entry.name)){await walk(entry,depth+1);if(st.capped)return;}
    }
  }
  try{await walk(h,0);}catch(e){return null;}
  return st;
}
function handleDirPicked(files){
  if(!files||!files.length)return;
  const rel=files[0].webkitRelativePath||'';
  const name=rel.indexOf('/')>0?rel.split('/')[0]:'';
  if(!name){setErr('Could not read the folder name; type or paste the full path instead.');return;}
  const st={images:0,ffxiv:0,capped:false};
  for(let i=0;i<files.length;i++){
    const parts=(files[i].webkitRelativePath||'').split('/');
    if(parts.length<2)continue;
    const fn=parts[parts.length-1];                      // files in sub-folders count too
    if(IMG_RE.test(fn)){st.images++;if(FFXIV_RE.test(fn))st.ffxiv++;}
  }
  afterBrowserPick(name,st);
}
async function browseFolder(){
  setErr('');
  const btn=$('pbrowse-btn');
  if(IS_SERVED){
    const old=btn.textContent;
    btn.disabled=true;btn.textContent='Opening\u2026';
    try{
      const r=await api('/api/browse',{initial:$('ppath').value.trim()});
      if(r.ok&&r.folder){
        $('ppath').value=r.folder;
        setHint('Selected <code>'+esc(maskPath(r.folder))+'</code>. Click <b>Apply Now</b> to switch instantly, or <b>Download .py File</b>.');
      }else if(r.error){setErr(r.error);}
    }catch(e){setErr('Could not reach the viewer server: '+(e&&e.message||e));}
    finally{btn.disabled=false;btn.textContent=old;}
    return;
  }
  if(window.showDirectoryPicker){
    try{
      const h=await window.showDirectoryPicker({mode:'read'});
      afterBrowserPick(h.name,await countHandle(h));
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
  const a=document.createElement('a');
  a.href=url;a.download=name;a.rel='noopener';a.style.display='none';
  document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>{try{URL.revokeObjectURL(url);}catch(e){}},5000);
}
function downloadPy(){
  const folder=normPath($('ppath').value);
  if(!validatePath(folder))return;
  const py=buildUpdatedPy(pSlot,folder);
  if(!py){setErr('This page has no copy of the script source, so no file could be made. Re-run the .py to regenerate the page.');return;}
  const marker='\n'+(pSlot==='local'?'SCREENSHOT_DIR = ':'BACKUP_SCREENSHOT_DIR = ')+JSON.stringify(folder);
  if(!py.includes(marker)){setErr('Could not find the folder setting inside the script, so nothing was downloaded.');return;}
  const name=(SCRIPT_INFO.stem||'ffxiv_screenshot_viewer')+'_v'+SCRIPT_INFO.version+'_updated.py';
  downloadText(py,name);
  setErr('');
  setHint('Downloaded <code>'+esc(name)+'</code> with <code>'+esc(maskPath(folder))+'</code> as the '+SRC_LABEL[pSlot]+'. Run it, then refresh this page.');
  toast('Downloaded '+name);
}
async function applyNow(){
  const folder=normPath($('ppath').value);
  if(!validatePath(folder))return;
  const btn=$('papply'),old=btn.textContent;
  btn.disabled=true;btn.textContent='Applying\u2026';
  try{
    const r=await api('/api/set-folder',{slot:pSlot,folder:folder});
    if(!r.ok){setErr(r.error||'Could not apply this folder.');return;}
    setErr('');
    toast(r.saved?'Folder applied and saved into the script. Reloading\u2026':'Folder applied. Reloading\u2026');
    setTimeout(()=>location.reload(),700);
  }catch(e){setErr('Could not reach the viewer server: '+(e&&e.message||e));}
  finally{btn.disabled=false;btn.textContent=old;}
}
async function rescan(){
  const btn=$('btn-rescan');
  btn.disabled=true;
  try{
    const r=await api('/api/rescan',{});
    if(r.ok){toast('Library rescanned. Reloading\u2026');setTimeout(()=>location.reload(),500);}
    else toast(r.error||'Rescan failed.',true);
  }catch(e){toast('Could not reach the viewer server.',true);}
  finally{btn.disabled=false;}
}
function copyCmd(){
  const t=$('pcmd').getAttribute('data-full')||$('pcmd').textContent;
  plainCopy(t).then(()=>toast('Command copied'),()=>toast('Could not copy - select the text and copy it manually.',true));
}
function togHelp(show){if(show)showOv('hmod');else hideOv('hmod');$('iinfo').classList.toggle('act',!!show);}

/* ---------- immersion wall ---------- */
function enterImmersion(){
  closeFilterPop();
  imPool=visIdx.slice();
  if(!imPool.length){toast('No screenshots match the current folder or filters.',true);return;}
  imOriginalScroll=window.scrollY;
  imCount=+$('im-count').value||12;
  imImgSecs=+$('im-secs').value||8;
  imErrs=0;
  showOv('immersion');
  toggleImMenu(false);
  imWake();
  buildImmersion();
}
function imPauseWall(){imPanels.forEach(p=>clearTimeout(p._t));}
function imResume(){
  if($('immersion').classList.contains('hid'))return;
  imWake();
  imPanels.forEach(p=>imSchedule(p,true));
}
function openImmersionItem(idx){
  if(!imInspect||idx<0||!D[idx])return;
  imPauseWall();
  mList=imPool.length?imPool:D.map((_,x)=>x);
  if(mList.indexOf(idx)<0)mList=[idx].concat(mList);
  setFromImm(true);
  showM(idx);
}
function imRelease(p){
  clearTimeout(p._t);
  p.querySelectorAll('.im-media').forEach(o=>o.remove());
}
function imClear(){imPanels.forEach(imRelease);}
function exitImmersion(){
  clearTimeout(imIdleT);
  setFromImm(false);
  toggleImMenu(false);
  imClear();
  imPanels=[];
  hideOv('immersion');
  setTimeout(()=>{if($('immersion').classList.contains('hid'))clearEl($('im-wall'));},360);
  window.scrollTo({top:imOriginalScroll,behavior:'auto'});
}
function imRefill(){imQueue=$('im-order').value==='rnd'?shuffle(imPool.slice()):imPool.slice();}
function imNext(panel){
  const shown=new Set(imPanels.map(p=>p._idx));
  for(let pass=0;pass<2;pass++){
    while(imQueue.length){const i=imQueue.shift();if(!shown.has(i))return i;}
    imRefill();
  }
  const cur=panel?panel._idx:-1;
  const others=imPool.filter(i=>i!==cur);
  return others.length?others[Math.floor(Math.random()*others.length)]:cur;
}
function imSchedule(p,first){
  clearTimeout(p._t);
  if(!imAuto)return;
  const base=imImgSecs*1000;
  const t=first?base*(0.4+Math.random()*0.9):base*(0.8+Math.random()*0.4);
  p._t=setTimeout(()=>{
    if(p.matches(':hover')){imSchedule(p);return;}
    imSwap(p);
  },t);
}
function imSwap(p){
  if(!p.isConnected||!imPool.length)return;
  p._idx=imNext(p);
  imRender(p);
}
function imFail(p){
  if(!imAuto)return;
  if(++imErrs>25){imAuto=false;imLabels();imPanels.forEach(q=>clearTimeout(q._t));return;}
  clearTimeout(p._t);
  p._t=setTimeout(()=>imSwap(p),600);
}
function imRender(p,first){
  clearTimeout(p._t);
  const m=D[p._idx];
  if(!m)return;
  const img=new Image();
  img.className='im-media';img.alt=maskName(m.n);img.decoding='async';
  img.addEventListener('error',()=>{img.remove();imFail(p);});
  img.addEventListener('load',()=>{
    imErrs=0;
    if(!img.isConnected)return;
    requestAnimationFrame(()=>{
      img.classList.add('in');
      p.querySelectorAll('.im-media').forEach(o=>{
        if(o===img)return;
        o.classList.remove('in');o.classList.add('out');
        setTimeout(()=>o.remove(),1100);
      });
    });
  });
  img.src=imgSrc(m);
  p.appendChild(img);
  imSchedule(p,first);
}
function syncInspectCursor(){imPanels.forEach(p=>p.classList.toggle('inspectable',imInspect));}
function buildImmersion(){
  if($('immersion').classList.contains('hid'))return;
  imClear();
  const wall=$('im-wall');
  clearEl(wall);
  imPanels=[];
  const n=Math.min(imCount,imPool.length);
  wall.dataset.cols=n<=1?1:n<=4?2:n<=6?3:4;
  imRefill();
  for(let k=0;k<n;k++){
    const p=document.createElement('div');
    p.className='im-panel';p._idx=-1;
    p.addEventListener('click',()=>{if(imInspect)openImmersionItem(p._idx);});
    wall.appendChild(p);imPanels.push(p);
  }
  imPanels.forEach(p=>{p._idx=imNext(p);imRender(p,true);});
  syncInspectCursor();
  imLabels();
}
function imShuffleAll(){
  if($('im-order').value==='rnd')imRefill();
  imPanels.forEach(p=>{p._idx=-1;});
  imPanels.forEach(p=>{p._idx=imNext(p);imRender(p,true);});
}
function toggleImMenu(force){
  const m=$('im-menu');
  const open=force===undefined?m.classList.contains('hid'):force;
  m.classList.toggle('hid',!open);
  $('im-gear').classList.toggle('on',open);
  imWake();
}
function imWake(){
  const im=$('immersion');
  im.classList.remove('im-idle');
  clearTimeout(imIdleT);
  imIdleT=setTimeout(()=>{
    if($('im-menu').classList.contains('hid')&&!im.classList.contains('hid'))im.classList.add('im-idle');
  },2500);
}
['mousemove','touchstart','click'].forEach(ev=>$('immersion').addEventListener(ev,imWake,{passive:true}));
$('im-wall').addEventListener('click',()=>toggleImMenu(false));
function imLabels(){
  $('im-auto').textContent='Auto-rotate: '+(imAuto?'On':'Off');
  $('im-inspect').textContent='Click to inspect: '+(imInspect?'On':'Off');
}
function toggleImAuto(){imAuto=!imAuto;imErrs=0;imLabels();imPanels.forEach(p=>imSchedule(p,true));}
function toggleImInspect(){imInspect=!imInspect;syncInspectCursor();imLabels();savePrefs();}
function setImCount(v){imCount=+v||12;buildImmersion();}
function setImSecs(v){imImgSecs=+v||8;savePrefs();imPanels.forEach(p=>imSchedule(p));}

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
  const k=e.key,kl=k.length===1?k.toLowerCase():k;

  if(kl==='b'){e.preventDefault();togBlur();return;}
  if(k==='Escape'){
    if(document.body.classList.contains('blurred')){e.preventDefault();togBlur();return;}
    if(dpAnyOpen()){e.preventDefault();dpCloseAll();return;}
    if(getFsEl())return;
    if(!$('pmod').classList.contains('hid')){closePathModal();return;}
    if(!$('hmod').classList.contains('hid')){togHelp(false);return;}
    if(modOpen){cls();return;}
    if(imOpen){if(!$('im-menu').classList.contains('hid'))toggleImMenu(false);else exitImmersion();return;}
    closeThemePop();
    closeFilterPop();
    return;
  }
  if(!$('pmod').classList.contains('hid')||!$('hmod').classList.contains('hid'))return;
  if(modOpen){
    if(k==='ArrowRight'){e.preventDefault();stp(1);}
    else if(k==='ArrowLeft'){e.preventDefault();stp(-1);}
    else if(kl==='r'&&rstZ){e.preventDefault();rstZ();}
    else if(kl==='f'){e.preventDefault();togFS();}
    else if(k===' '&&tag!=='button'){e.preventDefault();togAuto();}
    return;
  }
  if(imOpen&&!fromImm){
    if(k==='ArrowRight'||kl==='n'){e.preventDefault();imShuffleAll();}
    return;
  }
  if(kl==='/'&&tag!=='button'){e.preventDefault();openFilterPop();}
});

/* ---------- boot ---------- */
(function boot(){
  let initCols=3,liteSaved=null;
  try{
    const p=JSON.parse(lsGet(PREFS_KEY)||'{}');
    if(['new','old','rnd'].includes(p.sort))$('fsort').value=p.sort;
    if(typeof p.cols==='number')initCols=clampCols(p.cols);
    if([4,5,8,12,20,30,45,60].includes(p.imgSecs))imImgSecs=p.imgSecs;
    if(typeof p.imInspect==='boolean')imInspect=p.imInspect;
    if(p.source==='local'||p.source==='backup')curSource=p.source;
    if(typeof p.seps==='boolean')$('fsep').checked=p.seps;
    if(typeof p.lite==='boolean')liteSaved=p.lite;
  }catch(e){}
  /* first visit on a weak machine (<=2 CPU threads or <=2 GB RAM): start in Lite mode automatically */
  const weak=(navigator.deviceMemory&&navigator.deviceMemory<=2)||(navigator.hardwareConcurrency&&navigator.hardwareConcurrency<=2);
  setLite(liteSaved!==null?liteSaved:!!weak);
  $('im-secs').value=String(imImgSecs);
  if(IS_MAC){document.querySelectorAll('.k-mod').forEach(e=>{e.textContent='\u2318';});$('mcopy').title='Copy image (\u2318C)';}
  buildGrid();
  applyCols(initCols,true);
  updateSourceHeader();
  setNum($('fav-count'),favCount());
  syncFsBtn();
  if(IS_SERVED)$('btn-rescan').classList.remove('hid');
  $('view-tabs').dataset.mode='all';
  applyFilters();
  syncCardSize();
  moveAllInd();
  updScroll();
  /* the <head> script already applied the saved theme; read the saved value once more (a very early read can miss it) */
  setTheme((function(){
    const s=lsGet(THEME_KEY);
    if(s&&THEMES_META.some(t=>t[0]===s))return s;
    return document.documentElement.getAttribute('data-theme')||'dawn';
  })(),true,true);
  tickET();
  if(window.ResizeObserver){
    const ro=new ResizeObserver(moveAllInd);
    ['src-switch','view-tabs','pslot-sw'].forEach(id=>ro.observe($(id)));
  }
  if(document.fonts&&document.fonts.ready)document.fonts.ready.then(()=>{cardFoot=null;syncCardSize();moveAllInd();});
})();
"""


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
    try:
        from PIL import Image  # optional: only used for previews
        return Image
    except Exception:
        return None


def thumb_fresh(src: Path, dst: Path) -> bool:
    try:
        return dst.stat().st_mtime >= src.stat().st_mtime
    except OSError:
        return False


def make_thumb(src: Path, dst: Path, Image=None) -> bool:
    Image = Image or _pillow()
    if Image is None:
        return False
    tmp = dst.with_name(f"{dst.name}.{threading.get_ident()}.tmp")
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            try:
                im.draft("RGB", (THUMB_PX * 2, THUMB_PX * 2))  # JPEG: decode at reduced size
            except Exception:
                pass
            im = im.convert("RGB")
            im.thumbnail((THUMB_PX, THUMB_PX))
            im.save(tmp, "JPEG", quality=80)
        os.replace(tmp, dst)
        return True
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        return False


def existing_thumb_keys(items: list, thumb_dir: Path) -> set:
    return {it["key"] for it in items if thumb_fresh(it["full"], thumb_dir / f"{it['key']}.jpg")}


def ensure_thumbs(items: list, thumb_dir: Path) -> None:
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
    return "".join(
        f"<i class='{'g' if g else ''}' style='--x:{x}%;--s:{s}px;--d:{d}s;--dl:{dl}s;--dx:{dx}px'></i>"
        for x, s, d, dl, dx, g in _MOTES
    )


def _theme_chips_html() -> str:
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
    return (
        f"<div class='dp{extra}' id='dp-{k}'>"
        f"<span class='dp-lbl'>{label}</span>"
        f"<input id='f{k}' type='hidden' value=''>"
        f"<button type='button' class='dp-btn' id='dp-{k}-btn' onclick=\"dpToggle('{k}')\">{ICONS['ICO_CAL']}<span id='dp-{k}-txt' class='dp-txt'>Any date</span></button>"
        f"<div class='dp-pop hid' id='dp-{k}-pop' onclick='event.stopPropagation()'></div>"
        f"</div>"
    )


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
<div id='shield' class='hid' onclick='togBlur()'><div id='shield-pill'>__ICO_EYE__ <b>Privacy Blur Active</b> &mdash; Click or press B</div></div>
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
    <button type='button' class='cbtn' id='ifilter' onclick='togFilterPop(event)'>__ICO_FILTER__<span>Filter &amp; Sort</span><span id='fbadge' class='fbadge hid'></span></button>
    <button type='button' class='cbtn' onclick='enterImmersion()'>__ICO_IM__<span>Immersion</span></button>
    <button type='button' class='cbtn icon-only' id='ieye' title='Privacy Blur (B)' aria-label='Privacy Blur' onclick='togBlur()'>__ICO_EYE__</button>
    <button type='button' class='cbtn icon-only' id='iinfo' title='Info &amp; Shortcuts' aria-label='Info' onclick='togHelp(true)'>__ICO_INFO__</button>
    <button type='button' class='cbtn icon-only' id='itheme' title='Theme' aria-label='Theme' onclick='togThemePop(event)'>__ICO_THEME__</button>
    <div id='tpop' class='fpop tpop hid' onclick='event.stopPropagation()'>
      <div class='tgrid'>__THEME_CHIPS__</div>
    </div>
    <div id='fpop' class='fpop hid' onclick='fpopClick(event)'>
      <div class='fgrid'>
        <label class='full'>Search filename or date <input id='fq' type='search' placeholder='e.g. 02122026, Dec 02, 12:40...' autocomplete='off'></label>
        __DP_FROM__ __DP_TO__
        <label>Sort by timestamp <select id='fsort'><option value='new' selected>Newest first</option><option value='old'>Oldest first</option><option value='rnd'>Random</option></select></label>
        <label>Grid columns (1&ndash;10)<div class='slider-row'><input id='fsize' type='range' min='1' max='10' step='1' value='3'><span id='fsize-val' class='slider-val'>3 cols</span></div></label>
        <label class='full tgl-row'><span>Month &amp; year separators<small>Shown when sorted by date</small></span><span class='switch'><input id='fsep' type='checkbox' checked><i></i></span></label>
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

<div class='status-strip'><span id='status-count'></span><span id='status-sort'></span></div>
<main id='grid' class='ss-grid'></main>
<div id='empty' class='empty-box hid'></div>
<footer class='lode-foot'>
  <div class='orn'><span></span><i></i><span></span></div>
  <div><b>Unofficial fan-made tool.</b> Not affiliated with or endorsed by Square Enix. FINAL FANTASY is a registered trademark of Square Enix Holdings Co., Ltd.<br>Everything runs on your computer &mdash; your screenshots are never uploaded.</div>
  <div class='credit'>Made by <b>__CREDIT_AUTHOR__</b> of <b>__CREDIT_SERVER__</b> &middot; Built with <b>Claude</b> by Anthropic &middot; v__VERSION__</div>
</footer>
</div>

<div id='hmod' class='mod hid' role='dialog' aria-modal='true' aria-label='Info and shortcuts' onclick='if(event.target===this)togHelp(false)'>
  <div class='min guide-card'>
    <div class='mbar'><span class='mtitle'>Archive Info</span><button type='button' class='xbtn' aria-label='Close' onclick='togHelp(false)'>__ICO_X__</button></div>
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
      <li><b>Shortcuts:</b> <kbd>&larr;</kbd> <kbd>&rarr;</kbd> step through the lightbox (or shuffle the immersion wall), <kbd>Space</kbd> slideshow, <kbd>F</kbd> fullscreen, <kbd>R</kbd> reset zoom, <kbd class='k-mod'>Ctrl</kbd>+<kbd>C</kbd> copy image, <kbd>/</kbd> search, <kbd>B</kbd> privacy blur, <kbd>Esc</kbd> close.</li>
    </ol>
    <div class='guide-box'><b>Credits:</b> made by <b>__CREDIT_AUTHOR__</b> of <b>__CREDIT_SERVER__</b>, built with the help of <b>Claude</b> (Anthropic).</div>
    <p class='guide-note'><b>Privacy:</b> this page makes no network requests and never uploads anything. Your user name is hidden in on-screen paths, but the generated .html file does contain your folder paths and file names &mdash; share the .py script, not the .html.<br>Unofficial fan-made tool, not affiliated with Square Enix. FINAL FANTASY is a registered trademark of Square Enix Holdings Co., Ltd.</p>
  </div>
</div>

<div id='pmod' class='mod hid' role='dialog' aria-modal='true' aria-label='Change screenshot folder' onclick='if(event.target===this)closePathModal()'>
  <div class='min path-card'>
    <div class='mbar'><span class='mtitle'>Change Screenshot Folder</span><button type='button' class='xbtn' aria-label='Close' onclick='closePathModal()'>__ICO_X__</button></div>
    <div class='path-form'>
      <div class='path-field'>Folder target
        <div class='seg' id='pslot-sw' data-mode='local' style='align-self:flex-start'>
          <span class='ind'></span>
          <button type='button' class='act' id='pslot-local' onclick="setPSlot('local')">__ICO_LAPTOP__<span>__LABEL_LOCAL__</span></button>
          <button type='button' id='pslot-backup' onclick="setPSlot('backup')">__ICO_HDD__<span>__LABEL_BACKUP__</span></button>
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

<div id='mod' class='mod hid' role='dialog' aria-modal='true' aria-label='Screenshot viewer' onclick='if(event.target===this)cls()'>
  <div class='min'>
    <div class='mbar'>
      <div class='m-info'><span id='mc' class='m-counter'></span><span id='mfile' class='m-file'></span></div>
      <div class='m-controls'>
        <button type='button' id='miback' class='mbtn pri hid' onclick='cls()'>Back to Immersion</button>
        <button type='button' id='mzrst' class='mbtn hid' onclick='rstZ&&rstZ()'>Reset (1x)</button>
        <button type='button' id='mauto' class='mbtn' title='Slideshow (Space)' onclick='togAuto()'>__ICO_PLAY__&nbsp;<span id='mauto-lbl'>Slideshow</span></button>
        <button type='button' id='mcopy' class='mbtn' title='Copy image (Ctrl+C)' onclick='copyImg()'>Copy image</button>
        <button type='button' id='mfav' class='mbtn' aria-label='Favourite screenshot' onclick='togM()'><span class='heart'></span><span id='mfav-lbl'>Favourite</span></button>
        <button type='button' class='xbtn' aria-label='Close' onclick='cls()'>__ICO_X__</button>
      </div>
    </div>
    <div id='mstage' class='mmed'>
      <button type='button' class='arr l' aria-label='Previous' onclick='stp(-1)'>&#10094;</button>
      <div id='mp'></div>
      <div id='mprog'></div>
      <button type='button' id='mfsbtn' class='fs-ov' title='Fullscreen (F)' aria-label='Toggle Fullscreen' onclick='togFS()'>__ICO_FS__</button>
      <button type='button' class='arr r' aria-label='Next' onclick='stp(1)'>&#10095;</button>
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
    <button type='button' onclick='imShuffleAll()' title='Shuffle all panels (Right arrow / N)'>Shuffle all panels</button>
  </div>
  <div id='im-wall' class='im-wall'></div>
</div>

<button type='button' id='btt' class='hid' title='Back to Top' aria-label='Back to Top' onclick="window.scrollTo({top:0,behavior:'smooth'})">__ICO_UP__</button>
<script>__JS__</script>
</body></html>
"""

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
    keys = thumb_keys or set()
    raw = []
    for src_idx, items in ((0, local_items), (1, backup_items)):
        for it in items:
            row = [it["key"], it["rel"], it["ts"], src_idx]
            flags = (1 if it["key"] in keys else 0) | (2 if it.get("ftime") else 0)  # 1 = preview exists, 2 = date from file
            if flags:
                row.append(flags)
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
        f"const META={_js_json(meta)};"
        f"const LABELS={_js_json([LABEL_LOCAL, LABEL_BACKUP])};"
        f"const PFX={_js_json(prefixes)};"
        f"const IS_SERVED={'true' if is_served else 'false'};"
        f"const THUMB_DIR={_js_json(urllib.parse.quote(thumb_dir_name))};"
        f"const SCRIPT_INFO={_js_json(script_info)};"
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
        "GEN": html.escape(datetime.now().strftime("%b %d, %Y \u00b7 %H:%M")),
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
        except Exception:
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
    except Exception:
        return False


def pick_output_path(notes: list[str]) -> Path | None:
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
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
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
        except Exception:
            pass
    return 0


def _entry() -> None:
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
        except Exception:
            pass
    sys.exit(code)


if __name__ == "__main__":
    _entry()
