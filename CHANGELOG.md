# Changelog

All notable changes to the FFXIV Screenshot Viewer. Dates are release dates.

## 1.1 (2026-12-23)

### Patch labels
- Every screenshot now shows the game patch it was taken in: patch number, patch name and expansion (for example `7.58 · Trail to the Heavens`).
- The patch is worked out from the screenshot's date and time and a built-in release timeline, from the original 2010 release to Evercold. Patches go live at 10:00 UK time (09:00 GMT during British Summer Time), early access included.
- The full-size viewer shows the expansion's official logo in a fixed box, so nothing moves as you flip between screenshots. Cards show the patch number as a small badge.
- Screenshots from the original game (2010-2012) are labelled `1.X` (Legacy); the A Realm Reborn alpha and beta period is `2.0b`.
- New settings: `SHOW_PATCHES`, `SCREENSHOT_TIMEZONE` (if your screenshots were taken in another timezone) and `PATCH_LIVE_TIME_UK`.

### Search
- Separate filters with commas and all of them must match: `endwalker, december`.
- You can search by patch (`7.58`, `2.0b`), whole expansion (`6.x`), patch family (`7.5x`), expansion name or abbreviation (`ARR`, `HW`, `SB`/`StB`, `ShB`, `EW`, `DT`, `EC`), month, year, weekday, day of the month, time or file name.
- `or` (or `|`) means either, and `-` (or `not`) leaves something out.
- Each filter shows as a chip with the number of screenshots it matches. Click the × to remove it.
- If filters can never match together (such as patch `7.58` with `March`), or one filter rules out an option in another (`dt or ew, -ew`), the viewer explains why and offers a one-click fix.

### Interface
- Grid cards slim down their footer as you add columns, so dates are never cut off and the bar stays in proportion at 10 columns.
- **A** and **D** step through the full-size viewer like the arrow keys.
- The Favourite button no longer changes size when toggled.
- Tabs in the Dawn theme are centred.
- The Theme and Info buttons swapped places.

### Under the hood
- The script is now called `ffxiv_screenshot_viewer.py` (no version in the file name). If you are updating from 1.0, delete the old `ffxiv_screenshot_viewer_v1.0.py`. Folders you saved into the old script are not carried over; set them again with **Change Folder**.
- All data now sits at the end of the script (patch timeline, logos, stylesheet, font, page JavaScript and HTML), so the code reads first. Every function has a docstring, and each swallowed error says why it is safe to ignore. The page's JavaScript now uses readable names (`shot`, `word`, `terms`, `patchText` and so on) instead of single letters, with a short note describing what each screenshot entry holds.
- The patch timeline is written up in [docs/patch-timeline.md](docs/patch-timeline.md).

### Credits
- Expansion logos are credited to Square Enix in the README, the viewer's footer and the Guide.

## 1.0 (2026-12-19)

First release. Standalone, offline viewer for one or two screenshot folders: FFXIV-style interface with the Eorzea clock, favourites, search, date filter, full-size viewer, slideshow and immersion wall, automatic folder detection (Windows, macOS, Linux), several file-name date formats, nine themes, Lite mode and optional previews for older computers, privacy blur and masked paths.
