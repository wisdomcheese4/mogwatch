<h1 align="center">MogWatch</h1>

<p align="center">
  <b>A live companion window for FINAL FANTASY XI on Windower 4.</b><br>
  Your character, target and party, plus a live zone map showing where everyone and everything is, on your second monitor.
</p>

<p align="center">
  <a href="../../releases/latest"><b>Download the latest release</b></a> ·
  <a href="#installation">Installation</a> ·
  <a href="#features">Features</a> ·
  <a href="#addon-commands">Commands</a> ·
  <a href="#credits">Credits</a>
</p>

![MogWatch dashboard](docs/images/dashboard.png)

---

## What is MogWatch?

MogWatch has two parts that work together:

1. **The MogWatch addon** (`mogwatch.lua`) runs inside Windower. It reads what your client already knows, like your position, HP/MP/TP, buffs, target, party and nearby entities, and sends it to the viewer about five times a second.
2. **The MogWatch viewer** (`MogWatch.exe`) is a desktop window that shows all of that live: a dashboard with your character, target and party, and a zone map with your position and everything around you.

The viewer only **reads** game information the addon sends it. It doesn't automate anything or send anything to the game servers.

MogWatch also includes **Counter**, an item drop, gil and usable-item tracker, and works with **LootPopup**, an optional in-game popup that shows each drop as it happens.

---

## Features

### Live zone map
- **Your position and facing** shown as an arrow on the map for the zone you're in.
- **Automatic calibration for over 600 maps.** MogWatch uses the community `map.ini`, so most maps need no setup at all.
- **Automatic floor switching.** In multi-floor zones, the map changes as you move between floors.
- **Mouse-wheel zoom** toward the cursor, and **click-and-drag** to move around.
- **Hover any dot** to see its name, plus HP% for mobs.

### Dots for everything nearby
Everything within about 50 yalms (the game's own live-update range) shows as a colored dot:

| Color | What it is |
|---|---|
| 🟢 Green | NPCs and clickable objects: home points, ??? marks, doors |
| 🔴 Red | Mobs. A white ring means you or your party has claim |
| 🟣 Purple | Mobs claimed by someone outside your party |
| 🔵 Blue | Other players |
| 🩵 Light blue | Your party, alliance and trusts |
| ⚪ White | Whatever you have targeted |

Each type can be shown or hidden with the **Show** checkboxes. In multi-floor zones you only see dots on the floor you're viewing.

### Widescan on the map

![Widescan results and tracking on the map](docs/images/widescan.png)

- **Scan results** appear as hollow rings for everything your widescan reached: 100 yalms on most jobs at level 99, further on Ranger and Beastmaster. That's twice the 50-yalm live range. Rings are solid for the first minute, dashed after that, and cleared 2½ minutes after the scan.
- **Widescan tracking** shows a **gold ring that moves live**, even outside the 50-yalm live range. Track a mob in the in-game widescan list and you can watch it move for as long as the game keeps tracking it.
- Hovering a ring shows the mob's name, level and how long ago it was scanned, or its live distance if you're tracking it.

### Watch list

<img src="docs/images/watchlist.png" align="right" width="300" alt="Watch list window">

Type in mob names you're hunting and they get a **pulsing pink ring** on the map, both as live dots and as widescan results. Perfect for NMs.

- Part of a name works, and capitals don't matter: `bhoot` matches `Cachaemic Bhoot`.
- Save named lists (e.g. "Sortie") and load them whenever you need them.
- Your current list is remembered between sessions.

<br clear="right">

### Your party at a glance
The dashboard sidebar shows each party member's HP, MP and TP bars plus buffs and debuffs. HP bars change color as health drops and flash when someone is critical. Pop the party out for a full-width view:

![Party pop-out](docs/images/party.png)

### Counter: drops, gil and supplies

![Counter tab](docs/images/counter.png)

- Tracks item drops (this session and all-time), personal drops, gil, usable items, equipped ammo and key items.
- Auto-add toggles per category, saved tracking sets, and a "focus" item pinned to the top.
- Counts flash when they change. Everything can be controlled from the viewer or with `//counter` commands in game.

### Chat log

![Chat tab](docs/images/chat.png)

A relay of your chat channels (party, linkshell, tells and more) so you can follow conversations from the viewer.

### One window, with pop-outs

![Map popped out into its own window](docs/images/popout.png)

Everything lives in one dashboard: **Map**, **Counter** and **Chat** tabs, with you, your target and your party on the left. Any tab, and the party list, can **pop out** into its own window, for example the map on a second monitor or pinned over the game with **Stay on top**. Close the pop-out, or click **Dock**, to bring it back.

---

## Installation

### What you need
- FINAL FANTASY XI with **Windower 4**
- Windows 10 or 11

You **don't** need Python or anything else installed. `MogWatch.exe` is self-contained.

### 1. Download
From the [latest release](../../releases/latest), download:

| File | What it is |
|---|---|
| `MogWatch.exe` | The viewer |
| `MogWatch-Addon.zip` | The Windower addons (MogWatch, plus the optional LootPopup) |
| `MogWatch-Maps.zip` | The map images and `map.ini` (large: about 450 MB) |

### 2. Install the addon
1. Unzip `MogWatch-Addon.zip`.
2. Copy the `mogwatch` folder (and `lootpopup` if you want drop popups) into `Windower\addons\`. You should end up with `Windower\addons\mogwatch\mogwatch.lua`.
3. In game, type:
   ```
   //lua load mogwatch
   ```
   To load it automatically every time, add `lua load mogwatch` to `Windower\scripts\init.txt`.

### 3. Set up the viewer
1. Make a folder somewhere you have normal access to, such as `Documents\MogWatch`.
   > Don't use `Program Files`. MogWatch saves your watch lists and calibration next to itself, and Windows blocks that there.
2. Put `MogWatch.exe` in it.
3. Unzip `MogWatch-Maps.zip` into the same folder, so you have a `Maps` folder next to the .exe:
   ```
   Documents\MogWatch\
   ├── MogWatch.exe
   └── Maps\
       ├── map.ini
       ├── La Theine Plateau.jpg
       └── ...
   ```
4. Double-click `MogWatch.exe`. The first time, it offers to put a shortcut on your desktop. You can also do that later from **Menu → Create desktop shortcut**.

> **"Windows protected your PC"?** MogWatch isn't code-signed (certificates cost money), so Windows SmartScreen warns about it the first time. Click **More info → Run anyway**. Some antivirus programs also wrongly flag apps built with PyInstaller; you can check the source code in this repository.

That's it. With the game running and the addon loaded, the viewer fills in within a second or two. The addon and viewer both use port **8099** by default, so no setup is needed when they're on the same PC.

---

## Using the map

### Calibration
Most maps are calibrated automatically from `map.ini`. The status line under the map picker tells you which kind each map uses:

- **"Auto-calibrated from map.ini."** Nothing to do.
- **Slightly off?** Open **Options → Fine-tune position**, stand still, and click exactly where you are on the map (compare with the in-game map). One click fixes the whole map.
- **"Not calibrated"** (custom or non-square map art): choose **Options → Calibrate this map by hand**, then stand somewhere recognizable and click that spot on the map. Repeat at a second spot far away diagonally. More clicks average out small errors. Press **Done** when finished.

Calibration is saved next to each map image (as `<map name>.calib.json`), so every map only needs it once.

### Multi-floor zones
With **Options → Auto-switch map by floor** on (the default), MogWatch picks the right map as you change floors. If you pick a map from the dropdown yourself, your choice holds until you move to another floor, then automatic switching resumes. The bar next to the map picker shows what was detected, e.g. `auto: Map 2`.

### Adding your own maps
Maps are matched to zones by file name, in the `Maps` folder:
```
Bastok Markets.png              a zone with one map
Beadeaux - Map 1.png            first map of a multi-map zone
Beadeaux - Map 2.png            second map
Beadeaux - Map 1 v2.png         an alternate version of Map 1
```
Names must match the zone name exactly, apart from capitals, including apostrophes like `Ru'Lude Gardens`. PNG, GIF, JPG, BMP and WebP all work. After adding files, use **Options → Rescan Maps folder**.

---

## Addon commands

### Viewer connection

| Command | Description |
|---|---|
| `//mogwatch` | Show the current connection target and state |
| `//mogwatch host <address>` | Send to a viewer on another PC (same PC needs no setup) |
| `//mogwatch port <number>` | Change the port (must match the viewer's `--port`) |
| `//mogwatch pair <code>` / `unpair` | Pair with, or forget, a viewer on another device |
| `//mogwatch chatmode <N> on\|off` | Show or hide a chat mode in the relay |
| `//mogwatch chatname <N> <label>` | Give a chat mode number a readable name |

<details>
<summary>Troubleshooting commands</summary>

| Command | Description |
|---|---|
| `//mogwatch chatdebug` | Hex-dump captured chat lines to the console (for garbled text) |
| `//mogwatch buffdebug` | Log raw buff-timer values |
| `//mogwatch buffinfo <id>` | Dump a buff's resource entry (e.g. `buffinfo 2` for Poison) |
| `//mogwatch commandtest` | Force a fresh connection attempt for commands sent from the viewer |
| `//mogwatch commanddebug` | Log commands received from the viewer |

</details>

### Counter
Every command also works as `//cnt` instead of `//counter`.

| Command | Description |
|---|---|
| `//counter add <item>` | Track an item (several at once: `add ItemA, ItemB`) |
| `//counter remove <item>` | Stop tracking an item |
| `//counter list` | List tracked items in chat |
| `//counter reset [item]` | Reset all counts, or one item's count |
| `//counter clear` | Clear all lists |
| `//counter auto [drop\|personal\|usable\|gil\|all] on\|off` | Auto-add toggles (no arguments shows their status) |
| `//counter gil` · `use` · `ammo` · `drop` · `personal` · `key` | Show a category (`reset` / `clear` / `list` where it applies) |
| `//counter addset <name>` · `set <name>` · `listsets` · `deleteset <name>` | Save, load, list and delete tracking sets |
| `//counter focus <item>` / `unfocus` | Pin an item to the top |
| `//counter quiet` | Toggle quiet mode (no drop chat spam) |
| `//counter export` | Write a summary to a text file in the addon's data folder |
| `//counter show` / `hide` | Show or hide the in-game Counter window |
| `//counter help` | Print every command in game |

<details>
<summary>Counter debugging commands</summary>

| Command | Description |
|---|---|
| `//counter debug` | Print details for each "obtained" message |
| `//counter debugall` | Print the mode number and raw text of **every** chat line. Very spammy: use it to catch a drop message that isn't detected, then turn it off |
| `//counter test <item>` · `testpersonal <item>` · `testgil <amount>` | Simulate a drop, personal drop or gil gain |

</details>

### LootPopup (optional)
When LootPopup is loaded (`//lua load lootpopup`), Counter shows a fading in-game popup for every drop it detects: enemy loot, personal drops, chests and temporary items. See [`addons/lootpopup/README.md`](addons/lootpopup/README.md) for its options.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| The viewer says **"Starting..."** or never updates | Make sure the addon is loaded (`//lua load mogwatch`) and that both use the same port (8099 by default). If Windows Firewall asks about MogWatch, allow it on private networks. |
| **"No map image found for <zone>"** | The `Maps` folder isn't next to `MogWatch.exe`, or there's no map for that zone. Check the file is named after the zone (see [Adding your own maps](#adding-your-own-maps)). |
| My position is off by a little | **Options → Fine-tune position**, one click while standing still. |
| The wrong floor is shown | Note the height shown in the map bar (`auto: no floor match (height …)`) and pick the map by hand; it'll hold until you change floors. |
| Watch lists or calibration don't save | MogWatch is in a protected folder like `Program Files`. Move it to `Documents` or your desktop. |
| Nothing beyond about 50 yalms | That's the game's own live-update limit. Use widescan to see further (100 yalms on most jobs), and widescan **tracking** to follow one target live beyond 50 yalms. |

---

## Building from source

The viewer is a single Python file using Tkinter, plus Pillow for map images.

```
python viewer/mogwatch_viewer.py              # run it directly
python viewer/mogwatch_viewer.py --port 9090  # if you changed the addon's port
```

To build `MogWatch.exe`, run `viewer\build_exe.bat`. It installs PyInstaller and Pillow if they're missing and produces `viewer\dist\MogWatch.exe`. Python 3 is needed for building only (releases are built with Python 3.13); players don't need it.

### Repository layout
```
addons/
  mogwatch/      the Windower addon (copy into Windower\addons\)
  lootpopup/     optional drop popup addon
viewer/          the desktop viewer and its build script
docs/images/     screenshots for this README
CREDITS.md       everyone whose work MogWatch builds on
```
The map images aren't stored in the repository itself because of their size. They're attached to each [release](../../releases/latest) as `MogWatch-Maps.zip`.

---

## Credits

**MogWatch, Counter and LootPopup** are made by **wisdomcheese4**.

MogWatch builds on a lot of community work:

- **Maps:** Brehanin's community map pack, drawn and contributed by many Japanese, North American and European players, with many maps from **FFXIAtlas.com (Vana'diel Atlas)**.
- **Map calibration:** the community `map.ini`, refined by the FFXI community over many years (Japanese players, the Windower forums' "map.ini community edition", Themanii) and maintained by **KenshiDRK** in [mappy (Kenshi Version)](https://github.com/KenshiDRK/mappy--Kenshi-Version).
- **Techniques from other Windower addons** (no code copied): widescantool by **Mujihina** (far-away widescan names), InfoBar by **Kenshi** (entity types), DistancePlus by **Sammeh** (Windower's height axis).
- **Built on** Windower and its Lua libraries, Python, Tkinter, Pillow and PyInstaller.

See [CREDITS.md](CREDITS.md) for the full list. The screenshots in this README use made-up character names.

---

<sub>FINAL FANTASY XI is a registered trademark of Square Enix Holdings Co., Ltd. MogWatch is a fan-made tool and is not affiliated with or endorsed by Square Enix.</sub>
