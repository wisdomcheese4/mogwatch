<h1 align="center">MogWatch</h1>

<p align="center">
  <b>A live companion window for FINAL FANTASY XI on Windower 4.</b><br>
  Your character, target and party, plus a live zone map showing where everyone and everything is, on your second monitor.
</p>

<p align="center">
  <a href="../../releases/latest"><b>Download the latest release</b></a> ·
  <a href="#new-in-121">New in 1.2.1</a> ·
  <a href="#new-in-120">New in 1.2.0</a> ·
  <a href="#new-view-it-on-your-phone-or-tablet">Phone &amp; tablet</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#features">Features</a> ·
  <a href="#addon-commands">Commands</a> ·
  <a href="#credits">Credits</a>
</p>

![MogWatch dashboard](docs/images/dashboard.png)
<sub>Fighting a Yagudo Initiate in East Sarutabaruta with the trust Shantotto II beside you. Pippaporo is out of live range, so their last known spot shows as a party map marker (◆) to the north, and Rhaek is in another area, so the party list shows <i>in Southern San d'Oria</i>.</sub>

---

## New in 1.2.1

- **[Search the chat and battle log](#searching-chat-and-the-battle-log):** a search bar in the **Chat** and **Battle** tabs. Type words, a phrase or a player's name: matches are highlighted and counted, and **▲ Older** / **▼ Newer** step through them.
- **Show only matches:** one tick hides every line that doesn't match.
- **Click a name to search it:** player names in chat and the battle log are underlined; click one (or tap it on your phone) to search for everything that person said or did.
- **12-hour or 24-hour timestamps**, on the PC and the phone/tablet page.
- **Fixes:** Records of Eminence objectives and reward items now show their names in the battle log.

![Searching the battle log](docs/images/search-battle.png)

<p align="center">
  <img src="docs/images/phone-search-chat.png" width="31%" alt="Phone: chat search after tapping a name, showing only matches">
  &nbsp;
  <img src="docs/images/phone-search-battle.png" width="31%" alt="Phone: battle log search with matches highlighted">
</p>
<p align="center"><sub>On a phone: tapping Torvan's name in chat with Only matches on · searching the battle log</sub></p>

---

## New in 1.2.0

- **[Battle log](#battle-log):** battle text for you, your party, alliance and enemies hitting you, colored like the game, with filters.
- **[Damage meter](#damage-meter):** damage, share, accuracy, crit rate and weapon skill averages for everyone in your party and alliance.
- **[Recast timers](#recast-timers):** your job abilities and spells counting down.
- **[Target info and skillchain helper](#target-info-and-skillchain-helper):** what your target is casting or readying, its debuffs with time left, and a skillchain timer that shows which of your weapon skills continue the chain (and the tier it makes) plus which elements magic burst it.
- **[Chat](#chat-log):** every chat type in its game color (with a color picker), filters, and timestamps you can show or hide. Linkshell 2, emotes and assist channels now come through too.
- **Drag the tabs** into any order you like; MogWatch remembers it.
- **All of it on your [phone and tablet](#new-view-it-on-your-phone-or-tablet)** too.

![Battle log, target info and skillchain helper](docs/images/battle.png)

---

## New: view it on your phone or tablet

MogWatch can show everything on your **phone or tablet** too: player, target, party, the live map, Counter and chat. It opens in the device's web browser, so there's **no app to install**. You don't need a website either: MogWatch on your PC serves the page itself, over your **home Wi-Fi only**. Nothing is sent over the internet.

<p align="center">
  <img src="docs/images/phone-map.png" width="31%" alt="Phone: map, with a party member's map marker tapped">
  &nbsp;
  <img src="docs/images/phone-party.png" width="31%" alt="Phone: player, target and party">
  &nbsp;
  <img src="docs/images/phone-counter.png" width="31%" alt="Phone: Counter">
</p>
<p align="center"><sub>Map (tapping Pippaporo's party map marker) · Party (Rhaek is in another area) · Counter</sub></p>

- **Phones** get a layout made for small screens: your HP/MP/TP and target always at the top, with **Map**, **Party**, **Battle**, **Chat** and **More** (Damage meter, Recast timers, Counter) along the bottom.
- **Tablets** get the same layout as the PC window.
- **Search** in Chat and Battle works on the phone and tablet too: type in the search box, tap **▲** / **▼** to step through matches, **Only matches** to hide the rest, and **tap any underlined name** to search for it.
- **Battle log, damage meter, recast timers and target info** are on the phone and tablet too, along with the **skillchain helper** (on phones it sits under your HP/MP/TP on every tab). On phones, the meter, timers and Counter are under **More**.
- **Map:** **pinch to zoom**, drag to move, double-tap to zoom in, tap a dot to see its name. **Follow** keeps you centered as you move. Your zoom stays the same when you zone or change floors.
- **Counter buttons and the watch list work from the phone too**, and changes show up on the PC immediately (and the other way round).

<p align="center">
  <img src="docs/images/phone-battle.png" width="23%" alt="Phone: battle log">
  &nbsp;
  <img src="docs/images/phone-meter.png" width="23%" alt="Phone: damage meter">
  &nbsp;
  <img src="docs/images/phone-skillchain.png" width="23%" alt="Phone: skillchain helper on the map tab">
  &nbsp;
  <img src="docs/images/phone-chat.png" width="23%" alt="Phone: chat in game colors with timestamps">
</p>
<p align="center"><sub>New in 1.2.0 on phones: Battle log · Damage meter (under More) · the skillchain helper under your HP/MP/TP on every tab · chat colors and timestamps</sub></p>

![MogWatch on a tablet](docs/images/tablet.png)

![Battle log on a tablet](docs/images/tablet-battle.png)

### Setting it up (once)

**On the PC**
1. Start MogWatch and log in to the game as usual.
2. Click **Menu ▾** (top right) → **Phone & tablet...**
3. Tick **Let phones and tablets connect**. A QR code, a web address and a 6-digit pairing code appear.
4. If **Windows Firewall** asks about MogWatch, click **Allow** for **private networks**.

Make sure your phone or tablet is on the **same Wi-Fi** as the PC, not mobile data or a guest network.

<details open>
<summary><b>Android (phone or tablet)</b></summary>

1. Open the **Camera** app (or Google Lens) and point it at the QR code on the PC. Tap the link that appears. It opens in **Chrome** and connects on its own.
   *No camera?* Type the address shown on the PC (like `http://192.168.1.20:8100`) into Chrome and enter the 6-digit code.
2. **If Android asks to let Chrome find or connect to devices on your local network, tap Allow.** MogWatch on your PC counts as one of those devices.
   - If it sends you to Chrome's settings page instead: tap **Permissions**, set **Nearby devices** (or **Local network**) to **Allow**, then go back and reload the page.
   - If Chrome itself asks *"Allow this site to access devices on your local network?"*, tap **Allow**.
3. **Make it an app icon (optional):** in Chrome tap **⋮** → **Add to Home screen** (or **Install app**). It then opens full screen like an app.

</details>

<details open>
<summary><b>iPhone and iPad</b></summary>

1. Open the **Camera** app and point it at the QR code on the PC. Tap the yellow link that appears. It opens in **Safari** and connects on its own.
   *Or* type the address shown on the PC (like `http://192.168.1.20:8100`) into Safari and enter the 6-digit code.
2. **Using Chrome or another browser instead of Safari?** If it asks to *find and connect to devices on your local network*, tap **Allow**. If you tapped Don't Allow by accident: **Settings** → (that browser, e.g. **Chrome**) → turn on **Local Network**.
3. **Make it an app icon (optional):** in Safari tap the **Share** button → **Add to Home Screen**. It then opens full screen like an app.
4. Don't use a **Private** tab: it forgets the pairing every time.

</details>

### Good to know
- Each device pairs **once**. After that it reconnects by itself whenever MogWatch is running.
- **New code** in the Phone & tablet window signs every paired device out (handy if you paired someone else's phone).
- Devices can only use the same controls the PC window has. They can't type commands into the game.
- The phone/tablet page only works while MogWatch is running on your PC. It isn't reachable from outside your home network.

| Problem | Fix |
|---|---|
| The page never loads | Check the phone is on the same Wi-Fi as the PC. Then allow MogWatch through Windows Firewall: **Windows Security → Firewall & network protection → Allow an app through firewall**, tick **Private** for MogWatch. |
| Android keeps sending me to Chrome settings | Give Chrome the **Nearby devices** / **Local network** permission (see the Android steps above). |
| The PC window shows more than one address | Your PC is on more than one network. Try the others in the list. |
| "That code doesn't match" | Codes change when someone clicks **New code**. Use the one shown on the PC right now. |
| It says "Waiting for the game" | The PC is reachable, but the game isn't sending data yet. Load the addon (`//lua load mogwatch`). |

---

## What is MogWatch?

MogWatch has two parts that work together:

1. **The MogWatch addon** (`mogwatch.lua`) runs inside Windower. It reads what your client already knows, like your position, HP/MP/TP, buffs, target, party and nearby entities, and sends it to the viewer about five times a second.
2. **The MogWatch viewer** (`MogWatch.exe`) is a desktop window that shows all of that live: a dashboard with your character, target and party, and a zone map with your position and everything around you.

The viewer only **shows** game information the addon sends it. It doesn't automate anything and never talks to the game servers. The only things it ever sends into the game are the Counter commands you click, and an addon reload after you install an update.

MogWatch also includes **Counter**, an item drop, gil and usable-item tracker, and works with **LootPopup**, an optional in-game popup that shows each drop as it happens.

---

## Features

### Live zone map
- **Your position and facing** shown as an arrow on the map for the zone you're in.
- **Automatic calibration for over 600 maps.** MogWatch uses the community `map.ini`, so most maps need no setup at all.
- **Automatic floor switching.** In multi-floor zones, the map changes as you move between floors.
- **Mouse-wheel zoom** toward the cursor, and **click-and-drag** to move around. Your zoom stays when the map changes (zoning, floors), and the view re-centers on you. **Fit** shows the whole map again.
- **Hover any dot** to see its name, plus HP% for mobs.

### Dots for everything nearby
Everything within about 50 yalms (the game's own live-update range) shows as a colored dot:

| Color | What it is |
|---|---|
| 🟢 Green | NPCs and clickable objects: home points, ??? marks, doors |
| 🔴 Red | Mobs. A white ring means you or your party has claim |
| 🟣 Purple | Mobs claimed by someone outside your party |
| 🔵 Blue | Other players |
| 🩵 Light blue with a white ring | Your party, alliance and trusts |
| ⚪ White | Whatever you have targeted |

Each type can be shown or hidden with the **Show** checkboxes. In multi-floor zones you only see dots on the floor you're viewing.

### Party members further away (party map markers)
Past 50 yalms, party and alliance members drop off the live dots, as they do in game. When you open the **in-game map**, the game sends the position of each faraway party or alliance member, and MogWatch shows it as a **light-blue diamond ◆**. A party marker stays up to **10 minutes**, or until that person is back in live range and their normal dot takes over. Hover or tap a diamond to see who it is and how old the position is. (This is separate from widescan, below.)

### Widescan on the map

![Widescan results and tracking on the map](docs/images/widescan.png)

- **Scan results** appear as hollow rings for everything your widescan reached: 100 yalms on most jobs at level 99, further on Ranger and Beastmaster. That's twice the 50-yalm live range.
- Rings are solid for the first minute, dashed after that, and **all cleared 2½ minutes after the scan**.
- Once you get within live range of a scanned spot, its ring is **erased until your next scan** (the mob's live dot shows it if it's still there), so mobs that died or wandered off don't leave stale markers.
- **Widescan tracking** shows a **pulsing pink ring that moves live**, even outside the 50-yalm live range. Track a mob in the in-game widescan list and you can watch it move for as long as the game keeps tracking it.
- Hovering a ring shows the mob's name, level and how long ago it was scanned, or its live distance if you're tracking it.

### Watch list

<img src="docs/images/watchlist.png" align="right" width="300" alt="Watch list window">

Type in mob names you're hunting and they get a **pulsing pink ring** on the map, both as live dots and as widescan results. Perfect for NMs.

- Part of a name works, and capitals don't matter: `bhoot` matches `Cachaemic Bhoot`.
- Save named lists (e.g. "Sortie") and load them whenever you need them.
- Your current list is remembered between sessions.

<br clear="right">

### Your party at a glance
The dashboard sidebar shows each party member's HP, MP and TP bars plus buffs and debuffs. HP bars change color as health drops and flash when someone is critical. Anyone who isn't in your zone shows which area they're in, e.g. *in Southern San d'Oria*. (Trusts always stay with you, so this only ever shows for players.) Pop the party out for a full-width view:

![Party pop-out](docs/images/party.png)

### Counter: drops, gil and supplies

![Counter tab](docs/images/counter.png)

- Tracks item drops (this session and all-time), personal drops, gil, usable items, equipped ammo and key items.
- Auto-add toggles per category, saved tracking sets, and a "focus" item pinned to the top.
- Counts flash when they change. Everything can be controlled from the viewer or with `//counter` commands in game.

### Chat log

![Chat tab](docs/images/chat.png)

A relay of your chat channels (party, linkshell, linkshell 2, tells, emotes, unity, assist and more) so you can follow conversations from the viewer.

- **Colored like the game:** each chat type uses the game's default color. The game keeps your own color settings where addons can't read them, so **Colors...** has a color picker for every type, plus **Reset all to defaults**.
- **Filters:** tick or untick each chat type to show or hide it.
- **Timestamps:** every line's time is always recorded; tick **Timestamps** to show the times, untick to hide them again. Tick **12-hour** for times like *6:05:09 PM* instead of *18:05:09* (the battle log uses the same setting).
- **Search:** see [Searching chat and the battle log](#searching-chat-and-the-battle-log).
- On your phone or tablet, chat uses the colors you picked on the PC, with its own filters and Timestamps switch.

### Battle log

![Battle tab](docs/images/battle.png)

A **Battle** tab with the battle text for you, your party and alliance, and enemies hitting you, colored like the game's battle text (your colors can be changed with **Colors...**).

- **Show:** physical, magical, weapon skills, skillchains, magic bursts, healing, buffs & debuffs, misses & evades, defeats & rewards.
- **Who:** you, party, alliance, enemies hitting you. A line shows when both its type and its source are ticked.
- Optional timestamps (12- or 24-hour), and **Clear** to empty the log.

### Searching chat and the battle log

![Chat search with only matches shown](docs/images/search-chat.png)

The **Chat** and **Battle** tabs each have a search bar that's always there, under the filters.

- **Type words, a phrase or a name.** Capitals don't matter: `savage blade` finds *Savage Blade*. Every match is highlighted and the count shows next to the box (e.g. *12 matches*, or *3 of 12* once you're stepping through them).
- **▲ Older / ▼ Newer** jump between matches; the current one is bright yellow. Pressing **Enter** in the box jumps to the newest match (**Shift+Enter** goes the other way), and **Esc** or **✕** clears the search.
- **Show only matches** hides every line that doesn't match, including new lines as they come in. Untick it (or clear the search) to see everything again.
- **Click a name to search it:** player names are underlined (your party and alliance, trusts and pets, and anyone who talks in chat). Click one and the search box fills in with that name.
- Searches look at the text of each line, not the timestamps. Chat and the battle log each keep their own search; it's cleared when you restart MogWatch.
- On your phone or tablet it works the same way with touch: tap a name to search it, **▲** / **▼** to step, **Only matches** to filter, **✕** to clear.

### Damage meter

![Damage meter tab](docs/images/meter.png)

The **Meter** tab adds up the battle log: each party and alliance member's total damage and share, melee/ranged **accuracy**, critical hit rate, **weapon skill** count, average, best and accuracy, skillchain and magic damage. Click a name to see each of their weapon skills. **Reset** starts it over.

### Recast timers

![Timers tab](docs/images/timers.png)

The **Timers** tab lists your job abilities and spells that are on cooldown, counting down, soonest first.

### Target info and skillchain helper

<img src="docs/images/skillchain.png" align="right" width="320" alt="Target info and skillchain helper">

Under your target's HP bar:
- **Casting ... / Readying ...** while it's casting a spell or readying a TP move.
- **Debuffs** your party has landed on it, with the time left (from each spell's base duration; gear and merits that extend durations aren't known, so treat the time as a guide).
- **Skillchain helper:** when a weapon skill opens a skillchain window, a countdown to when the window opens and closes, and which of **your** weapon skills would close it, with the skillchain it makes. When a skillchain forms, it also shows which elements can **magic burst** it (e.g. *Burst: Wind, Lightning* for Fragmentation). The window opens about 3 seconds after the skill and closes about 10 seconds after it, a second sooner for each step; a chain ends after five steps or a level-4 skillchain (**Chain complete: magic burst now**).
- **Trusts and pets:** if you have Ivaar's **skillchains** addon installed, MogWatch reads its skill table to know the skillchain properties (and window timing) of trust and pet skills too, so a trust's weapon skill opens the window and shows your closers. Without it, a trust's skill only shows once it makes a skillchain.

<br clear="right">

### One window, with pop-outs, in your order

![Map popped out into its own window, next to the dashboard](docs/images/popout.png)

Everything lives in one dashboard: **Map**, **Counter** and **Chat** tabs, with you, your target and your party on the left. Any tab, and the party list, can **pop out** into its own window, for example the map on a second monitor or pinned over the game with **Stay on top**. Close the pop-out, or click **Dock**, to bring it back. **Drag the tabs** left or right to put them in the order you like; MogWatch remembers it.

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
   > Don't use `Program Files`. MogWatch saves your watch lists and calibration next to itself, and installs its updates there, and Windows blocks that in `Program Files`.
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

> **Maps somewhere else?** MogWatch looks next to itself first, then in the usual places (your Windower `addons\mogwatch` folder, Desktop, Downloads, Documents). If it still can't find them, use **Options → Choose Maps folder...** on the map tab. It remembers your choice.

> **"Windows protected your PC"?** MogWatch isn't code-signed (certificates cost money), so Windows SmartScreen warns about it the first time. Click **More info → Run anyway**. Some antivirus programs also wrongly flag apps built with PyInstaller; you can check the source code in this repository.

That's it. With the game running and the addon loaded, the viewer fills in within a second or two. The addon and viewer both use port **8099** by default, so no setup is needed when they're on the same PC.

### Updating
From version 1.1.1 or later, MogWatch **updates itself**. When a new version is out, it asks **"Install now?"** when it starts (or click the gold bar at the top left). Click **Install now** and it:
1. downloads the new `MogWatch.exe` and addon, and checks both against the checksums GitHub publishes, so a damaged or tampered download is never installed;
2. replaces `Windower\addons\mogwatch\mogwatch.lua` (keeping a backup next to it, e.g. `mogwatch.lua.bak-v1.1.1`), plus `lootpopup.lua` if you have LootPopup;
3. reloads the addon in game for you, then restarts MogWatch as the new version.

The **Install now** window lists what changed by category (new features first, then how to update, with bug fixes always last).

Nothing is installed unless you click **Install now**, and your maps, settings, watch lists and phone pairing stay as they are. If something gets in the way (it can't find your Windower addon folder, which is easiest with the game running and the addon loaded, or MogWatch can't write to its folder), nothing is changed and you can update by hand from the [releases page](../../releases/latest).

On **1.1.0 or older**, MogWatch only shows a "new version available" bar: download the new `MogWatch.exe` and `MogWatch-Addon.zip` by hand that one last time.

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
| **"No map image found for <zone>"** | MogWatch can't find the `Maps` folder, or there's no map for that zone. Use **Options → Choose Maps folder...**, and check the file is named after the zone (see [Adding your own maps](#adding-your-own-maps)). |
| My position is off by a little | **Options → Fine-tune position**, one click while standing still. |
| The wrong floor is shown | Note the height shown in the map bar (`auto: no floor match (height …)`) and pick the map by hand; it'll hold until you change floors. |
| Watch lists or calibration don't save | MogWatch is in a protected folder like `Program Files`. Move it to `Documents` or your desktop. |
| Nothing beyond about 50 yalms | That's the game's own live-update limit. Use widescan to see further (100 yalms on most jobs), widescan **tracking** to follow one target live beyond 50 yalms, and open the in-game map to get **party map markers** for faraway party members. |
| The update says it can't find the addon folder | Start the game with the MogWatch addon loaded, then click the gold update bar and **Install now** again. Or update by hand from the [releases page](../../releases/latest). |

---

## Building from source

The viewer is a Python program using Tkinter, plus Pillow for map images. The phone/tablet server is `mogwatch_web.py` (Python's built-in HTTP server) and the page it serves is the single file `mogwatch_web.html`; the pairing QR code uses the small `qrcode` package.

```
python viewer/mogwatch_viewer.py              # run it directly
python viewer/mogwatch_viewer.py --port 9090  # if you changed the addon's port
```

To build `MogWatch.exe`, run `viewer\build_exe.bat`. It installs PyInstaller, Pillow and qrcode if they're missing and produces `viewer\dist\MogWatch.exe`. Python 3 is needed for building only (releases are built with Python 3.13); players don't need it.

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
- **Features inspired by other Windower addons** (MogWatch's own code, nothing copied): battlemod by **Byrth, SnickySnacks and Kenshi** (battle log), scoreboard by **Suji** (damage meter), Debuffed by **Xathe** (target debuffs), skillchains by **Ivaar** (skillchain helper; MogWatch reads its trust/pet skill table if you have it installed), targetinfo by **Arcon** (what your target is casting or readying).
- **Built on** Windower and its Lua libraries, Python, Tkinter, Pillow and PyInstaller.

See [CREDITS.md](CREDITS.md) for the full list. The screenshots in this README use made-up character names.

---

<sub>FINAL FANTASY XI is a registered trademark of Square Enix Holdings Co., Ltd. MogWatch is a fan-made tool and is not affiliated with or endorsed by Square Enix.</sub>
