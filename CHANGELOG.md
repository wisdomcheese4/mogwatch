# MogWatch changelog

What changed in each version, newest first. What MogWatch does today is in the [README](README.md), and the downloads are on the [releases page](../../releases).

---

## 1.12.3 (2027-01-01)

### Craft
- **Item pictures** in the **Synth log** and **Recipes** (search results, the recipe and the shopping list), on the PC and the phone, like the ones in Inventory.

![Craft, Recipes with item pictures: Cloth. Kit 45, its ingredients and the shopping list](docs/images/craft-pictures.png)

### Bug fixes
- **Battle → EXP: capacity points stayed at 0** (reported on the forum by **Quetzalcoatl.Mrsnafu**). For a capacity chain, MogWatch read the chain number as the points, so the total hardly moved. It now adds the points you really gained, and checks them against the capacity point total the game sends after each gain.
- **Craft → Recipes: recipes were missing** (reported on the forum by **Asura.Hinox**), on the PC and the phone.
  - **Crafting shields:** every **set** for the guilds (*"Clothcraft Set 45"*, made with an Analysis Crystal), the **shields** themselves in all four phases, and the **spheres** for the last one.
  - **Guild kits:** picking a kit said there was no recipe. Kits are sold by the guild, not made, so it now shows the set of that level and what the kit makes.
  - **Newer gear and other recipes** that were missing, such as the Arasy, Blurred, Raetic and Kendatsuba gear, the Dynamis Divergence job weapons and automaton attachments. Where a craft level isn't known, it says so.

### FFXI config
- **Change your gamepad settings without restarting the game.** **Menu → FFXI config → Gamepad settings...** opens the game's own gamepad tool (buttons, movement and camera). When you save, every game that's open is told to use the new settings, however many you play at once.
  - The game's own in-game gamepad config closes by itself under Windower, because it looks for a window called "FINAL FANTASY XI" and Windower names windows after your characters.
  - **Use saved gamepad settings now** tells the open games to read the saved settings again, for when the camera or buttons change by themselves.
- **Game settings...** opens FINAL FANTASY XI Config. The game reads those only when it starts.
- Windows asks for administrator rights first: the tools can't save without them, and FFXI only listens to programs that have them.
- MogWatch finds the tools through PlayOnline's registry entries, and tells you if it can't.

![Menu > FFXI config: Gamepad settings, Use saved gamepad settings now, Game settings](docs/images/ffxi-config-menu.png)

---

## 1.12.2 (2026-12-23)

### Bug fixes
- **Game stuttered with the addon loaded:** MogWatch was doing too much work in busy zones, which could make the game hitch now and then. It now does that work less often, so the game should run smoothly with MogWatch loaded.
- **Craft: recipes couldn't be found, and recent crafts didn't show** (reported on the forum by **Quetzalcoatl.Mrsnafu**).
  - **Recipes:** MogWatch read recipes only from the item's FFXIAH page, which lists five at most, and for common materials those are mostly recipes that *use* the item. Bronze Ingot, for example, said there was no recipe. MogWatch now also has its own recipe book, so those are found, with or without an AH price server picked. Prices still come from FFXIAH when it has them. The search also finds an item by its full name now ("Arrowwood Lumber", not only the game's short "Arrowwood Lbr.").
  - **Synth log:** after MogWatch or the addon restarted, the page on the PC stayed on "No synths yet." until your next synth, though your crafts were saved. They now show right away. **Craft skills**, **AH listings** and **Bazaar sales** had the same problem.

---

## 1.12.1 (2026-12-19)

### Map key
- **The map's colour key can be minimized.** Click **Key ▾** at the top of the key in the map's bottom-right corner to fold it down to one small line; click **Key ▸** to open it again. MogWatch remembers which way you left it, for every map window. (On the phone the key is in Settings, not on the map.)

<p align="center">
  <img src="docs/images/map-key.png" width="98%" alt="The map key open (left) and folded down to Key ▸ (right), in Escha - Zi'Tah">
</p>

### Damage meter
- **Total weapon skill damage.** The damage meter now shows each person's **WS total** (all their weapon skill damage added up), between **WS** and **WS avg**, on the PC and the phone.
- **Current mob.** The damage meter's **Show** list has a new **Current mob** choice: just the fight against the mob you're on, fresh numbers for each mob. It moves to a new mob by itself once the party hits the mob you've targeted, and when a fight ends the result stays on screen until the next one starts (if you're not targeting anything, it follows the party's next pull). Saved fights and the **Current meter (since Reset)** view are unchanged. On the PC and the phone.

<p align="center">
  <img src="docs/images/meter-current-mob.png" width="49%" alt="Damage meter on Current mob: Eschan Yztarg, Rhaek's WS 2 · WS total 21,335 · WS avg 10,668">
  <img src="docs/images/meter-current-mob-list.png" width="49%" alt="The Show list with Current mob: Eschan Yztarg second">
  <img src="docs/images/phone-meter-current-mob.png" width="24%" alt="Phone: the damage meter on Current mob, with WS total">
</p>

### Bug fixes
- **Map: mobs shown as aggressive, linking or not when the game says otherwise.** The map's aggro and link marks came only from LandSandBoat's public mob data, which has some mobs wrong (Locus Dire Bats showed as aggressive and linking; they're neither). Every mob on the maps is now checked against its BG-Wiki page, zone by zone, and corrected where BG-Wiki says otherwise: about 7,500 of the 80,000 mobs MogWatch knows changed, among them whether they're aggressive (about 1,800), whether they link (about 3,700) and how they detect you. Where BG-Wiki has no clear answer the mob keeps LandSandBoat's value. Vrtra no longer shows as linking either.

### Where the map's aggro facts come from
- Each mob's facts start from **LandSandBoat**'s data, then **BG-Wiki**'s page for that mob: its Aggro and Link for that zone, and its Detects line (only for mobs found in one zone, and only to add true detection, since some places give every mob true detection). `tools/check_mobdata_bgwiki.py` reads BG-Wiki's mob pages and writes the corrections to `tools/mobdata_bgwiki.json`; a few checked by hand are in `tools/mobdata_corrections.py`. Only facts are taken (yes / no, sight / sound), no text. If a mark still looks wrong in game, please report it.

---

## 1.12.0 (2026-12-18)

A Checklist of what you've done and what's left, filled in from the game, the phone & tablet page away from home through Tailscale, and a fix for the map in Riverne - Site #B01.

To update, use **Install now** in MogWatch, or download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), then reload the addon in game (`//lua reload mogwatch`).

### Checklist (PC and phone)

RoE > **Checklist**. Pick a section, and each area shows how far along you are, with a progress bar. Tap an area to open or close it. Search finds names across every area and opens the areas with matches (tap one to close it again). The second box shows only one status (say, only **Not started** or only **Missing**) and leaves each area open or closed as it was.

![Checklist: quests by area on the PC and the phone](docs/images/checklist.png)

- **Quests:** done, in progress or not started, for San d'Oria, Bastok, Windurst, Jeuno, Other Areas, Outlands, Aht Urhgan, Crystal War, Abyssea, Adoulin and Coalition. Read from the game's own quest log, which it sends each time you zone in. If you load the addon after logging in, zone once and the lists fill in.
- **Missions:** each storyline, from the game's mission log, with the mission you're on marked **Current**. The game keeps a done list for the nation missions, Rise of the Zilart, Treasures of Aht Urhgan and Wings of the Goddess. For Chains of Promathia, the three add-on scenarios, Seekers of Adoulin, Rhapsodies of Vana'diel and The Voracious Resurgence it only says which mission you're on, so every mission before that one counts as done.
- **Key items:** owned or missing, grouped the way the game groups them (Permanent Key Items, **Mounts**, Magical Maps, Claim Slips, Voidwatch, Abyssea, Geas Fete, Mog Garden and the rest). The game takes the lower Voidwatch stratum abyssites away when you get a higher one, so every stratum below the highest one you have in that colour counts as owned. Where the game's key item list has the same name more than once (voidstone, for one), it's listed once and counts as owned if you have any of them. Quests that share a name (each nation's **Lure of the Wildcat**, say) are different quests, so they're all listed.
- **Spells:** every job's spells, learned or missing, by kind: White Magic, Black Magic, Songs, Ninjutsu, Summoning, Blue Magic and Geomancy. Under each spell are the jobs that learn it and at what level (job point gifts show as JP), so a search for "sch" or "rdm" lists one job's spells. Spells no player can learn are left out.
- **Trusts:** learned or missing, in their own section. Only trusts you can still get are listed: the Unity Concord (UC) trusts and the special ones given to everyone for a limited time (Cornelia, Matsui-P) are left out.
- **Daily & weekly:** your own to-do list. Add a name, pick Daily or Weekly and tap **Tick** when it's done. Daily ones untick at midnight Japan time. Weekly ones untick at midnight Japan time on the day you pick (Monday to start with). If you give one a key item, it ticks itself while you have that key item. Right-click one on the PC, or press and hold it on the phone, to remove it. Ticks are kept for each character.

The game's lists are kept for each character on your PC (`mogwatch_checklist.json` next to MogWatch.exe), so they're there when you start MogWatch again before you've zoned. MogWatch only reads what the game sends; it never asks the game for anything here, and nothing is sent to the game.

**Not included:** home points and survival guides. The game only tells your client which teleports you have inside the teleport menu itself, and MogWatch couldn't confirm it can read that reliably, so they're left out rather than guessed. Assault missions aren't listed yet either: the public game data MogWatch uses doesn't have their names.

![Checklist: your daily and weekly to-dos on the PC and the phone](docs/images/checklist-todos.png)

### Phone & tablet away from home, through Tailscale (PC and phone)

The phone & tablet page can now work away from home, on mobile data or someone else's Wi-Fi, through **[Tailscale](https://tailscale.com)**. Tailscale is a free app that links your own devices in a private network of their own. Your PC isn't opened to the internet, and there's nothing to set up on your router.

1. Install **Tailscale** on the PC and sign in.
2. Install **Tailscale** on the phone or tablet and sign in to the **same Tailscale account**.
3. In MogWatch: **Menu ▾ → Phone & tablet...**, tick **Let phones and tablets connect**, then tick **Also allow Tailscale**.
4. Scan the QR code. Pick **QR code for: Tailscale** if it isn't picked already. Then enter the 6-digit code if asked, as usual.

![The Tailscale setting in Phone & tablet: the Tailscale address and its QR code](docs/images/phone-tailscale.png)

The tick box is off to start with. The phone page now only answers this PC and your home network, plus Tailscale addresses (100.64.0.0/10 and fd7a:115c:a1e0::/48) while the box is ticked. Requests from anywhere else are turned away before pairing. The 6-digit pairing code and the game commands PIN work the same over Tailscale. If the phone can't connect over Tailscale, Windows Firewall may be blocking MogWatch on the Tailscale network: allow MogWatch there.

### Bug fixes
- **Map: wrong position in Riverne - Site #B01.** The B01 map picture shows the zone in two parts at different offsets: the south islands (Unstable Cluster, Boroka, Imdugud, the way to Misareaux Coast) and the north chain of displacements down to the Stone Monument. MogWatch always lined the picture up for the south part, so in the north part your dot was far off, even off the top of the map. It now uses the part you're in, on the PC and the phone, checked against the game's own positions of the zone's displacements, the Unstable Cluster ??? and the Stone Monument. Someone in the other part, 500+ yalms away, still shows at that part's offset.

### Where the Checklist's names come from
Quest and mission names and numbers come from the **[LandSandBoat](https://github.com/LandSandBoat/server)** project's public game data (GPL-3.0), built into a small file that comes with MogWatch (`mogwatch_checklist_data.json`) by MogWatch's own `tools/build_checklist.py`. That data writes names without apostrophes, so a few show as "Chocobos Wounds" rather than "Chocobo's Wounds". Key items, spells and trusts come from Windower's own resource files on your PC. The idea of a checklist that fills itself in comes from **Chronicle** by **Jintawk**, **FFXI Hub** by **Odin.Safa**, **FFXI Task Tracker** by **Cerberus.Warviper** and **[BG-Wiki](https://www.bg-wiki.com)**'s checklists; **Asura.Hinox** asked for it on the forum. MogWatch's Checklist is its own code; nothing was copied.

---

## 1.11.1 (2026-12-17)

A bug fix release for the damage meter's saved fights.

To update, use **Install now** in MogWatch, or download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), then reload the addon in game (`//lua reload mogwatch`). Only the app changed; the addon is the same as 1.11.0 apart from its version number.

### Bug fixes
- **Damage meter: one mob saved as two or three fights.** The game marks an enemy dead a moment before the last hits reach the battle log (the killing blow, the rest of a multi-hit, a skillchain), so those hits started a second, one-second fight against the same mob (two "Gere" fights a second apart, for example). Hits that land within 5 seconds of an enemy's defeat now count in the fight that just ended. Fights already saved that were split this way are joined back into one when MogWatch opens, with everyone's numbers added together.

---

## 1.11.0 (2026-12-16)

Trust sets you call with one tap, KO watch in the Healer view, what this run's drops are worth at AH prices, a big countdown of the time left in Dynamis, Sortie, Odyssey and Ambuscade, and a tick box for the map's aggro letters.

To update, download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch, then reload the addon in game (`//lua reload mogwatch`).

### Trust sets (PC and phone)
Save lineups of trusts by name (**Sortie**, **Dyna**...) and call one with a single tap. It's on the **Party** tab: on the PC next to **Party list / Healer view** (a popped-out party window has it above the list), on the phone above the party list. Pick a set, then **Call**.

- **Edit...** (on the phone, **Edit**): a name and up to five trusts, in the order to call them, picked from the trusts this character has learned. Saving under a name you already have replaces that set; **Delete** (✕ on the phone) removes one. Sets are per character, and the same on the PC and the phone.
- **Save trusts out now** (in the editor) saves the trusts you have out right now, in party order, as a set: it asks for a name, and that lineup is saved.
- **Call** goes down the list **once**, typing `/ma "<trust>" <me>` for each, like lockstyle **Set**. A trust takes a few seconds to cast and the game won't start another spell until it's done, so each next trust goes **a second after the one before has been cast** (or after a few seconds if the game never starts casting it, e.g. because you have hate).
- Trusts already in your party, not learned yet or still on recast are left out, and it stops once the party is full; the result line says which. Only the party leader (or someone alone) can call trusts.
- It runs only when you tap **Call**, and never repeats. It needs game commands on (**Menu > Game commands**), like the other game commands.

![Trust sets on the Party tab, PC and phone](docs/images/trust-sets.png)
<sub>The <b>Sortie</b> set picked on the PC and <b>Dyna</b> on the phone, each showing its lineup before <b>Call</b>.</sub>

### KO watch in the Healer view (PC and phone)
In **Party > Healer view**, a party member who is KO'd moves **to the top in red**, with **how long they've been down** and the **Raise** to use: **KO'd 1:42 → Raise II**. The summary at the top says how many are KO'd.

- The Raise is the strongest one you can cast right now: **Arise**, **Raise III**, **Raise II** or **Raise**, from the spells you've learned and your main and support jobs' levels. If you can't raise, it just says **Raise**.
- "Down for" counts from when MogWatch first saw them at 0 HP. Once they're raised they go back to their place.
- Someone in another area is never shown as KO'd, and neither is someone whose HP the game hasn't sent yet.

![KO watch in the Healer view, PC and phone](docs/images/ko-watch.png)
<sub>Rhaek is KO'd in Dynamis - Jeuno: moved to the top in red with how long they've been down and <b>Raise III</b> for a WHM/SCH at Lv.99.</sub>

### Run value in the Counter (PC and phone)
What this run's drops are worth at Auction House prices. Tap **Run value** (under the Counter's **Sets** row) and MogWatch reads each item's prices from FFXIAH for your server (**Menu > AH price server**) and adds it up: **≈ 184,300 gil**. **Details** lists each item: how many, how it's priced, and what it's worth.

- **The price:** the average of the item's **last 10 sales**, after leaving out any sale **over 3x or under 1/3 of the median** of those 10, so one 10x typo buy doesn't skew it.
- **Stacks:** each full stack is priced at the **stack price**, and what's left over at the **single price**: 25 of a 12-stack item is 2 stacks + 1 single. With no stack sales, the stacks are priced as singles (and the other way round), and Details says so.
- The counts are the Counter's **this run** numbers (the first number on each row), from Item Drops and Personal Drops. Items with no sales (Rare/Ex) count as nothing; gil you picked up isn't added.
- Prices are read only when you tap, one page at a time, and kept for 15 minutes, like **AH price**.
- **Don't want it?** Untick **Menu > Run value in Counter (AH prices)**: it's hidden in the Counter on the PC and the phone, and no prices are read for it.

![Run value in the Counter, PC and phone](docs/images/run-value.png)
<sub>A Dynamis - Jeuno run: 130 1 Byne Bills (one stack at the stack price, 31 singles), 45 Ordelle Bronzepieces and 22 Tukuku Whiteshells. The phone has <b>Details</b> open.</sub>

![Menu > Run value in Counter (AH prices)](docs/images/run-value-menu.png)
<sub><b>Menu > Run value in Counter (AH prices)</b> turns it on or off on the PC and the phone.</sub>

### Instance timer (PC and phone)
A **big countdown** of the time left in **Dynamis**, **Sortie**, **Odyssey** and **Ambuscade** (and other battlefields with a time limit), in MogWatch's title row on the PC and across the top of the phone page while you're in one. It turns **red** under 5 minutes.

- Where the game shows its own on-screen timer, MogWatch shows **that same time**, extensions included (each Dynamis - Divergence statue's extra minute, for example), straight from the game's timer data.
- Where it doesn't (regular Dynamis, for example), the time comes from the **game's own messages** ("You will be expelled from Dynamis in 10 minutes", "Your stay in Dynamis has been extended by 20 minutes", "Time remaining: 30 minutes"), so it shows up with the first one of those after you go in. In between, it counts down on its own.
- It goes away when you leave the area.
- It only reads system messages: nothing players type is read, nothing is sent to the game, and nothing is added to the chat log.

![Instance timer, PC and phone](docs/images/instance-timer.png)
<sub>29 minutes and change left in Dynamis: in the PC's title row, and across the top of the phone page.</sub>

### Map: aggro letters on or off (PC and phone)
The letters beside each mob on the map (**S+**, **Sc+**, **HB** and so on: how it finds you and whether it links) now have their own tick box, so you can hide them and keep the aggro rings.

- **PC:** **Aggro letters** in the map's **Show** row, next to **Hex ID**. In a narrow map window the row wraps onto a second line so no box is cut off. A popped-out map follows the same choice.
- **Phone:** **Settings → Map: show → Aggro letters**, kept on that phone or tablet.
- On by default. With it off, the red rings and the aggro line in a dot's tooltip stay; **Options > Aggro rings and marks** still turns everything off.

![Aggro letters on the map, PC and phone](docs/images/aggro-letters.png)
<sub>South Gustaberg at Lv.5: a Goblin Thug (<b>S+</b>, sight, links), a Black Wolf (<b>HB</b>, sound and low HP), a Carnero and your target Tococo. Left: the PC's <b>Show</b> row with <b>Aggro letters</b>; right: the phone setting.</sub>

### Bug fixes
- **Counter: missed counts when a lot dropped at once.** Counter added one for each drop message, and when many items dropped together some of those messages never reached it. It now watches how many of each item on its list are in your inventory (and temporary items) and adds however much that went up. A rise isn't added when it comes from buying (Auction House, NPC shop, a player's bazaar), a trade with another player, the delivery box, moving items in from your Mog Safe, Satchel, Sack, Case, Wardrobes or the Porter Moogle, or synthesis. Items still go on the list from their drop messages, only with **Drop** / **Personal** on, as before; gil, key items and anything that isn't an item still count from their messages. Each item counts once, and never more than your inventory actually went up: when the game takes a stack away and puts it back (merging stacks as it sorts, an NPC handing back what you tried to trade), that isn't counted again, and trading items to an NPC is skipped like a trade with a player.
- **Counter: Drops and Personal counted together.** An item on both lists shared one "this run" number, so obtaining one yourself also raised its Drops count. The two are now counted apart: Drops counts only what drops for the party, and an item you obtain counts only under Personal, never both.
- **Counter: reloading the addon reset this run's counts.** The first number on each row (what you got this run) started over from 0 after `//lua r mogwatch` in the middle of a run, so the run came up short. It's now kept through a reload as long as you're still in the same zone, and still starts over when you change zones, as before.
- **Auto loot / pass: list changes waited for the next drop.** Adding an item to the loot or pass list while auto loot / pass was on only worked for items that dropped later; ones already in the treasure pool were left alone. Changes to the lists now take effect right away, including for items already in the pool you haven't lotted or passed on, and an item taken off a list before its turn isn't lotted or passed.
- **Map: aggro letters hard to read.** The small pink **S+** / **Sc+** marks blended into the tan map and the red rings. They're now bigger, bold and white with a dark outline, set a little to the right of the ring so they never sit on it (PC and phone).
- **Map: no map for Windurst Walls.** The map pack had no picture for Windurst Walls, so the map stayed blank there. It's now in **MogWatch-Maps.zip**, and MogWatch 1.11.0 adds it to your Maps folder by itself when it starts, so you don't need to download the map pack again. It's only added if your Maps folder has no Windurst Walls map yet; a map you already have is never replaced.
- **Live hits: heal alert for friendly targets.** Curing your trusts (or anyone on your side) could set off the "healed the enemy" alert. It now only goes off when the one healed is an enemy mob: never a player, trust, pet, charmed mob or other friendly target.

### Where the prices and times come from
Run value's prices come from **[FFXIAH.com](https://www.ffxiah.com)**'s item pages, read only when you tap. The instance timer reads only the game's own timer and its time messages. Trust sets and KO watch use what the game already tells the addon (your spells, party and HP).

---

## 1.10.0 (2026-12-15)

Auto loot / pass and auto toss lists, how each mob finds you on the map, your target's weaknesses, map pins with notes, Export / Import for saved sets, and live hits with an alert when your attack heals the enemy.

To update, download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch, then reload the addon in game (`//lua reload mogwatch`).

MogWatch is now free software under the **GNU General Public License v3.0** (see [License](README.md#license)), because the mob facts come from GPL-3.0 game data.

### Auto loot and auto pass (PC and phone)
Open it from the **Treasure pool** page with **Auto loot / pass...**. One screen, for the character on screen: the items to **Lot on** at the top, the items to **Pass on** below.

- When an item on a list drops into the treasure pool, MogWatch lots or passes on it **once**, a moment after it drops. If you already lotted or passed on it yourself, it's left alone. An item can be on one list only: adding it to the other list moves it.
- **Turn on...** asks first, then sends the lists to the game. **Turn off** stops it. The page shows whether it's on and what it did lately ("Lotted on O. Bronzepiece").
- It stays on when you change areas, and turns off when you reload the addon.
- Suggested by **Row75** (GitHub issue #1).

![Auto loot / pass](docs/images/auto-loot.png)

### Auto toss (PC and phone)
Open it from the **Inventory** page with **Auto toss...**. Its own list and its own saved sets.

- While it's on, every item on the list that's in your **Inventory** is thrown away, the whole stack, whether you just won it or had it already: right away when you turn it on, and whenever more come in. Only the Inventory bag: nothing in your Mog Safe, Satchel, Wardrobes or any other bag is touched.
- Your favorites are never tossed (they can't be added to the list).
- Items the game asks "Are you sure?" about are tossed too when they're on your list: the addon sends the drop request itself, so the game's question doesn't come up.
- **Turn on...** asks first. It turns off when you reload the addon.
- What it did is listed on the page, and in `addons/mogwatch/data/autotoss-log.txt`.

![Auto toss](docs/images/auto-toss.png)
<sub>A farming toss list: cheap drops you'd only drop anyway.</sub>

### The lists (all three)
- Each item shows its picture, like the rest of MogWatch, and the lists are in alphabetical order. **Add items...** picks from your **inventory**, the **Counter** or the **Treasure pool**, with a search box. **✕** takes one item off.
- Or start from the item: click it in the **Counter**, the **Treasure pool** or your **Inventory** (on the phone, tap it, or **Auto lists** in the Counter) and pick **Add to auto loot**, **Add to auto pass** or **Add to auto toss** (**Take off ...** if it's on that list already).
- **Saved sets:** **Save as...** keeps the lists under a name, **Load** brings them back, **Delete set** forgets one, **Clear lists** empties the lists (not the sets). Saving under a name you already have asks before replacing it. Taking an item off a list never changes a saved set.
- Lists and sets are per character, and the same on the PC and the phone.
- **Export...** saves the lists and every saved set of that screen (loot and pass together, or toss) to a `.json` file: a backup, another PC or character, or a friend. **Import...** adds a file's saved sets to this character's (the lists on screen in the file come in as the set **Imported**). Importing never changes the lists on screen and sends nothing to the game: load a set when you want to use it. A set with a name you already have comes in as "Name (2)", and one holding the same items is left out.

### Counter sets: Export and Import (PC and phone)
Under the Counter's **Sets** row, **Export...** saves every saved Counter set (Item Drops, Personal Drops and Usable Items of each) to a `.json` file, and **Import...** adds a file's sets to this character's. Nothing on the Counter changes until you load a set, and names work like the auto lists ("Name (2)" for a name you already have, the same set left out). The Counter's sets live in the addon, so both need the game running with the addon.

![Counter sets: Export and Import](docs/images/counter-sets.png)
<sub>A Dynamis - Jeuno run with the "Dyna Jeuno" set loaded, just after importing a friend's Odyssey and Sortie sets.</sub>

### Live hits (PC and phone)
Your own hits, one bar each, as they happen: melee and ranged swings, weapon skills, spells, abilities, enspells and skillchains (your pet's too), on the enemy you're fighting. Above the bars: the **biggest hit**, the **average**, your **hit rate** and your best weapon skill on that enemy. Misses show as a flat "miss"; swings that only take off an enemy's shadows aren't counted. Open it with **Menu > Live hits...** on the PC (tick **Keep on top** to keep it over other windows); on the phone it's at the top of the **Damage meter** tab.

- **When your attack heals the enemy.** Some enemies absorb an element or a kind of damage (in the ROV battle *The Orb's Radiance*, **Cloud of Darkness** absorbs magic or physical damage for a while after Primordial Surge): the game says the enemy "recovers" HP. That hit is drawn **red, below the line**, and a red alert says what healed it: "Cloud of Darkness healed 812 HP from your Fire IV!". It counts spells, weapon skills, melee and ranged hits, enspells and skillchains. On the PC the Live hits window opens by itself for the alert (untick **Open when my attack heals an enemy** to stop that); on the phone the alert shows over any tab until you tap it.
- It only reads the game's battle messages. Nothing is sent to the game and nothing is added to the chat log.
- Inspired by the **AAEV** addon ("Auto Attacks Easily Visualized") by **darkwaffle**; asked for by **macy85** on FFXIAH. MogWatch's own code.

![Live hits](docs/images/live-hits.png)
<sub>A Lv.99 RDM/NIN on Cloud of Darkness in Reisenjima Sanctorium: melee hits, a crit, Enfire, Savage Blade, and a Fire IV that the boss absorbed after Primordial Surge.</sub>

### Aggro on the map (PC and phone)
Each mob dot shows how it finds you and whether it would aggro you:
- A **red ring**: an aggressive mob that would aggro you at your level. A **dashed amber ring**: it might (its level range straddles "too weak"; a widescan of it settles it).
- Letters next to the dot (white with a dark outline, beside the ring) say how it detects you: **S** sight, **H** sound, **M** magic, **Sc** scent, **B** low HP, **A** job abilities, with **t** for true sight/sound, and **+** if it links.
- Hover (PC) or tap (phone) a mob: "Goblin · aggressive · detects by sight · links · Lv.4-5 · would aggro you".
- Turn the rings off in the map's **Options**: **Aggro rings and marks**.

![Aggro on the map](docs/images/phone-map-aggro.png)

### Target weaknesses (PC and phone)
Under your target's HP bar: its **family**, whether it's aggressive and **links**, its level range, how it detects you, what it's **weak to** and **resists**, and what it's **immune to** (sleep, bind, gravity, silence, paralyze, slow, poison, blind, stun, elegy, requiem, petrify, terror).

![Target weaknesses](docs/images/target-weak.png)

### Map pins (PC and phone)
Drop a pin with a note anywhere on the map: **right-click** the map on the PC, or **press and hold** on the phone. Right-click (or hold) near a pin to change its note or remove it. Pins are saved per zone (and per map, in zones with several) and show on the PC and the phone.

![Map pins on the phone](docs/images/phone-map-pins.png)

### Bug fixes
- **Counter: chat showing up as drops.** Lines people typed (tells, party, linkshell, say, shout and so on) that used words like "steal" were added under Personal Drops. The Counter no longer reads anything players type.
- **Counter: empty after Clear All (PC).** If the list was scrolled down when you pressed Clear All, a set you loaded next was drawn out of view, so the Counter looked empty. The list now scrolls back to fit what it holds.
- **Recipes: no AH price server picked.** Picking an item only showed a popup, and the Recipes screen stayed blank. The screen now says to pick a server (Menu > AH price server), and the recipe comes up on its own once you do.
- **Counter: Save As (PC).** It took the set's name from the "Item to track" box, so with that box empty it did nothing. It now asks for the name (starting with the selected set's), and saving under a name you already have asks before replacing that set, on the PC and the phone.
- **Counter: "Pair of" items.** Drops the game calls "a pair of koga kyahan" showed as "Pair Of Koga Kyahan" with no picture. They now show like they do in your inventory (Koga Kyahan, Cleric's Pantaln.) with their picture, and counts saved under the old name move to the item's own row. Items whose real name starts with "pair of" keep it.
- **Counter: this run stuck at 0 (e.g. Sparkling Stone).** Adding an item by name stored the game's lower-case log name ("sparkling stone"), which drops never matched, so the total went up but this run stayed at 0, and with auto-add on a second row appeared. Items are now stored under the same name their drops get, and lists and sets saved the old way are fixed when the addon loads.

### Where the mob facts come from
Mob families, levels, detection, linking, weaknesses and immunities come from the **[LandSandBoat](https://github.com/LandSandBoat/server)** project's game data, built into a small file that comes with MogWatch (`mogwatch_mobdata.json.gz`). Dots and your target are matched by their entity ID. That data is the community's best understanding of the game and can be off for some mobs; MogWatch doesn't read anything extra from the game for it.

---

## 1.9.1 (2026-12-13)

A bug fix release: no more slow-update messages in the game's chat log, and the map dots are much lighter on the game in crowded areas and on slower PCs. Thank you to **Shiva.Paulu** on FFXIAH for reporting it.

To update, download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch, then reload the addon in game (`//lua reload mogwatch`).

### Bug fixes
- **Slow-update messages:** MogWatch no longer prints "a status update took N ms" or "handling the app's commands took N ms" in the game's chat log. Those notes now go to the app, under **Menu → Slow updates...** (it shows how many once there are some): newest first, with the time, how long it took and the slowest parts. No popup, and nothing on the pages. Kept for the session only, with a **Clear** button.
- **Map dots:** reading everyone and everything nearby for the map could hold the game up for 40 ms or more at a time in a crowded zone or on a slower PC. MogWatch now reads a few at a time each frame (at most about 1.5 ms a frame), reuses what it already has instead of making new tables, and checks far-off and empty spots less often. The map shows the same dots as before; in a very crowded zone a dot can be up to about a second behind (the app glides them as before), and a mob that pops near you shows up within about a second.

---

## 1.9.0 (2026-12-13)

Bigger (or smaller) text on the PC and the phone, from 80% to 300%, mobs' hex IDs in the widescan list and on the map, and how many of an item are up on the AH right now. The font size and the hex IDs were both asked for on the forums.

To update, download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch, then reload the addon in game (`//lua reload mogwatch`).

### Font size (PC and phone)
- **PC: Menu → Font size.** Pick from 80% to 300% (Normal is 100%). MogWatch asks to **Restart now** (or Later: it changes the next time MogWatch opens). Every page, menu and window grows with the text, up to the size of your screen.
- **Phone and tablet: Settings → Text size**, at the top. It changes at once. The bars at the top and bottom grow only a little, so they always fit, and a page with more than fits scrolls.
- **Reset to the default size** (PC menu) and **Reset** (phone) go back to Normal.
- The size is **remembered**: MogWatch opens with it every time. The PC and each phone or tablet keep their own.
- Thank you to **Asura.Hinox** on FFXIAH for asking about it.

<p align="center">
  <img src="docs/images/fontsize-menu.png" width="49%" alt="PC: Menu, Font size, with the sizes from 80% to 300% and Reset to the default size">
  <img src="docs/images/fontsize-pc-200.png" width="49%" alt="PC: the treasure pool at 200%">
</p>
<p align="center">
  <img src="docs/images/phone-textsize.png" width="24%" alt="Phone: Settings, Text size and Reset">
  <img src="docs/images/phone-textsize-200.png" width="24%" alt="Phone: the treasure pool at 200%">
</p>

### Widescan: hex IDs (PC and phone)
- Tick **Hex ID** in the map's **Show** row (phone: **Settings → Map: show**) to see each mob's hex ID, like **0C7**, the way players write it.
- It shows after the name in the **widescan list**, and in the text you see when the mouse is over a mob's dot (or ring) on the map. Nowhere else.
- It starts unticked, and MogWatch remembers your choice.
- Thank you to **Quetzalcoatl.Mrsnafu** for suggesting it.

<p align="center">
  <img src="docs/images/widescan-hex.png" width="49%" alt="PC: the widescan list with hex IDs, and the Hex ID box in the Show row">
  <img src="docs/images/widescan-hex-hover.png" width="35%" alt="PC: the mouse over a Mandragora's ring shows Mandragora 12D Lv.4">
  <img src="docs/images/phone-widescan-hex.png" width="14%" alt="Phone: widescan list with hex IDs">
</p>

### Bug fixes
- **Home page Party panel:** when your party grew or shrank, MogWatch's whole window was resized to fit the panel. Now only a popped-out Party window fits itself to the party.
- **AH listings:** a sale wasn't marked sold when the buyer paid more than your price (on the Auction House a buyer's bid can be above your asking price, and you get the bid). Refresh now finds it on FFXIAH at your price or more, and when the same item is listed twice, each listing gets its own sale.
- **AH listings and Sales status:** opening **Sales status** in game could add a second copy of a listing already marked sold ("Sold from game" under another time), or change a listing's time to a later one. It now marks the listing you already have sold and keeps the time you listed it. Copies already on your list are merged into one when MogWatch opens.

### AH price: how many are for sale now (PC and phone)
- The **AH price** window now says how many of the item are up on the Auction House right now, for the view shown: **On the AH now: 4 single**, or with **Stack**, **On the AH now: 1 stack**.
- It's FFXIAH's own count (the *Stock* on the item's page), read from the same page as the prices, and only when you tap **AH price**, as before.
- If FFXIAH doesn't give a count, it says so instead of guessing.

<p align="center">
  <img src="docs/images/ahprice-stock.png" width="49%" alt="PC: AH price for Fire Crystal, On the AH now: 4 single">
  <img src="docs/images/phone-ahprice-stock.png" width="24%" alt="Phone: AH price, On the AH now: 1 stack">
</p>

---

## 1.8.0 (2026-12-11)

Every fight saved by mob on the damage meter, with pets under their owner's name and Helix and Kaustra estimates, and a switch that hides the Records of Eminence objectives you've finished. Saved fights and Hide done were asked for on the forums.

To update, download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch, then reload the addon in game (`//lua reload mogwatch`).

### Damage meter: saved fights (PC and phone)
- **Every fight is saved by mob**, from the update on, for each of your characters (the last 300). A fight is kept by the game's own ID for the enemy plus the zone, never by its name, so two mobs with the same name fought at once are two fights. A fight ends only when the enemy is **defeated**, **despawns** or you **leave the zone**, never after a quiet spell, so a long fight with the enemy asleep or held by a pet is still one fight. (A despawn is seen when the enemy disappears while it was within 40 yalms of you.)
- **Pets and avatars** have their own line, under their owner's name: **Ifrit (Kaelynn)**. Their damage was already counted, under the pet's name only.
- **Helix and Kaustra estimates:** the game prints the first hit of a Helix or Kaustra but none of its damage over time, so MogWatch estimates the ticks and gives them to the caster, marked as estimated (**DoT est.** under their name, and its own column in the export):
  - **Helix**: each tick repeats the first hit, every 10 seconds, up to 9,999 a tick. A Tier I replaces a Tier I and a Tier II replaces either; Modus Veritas doubles each tick and halves the time left.
  - **Kaustra**: each tick is about a quarter of the first hit, every 3 seconds, up to 24,999 a tick. It ends if the enemy stops fighting.
  - It starts from the first hit MogWatch sees, and casting it again starts over from the new hit. It stops when it wears off or is dispelled, is overwritten, or the enemy is defeated or despawns.
  - **Never more than the enemy lost:** each tick is checked against the enemy's HP and only given once its HP has dropped further than the damage the game printed explains. The game shows an enemy's HP in whole percents, so the estimate errs a little low and catches up as the HP falls. Damage from people outside your party and alliance isn't seen, so it can let a little more through on a mob others are fighting too.
- **Show** (next to Reset) picks what the meter shows:
  - **Current meter (since Reset)**: the meter as it always was. **Reset** clears only this; your saved fights stay.
  - **All saved fights**, added up.
  - **A mob name**: all its fights added up, with each **level** on its own line when you know it (the level comes from `/check`, so it's only there for mobs you've checked).
  - **One fight**: same-name mobs are listed separately, each with its level, zone, start time and ID.
- Click a name for each of their **weapon skills** in what's shown, as before.
- **Export** saves the fights shown as a **CSV file** that opens in **Excel** or **Google Sheets**: one row per person per fight, with a blank row between fights so each new one stands out, and the date, start and end time, the mob, its ID, the zone and level, how the fight ended, damage (with the estimated Helix and Kaustra damage, and what the game printed, in their own columns) and share, hits and misses, accuracy, crits, and the weapon skill count, damage, average, best and accuracy, plus each weapon skill. The PC asks where to save it; a phone or tablet downloads it. With **Current meter** picked, it exports the fights since your last Reset.
- Thank you to **Fenrir.Brimstonefox** for the idea. Helix and Kaustra tick rules are from **BG-Wiki**. Saving fights by mob and exporting them are ideas from Flippant's **parse** addon and the old **kparser**; MogWatch's are its own code.

<p align="center">
  <img src="docs/images/meter-saved-dot.png" width="49%" alt="Damage meter: Kaelynn's Helix estimate as DoT est., and Garuda (Pippaporo) on its own line">
  <img src="docs/images/meter-show-list.png" width="49%" alt="Damage meter: the Show list with all saved fights, each mob, its levels and each fight">
</p>
<p align="center">
  <img src="docs/images/meter-mob.png" width="49%" alt="Damage meter: Eschan Coeurl, its 2 fights added up">
  <img src="docs/images/phone-meter-dot.png" width="24%" alt="Phone: the damage meter with DoT est. and the pet under its owner's name">
  <img src="docs/images/phone-meter-mob.png" width="24%" alt="Phone: Show set to Eschan Coeurl, with Export">
</p>
<p align="center">
  <img src="docs/images/meter-export-sheet.png" width="98%" alt="Export opened in a spreadsheet: a blank row between fights, with Date, Start, End and Ended columns">
</p>
<sub>A SCH/RDM, a PLD/RUN and a SMN/WHM in Escha - Zi'Tah. Two Eschan Coeurl (Lv.66 and Lv.68) fought at once are two fights, kept apart by their IDs, then an Eschan Weapon where Kaelynn's Helix ticked once (DoT est. 1,702). Garuda's damage is on its own line, Garuda (Pippaporo). The spreadsheet is the first columns of the Export, opened in a spreadsheet.</sub>

### Records of Eminence (PC and phone)
- **Hide done**, next to the search box on **RoE → Records of Eminence**. While it's on, objectives you've finished that can't be repeated (the ones showing **Done**) leave the category lists, so what's left is what you can still do. The **search box still finds them**, and **repeatable objectives never hide**. It's saved for each character, and turning it on on your phone turns it on on the PC too.
- Done comes only from what the game says now, never from anything MogWatch saves. So a one-time objective the game hands back (at the monthly reset or after an update) drops Done, shows **Accept** and is back in the lists as soon as the game tells MogWatch.
- Thank you to **Quetzalcoatl.Mrsnafu** for the idea.
- **Objective names from the game's own files:** new objectives have their real names (and retired ones go away) the day of a game update, without waiting for Windower's files.

<p align="center">
  <img src="docs/images/roe-hide-done.png" width="49%" alt="RoE: Hide done on, so the Tutorial list shows only what's left to do">
  <img src="docs/images/phone-roe-hide-done.png" width="24%" alt="Phone: RoE with Hide done on">
</p>

### Bug fixes
- **Counter: Reset count** (tap an item, PC or phone) did nothing you could see: it cleared an old total the Counter no longer shows. It now puts the item's first number (what you got this run) back to 0; the number in [ ] is what you have, so it stays. `//counter reset` clears every item's run count the same way.
- **Counter: items with a lowercase name or an apostrophe:** Reset count and Remove did nothing for items saved under a lowercase name (like "bat fang") or with an apostrophe in the name. They now find every item as the Counter lists it.
- **Counter blinking:** when one count changed, the whole list blinked until its color faded back to white (PC and phone). Now only that item lights up, and it fades back on its own.

---

## 1.7.0 (2026-12-11)

Crafting, your bazaar and the Auction House, each kept for every one of your characters.

To update, download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch, then reload the addon in game (`//lua reload mogwatch`).

### Crafting
- **Synth log** (Craft tab): every synthesis result (NQ, HQ1 to HQ3, or a break), what a break cost you, and your skill-ups, with this session's success and HQ rates.
- **Materials lost in synths** are added up in the Counter, in a **Lost in Synths** section (this session, and the total ever).
- **Craft skills:** each craft's level and rank, the skill-ups you've had this session, and how far you are to the next level (counted from the skill-ups MogWatch sees, in tenths).
- **Recipes:** type an item's name to see its crystal, ingredients and the craft levels it needs. What you have is marked (inventory and your other bags), and what you're missing makes a shopping list with FFXIAH median prices.
- **Synth button** in Recipes: one tap is one synthesis. Nothing repeats, queues or retries. It needs game commands on (off until you turn them on, PIN, local network only), and only goes ahead when the crystal and every ingredient are in your inventory; otherwise it says what's missing, or which bag to move it from. Do each recipe once by hand in game first, so MogWatch can learn the game's check for it.

<p align="center">
  <img src="docs/images/craft-synthlog.png" width="49%" alt="Craft → Synth log: each result, what a break cost, skill-ups and this session's rates">
  <img src="docs/images/craft-skills.png" width="49%" alt="Craft → Craft skills: level, rank and this session's skill-ups">
</p>
<p align="center">
  <img src="docs/images/recipes.png" width="49%" alt="Craft → Recipes: Bronze Ingot with what you have, a shopping list and the Synth button">
  <img src="docs/images/counter.png" width="49%" alt="Counter: Lost in Synths">
</p>
<sub>Smithing up to 2.3 on Bronze Ingots (Fire Crystal, Copper Ore x3, Tin Ore; Smithing 2). One break cost two Copper Ore and a Tin Ore, which the Counter adds up under Lost in Synths. With two Copper Ore in the inventory and no Tin Ore, Recipes lists one of each to buy.</sub>

### Bazaar and Auction House
- **Bazaar** (Market tab): **For sale** at the top shows what's in your bazaar now and its price each; **Sold** at the bottom shows each item sold, how many, the price each, the gil made, and the total for the list. **Clear sold** empties the Sold list (it asks first). A running total for this session sits above.
- **Set bazaar prices from MogWatch:** in the Inventory, right-click an item (tap it on your phone) and pick **Bazaar...**, type the price each and press **Set price**. Items in your other bags are moved to your inventory first and then priced, in that one tap, since only your inventory can be in a bazaar. Items already for sale show **Change bazaar price** and **Take out of bazaar**, and so do the rows under For sale. It needs game commands on, and MogWatch reads your bazaar back after each price to say if the game took it. Favorites can't go in your bazaar (one you put up in game can still be taken out). Items in your bazaar show a coin pouch where a favorite's star goes, in the Inventory on the PC and your phone.
- **AH listings:** the items you put up on the Auction House, marked sold from the game (Sales status), from gil arriving in your delivery box, or from an FFXIAH sale with your name as the seller (checked only when you open the page or tap Refresh). Sold shows in green, Not sold yet (still up) in yellow, Didn't sell (its time ran out) in orange and Returned in red, and **Clear finished** removes the listings that are over (the last 200 are kept otherwise). An item you take down shows as **No longer listed** once the game shows its slot empty (open Sales status), and **Remove from this list** (right-click it, or the button on your phone) takes any listing off MogWatch's list. They're saved, so you can check them without going to the Auction House, even with the game closed (it shows the last character you played). **AH price** (or a double-click, or tapping the name on your phone) shows an item's prices.
- **AH price:** tap an item in the Inventory or Counter, or the new **AH Price** button next to Lot and Pass in the Treasure pool, for its last 10 sales on your server (price, when, seller and buyer; single and stack). Pick your server in **Menu > AH price server**. Prices come from FFXIAH, only when you tap, and are kept for 15 minutes. Prices sit at the left of their column like the rest, so they don't run into the date.

<p align="center">
  <img src="docs/images/market-bazaar.png" width="49%" alt="Market → Bazaar sales: For sale and Sold">
  <img src="docs/images/market-ahlistings.png" width="49%" alt="Market → AH listings: Not sold yet, Sold, and Sold to a buyer from FFXIAH">
</p>
<p align="center">
  <img src="docs/images/bazaar-price.png" width="49%" alt="Inventory → Bazaar...: the price each, with a coin pouch on the items already in your bazaar">
  <img src="docs/images/inventory.png" width="49%" alt="Inventory: a coin pouch on the items in your bazaar">
</p>
<p align="center">
  <img src="docs/images/ahprice.png" width="49%" alt="AH price from the Treasure pool's AH Price button: the last 10 sales">
  <img src="docs/images/ahprice-server.png" width="49%" alt="AH price before a server is picked: pick your server first">
</p>

### PC pages look like the phone
- The PC's lists now look like the phone and tablet pages, in the same font. **Bazaar**, **AH listings**, **Synth log**, **Craft skills**, **Currency** and **EXP** show each item boxed in with its details under the name. The **Inventory** and **Recipes** list items one under another with a thin line between them, and the bags sit on the left with how many free slots each has. **AH price** shows its sales with lines between them and the prices in gold. The **Damage meter** boxes each person with a gold bar for their share and their rates under it, and the **Counter**, **Recast timers** and the map's **Widescan** list have a line under each row with the count, time or distance at the right. The **Treasure pool** boxes each item with its timer at the top right, each lot under it (the highest in green), and **AH Price**, **Lot** and **Pass** at the bottom. Right-click menus and double-clicks work as before.
- **Quick use** shows each item's picture left of its name, on the PC and phone.
- Messages, questions and windows like **AH price** open next to where you clicked, on the same screen, instead of in the middle of the window or wherever Windows put them.
- The **Records of Eminence** list updates by itself when Windower gets the game's new objectives after an update; before, MogWatch kept the old names until you restarted it.

<p align="center">
  <img src="docs/images/treasure.png" width="49%" alt="Treasure pool: each item boxed, with AH Price, Lot and Pass">
  <img src="docs/images/meter.png" width="49%" alt="Damage meter: a gold bar for each person's share">
</p>
<p align="center">
  <img src="docs/images/timers.png" width="49%" alt="Recast timers">
  <img src="docs/images/widescan-list.png" width="49%" alt="The map's Widescan list">
</p>
<p align="center">
  <img src="docs/images/currency.png" width="49%" alt="Currency">
  <img src="docs/images/exp.png" width="49%" alt="EXP tracker">
</p>
<p align="center">
  <img src="docs/images/quickuse.png" width="49%" alt="Quick use with each item's picture">
</p>

### Phone and tablet
- A new **Craft** tab (⚒) has **Synth log**, **Craft skills** and **Recipes**, and the **Loot** tab now also has **Bazaar sales** and **AH listings**, for whichever character you're looking at.
- **Recipes** on the phone works like the PC: search, the crystal and ingredients with what's in your inventory (and what's in other bags, to move first), a shopping list with FFXIAH prices, and **Synth (one)** when game commands are on.
- **AH price:** tap an item in the Inventory (or **AH price** on its menu when game commands are on), **AH price** on a Counter item, **AH Price** on each Treasure pool item, or any item name on the Craft pages. The server is the one picked on the PC.
- **Lost in synths** shows in the phone's Counter too.

<p align="center">
  <img src="docs/images/phone-synthlog.png" width="24%" alt="Phone: Craft → Synth log">
  <img src="docs/images/phone-skills.png" width="24%" alt="Phone: Craft → Craft skills">
  <img src="docs/images/phone-recipes.png" width="24%" alt="Phone: Craft → Recipes with Synth (one)">
  <img src="docs/images/phone-ahprice.png" width="24%" alt="Phone: AH price for Copper Ore">
</p>
<p align="center">
  <img src="docs/images/phone-bazaar.png" width="24%" alt="Phone: Bazaar sales">
  <img src="docs/images/phone-ahlist.png" width="24%" alt="Phone: AH listings with Remove from list">
  <img src="docs/images/phone-treasure.png" width="24%" alt="Phone: Treasure pool with AH Price">
  <img src="docs/images/phone-counter.png" width="24%" alt="Phone: Counter with Lost in synths">
</p>

### Per character
- Craft skills, synth logs, bazaar sales and AH listings are kept for each character, and each page can pop out in its own window for each character.

![Craft skills popped out for two characters](docs/images/popouts-per-character-craft.png)

### Bug fixes
- **Game commands PIN:** the addon forgot your game commands PIN on every login or addon reload, until you typed `//mogwatch commands on <PIN>` again. Windower's settings file couldn't keep it (it saved an empty PIN as a blank that came back as the wrong kind of value, and then refused to save the real one). The on/off setting and the PIN (stored hashed, never as typed) now live in their own file, `data/gamecmd.txt`, for each character. It wasn't caused by 1.6.1. Type `//mogwatch commands on <PIN>` once after updating.
- **AH listings:** an item you took down from the Auction House stayed on the list as Not sold yet, with no way to remove it. It now shows as No longer listed once the game shows its slot empty, and **Remove from this list** takes off any listing.

---

## 1.6.1 (2026-12-10)

A smoother, lighter MogWatch: windows move without stutter, and a long play session no longer makes MogWatch slowly use more and more memory.

To update, download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch. The addon changed only its version number, so reload it in game (`//lua reload mogwatch`) if Install now doesn't do it for you.

### Smoother windows (PC)
- **Dragging or resizing a MogWatch window no longer stutters.** While a window moves, the game's updates wait, and they're all drawn as soon as you let go, so nothing is lost.
- **Updates draw in about half the time.** MogWatch no longer reads its settings file from disk several times for every update, and HP, MP and TP bars are only redrawn when they change.
- After a long drag, the waiting updates are drawn a few at a time, so the window keeps answering while it catches up.

### Bug fixes
- **Records of Eminence page (PC):** each time the page was redrawn (your progress changed, you searched, or the window was resized), its old buttons stayed in memory, so MogWatch slowly grew over a long session. Fixed.
- **Lot and Pass (PC):** clicking a greyed **Lotted** or **Passed** button could send the lot or pass again. Fixed, along with a small memory leak each time the treasure pool was redrawn.
- **The check for your Windower addon folder** used a little more memory each time it ran (every few seconds, about 10 MB an hour). Fixed.
- **Closed windows are freed:** a closed Chat, Battle log, Inventory, Currency, Records of Eminence or Widescan window stayed in memory, held by its search box (and Chat and Battle log by their color settings). Now it's freed when you close it.

---

## 1.6.0 (2026-12-09)

### EXP tracker (PC and phone)
- **Battle → EXP**, next to the damage meter, adds up the **experience, limit, merit, capacity, job and exemplar points** you gain, with **how many per hour**, since MogWatch started.
- It also shows your merit point and job point totals (after you earn the next one) and your current chain.
- **Reset** starts it again from now. Resetting on a phone resets the PC too. Each of your characters has its own.
- It counts the game's own *"gains ... points"* messages, so nothing is guessed.

<p align="center">
  <img src="docs/images/exp.png" width="62%" alt="The EXP tracker on the PC">
  &nbsp;
  <img src="docs/images/phone-exp.png" width="24%" alt="Phone: the EXP tracker">
</p>
<p align="center"><sub>The EXP tracker on the PC · on a phone</sub></p>

### Records of Eminence (PC and phone)
- A new **RoE** tab. **RoE → Records of Eminence** lists the objectives you've undertaken with their **progress** (for example *Subjugation: Rancibus 3/5*) and how many of your 30 slots are in use.
- With the search box empty, **every objective** is listed under the game's own categories ([more](#full-records-of-eminence-catalog-pc-and-phone)). Type in the **search box** to find objectives by name, category or what they ask (*subjugation*, *vanquish*, *ronfaure*...). On a phone, tap an objective to see what it asks and its rewards.
- With [game commands](README.md#game-commands) on, each objective has **Accept** or **Cancel**. One tap sends one request, once, like Lot and Pass. **Cancel asks first**, because the objective's progress is lost.
- Objectives you've already finished that can't be repeated say **Done**, and Accept is greyed out when all 30 slots are in use.
- Objective names, goals and rewards come from Windower's own `res` folder on your PC. Progress comes from the game when you log in or zone, and whenever an objective moves.

<p align="center">
  <img src="docs/images/roe.png" width="62%" alt="Records of Eminence on the PC: undertaken objectives with progress and Cancel">
  &nbsp;
  <img src="docs/images/phone-roe.png" width="24%" alt="Phone: Records of Eminence">
</p>
<p align="center"><sub>Undertaken objectives on the PC · on a phone</sub></p>

<p align="center">
  <img src="docs/images/roe-search.png" width="62%" alt="Records of Eminence: search and Accept">
  &nbsp;
  <img src="docs/images/phone-roe-cancel.png" width="24%" alt="Phone: Cancel asks first">
</p>
<p align="center"><sub>Search and Accept on the PC · Cancel asks first on a phone</sub></p>

### Currency (PC and phone)
- **RoE → Currency** lists **sparks of eminence, Unity accolades** and the game's other currencies, including conquest points, Imperial standing, Allied notes, bayld, cruor, Escha beads and silt, Mweya plasm, hallmarks, Mog segments, Domain points and more.
- Each one shows its **total**, what you've gained **this session**, and when it last changed.
- MogWatch updates them from the lines the game prints when you gain them, like *"... you have been awarded 1,000 sparks of eminence"*. Every currency is also read from the game's own Currencies lists when the addon loads and when the page opens ([more](#every-currency-on-load-pc-and-phone)). Totals are kept for each character, so they're there next time.
- A **search box** filters the list.

<p align="center">
  <img src="docs/images/currency.png" width="62%" alt="Currency on the PC">
  &nbsp;
  <img src="docs/images/phone-currency.png" width="24%" alt="Phone: Currency">
</p>
<p align="center"><sub>Currency on the PC · on a phone</sub></p>

### Temporary items (PC and phone)
- **Loot → Inventory** now lists your **temporary items** (the ones you get in Sortie, Ambuscade, Dynamis and so on) in **their own section at the top, in orange**. Gold still means your own usable and equippable items.
- They're **not counted in your bag slots**, since the game keeps them apart from your inventory.
- With [game commands](README.md#game-commands) on, each one you can use has a **Use** button: one tap, one `/item`.
- Search finds them too. Right-click one (tap it on a phone) to add it to quick use.

<p align="center">
  <img src="docs/images/inventory-temp.png" width="62%" alt="Temporary items in their own orange section at the top of the inventory, with Use">
  &nbsp;
  <img src="docs/images/phone-temp.png" width="24%" alt="Phone: temporary items with Use">
</p>
<p align="center"><sub>Temporary items on the PC · on a phone</sub></p>

### Quick use sets (PC and phone)
- **Loot → Quick use** has a **Set** picker. Save the list on screen under a name with **Save as...** (*Sortie*, *Ambuscade*...), then switch between them, like saved lockstyles.
- Add to and remove from quick use change only the set you've picked. **(no set)** is your plain list, as before. **Delete set** removes the picked set; the items stay in your bags.
- Temporary items can go in sets. Each character has its own sets.
- Switching sets only changes the list; it sends nothing to the game.

### Out of Stock (PC and phone)
- In quick use, items you have **none of** move to the bottom under an **Out of Stock** heading, grayed out.
- They move back up as soon as you have some again.

<p align="center">
  <img src="docs/images/quickuse-sets.png" width="62%" alt="Quick use with the Sortie set picked and Echo Drops under Out of Stock">
  &nbsp;
  <img src="docs/images/phone-quick-sets.png" width="24%" alt="Phone: quick use sets and Out of Stock">
</p>
<p align="center"><sub>A quick use set with Out of Stock on the PC · on a phone</sub></p>

### Mog House moves (PC and phone)
- **In your Mog House**, **Move to** also offers **Mog Safe, Mog Safe 2, Storage and Mog Locker**, and items in them can be moved out.
- One tap goes **through your inventory in two steps**, like the other bags.
- **If your inventory is full to start, nothing moves**, and MogWatch says so.
- Outside the Mog House these bags aren't offered (the game only lets you reach them there).
- **Move to** lists just the bag names. A move between two bags that aren't your inventory still goes through it.

### Put it back (PC and phone)
- If the **second step** of a move through your inventory fails, because the bag you picked **filled up** or **won't take that item**, MogWatch moves the item **back where it started**.
- It shows why under the button you pressed, for example *Not done: your Mog Safe didn't take Iron Ore...; Iron Ore was put back in your Mog Satchel*.
- It tries once. If the first bag has no room by then either, the item stays in your inventory and MogWatch says so.

<p align="center">
  <img src="docs/images/mh-move.png" width="49%" alt="PC: Move to from the Mog Satchel offers the Mog Safe in the Mog House">
  <img src="docs/images/toss-any.png" width="49%" alt="PC: Toss from the Mog Satchel asks first">
</p>
<p align="center"><sub>On the PC: Mog Safe in Move to · Toss from the Satchel asks first</sub></p>

<p align="center">
  <img src="docs/images/phone-mh-move.png" width="24%" alt="Phone: Move to with Mog Safe in the Mog House, and Toss">
  &nbsp;
  <img src="docs/images/phone-putback.png" width="24%" alt="Phone: the item was put back, and why">
  &nbsp;
  <img src="docs/images/phone-toss-any.png" width="24%" alt="Phone: Toss from the Mog Satchel asks first">
</p>
<p align="center"><sub>Mog Safe in Move to · put back, and why · Toss from the Satchel asks first</sub></p>

### Toss from any bag (PC and phone)
- **Toss...** now works for items **outside your inventory** too: Satchel, Sack, Case and the Wardrobes anywhere, and the Mog House bags in your Mog House.
- It **still asks first**. When you confirm, the item goes to your inventory, then it's dropped: two steps from one tap.
- **If your inventory is full, nothing moves** and nothing is tossed. [Favorites](#favorites-items-that-cant-be-tossed-pc-and-phone) are never tossed, from any bag.

### Exemplar points per hour (PC and phone)
- The EXP tracker has an **Exemplar points** row: what you've gained and **how many per hour**, next to EXP, CP, merits and job points.
- Master chains show as the current chain, like EXP and capacity chains. **Reset** and the per-hour rate work the same as for the others.
- Only your own exemplar points count, read from the game's own *"gains ... exemplar points"* messages.

<p align="center">
  <img src="docs/images/exp-exemplar.png" width="62%" alt="The EXP tracker with an Exemplar points row, gained and per hour">
</p>
<p align="center"><sub>Exemplar points in the EXP tracker</sub></p>

### Collapsible left bar (PC)
- The left bar (you, your target and your party) **collapses to the left**: click **◀** on the thin strip between it and the tabs. The tabs then get the whole window.
- Click **▶** to bring it back. MogWatch remembers which way you left it.
- The bar keeps up to date while it's hidden. Pop-outs aren't affected.

<p align="center">
  <img src="docs/images/left-bar-collapsed.png" width="62%" alt="The main window with the left bar collapsed and ▶ to show it again">
</p>
<p align="center"><sub>The left bar collapsed: ▶ brings it back</sub></p>

### Every currency on load (PC and phone)
- **RoE → Currency** now shows **every currency** you hold as soon as the addon loads, without gaining any first: everything in the game's own **Currencies** and **Currencies 2** menus (conquest points for each nation, guild points, Infamy, Escha silt, Gallimaufry, Domain points, Temenos and Apollyon units and the rest).
- MogWatch asks the game for the same two lists its Currencies menu gets: a few seconds after the addon loads or you log in, and again when you open a Currency page on the PC or a phone (at most once every 30 seconds). It only asks for the lists; nothing in the game changes.
- Currencies you have are listed first, then the ones you have none of. The search box finds any of them. Between those reads, the lines the game prints when you gain a currency keep the totals up to date.
- The lists are read with Windower's own packet definitions (`libs/packets`).

<p align="center">
  <img src="docs/images/currency-all.png" width="62%" alt="Currency on the PC: every currency, read on load">
  &nbsp;
  <img src="docs/images/phone-currency-all.png" width="24%" alt="Phone: every currency">
</p>
<p align="center"><sub>Every currency on the PC · on a phone</sub></p>

### Full Records of Eminence catalog (PC and phone)
- With the search box empty, **RoE → Records of Eminence** lists **every objective**, not just the ones you've undertaken. They're grouped by the **same categories the game uses** (Tutorial, Combat (Wide Area), Combat (Region), Fishing, Crafting, Harvesting, Content, Achievements, Unity, Vana'versary, Trust Ascension, Other), each with its groups in the game's order and how many objectives it has.
- Click (tap) a category to open it, then a group. Each objective has **Accept**: one tap, one request. One you've already undertaken shows its progress, and one you've finished that can't be repeated says **Done**.
- The **search box** still finds objectives across every category.
- **Limited-time challenges come first.** The game rotates these and undertakes them for you, so they're at the top of the catalog (and of Undertaken), with **Auto** in place of Accept.
- **Vanabout objectives are hidden while Vanabout isn't on.** They're the ones the game marks *(VB)* or *(VBD)*, with plaudits as the reward. MogWatch counts Vanabout as on while you have one of them undertaken (the game only offers them then); they then show in their own **Vanabout** category and in search.
- The objectives and categories come from the game's own files, which the game updates itself, so new objectives have their real names (and retired ones go away) the day of a game update. Windower's `res` folder (`roe_objectives.lua` and `roe_categories.lua`) fills in anything the game files don't have, and is used alone if MogWatch can't find the game files. The objectives that file doesn't put in a category are filed where they belong: the Limbus chips and Proto-Ultima/Proto-Omega under **Content → Limbus**, the Escutcheon records under their craft, Lu Shang's rod under Fishing, and the scenario and unlock records under **Other**. Anything new that MogWatch doesn't know yet goes under *Not in a category*. When the game updates (or Windower gets new copies of its files), MogWatch picks up the new list within half a minute, with no restart, on the PC and phone.

<p align="center">
  <img src="docs/images/roe-catalog-open.png" width="62%" alt="Records of Eminence: the Tutorial category open at Basics, with Accept and Done">
  &nbsp;
  <img src="docs/images/phone-roe-catalog.png" width="24%" alt="Phone: Records of Eminence categories">
</p>
<p align="center"><sub>A category opened on the PC · the categories on a phone</sub></p>

<p align="center">
  <img src="docs/images/roe-limited.png" width="62%" alt="Records of Eminence: the limited-time challenges first, each with Auto">
  &nbsp;
  <img src="docs/images/phone-roe-limited.png" width="24%" alt="Phone: the limited-time challenges first">
</p>
<p align="center"><sub>Limited-time challenges first, on the PC and a phone</sub></p>

### Party positions on the map (PC and phone)
- A new **Party** button on the map, next to **Widescan**. One tap asks the game where your faraway party and alliance members are: the same request the game sends when you open its own map. They show as the light-blue diamonds ◆ (as when you open the in-game map), so you don't have to open the map in game.
- The game only answers for members more than about 50 yalms away; anyone closer already shows live. It asks once per tap and never again on its own.
- Like Widescan, it's a [game command](README.md#game-commands): off until you turn game commands on, and it needs your PIN.

<p align="center">
  <img src="docs/images/map-party.png" width="62%" alt="The map's buttons: Options, Party, Widescan, List, with the answer on the line below">
  &nbsp;
  <img src="docs/images/phone-map-party.png" width="24%" alt="Phone: the Party button on the map">
</p>
<p align="center"><sub>Party beside Widescan, on the PC and a phone</sub></p>

### Magic burst elements in color (PC and phone)
- The skillchain helper's **Burst:** line shows each element in its own color: fire red, ice light blue, wind green, earth yellow, lightning violet, water blue, light white and dark grey-violet. *Burst: Fire, Light* after Fusion, for example.

<p align="center">
  <img src="docs/images/burst-colors.png" width="62%" alt="The Target panel after a Light skillchain: Burst: Fire, Wind, Lightning, Light, each in its color">
  &nbsp;
  <img src="docs/images/phone-burst-colors.png" width="24%" alt="Phone: the burst elements in color">
</p>
<p align="center"><sub>Burst elements in color on the PC · on a phone</sub></p>

### A pop-out for each character (PC)
- When you play more than one character, **Pop out** opens the page in its own window **for the character on screen**, and that window stays with them. Switch the dashboard to another character and pop out the same page again to get a second window for them: **two Counters, two Inventories or two Maps side by side**, one per character.
- Each window's title says whose it is (*MogWatch - Counter - Kaelynn*), and its buttons act for that character.
- Pop out again on a page that already has a window for that character brings it to the front. Close a window with its close button. With one character, Pop out works as before, and the window's title shows your character's name too.
- **Saved pop-out layouts include them**, with each window's size and place: the layout MogWatch reopens at start, and the ones you save by name (Menu → Pop-out layouts...). When MogWatch starts, each character's windows come back as soon as that character logs in (or reloads the addon), where they were.

<p align="center">
  <img src="docs/images/popouts-per-character.png" width="80%" alt="Two Counter pop-outs side by side, one for Kaelynn and one for Pippaporo">
</p>
<p align="center"><sub>Two Counters, one per character</sub></p>

### Bug fixes
- **Widescan:** *Sent...*, *Done: widescan* and other answers now show on their own line under the map's buttons, so the buttons no longer move when a message appears.
- **Healer view (PC):** someone with a lot of status ailments gets a taller box, so their list no longer runs into the next person's box.

<p align="center">
  <img src="docs/images/widescan-message.png" width="49%" alt="Done: widescan on its own line under the map's buttons">
  <img src="docs/images/healer-many.png" width="49%" alt="Healer view: a tall box for someone with many ailments, clear of the next person">
</p>
<p align="center"><sub>The Widescan answer under the buttons · a taller Healer box</sub></p>

### Updating
- Download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch.
- The addon changed (eleven new files in its `modules` folder), so reload it in game (`//lua reload mogwatch`) if Install now doesn't do it for you.

---

## 1.5.1 (2026-12-07)

### Party on the left (PC)
- Your **party is back on the left side of the main window**, under your own panel and your target, like earlier versions: name, job, HP/MP/TP and buffs for everyone else in the party.
- Click **▾ PARTY** to collapse it to its title line (more room for your Player panel), and click it again to show it. MogWatch remembers which.

<p align="center">
  <img src="docs/images/side-party.png" width="49%" alt="Party on the left of the main window">
  <img src="docs/images/side-party-collapsed.png" width="49%" alt="The party on the left, collapsed">
</p>
<p align="center"><sub>Party showing · collapsed with ▸ PARTY</sub></p>

### Party window (PC)
- **⇱ Party window**, next to the party's title, opens the party in a **window of its own**, laid out like the Party tab's Party list (you included; with game commands on, click a member to target them). The Party tab stays as it is.
- MogWatch remembers whether the window was open and where, and opens it there again next time.

![The party window](docs/images/party-window.png)

### Favorites: items that can't be tossed (PC and phone)
- Right-click an item in **Loot → Inventory** (tap it on a phone) and pick **★ Add to favorites**. A **gold star** shows to the left of its picture, and **Toss** isn't offered for it any more.
- To toss it after all, pick **Remove from favorites** first.
- It's not just the menu: MogWatch checks every toss before it goes to the game, from the PC or a phone, and refuses one for a favorite.
- Favorites are kept on the PC, by item, for all your characters and bags; phones and tablets show the same stars. Marking favorites isn't a game command, so it works with game commands off.

<p align="center">
  <img src="docs/images/favorites.png" width="62%" alt="Favorites with gold stars on the PC">
  &nbsp;
  <img src="docs/images/phone-favorites.png" width="24%" alt="Phone: favorites with gold stars">
</p>
<p align="center"><sub>Favorites on the PC · on a phone</sub></p>

<p align="center">
  <img src="docs/images/favorites-menu.png" width="62%" alt="PC menus: Toss and Add to favorites for an ordinary item; no Toss for a favorite">
  &nbsp;
  <img src="docs/images/phone-favorites-menu.png" width="24%" alt="Phone: a favorite's sheet has no Toss">
</p>
<p align="center"><sub>PC menus: an ordinary item (Toss, Add to favorites) and a favorite (no Toss) · a favorite on a phone</sub></p>

### Inventory: Sort Bag (PC and phone)
- The **Auto sort** button is now called **Sort Bag**. It works the same way.

<p align="center">
  <img src="docs/images/sort-bag.png" width="62%" alt="The Sort Bag button on the PC">
  &nbsp;
  <img src="docs/images/phone-sort-bag.png" width="24%" alt="Phone: the Sort Bag button">
</p>
<p align="center"><sub>Sort Bag on the PC · on a phone</sub></p>

### Bug fixes
- **Counter** now counts **Records of Eminence bonus rewards** as personal drops. Lines like *"As a special bonus for your valiant efforts, you have been awarded Plovid Effluvium."* weren't counted before.

<p align="center">
  <img src="docs/images/counter-roe-bonus.png" width="62%" alt="Counter: Plovid Effluvium and Plovid Flesh under Personal Drops">
  &nbsp;
  <img src="docs/images/phone-counter-roe-bonus.png" width="24%" alt="Phone: Records of Eminence bonus items under Personal Drops">
</p>
<p align="center"><sub>Records of Eminence bonus items under Personal Drops, on the PC · on a phone</sub></p>
- **Counter's Equipped ammo** could list something that isn't ammo, like a crystal or food, when the game's ammo slot pointed at an inventory slot that now held that item. Now only items that go in the ammo slot (arrows, bolts, bullets, shuriken...) are listed.

<p align="center">
  <img src="docs/images/counter.png" width="62%" alt="Counter: real ammo under Equipped Ammo">
  &nbsp;
  <img src="docs/images/phone-counter-icons.png" width="24%" alt="Phone: real ammo under Equipped Ammo">
</p>
<p align="center"><sub>Equipped Ammo shows only ammo, on the PC · on a phone</sub></p>

### Updating
- Download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch.
- The addon changed (Counter), so reload it in game (`//lua reload mogwatch`) if Install now doesn't do it for you.

---

## 1.5.0 (2026-12-07)

### Treasure pool: Lot and Pass (PC and phone)
- **Lot** and **Pass** buttons on every item in **Loot → Treasure pool**, plus **Lot all** and **Pass all** above the list. Lot all and Pass all only go through items you haven't lotted on or passed yet, once each, half a second apart. Pass all never takes back a lot you've made.
- Each item now shows its **icon** next to its name.

![Treasure pool with Lot and Pass](docs/images/treasure-lotpass.png)

### Inventory: Move to, Toss, Auto sort and icons (PC and phone)
- **Move to:** right-click an item in **Loot → Inventory** (tap it on a phone) and pick a bag. Items and gear move between your **inventory, Mog Satchel, Mog Sack and Mog Case**; gear also moves to and from **any Mog Wardrobe** (1 to 8), either way.
- A move that doesn't involve your inventory (Satchel → Sack, Wardrobe → Case...) goes **through your inventory** in two steps from one tap, two seconds apart, as the game needs. If your inventory is full, MogWatch says so and moves nothing. Gear you're wearing can't be moved.
- **How many:** when you have more than one of an item, MogWatch asks: **Move all**, or type how many to move. It's still one move from one tap.
- **Toss...:** drops an item from your inventory, always after asking first (*Toss Beehive Chip x12? It's dropped for good and can't be got back.*).
- **Item icons** next to every item name. The PC reads each icon from your own FFXI game files the first time it's needed and keeps it in the MogWatch folder; phones and tablets get them from the PC.
- **Counter icons:** items on the **Counter** page (item drops, personal drops and equipped ammo) show their icons too, the same ones as the Inventory and Treasure pool.
- **Auto sort:** a button on the Inventory page sorts a bag the way the game's own Sort does: the bag picked on the left, or your inventory when *All bags* is picked. One tap, sent once; the game does the sorting.

![Inventory with item icons](docs/images/inventory-icons.png)

<p align="center">
  <img src="docs/images/phone-treasure-lotpass.png" width="24%" alt="Phone: treasure pool with Lot and Pass">
  &nbsp;
  <img src="docs/images/phone-inventory-icons.png" width="24%" alt="Phone: inventory with icons">
  &nbsp;
  <img src="docs/images/phone-move.png" width="24%" alt="Phone: Move to and Toss for an item">
  &nbsp;
  <img src="docs/images/phone-toss.png" width="24%" alt="Phone: Toss asks first">
</p>
<p align="center"><sub>On a phone: Lot and Pass · inventory with icons · Move to and Toss · Toss asks first</sub></p>

<p align="center">
  <img src="docs/images/move-count.png" width="49%" alt="How many to move">
  &nbsp;
  <img src="docs/images/counter.png" width="49%" alt="Counter with item icons">
</p>
<p align="center"><sub>Move all, or type how many · Counter with item icons</sub></p>

<p align="center">
  <img src="docs/images/phone-move-count.png" width="24%" alt="Phone: how many to move">
  &nbsp;
  <img src="docs/images/phone-counter-icons.png" width="24%" alt="Phone: Counter with item icons">
</p>
<p align="center"><sub>On a phone: how many to move · Counter with item icons</sub></p>

### Widescan button (PC and phone)
- **Widescan** on the map asks the game for one widescan, like the game's own Widescan menu. The results show on the map, and **List** opens them as a list (Widescan itself doesn't open it): name, level and distance, nearest first, enemies in red, with a search box. The list also shows scans you do in the game yourself.

![Widescan results listed over the map](docs/images/widescan-list.png)

<p align="center">
  <img src="docs/images/phone-widescan.png" width="31%" alt="Phone: widescan list">
</p>
<p align="center"><sub>The widescan list on a phone</sub></p>

### Saved pop-out layouts (PC)
- MogWatch remembers which pages you've popped out, and each window's size and place, and opens them that way again next time it starts.
- **Menu → Pop-out layouts...** saves the pop-outs you have open under a name (*Farming*, *Healing*...) to switch to later, and can turn the reopening off.
- The ideas for saved layouts and the front page come from **Asura.Hinox** on FFXIAH. Thank you!

### Custom front page (PC and tablet)
- A **Home** tab with **four panels**, each showing the page you pick from the box above it (Map, Party list, Treasure pool, Chat, Inventory...).
- On the PC it's **on** and opens when MogWatch starts; turn it off with **Menu → Front page** (the other tabs are unchanged). Tablets get a Home tab first in the row. Phones keep their normal layout.

![The PC front page: four panels you pick](docs/images/frontpage.png)

<p align="center">
  <img src="docs/images/tablet-home.png" width="70%" alt="Tablet: the Home tab">
</p>
<p align="center"><sub>The Home tab on a tablet</sub></p>

### Messages
- Results and status messages (*Done: widescan*, *Not done: ...*, *Saved.*) now **fade out after a few seconds** instead of staying up until your next action, on the PC and on phones.

### Safety
- Lot, Pass, Move, Toss, Auto sort and Widescan are [game commands](README.md#game-commands) like the others: **off until you turn them on**, they need your PIN, and they only work from your PC or your home network.
- Every command is **one tap**, and nothing repeats or runs on a timer. Lot all, Pass all and moves through your inventory are the only taps with more than one step, and those steps are spaced apart, never sent together.

### Bug fixes
- Dropdown lists and menus now open **right under their box, or above it when there isn't room below**, and stay on the screen they're on. Before, a list near the bottom of the screen (like the chat channel list under the chat log in the main window) ran off the screen or under the taskbar, and on some setups a list opened away from its box.
- Confirmations, warnings and result messages now open **centred over the window they came from** (a pop-out or the main window) and on top of it, instead of over the main window or behind a pop-out that stays on top.
- **Updating from 1.3.0 when Windower is in a folder MogWatch doesn't usually look in** (like `D:\FINAL FANTASY XI\Windower`) didn't add the addon's `modules` folder, so the addon kept saying a file like `modules/text.lua` was missing. Now the waiting addon tells MogWatch where it is (only to MogWatch on the same PC), MogWatch also looks through your drives for a `Windower\addons\mogwatch` folder, and it keeps trying for as long as it's open. If a file can't be written, MogWatch says which one and what to do.

### Updating
- Download **MogWatch.exe** (the app) and **MogWatch-Addon.zip** (the addon), or use **Install now** in MogWatch.
- **Install now** now puts in **every** addon file each time, not just the ones that changed, then checks they're all there and right. If one isn't, it tries again, and if it still isn't, nothing is changed and MogWatch tells you which file. Skipping versions (say from 1.3.0 straight to 1.5.0) gets you everything the new version needs.
- The addon has five new files, `modules/lotpass.lua`, `modules/bagmove.lua`, `modules/toss.lua`, `modules/widescancmd.lua` and `modules/autosort.lua`. **Install now** adds them. If you install by hand, copy the whole `mogwatch` folder from `MogWatch-Addon.zip`, `modules` included.

---

## 1.4.0 (2026-12-06)

### Game commands from MogWatch (PC and phone)
- **[Game commands](README.md#game-commands)**, **off until you turn them on** with a PIN: chat and answer tells, equip gear, use items (or keep a quick use list), answer party invites, target party members and set a lockstyle from the MogWatch window or your phone.
- **Chat:** a message box under the chat log sends **Say**, **Party**, **Linkshell**, **Linkshell 2**, **Tell**, **Shout**, **Yell**, **Unity**, **Emote** and both **Assist** channels (J and E).
- **Equip:** right-click a piece of gear in **Loot → Inventory** (tap it on a phone) and pick the slot, e.g. *Equip: Left ring*. Gear comes from your inventory or a wardrobe.
- **Use an item:** food, medicine, warp rings and other usable items, the same way. Gear with charges (a Warp Ring) has to be equipped first, as in game.
- **Party invites:** *"Shantotto invited you to a party."* shows above your party list, with **Accept** and **Decline**.
- **Saved lockstyles:** wear the head, body, hands, legs and feet you want, press **Edit...** on the Inventory page (on a phone, open **Loot → Lockstyle**) and save the look under a name (*Scholar*, *Town*...). Pick it later and press **Set**: MogWatch puts those pieces on (`/equip`) and then locks the look (`/lockstyle on`), one command a second, so it takes a few seconds. If a lockstyle is already on, press **Off** first and give the game a little while before **Set** (it refuses to turn lockstyle back on right away). If a piece isn't in your inventory or a wardrobe, or your current job can't wear it, nothing is sent and MogWatch tells you which piece. You can also give a game equip set (Main menu → Equipment → Equip Set) a name, and Set uses `/lockstyleset`. Each character has its own list, and you can save looks from your phone too.
- **Lock current look:** locks the look of whatever you're wearing right now (`/lockstyle on`).
- Each tap runs the normal slash command once (`/p`, `/equip`, `/item`, `/join`, `/lockstyleset`...), exactly as if you typed it. The one exception is Set on a saved look: that single tap sends an `/equip` for each piece and then `/lockstyle on`, once each, a second apart. Nothing repeats, loops or runs on a timer.

![Inventory with game commands: the lockstyle bar and the result of Set](docs/images/inventory-commands.png)

<p align="center">
  <img src="docs/images/phone-lockstyle.png" width="24%" alt="Phone: the Lockstyle page">
  &nbsp;
  <img src="docs/images/phone-inventory-bags.png" width="24%" alt="Phone: inventory with the bag dropdown">
  &nbsp;
  <img src="docs/images/phone-item.png" width="24%" alt="Phone: tapping a Warp Ring to equip or use it">
  &nbsp;
  <img src="docs/images/phone-invite.png" width="24%" alt="Phone: a party invite with Accept and Decline">
</p>
<p align="center"><sub>On a phone: Loot → Lockstyle · Inventory with the bag dropdown · tap an item to equip or use it · a party invite</sub></p>

### Tells and chat
- **Tells:** a new **Chat → Tells** page groups your tells by player, like text messages. Pick a player to see the whole conversation and answer from the box underneath.
- **Unread count:** when a tell comes in, the **Chat** tab shows how many you haven't seen, e.g. *Chat (2)*. Opening Chat clears it.
- **Reply:** the **Reply** button next to **Send** starts a tell to whoever last sent you one.
- **Click a name to send a tell:** clicking a player's name in the chat log now starts a tell to them, ready to type, instead of searching for the name. (In the battle log, clicking a name still searches.)

![Chat → Tells, one conversation per player](docs/images/tells.png)

<p align="center">
  <img src="docs/images/phone-chat-send.png" width="31%" alt="Phone: chat with the message box">
  &nbsp;
  <img src="docs/images/phone-tells.png" width="31%" alt="Phone: Chat → Tells">
</p>
<p align="center"><sub>On a phone: chat with the message box · Tells</sub></p>

### Quick use
- **Loot → Quick use** is your own list of items to use with one tap: food, medicine, warp rings and so on. Add one by right-clicking it in **Loot → Inventory** (tap it on a phone) and choosing **Add to quick use**.
- Each item shows **how many you have left**, in red with *low* when you're down to 3 or fewer, and *none left* when you're out.
- Every character has its own list. The page pops out into its own window like the other pages, and works on your phone too.

![Loot → Quick use](docs/images/quickuse.png)

<p align="center">
  <img src="docs/images/phone-quickuse.png" width="31%" alt="Phone: Loot → Quick use">
</p>
<p align="center"><sub>Quick use on a phone</sub></p>

### Party
- **Target from the Party page:** click (or tap) a party member on the Party page to target them in game (`/target`).

### Safety
- Turn it on in game with `//mogwatch commands on <PIN>` (4 to 8 digits), then type the same PIN in **Menu → Game commands** on the PC. Phones ask for it the first time you send something.
- The game runs nothing without the PIN, and 5 wrong PINs lock commands for a minute. Commands are only taken from your PC or your home network.
- The addon now runs only MogWatch's own commands (Counter's buttons, reloading the addon) without the PIN. Anything else sent to it is ignored.
- Everything above is part of game commands: reading tells and the unread count work any time, but sending a tell, using a quick use item and targeting need game commands on and the PIN.
- Not included: moving items between bags, dropping items, lotting or passing, and widescan.

### Inventory
- Each bag is listed in the **same order as the game's sort**: usable items (crystals, food, medicine, scrolls) first, then weapons, then armor from head to feet, then everything else. Searching still sorts by name.
- Items you can equip or use are shown in gold.
- On a phone the bags are one dropdown above the list (with each bag's used slots, and the picked bag's free slots), so the list gets most of the screen. Lockstyle has its own page there, **Loot → Lockstyle**.

### Updating
- The addon has three new files, `modules/gamecmd.lua`, `modules/partytarget.lua` and `modules/lookset.lua`. **Install now** adds them, from 1.3.1 or 1.3.0. If you install by hand, copy the whole `mogwatch` folder from `MogWatch-Addon.zip`, `modules` included.

---

## 1.3.1 (2026-12-05)

### Player stats
- **15 more gear stats:** Critical hit damage, TP Bonus, Skillchain bonus, Regain, Counter, Kick Attacks, Martial Arts, Magic burst damage, Magic damage, Magic Def. Bonus, Conserve MP, Cure potency received, Snapshot, Rapid Shot and Physical damage limit, short forms included (e.g. *M.Dmg.*, *Mag. Def. Bonus*).
- **The II stats get their own lines:** Damage taken II (and its Physical and Magic versions), Subtle Blow II, Cure potency II and Magic burst damage II, each separate from the plain stat.
- **More caps shown:** Skillchain bonus, Snapshot, Cure potency, Cure potency II, Cure potency received, Magic burst damage, Subtle Blow and Subtle Blow II now show how close you are to the cap, like Haste, PDT and MDT. Damage taken II has no known cap, so it shows just the total.
- **Quad Attack** in quotes on an item (e.g. Niqmaddu Ring's `"Quad Attack"+3%`) now counts.

### Treasure pool
- Under each item, only the people who **lotted** (highest first) and who **passed** are listed. People who haven't lotted yet are left out.

### PC window
- The **party list** is now the first page of the **Party** tab (before Healer view), like on phones, with everyone in the party, you included. The left side keeps **Player** and **Target**.
- In the party list, everyone's **HP, MP and TP bars** sit on their own line below the name and job, so they're the same size and line up from member to member, whatever the name's length.
- The left side **scrolls** when it doesn't all fit, for example with a long Stats list on a small screen. So do the **Player** and **Target** pop-out windows, so you no longer have to make the window bigger to see the rest of Stats.

### Bug fixes
- **Less lag in busy areas:** MogWatch does much less work on the game's side, so crowded towns and a full set of bags should no longer make the game hitch. It reads the players and NPCs around you once per update instead of twice, and refreshes the map dots about twice a second. Counter and the Inventory tab now share one bag reader that re-reads your inventory every second and the other bags a few at a time, instead of every bag three times a second, and parts of an update that didn't change aren't rebuilt. If an update is ever slow, the chat log says which part took the time, at most once every 30 seconds.
- Stats no longer counts *Magic critical hit rate* or *Enemy critical hit rate* as Critical hit rate.
- Stats no longer counts *Synergy*, *Critical*, *Absorbs* or *Annuls damage taken* as Damage taken.
- Stats no longer counts Step, Flourish, Barrage, Magic burst or Ranged accuracy as Accuracy, and now counts the short forms of Magic Accuracy and Magic Evasion.

### Updating
- The MogWatch addon is now split into files: `mogwatch.lua` plus a `modules` folder next to it, one file per part (battle log, treasure pool, gear stats, Counter...). You won't notice a difference in game.
- **Updating from 1.3.0** with **Install now** adds the `modules` folder for you: the first time the new MogWatch starts, it puts the files in place and the addon starts by itself a few seconds later. Until then, the addon shows *"MogWatch: finishing the update..."* in your chat log.
- Installing by hand: copy the whole `mogwatch` folder from `MogWatch-Addon.zip`, `modules` folder included.

---

## 1.3.0 (2026-12-05)

### Healer view
- **[Healer view](#healer-view)** (Party → Healer view): your party's HP and MP, and each member's status ailments next to the spell that removes them: **Poison → Poisona**, **Paralysis → Paralyna**, **Slow → Erase**, and so on.
- Shows who is **out of casting range** or in another zone, and suggests **Esuna** when several of you share the same ailment.

### Treasure pool
- **[Treasure pool](#treasure-pool)** (Loot → Treasure pool): every item on its own line, in the order it will drop, with a **countdown**. Under each item, a list of names: lots from highest to lowest, then who hasn't lotted yet, then who passed.

### Inventory
- **[Inventory](#inventory)** (Loot → Inventory): all your bags and Mog House storage with **free slots** for each, and a **search across every bag**.

### Playing more than one character
- **[One MogWatch for all your characters](#playing-more-than-one-character):** a tab per character, each with its own chat, battle log, meter, treasure pool and inventory, and one shared map when they're in the same zone.

### Phone, tablet and PC
- **New layout** with five groups: **Map**, **Party** (Party list, Healer view, Stats), **Battle** (Battle log, Damage meter, Recast timers), **Loot** (Treasure pool, Counter, Inventory) and **Chat**. Each group remembers the page you were last on.
- On phones your HP/MP/TP, target and skillchain helper stay pinned at the top of every page, and **Settings** are behind the **⚙** in the corner.
- The PC window uses the same groups, with page buttons under each tab.
- On the PC, the **Player** and **Target** panels can **pop out** into their own windows too, like the party list.
- The PC map **zooms in further**: up to 12x (it stopped at 4x).
- The PC map has a **Follow** button, like phones and tablets: it keeps you in the middle of the map as you move.
- **Report a bug, suggest a change or ask a question** from **Menu** on the PC or **⚙ Settings** on a phone (see [Bugs and suggestions](README.md#bugs-and-suggestions)).

### Player stats
- On the PC, the **Player** panel has a **Stats** switch (off until you turn it on), and phones and tablets have a **Stats** page (Party → Stats). Both show the same numbers:
  - **Totals from the game**, counting gear, job traits, merits, food and buffs: **STR to CHR** (with how much your gear adds), **Accuracy, Attack, Evasion and Defense** (off-hand and ranged too, when you have them) and your **item level**. MogWatch asks the game for these quietly whenever your gear, job or buffs change (the same numbers `/checkparam` shows) and keeps the reply out of your chat log.
  - **From your gear**: stats the game never gives a total for, added up from the gear you have on, augments included: Magic Accuracy, Magic Evasion, Magic Attack Bonus, Haste, Double/Triple/Quad Attack, Store TP, Dual Wield, Critical hit rate, Weapon skill damage, PDT and MDT, Fast Cast, Cure potency, Subtle Blow, Enmity, Refresh, Regen and Treasure Hunter. Set bonuses and latent effects aren't counted. Haste, PDT and MDT show how close you are to the gear cap.

### Skillchain helper
- **Trust and pet skillchains work on their own:** you no longer need the separate skillchains addon. MogWatch doesn't need any other addon.

### Recast and skillchain timers
- The **recast timers** and the **skillchain countdown** now move smoothly on the PC and on phones, instead of jumping back and forth, and they're just as accurate (a little more, once they settle). They lean toward "not ready yet", so they never say ready before the game does.

### Chat
- **NPC dialogue** now shows in Chat, in its own color with its own filter button (text-box codes are cleaned up).

### Counter
- **Counter no longer writes anything to the game's chat log.** Everything it tracks is in the MogWatch app, so the **Quiet** button is gone.
- **Each item shows what you got this run, then your total in brackets** (e.g. `5 [25]`). A run is one stay in a zone, such as one Sortie: the count starts over with the first item you get after changing zone, so the last run's numbers stay up until then.
- **No more Usable Items list.** Usable items (Old Case and the like) are counted like any other drop, with the same run and total numbers. Anything already in that list moves to Personal Drops.

### Bug fixes
- On login, Counter no longer sends a command meant for itself to a separately installed Counter addon.
- Party members' status effects with IDs above 255 now show in the party list.
- The map now shows in Sortie (Outer Ra'Kaznar [U1], [U2] and [U3]): the map pack has Sortie maps for only one of these zones, so the others now use those (and the plain zone's map only for anything still missing).
- Counter's "Exported" message names the right folder.
- The map no longer lags in large zones like Sortie when Follow is on: it reuses the part already drawn instead of redrawing the whole map on every update.
- The Battle log no longer shows `?` for some trust moves (e.g. Apururu's Nott) or for the item found in an Old Case.
- The treasure pool list no longer jumps back to the top every second while you scroll it (PC and phone), and it has a scrollbar on PC.
- **Stratagems** in Recast timers now shows how many charges are ready (e.g. `Stratagems 2/5`), and the timer and bar count down to the next charge instead of to when all of them are back.

### Downloads
- **LootPopup is no longer included** in `MogWatch-Addon.zip`: MogWatch never needed it. If you already have it installed, it stays as it is, but MogWatch no longer tells it to show drops and the updater no longer updates it.

![Healer view](docs/images/healer.png)

<p align="center">
  <img src="docs/images/phone-healer.png" width="24%" alt="Phone: healer view">
  &nbsp;
  <img src="docs/images/phone-treasure.png" width="24%" alt="Phone: treasure pool">
  &nbsp;
  <img src="docs/images/phone-inventory.png" width="24%" alt="Phone: inventory">
  &nbsp;
  <img src="docs/images/phone-groups.png" width="24%" alt="Phone: the Battle group with its page menu">
</p>
<p align="center"><sub>On a phone: Healer view · Treasure pool · Inventory · the Battle group with its pages across the top</sub></p>

---

## 1.2.1 (2026-12-03)

- **[Search the chat and battle log](README.md#searching-chat-and-the-battle-log):** a search bar in the **Chat** and **Battle** tabs. Type words, a phrase or a player's name: matches are highlighted and counted, and **▲ Older** / **▼ Newer** step through them.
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

## 1.2.0 (2026-12-03)

- **[Battle log](README.md#battle-log):** battle text for you, your party, alliance and enemies hitting you, colored like the game, with filters.
- **[Damage meter](#damage-meter):** damage, share, accuracy, crit rate and weapon skill averages for everyone in your party and alliance.
- **[Recast timers](README.md#recast-timers):** your job abilities and spells counting down.
- **[Target info and skillchain helper](README.md#skillchain-helper):** what your target is casting or readying, its debuffs with time left, and a skillchain timer that shows which of your weapon skills continue the chain (and the tier it makes) plus which elements magic burst it.
- **[Chat](README.md#chat-log):** every chat type in its game color (with a color picker), filters, and timestamps you can show or hide. Linkshell 2, emotes and assist channels now come through too.
- **Drag the tabs** into any order you like; MogWatch remembers it.
- **All of it on your [phone and tablet](README.md#phone-and-tablet)** too.

![Battle log, target info and skillchain helper](docs/images/battle.png)

