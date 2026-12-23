# Patch timeline

The viewer labels each screenshot with the game patch it was taken in. That label comes from the table below, which is the same list that is built into the script (`PATCH_TABLE`).

## How dates are read

- **Release dates are GMT.** Each row is the day a patch went live in GMT. Square Enix usually starts maintenance on the evening of the previous day in US time, so US-dated sources are often one day behind the date shown here.
- **Go-live time is 10:00 UK time**, which is 10:00 GMT in winter and 09:00 GMT during British Summer Time (last Sunday of March to last Sunday of October). The viewer uses that single rule for every patch, early access launches included. A screenshot taken earlier on a release day belongs to the previous patch.
- **Your screenshot times are read as your computer's clock** (or `SCREENSHOT_TIMEZONE` in the script if you set it), then converted to GMT before comparing.
- **Early access** launches of a new expansion are marked in the table. The patch label starts at early access, not at the official launch day.
- **`1.X` (Legacy)** covers the original 2010 to 2012 game, from the alpha on 11 Mar 2010 up to the day before the A Realm Reborn alpha/beta period. **`2.0b`** is that alpha/beta period (from 12 Nov 2012) until `2.0` released. Screenshots from before March 2010 get no label.
- **Sub-patches use the name of their main patch.** For example 7.5 to 7.58 are all "Trail to the Heavens".

## Found a wrong date?

Please open an issue with the patch number, the date you believe is right, and a link to where it is dated (a Lodestone notice or patch notes page is ideal). To add a new patch yourself, append one row to `PATCH_TABLE` at the end of the script: `(patch, "YYYY-MM-DD", expansion, patch name, early_access)`.


## Legacy

| Patch | Released (GMT) | Day | Name |
|---|---|---|---|
| 1.X | 11 Mar 2010 | Thursday | The Original Release |

## A Realm Reborn

| Patch | Released (GMT) | Day | Name |
|---|---|---|---|
| 2.0b | 12 Nov 2012 | Monday | Alpha & Beta Testing |
| 2.0 | 24 Aug 2013 | Saturday | A Realm Reborn *(early access)* |
| 2.05 | 15 Oct 2013 | Tuesday | A Realm Reborn |
| 2.1 | 17 Dec 2013 | Tuesday | A Realm Awoken |
| 2.15 | 21 Jan 2014 | Tuesday | A Realm Awoken |
| 2.16 | 20 Feb 2014 | Thursday | A Realm Awoken |
| 2.2 | 27 Mar 2014 | Thursday | Through the Maelstrom |
| 2.21 | 9 Apr 2014 | Wednesday | Through the Maelstrom |
| 2.25 | 24 Apr 2014 | Thursday | Through the Maelstrom |
| 2.28 | 5 Jun 2014 | Thursday | Through the Maelstrom |
| 2.3 | 8 Jul 2014 | Tuesday | Defenders of Eorzea |
| 2.35 | 19 Aug 2014 | Tuesday | Defenders of Eorzea |
| 2.38 | 16 Sep 2014 | Tuesday | Defenders of Eorzea |
| 2.4 | 28 Oct 2014 | Tuesday | Dreams of Ice |
| 2.41 | 18 Nov 2014 | Tuesday | Dreams of Ice |
| 2.45 | 9 Dec 2014 | Tuesday | Dreams of Ice |
| 2.5 | 20 Jan 2015 | Tuesday | Before the Fall |
| 2.51 | 24 Feb 2015 | Tuesday | Before the Fall |
| 2.55 | 31 Mar 2015 | Tuesday | Before the Fall |
| 2.56 | 21 Apr 2015 | Tuesday | Before the Fall |
| 2.57 | 12 May 2015 | Tuesday | Before the Fall |

## Heavensward

| Patch | Released (GMT) | Day | Name |
|---|---|---|---|
| 3.0 | 19 Jun 2015 | Friday | Heavensward *(early access)* |
| 3.01 | 7 Jul 2015 | Tuesday | Heavensward |
| 3.05 | 21 Jul 2015 | Tuesday | Heavensward |
| 3.07 | 25 Aug 2015 | Tuesday | Heavensward |
| 3.1 | 10 Nov 2015 | Tuesday | As Goes Light, So Goes Darkness |
| 3.15 | 15 Dec 2015 | Tuesday | As Goes Light, So Goes Darkness |
| 3.2 | 23 Feb 2016 | Tuesday | The Gears of Change |
| 3.21 | 10 Mar 2016 | Thursday | The Gears of Change |
| 3.22 | 17 Mar 2016 | Thursday | The Gears of Change |
| 3.25 | 29 Mar 2016 | Tuesday | The Gears of Change |
| 3.26 | 14 Apr 2016 | Thursday | The Gears of Change |
| 3.3 | 7 Jun 2016 | Tuesday | Revenge of the Horde |
| 3.35 | 19 Jul 2016 | Tuesday | Revenge of the Horde |
| 3.38 | 23 Aug 2016 | Tuesday | Revenge of the Horde |
| 3.4 | 27 Sep 2016 | Tuesday | Soul Surrender |
| 3.41 | 18 Oct 2016 | Tuesday | Soul Surrender |
| 3.45 | 1 Nov 2016 | Tuesday | Soul Surrender |
| 3.5 | 17 Jan 2017 | Tuesday | The Far Edge of Fate |
| 3.51 | 25 Jan 2017 | Wednesday | The Far Edge of Fate |
| 3.55a | 28 Feb 2017 | Tuesday | The Far Edge of Fate |
| 3.55b | 8 Mar 2017 | Wednesday | The Far Edge of Fate |
| 3.56 | 28 Mar 2017 | Tuesday | The Far Edge of Fate |
| 3.57 | 18 Apr 2017 | Tuesday | The Far Edge of Fate |

## Stormblood

| Patch | Released (GMT) | Day | Name |
|---|---|---|---|
| 4.0 | 16 Jun 2017 | Friday | Stormblood *(early access)* |
| 4.01 | 4 Jul 2017 | Tuesday | Stormblood |
| 4.05 | 18 Jul 2017 | Tuesday | Stormblood |
| 4.06 | 8 Aug 2017 | Tuesday | Stormblood |
| 4.06a | 29 Aug 2017 | Tuesday | Stormblood |
| 4.1 | 10 Oct 2017 | Tuesday | The Legend Returns |
| 4.11 | 24 Oct 2017 | Tuesday | The Legend Returns |
| 4.15 | 21 Nov 2017 | Tuesday | The Legend Returns |
| 4.18 | 12 Dec 2017 | Tuesday | The Legend Returns |
| 4.2 | 30 Jan 2018 | Tuesday | Rise of a New Sun |
| 4.21 | 13 Feb 2018 | Tuesday | Rise of a New Sun |
| 4.25 | 13 Mar 2018 | Tuesday | Rise of a New Sun |
| 4.3 | 22 May 2018 | Tuesday | Under the Moonlight |
| 4.31 | 5 Jun 2018 | Tuesday | Under the Moonlight |
| 4.35 | 3 Jul 2018 | Tuesday | Under the Moonlight |
| 4.36 | 7 Aug 2018 | Tuesday | Under the Moonlight |
| 4.4 | 18 Sep 2018 | Tuesday | Prelude in Violet |
| 4.41 | 2 Oct 2018 | Tuesday | Prelude in Violet |
| 4.45 | 6 Nov 2018 | Tuesday | Prelude in Violet |
| 4.5 | 8 Jan 2019 | Tuesday | A Requiem for Heroes |
| 4.55 | 12 Feb 2019 | Tuesday | A Requiem for Heroes |
| 4.56 | 26 Mar 2019 | Tuesday | A Requiem for Heroes |
| 4.57 | 23 Apr 2019 | Tuesday | A Requiem for Heroes |
| 4.58 | 14 May 2019 | Tuesday | A Requiem for Heroes |

## Shadowbringers

| Patch | Released (GMT) | Day | Name |
|---|---|---|---|
| 5.0 | 28 Jun 2019 | Friday | Shadowbringers *(early access)* |
| 5.01 | 16 Jul 2019 | Tuesday | Shadowbringers |
| 5.05 | 30 Jul 2019 | Tuesday | Shadowbringers |
| 5.08 | 29 Aug 2019 | Thursday | Shadowbringers |
| 5.1 | 29 Oct 2019 | Tuesday | Vows of Virtue, Deeds of Cruelty |
| 5.11 | 12 Nov 2019 | Tuesday | Vows of Virtue, Deeds of Cruelty |
| 5.15 | 10 Dec 2019 | Tuesday | Vows of Virtue, Deeds of Cruelty |
| 5.18 | 24 Dec 2019 | Tuesday | Vows of Virtue, Deeds of Cruelty |
| 5.2 | 18 Feb 2020 | Tuesday | Echoes of a Fallen Star |
| 5.21 | 10 Mar 2020 | Tuesday | Echoes of a Fallen Star |
| 5.25 | 7 Apr 2020 | Tuesday | Echoes of a Fallen Star |
| 5.3 | 11 Aug 2020 | Tuesday | Reflections in Crystal |
| 5.31 | 8 Sep 2020 | Tuesday | Reflections in Crystal |
| 5.35 | 13 Oct 2020 | Tuesday | Reflections in Crystal |
| 5.4 | 8 Dec 2020 | Tuesday | Futures Rewritten |
| 5.41 | 12 Jan 2021 | Tuesday | Futures Rewritten |
| 5.45 | 2 Feb 2021 | Tuesday | Futures Rewritten |
| 5.5 | 13 Apr 2021 | Tuesday | Death Unto Dawn |
| 5.55 | 25 May 2021 | Tuesday | Death Unto Dawn |
| 5.57 | 22 Jun 2021 | Tuesday | Death Unto Dawn |
| 5.58 | 20 Jul 2021 | Tuesday | Death Unto Dawn |

## Endwalker

| Patch | Released (GMT) | Day | Name |
|---|---|---|---|
| 6.0 | 3 Dec 2021 | Friday | Endwalker *(early access)* |
| 6.01 | 21 Dec 2021 | Tuesday | Endwalker |
| 6.05 | 4 Jan 2022 | Tuesday | Endwalker |
| 6.08 | 25 Jan 2022 | Tuesday | Endwalker |
| 6.1 | 12 Apr 2022 | Tuesday | Newfound Adventure |
| 6.11 | 26 Apr 2022 | Tuesday | Newfound Adventure |
| 6.11a | 24 May 2022 | Tuesday | Newfound Adventure |
| 6.15 | 7 Jun 2022 | Tuesday | Newfound Adventure |
| 6.18 | 5 Jul 2022 | Tuesday | Newfound Adventure |
| 6.2 | 23 Aug 2022 | Tuesday | Buried Memory |
| 6.21 | 13 Sep 2022 | Tuesday | Buried Memory |
| 6.25 | 18 Oct 2022 | Tuesday | Buried Memory |
| 6.28 | 1 Nov 2022 | Tuesday | Buried Memory |
| 6.3 | 10 Jan 2023 | Tuesday | Gods Revel, Lands Tremble |
| 6.31 | 24 Jan 2023 | Tuesday | Gods Revel, Lands Tremble |
| 6.35 | 7 Mar 2023 | Tuesday | Gods Revel, Lands Tremble |
| 6.38 | 4 Apr 2023 | Tuesday | Gods Revel, Lands Tremble |
| 6.4 | 23 May 2023 | Tuesday | The Dark Throne |
| 6.41 | 20 Jun 2023 | Tuesday | The Dark Throne |
| 6.45 | 18 Jul 2023 | Tuesday | The Dark Throne |
| 6.48 | 8 Aug 2023 | Tuesday | The Dark Throne |
| 6.5 | 3 Oct 2023 | Tuesday | Growing Light |
| 6.51 | 31 Oct 2023 | Tuesday | Growing Light |
| 6.55 | 16 Jan 2024 | Tuesday | Growing Light |
| 6.57 | 13 Feb 2024 | Tuesday | Growing Light |
| 6.58 | 19 Mar 2024 | Tuesday | Growing Light |

## Dawntrail

| Patch | Released (GMT) | Day | Name |
|---|---|---|---|
| 7.0 | 28 Jun 2024 | Friday | Dawntrail *(early access)* |
| 7.01 | 16 Jul 2024 | Tuesday | Dawntrail |
| 7.05 | 30 Jul 2024 | Tuesday | Dawntrail |
| 7.1 | 12 Nov 2024 | Tuesday | Crossroads |
| 7.11 | 26 Nov 2024 | Tuesday | Crossroads |
| 7.15 | 17 Dec 2024 | Tuesday | Crossroads |
| 7.16 | 21 Jan 2025 | Tuesday | Crossroads |
| 7.18 | 25 Feb 2025 | Tuesday | Crossroads |
| 7.2 | 25 Mar 2025 | Tuesday | Seekers of Eternity |
| 7.21 | 22 Apr 2025 | Tuesday | Seekers of Eternity |
| 7.25 | 27 May 2025 | Tuesday | Seekers of Eternity |
| 7.3 | 5 Aug 2025 | Tuesday | The Promise of Tomorrow |
| 7.31 | 2 Sep 2025 | Tuesday | The Promise of Tomorrow |
| 7.35 | 7 Oct 2025 | Tuesday | The Promise of Tomorrow |
| 7.38 | 11 Nov 2025 | Tuesday | The Promise of Tomorrow |
| 7.4 | 16 Dec 2025 | Tuesday | Into the Mist |
| 7.41 | 27 Jan 2026 | Tuesday | Into the Mist |
| 7.45 | 3 Mar 2026 | Tuesday | Into the Mist |
| 7.5 | 28 Apr 2026 | Tuesday | Trail to the Heavens |
| 7.51 | 2 Jun 2026 | Tuesday | Trail to the Heavens |
| 7.55 | 28 Jul 2026 | Tuesday | Trail to the Heavens |
| 7.56 | 8 Sep 2026 | Tuesday | Trail to the Heavens |
| 7.57 | 13 Oct 2026 | Tuesday | Trail to the Heavens |
| 7.58 | 10 Nov 2026 | Tuesday | Trail to the Heavens |

## Evercold

| Patch | Released (GMT) | Day | Name |
|---|---|---|---|
| 8.0 | 19 Feb 2027 | Friday | Evercold *(early access)* |
