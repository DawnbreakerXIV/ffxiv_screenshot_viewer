# Changelog

All notable changes to the FFXIV Screenshot Viewer. Dates are release dates.

## 1.2 (29 December 2026)

### Search
- Ranges: `6.0 to 6.5`, `2019 to 2021`, `EW to DT`, or `6.0-6.5`. Both ends are included.
- `after 6.3` and `before 2020` find everything after or before a patch or year, not including it. `since 6.3` and `until 2020` do the same but include it.
- If you type something like `7.58, before 7.58`, the warning offers to merge them into `until 7.58`. `7.58 or before 7.58` is turned into `until 7.58` for you.
- Ranges work with everything else: `6.x to 7.x, december`, `-2022 to 2023`, `after 6.3 or before 3.0`.

### Favourites
- On the Favourites tab, **Save favourites** writes them to a small file and **Load favourites** reads one back. Use it for a new browser, after clearing your browser data, or after moving your screenshots.
- Each time you run the script it looks for your newest saved favourites file, next to the script or in your Downloads folder, and adds it to the page. A file is only added once per browser, so favourites you remove later stay removed. Set `AUTO_LOAD_FAVOURITES = False` to turn it off.
- A dot on the Favourites tab, and a note beside **Save favourites**, show when you have favourites you added or removed since the last save. It's there to remind you to save after a big sort-out. The heart on each screenshot gets a tiny dot (added since the last save) or ring (removed since the last save).
- Loading matches by the screenshot's ID first and then by file name, so favourites still find their screenshots after the folder moved. Loading adds to your current favourites; it doesn't replace them.

### Interface
- **Group headings** in Filter & Sort now has two switches, month and year (as before) and patch, which you can use together. Patch headings show the patch number and name, with the expansion logo and screenshot counts.
- The favourite heart is a proper red, tuned for each theme instead of one pale pink, and the unsaved dot is easier to see on light themes.
- Save and Load favourites, and the screenshot count, fade when you switch tabs instead of popping in. The dots on the tab and the hearts pop in.
- The highlighted Save favourites button takes its colour from the theme in every theme: pink in Clear Pink, silver in Clear Grey and Clear White.
- Search warnings are easier to read on the light themes (Light, Clear White and Clear Pink).
- A **?** button inside the search box opens a list of everything you can type, with examples. It replaces the line of hints under the box.
- The outline of the on/off switches shows on Clear White and Clear Pink too.
- Selected text is light on Light, Clear White and Clear Pink, like the other themes, with a deeper highlight so it stays readable.
- Changing theme no longer nudges the page by a pixel while the transition plays.
- Un-favouriting a heart now animates too: it shrinks away and the outline grows back.
- The sort list in Filter & Sort opens with a fade like the other popups.
- Headings that are still there after switching between All captures and Favourites stay put instead of fading in again.

### Lighter on big folders
- Cards are drawn as they come near the screen instead of all at once. With 6,000 screenshots the page has about 8,600 elements instead of 74,000, and starts faster.
- Search warnings are worked out once per search, not on every change. Typing a search with thousands of screenshots is several times faster.
- Nothing about how it looks or behaves has changed.

### Under the hood
- The generated page is now `ffxiv_screenshots_v1.2.html`. Favourites from 1.1 carry over in Chrome. Some browsers keep each page file's favourites separate, so if yours look empty there, they are still in the old page.

## 1.1 (23 December 2026)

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

## 1.0 (19 December 2026)

First release. Standalone, offline viewer for one or two screenshot folders: FFXIV-style interface with the Eorzea clock, favourites, search, date filter, full-size viewer, slideshow and immersion wall, automatic folder detection (Windows, macOS, Linux), several file-name date formats, nine themes, Lite mode and optional previews for older computers, privacy blur and masked paths.
