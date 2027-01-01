# MogWatch credits

## MogWatch
- **MogWatch** (the Windower addon and the companion viewer) and **Counter** (item/gil tracker, now merged into MogWatch): **wisdomcheese4**
- License: GNU General Public License v3.0 from 1.10.0 on (see `LICENSE`), since MogWatch ships the GPL-3.0 mob data below. Parts from others keep their own notices (Ivaar's skillchains table: BSD; LuaSocket: MIT).

## Maps
The map images MogWatch displays are not part of MogWatch. They come from the community map pack:

- **Brehanin's Map Pack** (formerly "Sean's Map Pack"), March 9, 2014. Brehanin compiled the pack and credits the many Japanese, North American, and European players who drew and contributed the maps. The pack's own readme (`- Mar 9 - 2014 -.txt`) is included in the Maps folder.
- Many of the maps come from **FFXIAtlas.com (Vana'diel Atlas)**, as marked on the images.

## Map calibration (map.ini)
Automatic positioning and floor switching use the community **map.ini**, version 20230525:
- Built up over many years by the FFXI community: Japanese players, the Windower forums' "map.ini community edition", and the FFXIclopedia map.ini page by Themanii.
- Currently maintained in **KenshiDRK**'s "mappy (Kenshi Version)" repository: https://github.com/KenshiDRK/mappy--Kenshi-Version
- Originally made for the tools Mappy, FFAssist, and Apradar.

## Techniques learned from other Windower addons
No code was copied from these addons, but MogWatch follows approaches they worked out first:
- **widescantool** by **Mujihina**: looking up the real names of far-away widescan results by entity ID.
- **InfoBar** by **Kenshi**: which entity types are mobs, NPCs/objects, players, party members, and trusts.
- **DistancePlus** by **Sammeh of Quetzalcoatl**: confirming that z is height in Windower's coordinates.
- **XivParty** by **Tylas11**: which packets carry party members' jobs and status effects (MogWatch reads them with its own code).
- **ResourceExtractor** (the Windower tool that makes Windower's `res` files): where the game keeps its Records of Eminence objectives and categories, and how they're laid out (MogWatch's reader is its own code).

## Features inspired by other Windower addons
These addons inspired MogWatch features. MogWatch's versions are its own code, built from Windower's game data and resource files; nothing was copied:
- **battlemod** by **Byrth, SnickySnacks and Kenshi**: the battle log (battle text built from the game's message templates, color coded by message type).
- **scoreboard** by **Suji**: the damage meter.
- **parse** by **Flippant**, and the old **kparser**: saving each fight by mob, and exporting fights for a spreadsheet.
- **Debuffed** by **Xathe (Asura)**: showing the debuffs on your target with time left.
- **Checkparam** by **from20020516 and Kigen**: the Player panel's gear stats (adding up stats from the descriptions of the gear you have on).
- **skillchains** by **Ivaar**: the skillchain helper (window timer and which weapon skills close it). Its trust and pet skill data is built into MogWatch (see Skillchain data below).
- **targetinfo** by **Arcon**: showing what your target is casting or readying.
- **Treasury** by **Ihina**: the Sort Bag button (asking the game for its own sort, with MogWatch's own code), and lists of items to lot, pass or drop, which MogWatch's auto loot / pass and auto toss lists follow (1.10.0, its own code).
- **roe** by **Cair**: Accept and Cancel for Records of Eminence objectives (that addon does it with typed commands; MogWatch's are one tap each, sent once, with its own code).
- **pointwatch** by **Byrth**: the EXP tracker (experience, limit, merit, capacity, job and exemplar points per hour), which game messages carry exemplar points, and which number in a capacity chain message is the points.
- **Equipviewer** by **Tako and Rubenator**: showing item icons by reading them straight from the game's own files (MogWatch's reader of the item files is its own code).
- **Chronicle** by **Jintawk**, **FFXI Hub** by **Odin.Safa**, **FFXI Task Tracker** by **Cerberus.Warviper**, and **BG-Wiki**'s checklists: the idea of the Checklist (1.12.0), a list of quests, missions, key items, spells and trusts that fills itself in from the game, with your own daily and weekly to-dos. MogWatch's Checklist is its own code; nothing was copied.
- **AAEV** ("Auto Attacks Easily Visualized") by **darkwaffle**: Live hits (1.10.0), a live bar chart of your own hits, with heals given to the enemy in their own color.
- **craft** by **Mojo** (README by **Snaps**; its recipes are from BG-Wiki): which fields of the game's synthesis request a synthesis uses. MogWatch's Synth button is its own code: it learns the request's check from a synthesis you do yourself, rather than using craft's.

## Prices, sales and recipes
- **FFXIAH.com**: the AH price popup, the recipe lookup's recipes and median prices, the AH listings' sale check and the Counter's Run value (1.11.0) all read FFXIAH's public item pages (only those pages, which its robots.txt allows), only when you tap, at most one page every 2 seconds, and keep each answer for 15 minutes. Thank you, FFXIAH!

## Ideas from players
- **Asura.Hinox** (FFXIAH): saved pop-out layouts, a front page you lay out yourself, and asking about the font size; and a checklist of quests, missions, key items and more that fills itself in (Checklist, 1.12.0).
- **Quetzalcoatl.Mrsnafu**: Hide done on Records of Eminence, and hex IDs in the widescan list and on the map.
- **Fenrir.Brimstonefox**: the damage meter's saved fights by mob and Export.
- **Row75** (GitHub issue #1): auto loot and auto pass lists with saved sets (1.10.0).
- **macy85** (FFXIAH): live damage numbers with a clear alert when your attack heals the enemy (Live hits, 1.10.0).
- **Shiva.Paulu** (FFXIAH): reporting the slow-update messages in the chat log, which led to Menu > Slow updates and the lighter map dots in 1.9.1.

## Game data
- **LandSandBoat** (https://github.com/LandSandBoat/server, GPL-3.0): the mob facts on the map and the target panel (1.10.0): each mob's family, level range, whether it's aggressive and links, how it detects you, elemental weaknesses and resistances, and status immunities, from its `data/ecosystems.yaml` and `data/zones/*/mobs.yaml`; and the experience table behind "too weak to aggro". MogWatch's own `tools/build_mobdata.py` turns them into `viewer/mogwatch_mobdata.json.gz` (LandSandBoat commit ab5e722). That file is derived from GPL-3.0 data and is shared under GPL-3.0 with the rest of MogWatch. Where LandSandBoat has a mob's aggro, links or detection wrong, it's corrected from the mob's **[BG-Wiki](https://www.bg-wiki.com)** page (1.12.1): `tools/check_mobdata_bgwiki.py` reads BG-Wiki's mob pages through its public API and writes `tools/mobdata_bgwiki.json` (facts only: aggressive yes/no, links yes/no, how it detects you), and a few hand-checked ones (Locus Dire Bat, Locus Armet Beetle, Locus Colibri) are in `tools/mobdata_corrections.py`.
- **LandSandBoat** (the same project, GPL-3.0): the names and numbers of quests and missions for the Checklist (1.12.0), from its `scripts/globals/quests.lua` and `scripts/globals/missions.lua`. MogWatch's own `tools/build_checklist.py` turns them into `viewer/mogwatch_checklist_data.json` (LandSandBoat commit 38d0a40), shared under GPL-3.0 with the rest of MogWatch. How the game's quest and mission log packet is laid out was checked against LandSandBoat's server code and Windower's packets library.
- **LandSandBoat** (the same project, GPL-3.0): every crafting recipe for Craft > Recipes (1.12.2), from its `sql/synth_recipes.sql`. MogWatch's own `tools/build_recipes.py` turns the facts (item numbers, amounts, craft levels) into `mogwatch_recipes_data.json.gz`.
- **BG-Wiki** (www.bg-wiki.com): the recipes LandSandBoat's list doesn't have (1.12.3): craft sets, crafting shields, spheres and newer gear, from its guild pages. MogWatch's own `tools/build_recipes_more.py` keeps only the facts (items, amounts, crafts, levels).
- **BG-Wiki**: how Helix and Kaustra tick (how often, how much, the caps, and Modus Veritas), for the damage meter's estimates of the damage the game doesn't print.

## Item icons
- Item icons come from your own FINAL FANTASY XI game files, read on your PC. When those can't be read, MogWatch falls back to the icon set of the **LootPopup** addon by **wisdomcheese4**, if it's installed.

## Skillchain data
The skillchain properties and window timing of trust and pet skills come from the skill table of the **skillchains** addon by **Ivaar** (Copyright (c) 2017, Ivaar; BSD licence). Only the data is used, built into `mogwatch.lua` with the licence notice; the skillchains addon doesn't need to be installed.

## Platform and tools
- **Windower's resource files** (`res/roe_objectives.lua` and `res/roe_categories.lua`): the names, goals, categories and rewards of Records of Eminence objectives, read by MogWatch on your PC.
- **Windower's resource files** (`res/key_items.lua` and `res/spells.lua`): the names and categories of key items, and the names, kinds and job levels of spells and trusts, for the Checklist (1.12.0), read by MogWatch on your PC.
- **Windower** and its Lua libraries, including the packets library's field definitions (Windower team and contributors). Game commands read party invites using the invite packet's layout from those definitions, with MogWatch's own code. The same definitions name the requests behind the map's Party button (Party Marker Request) and the currency lists (Currency Menu). The Counter (1.11.0) uses them to tell drops from items you bought, traded for, took from the delivery box, moved in from another bag or synthesized (Move Item, Buy Item, Shop Buy Response, the bazaar, Auction House, delivery box and trade packets, Synth and Synth Result).
- **Inventory sort order:** how the game's sort groups items (usable items first, then weapons, then armor from head to feet) follows what players described in the FFXIAH forum thread "[Dev] Sorting Inventory".
- **Tailscale** ([tailscale.com](https://tailscale.com)): the free private network app the phone & tablet page can be used through away from home (1.12.0). MogWatch only accepts its address ranges (100.64.0.0/10 and fd7a:115c:a1e0::/48, from Tailscale's documentation). No Tailscale code is used or included.
- **LuaSocket** by **Diego Nehab** (MIT licence), which comes with Windower: the addon uses it to send its updates to MogWatch on your PC.
- The viewer is written in **Python** with **Tkinter**, uses **Pillow** for map images, and is packaged into `MogWatch.exe` with **PyInstaller**.

## Disclaimer
FINAL FANTASY XI is a registered trademark of Square Enix Holdings Co., Ltd. MogWatch is a fan-made tool and is not affiliated with or endorsed by Square Enix.
