<h1 align="center">MogWatch</h1>

<p align="center">
  <b>A live companion window for FINAL FANTASY XI on Windower 4.</b><br>
  Your character, target and party, plus a live zone map showing where everyone and everything is, on your second monitor, phone or tablet.
</p>

<p align="center">
  <a href="../../releases/latest"><b>Download the latest release</b></a> ·
  <a href="#features">Features</a> ·
  <a href="#phone-and-tablet">Phone &amp; tablet</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#addon-commands">Commands</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="#bugs-and-suggestions">Report a bug</a> ·
  <a href="#credits">Credits</a> ·
  <a href="#license">License</a>
</p>

![MogWatch dashboard](docs/images/dashboard.png)
<sub>Fighting a Yagudo Initiate in East Sarutabaruta with the trust Shantotto II beside you. Pippaporo is out of live range, so their last known spot shows as a party map marker (◆) to the north, and Rhaek is in another area.</sub>

---

## What is MogWatch?

MogWatch has two parts that work together:

1. **The MogWatch addon** runs inside Windower. It reads what your client already knows, like your position, HP/MP/TP, buffs, target, party and nearby entities, and sends it to the app about five times a second.
2. **The MogWatch app** (`MogWatch.exe`) shows all of that live, in a window on your PC and on your [phone or tablet](#phone-and-tablet).

It doesn't need any other addon. Out of the box MogWatch mostly just **shows** you things. Sending [commands to the game](#game-commands) (chat, equip, lot, move items and so on) is **off until you turn it on** with a PIN, and each command is one tap that runs once. The only things that act without a tap are the [auto loot, auto pass and auto toss](#auto-loot-auto-pass-and-auto-toss) lists, and only while you have them turned on.

---

## Features

| Tab | What's there |
|---|---|
| **Map** | [Live map](#live-map) · [Aggro](#aggro-on-the-map) · [Widescan](#widescan) · [Watch list](#watch-list) · [Map pins](#map-pins) |
| **Party** | [Party list](#party-list) · [Trust sets](#trust-sets) · [Healer view](#healer-view) |
| **Battle** | [Battle log](#battle-log) · [Damage meter](#damage-meter) · [Live hits](#live-hits) · [EXP tracker](#exp-tracker) · [Recast timers](#recast-timers) |
| **Loot** | [Treasure pool](#treasure-pool) · [Auto loot, pass and toss](#auto-loot-auto-pass-and-auto-toss) · [Counter](#counter) · [Inventory](#inventory) · [Quick use](#quick-use) · [Lockstyles](#lockstyles) |
| **RoE** | [Records of Eminence](#records-of-eminence) · [Currency](#currency) · [Checklist](#checklist) |
| **Chat** | [Chat log](#chat-log) · [Tells](#tells) · [Search](#searching-chat-and-the-battle-log) |
| **Craft** | [Synth log](#synth-log-and-craft-skills) · [Craft skills](#synth-log-and-craft-skills) · [Recipes](#recipes) |
| **Market** | [Bazaar](#bazaar) · [AH listings](#ah-listings) · [AH prices](#ah-prices) |
| **Always there** | [You and your stats](#you-and-your-stats) · [Target](#target) · [Skillchain helper](#skillchain-helper) · [Instance timer](#instance-timer) |
| **The app** | [Game commands](#game-commands) · [Several characters](#playing-more-than-one-character) · [Windows and layout](#windows-and-layout) · [FFXI config](#ffxi-config) · [Phone and tablet](#phone-and-tablet) |

Everything works on the PC and on the phone or tablet page, except where it says otherwise.

### Live map
- **Your position and facing** as an arrow on the map of the zone you're in. Over 600 maps are calibrated for you, and multi-floor zones change maps as you change floors.
- **Zoom** with the mouse wheel (up to 12x), **drag** to move around, **Follow** to stay centered on you, **Fit** to see it all. Your zoom stays when you zone or change floors.
- **Hover a dot** to see its name, plus HP% for mobs. Everything within about 50 yalms (the game's own live range) is a colored dot:

| Color | What it is |
|---|---|
| 🟢 Green | NPCs and clickable objects: home points, ??? marks, doors |
| 🔴 Red | Mobs. A white ring means you or your party has claim |
| 🟣 Purple | Mobs claimed by someone outside your party |
| 🔵 Blue | Other players |
| 🩵 Light blue with a white ring | Your party, alliance and trusts |
| ⚪ White | Whatever you have targeted |

- The **Show** boxes turn each type on or off. You only see dots on the floor you're viewing.
- **Party members further away** show as a light-blue diamond ◆ with where they were last seen, for up to 10 minutes. Press **Party** on the map (a [game command](#game-commands)) to ask the game where they are, or open the in-game map.
- The color **Key** in the corner folds down to one small line.

<p align="center">
  <img src="docs/images/map-party.png" width="62%" alt="The map's buttons: Options, Party, Widescan, List">
  &nbsp;
  <img src="docs/images/phone-map.png" width="24%" alt="Phone: the map, with a party member's map marker tapped">
</p>

### Aggro on the map
Each mob shows whether it would aggro you, and how it finds you:

- **Red ring:** it would aggro you at your level. **Dashed amber ring:** it might (its level range straddles "too weak"; a widescan of it settles it).
- **Letters:** **S** sight, **H** sound, **M** magic, **Sc** scent, **B** low HP, **A** job abilities, **t** for true sight or sound, **+** if it links.
- Hover or tap a mob to read it in words: *Goblin · aggressive · detects by sight · links · Lv.4-5 · would aggro you*.
- **Aggro letters** in the **Show** row hides just the letters. **Options → Aggro rings and marks** turns it all off.

The mob facts come from LandSandBoat and BG-Wiki, and can be off for some mobs. If a mark looks wrong in game, please [report it](#bugs-and-suggestions).

![Aggro letters on the map, PC and phone](docs/images/aggro-letters.png)

### Widescan
- **Scan results** show as hollow rings on the map: 100 yalms on most jobs at level 99, further on Ranger and Beastmaster. They clear 2½ minutes after the scan, and a ring goes away once you're close enough to see the spot live.
- **Tracking** a mob from the in-game list shows a **pulsing pink ring that moves live**, even past 50 yalms.
- **Widescan** on the map does one scan for you (a [game command](#game-commands)), and **List** shows the results by name, level and distance, nearest first, with a search box.
- **Hex ID** in the **Show** row adds each mob's hex ID (like **0C7**) to the list and to what you see when you hover a mob.

<p align="center">
  <img src="docs/images/widescan.png" width="70%" alt="Widescan results and tracking on the map">
</p>

<p align="center">
  <img src="docs/images/widescan-hex.png" width="62%" alt="PC: the widescan list with hex IDs">
  &nbsp;
  <img src="docs/images/phone-widescan-hex.png" width="24%" alt="Phone: the widescan list with hex IDs">
</p>

### Watch list

<img src="docs/images/watchlist.png" align="right" width="300" alt="Watch list window">

Type the names of mobs you're hunting and they get a **pulsing pink ring** on the map, both live and in widescan results. Perfect for NMs.

- Part of a name works, and capitals don't matter: `bhoot` matches `Cachaemic Bhoot`.
- Save named lists (*Sortie*, say) and load them when you need them.
- Your current list is remembered between sessions.

<br clear="right">

### Map pins
**Right-click** the map on the PC, or **press and hold** on the phone, to drop a pin with a note. Do the same near a pin to change or remove it. Pins are saved per zone and map, and show on the PC and the phone.

<p align="center">
  <img src="docs/images/phone-map-pins.png" width="24%" alt="Map pins on the phone">
</p>

### You and your stats
Your HP, MP, TP, job and buffs are always on the left. Turn on **Stats** in your panel (on the phone, **Party → Stats**) to add:

- **Totals from the game:** STR to CHR, Accuracy, Attack, Evasion, Defense and item level, counting gear, traits, merits, food and buffs.
- **Added up from your gear:** what the game never gives a total for, augments included, such as Haste, Double/Triple/Quad Attack, Store TP, Dual Wield, Magic Accuracy, Magic Attack Bonus, Fast Cast, Cure potency, PDT and MDT, Subtle Blow, Skillchain bonus, Magic burst damage, Refresh, Regain and Treasure Hunter.
- **How close you are to the cap** for the stats that have one. Set bonuses and latent effects aren't counted.

### Target
Under your target's HP bar:

- **Casting ... / Readying ...** while it's casting a spell or readying a TP move.
- **Debuffs** your party has landed on it, with the time left. That's each spell's base time, so gear and merits that extend it aren't counted.
- **Mob facts:** its family and level range, whether it's aggressive and links, how it detects you, what it's **weak to**, **resists** and is **immune to**.

![Target weaknesses](docs/images/target-weak.png)

### Skillchain helper

<img src="docs/images/skillchain.png" align="right" width="320" alt="Target info and skillchain helper">

- When a weapon skill opens a skillchain window, you get a **countdown** to when it opens and closes, and which of **your** weapon skills close it, with the skillchain each one makes.
- When a skillchain forms, it shows which elements can **magic burst**, each in its own color.
- **Trust and pet skills** count too.
- On phones it sits under your HP/MP/TP on every tab.

<br clear="right">

### Party list
- Everyone's HP, MP and TP bars, buffs and debuffs, you first. HP bars change color as health drops and flash when someone is critical. Someone in another zone shows where they are.
- Your party is also on the **left side of the main window** (click **▾ PARTY** to fold it), and **⇱ Party window** opens it in its own window.
- **Party invites** show above the list with **Accept** and **Decline**, and clicking a member **targets** them ([game commands](#game-commands)).

![Party pop-out](docs/images/party.png)

### Trust sets
Save lineups of up to five trusts by name (*Sortie*, *Dyna*...) and call one with a single tap. It's a [game command](#game-commands).

- **Edit** picks the trusts and their order, or **Save trusts out now** saves the ones you have out.
- **Call** goes down the list once, each trust a second after the last one was cast. Trusts already out, not learned or on recast are skipped, and it tells you which. Only the party leader (or someone alone) can call trusts.

![Trust sets on the Party tab, PC and phone](docs/images/trust-sets.png)

### Healer view
Everyone in your party with HP and MP, and each status ailment next to the spell that removes it:

| Ailment | Shown as |
|---|---|
| Poison, Paralysis, Blindness, Silence, Petrification, Disease/Plague, Curse/Doom | Poisona, Paralyna, Blindna, Silena, Stona, Viruna, Cursna |
| Slow, Weight, Bind, Bio, Dia, Elegy, Requiem, "… Down" effects and the like | Erase |
| Sleep, Charm | a hint (no spell removes them) |

- Members out of casting range (about 20 yalms) are marked, and members in another zone are grayed out. When two or more in range share an ailment, it suggests **Esuna**.
- **KO watch:** someone KO'd moves to the top in red, with how long they've been down and the best Raise you can cast: **KO'd 1:42 → Raise II**.
- The game only reports ailments for your own party, so alliance members aren't listed.

![KO watch in the Healer view, PC and phone](docs/images/ko-watch.png)

### Battle log
Battle text for you, your party and alliance, and enemies hitting you, colored like the game.

- **Show:** physical, magical, weapon skills, skillchains, magic bursts, healing, buffs & debuffs, misses & evades, defeats & rewards.
- **Who:** you, party, alliance, enemies hitting you.
- **Colors...** changes any color. Timestamps are optional, and **Clear** empties the log.

<p align="center">
  <img src="docs/images/battle.png" width="70%" alt="Battle tab">
</p>

### Damage meter
Everyone's total damage and share, melee and ranged accuracy, crit rate, weapon skill count, total, average, best and accuracy, and skillchain and magic damage. Click a name for each of their weapon skills. Pets and avatars have their own line under their owner's name.

- **Every fight is saved by mob** (the last 300 for each character). **Show** picks the meter since your last **Reset**, the **Current mob**, one fight, every fight against a mob (or one level of it), or all of them.
- **Export** saves the fights shown as a CSV for Excel or Google Sheets.
- **Helix and Kaustra** damage over time isn't printed by the game, so MogWatch estimates it and marks it **DoT est.**

<p align="center">
  <img src="docs/images/meter-current-mob.png" width="49%" alt="Damage meter on Current mob, with each person's weapon skill total and average">
  <img src="docs/images/meter-show-list.png" width="49%" alt="The Show list: all saved fights, each mob, its levels and each fight">
</p>

<details>
<summary>How fights are split, and how the estimates work</summary>

- A fight is kept by the game's own ID for the enemy, so two mobs with the same name are two fights. It ends when the enemy is defeated, despawns or you leave the zone, never after a quiet spell. Levels come from `/check`, so they're only there for mobs you've checked.
- **Helix:** each tick repeats the first hit, every 10 seconds, up to 9,999. A Tier II replaces either tier, and Modus Veritas doubles each tick and halves the time left.
- **Kaustra:** each tick is about a quarter of the first hit, every 3 seconds, up to 24,999.
- Estimates are never more than the HP the enemy lost, so they err a little low. Damage from people outside your party and alliance isn't seen, so they can run a bit high on a mob others are fighting too.

</details>

### Live hits
Your own hits, one bar each, as they happen: swings, weapon skills, spells, abilities, enspells and skillchains, your pet's too. Above the bars are your biggest hit, average, hit rate and best weapon skill on that enemy.

- **When your attack heals the enemy**, the hit is drawn red below the line and an alert says what did it: *Cloud of Darkness healed 812 HP from your Fire IV!* On the PC the window opens by itself for it, unless you untick that.
- **Menu → Live hits...** on the PC (**Keep on top** keeps it over other windows); at the top of the **Damage meter** page on the phone.

![Live hits](docs/images/live-hits.png)

### EXP tracker
**Battle → EXP** adds up the experience, limit, merit, capacity, job and exemplar points you gain and **how many per hour**, with your merit and job point totals and current chain. **Reset** starts it over.

<p align="center">
  <img src="docs/images/exp-exemplar.png" width="62%" alt="The EXP tracker, gained and per hour">
  &nbsp;
  <img src="docs/images/phone-exp.png" width="24%" alt="Phone: the EXP tracker">
</p>

### Recast timers
Your job abilities and spells on cooldown, soonest first. **Stratagems** show how many charges are ready.

<p align="center">
  <img src="docs/images/timers.png" width="62%" alt="Timers tab">
</p>

### Instance timer
A **big countdown** of the time left in **Dynamis**, **Sortie**, **Odyssey**, **Ambuscade** and other battlefields with a time limit, across the top of MogWatch. It turns red under 5 minutes. It uses the game's own on-screen timer, or where there isn't one (regular Dynamis), the game's time messages, so there it appears with the first message after you go in.

![Instance timer, PC and phone](docs/images/instance-timer.png)

### Treasure pool
- Every item on its own line, next to drop first, with a **countdown** (orange under 2 minutes, red under 1).
- Under each item, who lotted (**highest first**) and who passed. Items that just left the pool stay for a minute with who won them.
- **Lot**, **Pass**, **Lot all** and **Pass all** ([game commands](#game-commands)). Pass all never takes back a lot. **AH Price** shows what an item sells for.

<p align="center">
  <img src="docs/images/treasure.png" width="70%" alt="Treasure pool">
</p>

### Auto loot, auto pass and auto toss
Lists of items for MogWatch to handle for you. Each is **off until you turn it on**, asks first, and turns off when you reload the addon.

- **Auto loot / pass...** (on the Treasure pool page) lots or passes **once** on each listed item, a moment after it drops. It leaves alone anything you already decided on.
- **Auto toss...** (on the Inventory page) throws away every listed item in your **Inventory** bag, the whole stack, including ones you already had and ones the game would ask *"Are you sure?"* about. Other bags are never touched, and [favorites](#inventory) are never tossed.
- **Add items** from your inventory, the Counter or the Treasure pool, or from an item's own menu.
- **Saved sets** keep lists by name, and **Export / Import** moves them to another character, PC or friend.

![Auto loot / pass](docs/images/auto-loot.png)

![Auto toss](docs/images/auto-toss.png)

### Counter
- Tracks item drops, personal drops, gil, equipped ammo, key items and materials lost in synths. Each item shows what you got **this run** (one stay in a zone), then your total in brackets.
- **Auto-add** for each category, **saved sets** with **Export / Import**, and a **focus** item pinned to the top.
- **Run value** adds up what this run's drops are worth at AH prices: **≈ 184,300 gil**. **Details** lists each item. Hide it with **Menu → Run value in Counter**.
- It never writes to the game's chat log. Use it from the app or with [`//counter`](#counter-commands) in game.

![Run value in the Counter, PC and phone](docs/images/run-value.png)

<details>
<summary>How run value prices things</summary>

It uses the average of the item's last 10 sales on your server, leaving out any sale over 3x or under 1/3 of the median, so a typo buy doesn't skew it. Full stacks use the stack price and the rest the single price. Items with no sales (Rare/Ex) count as nothing, and gil you picked up isn't added.

</details>

### Inventory
- **Every bag** with used and free slots, in the game's own sort order, and a **search across all of them**.
- **Temporary items** have their own section at the top, in orange.
- **★ Favorites:** right-click an item (tap it on a phone) to mark it with a gold star. Favorites can't be tossed or sold in your bazaar from MogWatch.

With [game commands](#game-commands) on, right-click or tap an item to:

- **Equip** it to a slot, or **Use** it. What you can equip or use is in gold.
- **Move to** another bag: inventory, Satchel, Sack, Case, Wardrobes for gear, and your Mog House bags while you're in your Mog House. With more than one, pick how many. If the second step of a move fails, the item is put back where it was.
- **Toss...** it, after asking first.
- **Bazaar...** it at the price you type.

**Sort Bag** sorts a bag the way the game's own Sort does.

<p align="center">
  <img src="docs/images/inventory.png" width="70%" alt="Inventory">
</p>

<p align="center">
  <img src="docs/images/phone-inventory-icons.png" width="24%" alt="Phone: inventory">
  &nbsp;
  <img src="docs/images/phone-move.png" width="24%" alt="Phone: Move to and Toss for an item">
  &nbsp;
  <img src="docs/images/phone-favorites.png" width="24%" alt="Phone: favorites with gold stars">
</p>

### Quick use
Your own list of items to use with one tap: food, medicine, warp rings and so on. Add them from the Inventory.

- Shows how many you have left. Items you're out of move to the bottom under **Out of Stock**.
- Save lists as named **sets** (*Sortie*, *Ambuscade*...) and switch between them.

<p align="center">
  <img src="docs/images/quickuse-sets.png" width="62%" alt="Quick use with the Sortie set picked and Echo Drops under Out of Stock">
  &nbsp;
  <img src="docs/images/phone-quick-sets.png" width="24%" alt="Phone: quick use sets and Out of Stock">
</p>

### Lockstyles

<img src="docs/images/lockstyle.png" align="right" width="380" alt="Lockstyles window: save what you're wearing, name a game equip set">

Wear the look you want, press **Edit...** on the Inventory page (on a phone, **Loot → Lockstyle**) and save it under a name. Later, pick it and press **Set**: MogWatch puts the pieces on, one a second, then locks the look.

- You can also name one of the game's own equip sets, or **Lock current look**.
- The pieces have to be in your inventory or a wardrobe and wearable on your job. If one isn't, nothing is sent and it tells you which.
- If a lockstyle is already on, press **Off** first and wait a little: the game won't turn it back on right away.

<br clear="right">

### Records of Eminence
- The objectives you've **undertaken** with their progress, and how many of your 30 slots are in use.
- **Every objective** in the game's own categories, limited-time challenges first, with a search box. The list comes from your game files, so it's right the day of a game update.
- **Accept** and **Cancel** ([game commands](#game-commands)). Cancel asks first.
- **Hide done** leaves only what you can still do.

<p align="center">
  <img src="docs/images/roe.png" width="62%" alt="Records of Eminence on the PC: undertaken objectives with progress and Cancel">
  &nbsp;
  <img src="docs/images/phone-roe-catalog.png" width="24%" alt="Phone: Records of Eminence categories">
</p>

### Currency
**Every currency** in the game's own Currencies menus: sparks, Unity accolades, conquest points, Escha silt, Gallimaufry, Domain points and the rest. Each shows its total, what you've gained this session and when it last changed, with a search box.

<p align="center">
  <img src="docs/images/currency-all.png" width="62%" alt="Currency on the PC: every currency">
  &nbsp;
  <img src="docs/images/phone-currency-all.png" width="24%" alt="Phone: every currency">
</p>

### Checklist
What you've done and what's left, filled in from the game, with a progress bar for each area, a search box and a status filter:

- **Quests** and **missions** for every area and storyline
- **Key items**, grouped the way the game groups them, mounts and maps included
- **Spells** for every job, with the jobs and levels that learn each one
- **Trusts** you can still get
- **Daily & weekly** to-dos of your own, which untick themselves at the Japanese midnight reset and can tick themselves from a key item

![Checklist: quests by area on the PC and the phone](docs/images/checklist.png)

<details>
<summary>Good to know about the Checklist</summary>

- The game sends your quest and mission logs when you zone in. If you load the addon after logging in, zone once and the lists fill in.
- For some storylines (Chains of Promathia, the add-on scenarios, Seekers of Adoulin, Rhapsodies of Vana'diel and The Voracious Resurgence) the game only says which mission you're on, so every one before it counts as done.
- Not included: home points, survival guides and Assault missions.
- It only reads what the game sends, and is kept for each character.

</details>

### Chat log
Your chat channels, colored like the game: say, party, both linkshells, tells, emotes, unity, assist, NPC dialogue and more.

- **Filters** for each chat type, a color picker (**Colors...**), and timestamps in 12- or 24-hour time.
- **Send messages** from the box underneath: Say, Party, Linkshell 1 and 2, Tell, Shout, Yell, Unity, Emote and Assist ([game commands](#game-commands)).

<p align="center">
  <img src="docs/images/chat-send.png" width="62%" alt="Chat with the message box: channel, message, Send and Reply">
</p>

### Tells
**Chat → Tells** groups your tells by player, like text messages, and you can answer there. The **Chat** tab shows how many you haven't seen, **Reply** answers whoever last sent you one, and clicking a name in the chat log starts a tell to them.

<p align="center">
  <img src="docs/images/tells.png" width="62%" alt="Chat → Tells, one conversation per player">
</p>

### Searching chat and the battle log
Both have a search bar. Type words, a phrase or a name: every match is highlighted and counted, **▲ Older** / **▼ Newer** step through them (or **Enter** and **Shift+Enter**), and **Show only matches** hides the rest. In the battle log, click an underlined name to search for it.

<p align="center">
  <img src="docs/images/search-chat.png" width="62%" alt="Chat search with only matches shown">
</p>

### Synth log and craft skills
- **Synth log:** every result (NQ, HQ1 to HQ3, or a break), what a break cost you and your skill-ups, with this session's success and HQ rates.
- **Craft skills:** each craft's level and rank, this session's skill-ups and how far you are to the next level.

<p align="center">
  <img src="docs/images/craft-synthlog.png" width="49%" alt="Synth log: each result, what a break cost, skill-ups and this session's rates">
  <img src="docs/images/craft-skills.png" width="49%" alt="Craft skills: level, rank and this session's skill-ups">
</p>

### Recipes
- Type an item's name to see its crystal, ingredients and the craft levels it needs, including guild kits and sets, crafting shields and newer gear.
- What you have is marked, and what you're missing makes a **shopping list** with AH prices.
- **Synth** does one synthesis per tap ([game command](#game-commands)), and only when everything is in your inventory. Do each recipe once by hand in game first, so MogWatch can learn the game's check for it.

![Craft, Recipes with item pictures: Cloth. Kit 45, its ingredients and the shopping list](docs/images/craft-pictures.png)

### Bazaar
What's **for sale** in your bazaar and its price, and what **sold**, for how much, with the total (**Clear sold** empties that list). With [game commands](#game-commands) on, set or change a price, or take an item out, from MogWatch. An item in another bag is moved to your inventory first. Items in your bazaar show a coin pouch in the Inventory.

### AH listings
The items you've put up on the Auction House: **not sold yet**, **sold**, **didn't sell** or **returned**. They're marked from the game (Sales status and your delivery box) and from FFXIAH sales when you open the page or tap **Refresh**. They're saved, so you can check them with the game closed. **Clear finished** and **Remove from this list** tidy it up.

<p align="center">
  <img src="docs/images/market-bazaar.png" width="49%" alt="Market → Bazaar sales: For sale and Sold">
  <img src="docs/images/market-ahlistings.png" width="49%" alt="Market → AH listings">
</p>

### AH prices
**AH price** on an item in the Inventory, Counter, Treasure pool, Craft or AH listings shows its **last 10 sales** on your server, single and stack, and how many are for sale now. Pick your server in **Menu → AH price server**. Prices come from FFXIAH, only when you ask for them (or open AH listings), and are kept for 15 minutes.

<p align="center">
  <img src="docs/images/ahprice-stock.png" width="49%" alt="PC: AH price for Fire Crystal, On the AH now: 4 single">
  <img src="docs/images/phone-ahprice-stock.png" width="24%" alt="Phone: AH price, On the AH now: 1 stack">
</p>

### Game commands
Everything marked as a game command above works from the MogWatch window or your phone. It's **off** until you turn it on:

1. In game, pick a PIN of 4 to 8 digits and type `//mogwatch commands on <PIN>`.
2. On the PC, open **Menu → Game commands**, tick **Let MogWatch send commands to the game**, type the same PIN and press **Save**.
3. On a phone or tablet, the page asks for the PIN the first time you send something, and remembers it until you close the page.

**What a tap does:** it runs the normal slash command, or does what the game's own menu does, **once**. Some taps take a few steps, spaced apart: a saved lockstyle, a trust set, Lot all and Pass all, and a move, toss or bazaar price for an item that has to go through your inventory. No tap ever repeats or loops. Whether it worked shows under the controls.

**Safety:** the game runs nothing without the PIN, and 5 wrong PINs lock commands for a minute. Commands are only taken from your PC and your home network (and your own Tailscale devices, if you [allow them](#away-from-home-with-tailscale)). Turn it off any time with `//mogwatch commands off` or in **Menu → Game commands**.

### Playing more than one character
Load the addon in each game window and one MogWatch follows them all, with a tab per character. Each keeps its own chat, battle log, meter, loot, inventory, crafting and sales, and commands go to the character on screen.

- In the same zone, the map shows **all of them** (orange dots), and what any of them can see.
- **Pop-outs stay with their character**, so you can have two Counters or two Inventories side by side.
- On a phone or tablet, tap **⇄** next to the name to switch.

<p align="center">
  <img src="docs/images/multibox.png" width="70%" alt="Two characters">
</p>

### Windows and layout
On the PC:

- **Pop out** any page, or the Player and Target panels, into its own window, and **Stay on top** keeps it over the game. They reopen where they were next time.
- **Menu → Pop-out layouts...** saves sets of them by name (*Farming*, *Healing*...).
- The **Home** tab shows four panels with the pages you pick (also on tablets). Turn it off with **Menu → Front page**.
- **Drag the tabs** into your own order, and click **◀** to fold the left side away.
- **Menu → Font size** goes from 80% to 300%. Phones and tablets have their own in **Settings → Text size**.

<p align="center">
  <img src="docs/images/frontpage.png" width="70%" alt="The PC front page: four panels you pick">
</p>

<p align="center">
  <img src="docs/images/popout.png" width="80%" alt="Map popped out into its own window, next to the dashboard">
</p>

### FFXI config
On the PC, **Menu → FFXI config**:

- **Gamepad settings...** opens the game's own gamepad tool and applies what you save to every open game, **without restarting**. (The in-game one closes by itself under Windower.)
- **Use saved gamepad settings now** applies them again, for when the camera or buttons change by themselves.
- **Game settings...** opens FINAL FANTASY XI Config. The game reads those when it starts.

Windows asks for administrator rights, because the game's tools can't save without them.

![Menu > FFXI config: Gamepad settings, Use saved gamepad settings now, Game settings](docs/images/ffxi-config-menu.png)

---

## Phone and tablet

MogWatch can show everything on your **phone or tablet** too. It opens in the device's web browser, so there's **no app to install**. MogWatch on your PC serves the page itself, over your **home Wi-Fi**; nothing goes through a website.

<p align="center">
  <img src="docs/images/phone-party.png" width="23%" alt="Phone: player, target and party">
  &nbsp;
  <img src="docs/images/phone-counter.png" width="23%" alt="Phone: Counter">
  &nbsp;
  <img src="docs/images/phone-meter.png" width="23%" alt="Phone: damage meter">
  &nbsp;
  <img src="docs/images/phone-skillchain.png" width="23%" alt="Phone: skillchain helper on the map tab">
</p>

- **Phones** get a layout made for small screens: your HP/MP/TP, target and skillchain helper at the top, the tabs along the bottom, and **Settings** behind the **⚙**. Bazaar sales and AH listings are under **Loot**. **Tablets** get the same layout as the PC.
- **Map:** pinch to zoom, drag to move, double-tap to zoom in, tap a dot to see its name.
- Changes you make show up on the PC right away, and the other way round.

<p align="center">
  <img src="docs/images/tablet.png" width="70%" alt="MogWatch on a tablet">
</p>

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

### Away from home with Tailscale
The page can also work on mobile data or someone else's Wi-Fi, through **[Tailscale](https://tailscale.com)**, a free app that links your own devices in a private network. Your PC isn't opened to the internet, and there's nothing to set up on your router.

1. Install **Tailscale** on the PC and on the phone or tablet, and sign in to the **same Tailscale account** on both.
2. In MogWatch: **Menu ▾ → Phone & tablet...**, tick **Let phones and tablets connect**, then **Also allow Tailscale**.
3. Scan the QR code (pick **QR code for: Tailscale** if it isn't picked already), and enter the 6-digit code if asked.

It's off to start with. The page only answers this PC and your home network, plus your Tailscale network while the box is ticked. If the phone can't connect, allow MogWatch through Windows Firewall on the Tailscale network.

![The Tailscale setting in Phone & tablet: the Tailscale address and its QR code](docs/images/phone-tailscale.png)

### Good to know
- Each device pairs **once**. After that it reconnects by itself whenever MogWatch is running.
- **New code** in the Phone & tablet window signs every paired device out (handy if you paired someone else's phone).
- Devices can only use the same controls the PC window has, and [game commands](#game-commands) need your PIN.
- The phone/tablet page only works while MogWatch is running on your PC. It isn't reachable from outside your home network, unless you [allow Tailscale](#away-from-home-with-tailscale).

| Problem | Fix |
|---|---|
| The page never loads | Check the phone is on the same Wi-Fi as the PC. Then allow MogWatch through Windows Firewall: **Windows Security → Firewall & network protection → Allow an app through firewall**, tick **Private** for MogWatch. |
| Android keeps sending me to Chrome settings | Give Chrome the **Nearby devices** / **Local network** permission (see the Android steps above). |
| The PC window shows more than one address | Your PC is on more than one network. Try the others in the list. |
| "That code doesn't match" | Codes change when someone clicks **New code**. Use the one shown on the PC right now. |
| It says "Waiting for the game" | The PC is reachable, but the game isn't sending data yet. Load the addon (`//lua load mogwatch`). |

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
| `MogWatch-Addon.zip` | The MogWatch Windower addon |
| `MogWatch-Maps.zip` | The map images and `map.ini` (large: about 450 MB) |

### 2. Install the addon
1. Unzip `MogWatch-Addon.zip`.
2. Copy the `mogwatch` folder into `Windower\addons\`. You should end up with `Windower\addons\mogwatch\mogwatch.lua` and a `modules` folder next to it:
   ```
   Windower\addons\mogwatch\
   ├── mogwatch.lua
   └── modules\
       ├── battle.lua
       ├── treasure.lua
       └── ...
   ```
   The addon needs both. If the `modules` folder is missing or from another version, the addon says so in the chat log and waits instead of loading.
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
MogWatch **updates itself**. When a new version is out, it asks **"Install now?"** when it starts (or click the gold bar at the top left). Click **Install now** and it:
1. downloads the new `MogWatch.exe` and addon, and checks both against the checksums GitHub publishes, so a damaged or tampered download is never installed;
2. replaces `Windower\addons\mogwatch\mogwatch.lua` and the files in its `modules` folder, keeping a backup of each next to it (e.g. `mogwatch.lua.bak-v1.3.1`), and adds any new ones. It puts in every addon file, not just the changed ones, and checks afterwards that they're all there, so skipping versions is fine;
3. reloads the addon in game for you, then restarts MogWatch as the new version.

The **Install now** window lists what changed. Every version's changes are in the [changelog](CHANGELOG.md).

Nothing is installed unless you click **Install now**, and your maps, settings, watch lists and phone pairing stay as they are. If something gets in the way (it can't find your Windower addon folder, which is easiest with the game running and the addon loaded, or MogWatch can't write to its folder), nothing is changed and you can update by hand from the [releases page](../../releases/latest).

<details>
<summary>Updating from 1.3.0 or older</summary>

**Updating from 1.3.0** works the same way, with one extra step MogWatch does by itself: the 1.3.0 updater only knows about `mogwatch.lua`, so the new MogWatch adds the addon's `modules` folder when it starts. The waiting addon tells MogWatch where it is (only to MogWatch on the same PC), and MogWatch also looks through your drives for it, so Windower can be in any folder. Until then the addon shows *"MogWatch: finishing the update..."* in the chat log, and it starts by itself a few seconds after the files are in place. If you closed MogWatch in between, just open it again.

On **1.1.0 or older**, MogWatch only shows a "new version available" bar: download the new `MogWatch.exe` and `MogWatch-Addon.zip` by hand that one last time.

</details>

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
| `//mogwatch commands on <PIN>` | Turn on [game commands](#game-commands) from MogWatch with a PIN (4 to 8 digits) |
| `//mogwatch commands off` | Turn game commands off |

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

### Counter commands
Every command also works as `//cnt` instead of `//counter`. Counter doesn't print anything in game: each command's result shows in the MogWatch app.

| Command | Description |
|---|---|
| `//counter add <item>` | Track an item (several at once: `add ItemA, ItemB`) |
| `//counter remove <item>` | Stop tracking an item |
| `//counter reset [item]` | Reset all counts, or one item's count |
| `//counter clear` | Clear all lists |
| `//counter auto [drop\|personal\|gil\|all] on\|off` | Auto-add toggles |
| `//counter gil` · `ammo` · `drop` · `personal` · `key` | Add `reset` or `clear` to reset or empty a category |
| `//counter addset <name>` · `set <name>` · `deleteset <name>` | Save, load and delete tracking sets |
| `//counter focus <item>` / `unfocus` | Pin an item to the top |
| `//counter export` | Write a summary to a text file in the addon's data folder |

<details>
<summary>Counter test commands</summary>

| Command | Description |
|---|---|
| `//counter test <item>` · `testpersonal <item>` · `testgil <amount>` | Simulate a drop, personal drop or gil gain |

</details>

---

## Troubleshooting

| Problem | Fix |
|---|---|
| The viewer says **"Starting..."** or never updates | Make sure the addon is loaded (`//lua load mogwatch`) and that both use the same port (8099 by default). If Windows Firewall asks about MogWatch, allow it on private networks. |
| **"No map image found for &lt;zone&gt;"** | MogWatch can't find the `Maps` folder, or there's no map for that zone. Use **Options → Choose Maps folder...**, and check the file is named after the zone (see [Adding your own maps](#adding-your-own-maps)). |
| My position is off by a little | **Options → Fine-tune position**, one click while standing still. |
| The wrong floor is shown | Note the height shown in the map bar (`auto: no floor match (height …)`) and pick the map by hand; it'll hold until you change floors. |
| Watch lists or calibration don't save | MogWatch is in a protected folder like `Program Files`. Move it to `Documents` or your desktop. |
| Nothing beyond about 50 yalms | That's the game's own live-update limit. Use widescan to see further (100 yalms on most jobs), widescan **tracking** to follow one target live beyond 50 yalms, and open the in-game map to get **party map markers** for faraway party members. |
| The game feels slow with the addon loaded | **Menu → Slow updates...** lists any update that took long, and which part. Please include it if you [report it](#bugs-and-suggestions). |
| The update says it can't find the addon folder | Start the game with the MogWatch addon loaded, then click the gold update bar and **Install now** again. Or update by hand from the [releases page](../../releases/latest). |

Still stuck? See [Bugs and suggestions](#bugs-and-suggestions) below.

---

## Bugs and suggestions
Found something that isn't working, or have an idea? You'll need a free GitHub account to post.

- **[Report a bug](../../issues/new?template=bug_report.yml)**: what happened, how to make it happen again, and your MogWatch version (shown in **Menu → About and credits**).
- **[Suggest a change](../../issues/new?template=suggestion.yml)**: a new feature or something that could work better.
- **[Ask a question](../../discussions)**: help with setup or using MogWatch.

You can also get to these from inside MogWatch: **Menu → Report a bug...** on the PC (your version is filled in for you), or **⚙ → Help and feedback** on a phone or tablet. Please check the [open issues](../../issues) first in case it's already been reported, and hide anything you don't want public in screenshots (other players' names, your IP address, the 6-digit code).

---

## Building from source

The viewer is a Python program using Tkinter, plus Pillow for map images. The phone/tablet server is `mogwatch_web.py` (Python's built-in HTTP server) and the page it serves is `mogwatch_web.html` with its game commands script `mogwatch_web_cmds.js`; the pairing QR code uses the small `qrcode` package.

```
python viewer/mogwatch_viewer.py              # run it directly
python viewer/mogwatch_viewer.py --port 9090  # if you changed the addon's port
```

To build `MogWatch.exe`, run `viewer\build_exe.bat`. It installs PyInstaller, Pillow and qrcode if they're missing and produces `viewer\dist\MogWatch.exe`. The .exe carries a copy of `addons\mogwatch\modules`, which it uses to finish updates from 1.3.0. Python 3 is needed for building only (releases are built with Python 3.13); players don't need it.

### Repository layout
```
addons/
  mogwatch/      the Windower addon (copy into Windower\addons\)
    mogwatch.lua   loads the files in modules/ and checks they're all there
    modules/       the addon's parts, one file each (battle log, treasure
                   pool, gear stats, Counter...); new features get a new file
viewer/          the desktop viewer and its build script
tests/           checks to run before a release (e.g. tests/test_sortie_maps.py <Maps folder>)
docs/images/     screenshots for the README and the changelog
CHANGELOG.md     what changed in each version
CREDITS.md       everyone whose work MogWatch builds on
LICENSE          the GNU General Public License v3.0
```
The map images aren't stored in the repository itself because of their size. They're attached to each [release](../../releases/latest) as `MogWatch-Maps.zip`.

---

## Credits

**MogWatch and Counter** are made by **wisdomcheese4**.

MogWatch builds on a lot of community work:

- **Maps:** Brehanin's community map pack, drawn and contributed by many Japanese, North American and European players, with many maps from **FFXIAtlas.com (Vana'diel Atlas)**.
- **Map calibration:** the community `map.ini`, refined by the FFXI community over many years (Japanese players, the Windower forums' "map.ini community edition", Themanii) and maintained by **KenshiDRK** in [mappy (Kenshi Version)](https://github.com/KenshiDRK/mappy--Kenshi-Version).
- **Techniques from other Windower addons** (no code copied): widescantool by **Mujihina** (far-away widescan names), InfoBar by **Kenshi** (entity types), DistancePlus by **Sammeh** (Windower's height axis).
- **Features inspired by other Windower addons** (MogWatch's own code, nothing copied): battlemod by **Byrth, SnickySnacks and Kenshi** (battle log), scoreboard by **Suji** (damage meter), parse by **Flippant** and the old **kparser** (saved fights by mob, and exporting them), Debuffed by **Xathe** (target debuffs), skillchains by **Ivaar** (skillchain helper), targetinfo by **Arcon** (what your target is casting or readying), XivParty by **Tylas11** (which packet carries party members' status effects), Checkparam by **from20020516 and Kigen** (adding up stats from gear descriptions), roe by **Cair** (Records of Eminence Accept and Cancel), pointwatch by **Byrth** (the EXP tracker, and which game messages carry exemplar points).
- **Data:** the skillchain properties of trust and pet skills come from the skill table of **Ivaar**'s skillchains addon, used under its BSD licence (notice kept in `mogwatch.lua`).
- **Inventory sort order:** how the game's sort groups items follows what players described in the FFXIAH forum thread "[Dev] Sorting Inventory".
- **Records of Eminence from the game files:** where the game keeps its objectives and categories, and how they're laid out, was learned from Windower's **ResourceExtractor** (the tool that makes Windower's `res` files); MogWatch's reader is its own code.
- **Item icons:** reading each item's icon straight from the game's own files is an idea from the **equipviewer** addon (by **Tako and Rubenator**); MogWatch's reader is its own code. If the game files can't be read, MogWatch uses the icons from the **LootPopup** addon (also by wisdomcheese4) when it's installed.
- **Saved pop-out layouts, the front page and the font size:** ideas from **Asura.Hinox** on FFXIAH.
- **RoE Hide done and widescan hex IDs:** asked for on the forums by **Quetzalcoatl.Mrsnafu**.
- **Slow updates and lighter map dots:** reported on FFXIAH by **Shiva.Paulu**.
- **Auto loot / pass:** suggested by **Row75** (GitHub issue #1). Lot, pass and drop lists are an idea the **Treasury** addon by **Ihina** had first; MogWatch's lists are its own code.
- **Live hits and the heal alert:** asked for on FFXIAH by **macy85**. A live chart of your hits with heals in their own color is an idea the **AAEV** addon ("Auto Attacks Easily Visualized") by **darkwaffle** had first; MogWatch's chart is its own code.
- **Tailscale:** the phone & tablet page can also answer devices on your own **[Tailscale](https://tailscale.com)** network. MogWatch only checks which address a request comes from, using the address ranges in Tailscale's documentation. It doesn't use or include any Tailscale code.
- **Checklist:** inspired by **Chronicle** by **Jintawk**, **FFXI Hub** by **Odin.Safa**, **FFXI Task Tracker** by **Cerberus.Warviper** and **[BG-Wiki](https://www.bg-wiki.com)**'s checklists, and asked for on the forum by **Asura.Hinox** (MogWatch's own code, nothing copied). Quest and mission names come from **[LandSandBoat](https://github.com/LandSandBoat/server)**'s game data (GPL-3.0), built into `mogwatch_checklist_data.json` by MogWatch's own `tools/build_checklist.py`; key items, spells and trusts from Windower's resource files.
- **Mob facts:** families, levels, detection, linking, weaknesses and immunities come from **[LandSandBoat](https://github.com/LandSandBoat/server)**'s game data (GPL-3.0), built into `mogwatch_mobdata.json.gz` by MogWatch's own `tools/build_mobdata.py`; the "too weak" levels come from LandSandBoat's experience table. Aggro, links and detection are corrected from each mob's **[BG-Wiki](https://www.bg-wiki.com)** page.
- **Recipes:** every crafting recipe comes from **[LandSandBoat](https://github.com/LandSandBoat/server)**'s game data (GPL-3.0), built into `mogwatch_recipes_data.json.gz` by MogWatch's own `tools/build_recipes.py`. Craft sets, crafting shields, spheres and newer gear come from **[BG-Wiki](https://www.bg-wiki.com)**'s guild pages. Missing recipes were reported on the forum by **Quetzalcoatl.Mrsnafu** and **Asura.Hinox**.
- **Damage meter saved fights by mob and Export:** asked for on the forums by **Fenrir.Brimstonefox**.
- **Helix and Kaustra estimates:** how their ticks work (how often, how much, the caps, Modus Veritas) is from **[BG-Wiki](https://www.bg-wiki.com)**.
- **Sort Bag:** sending the game's own sort request is an idea from the **Treasury** addon by **Ihina** (MogWatch's own code).
- **Prices, sales and recipes:** from **[FFXIAH.com](https://www.ffxiah.com)**'s item pages, read only when you tap (AH price, Recipes, AH listings' Refresh, the Counter's Run value).
- **Synth button:** which fields of the game's synthesis request a synthesis uses, from the **craft** addon by **Mojo** (MogWatch's own code; it learns the request's check from a synthesis you do yourself).
- **Built on** Windower and its Lua libraries, Python, Tkinter, Pillow and PyInstaller. Party invites are read using the invite packet's layout from the field definitions in Windower's packets library (with MogWatch's own code); the same definitions name the requests behind the map's Party button and the currency lists.

See [CREDITS.md](CREDITS.md) for the full list. The screenshots in this README use made-up character names.

---

## License

MogWatch (the app and the addon) is free software, licensed under the **GNU General Public License v3.0** from 1.10.0 on: see [LICENSE](LICENSE). You may use, share and change it under those terms; if you share a changed version, it must stay under GPL-3.0 with its source available. MogWatch comes with no warranty.

GPL-3.0 because MogWatch now ships mob facts built from **[LandSandBoat](https://github.com/LandSandBoat/server)**'s GPL-3.0 game data (`viewer/mogwatch_mobdata.json.gz`, made by `tools/build_mobdata.py`). Parts that come from others keep their own notices: the skillchains table from Ivaar's addon (BSD licence, notice kept in the addon) and LuaSocket (MIT licence, comes with Windower). See [CREDITS.md](CREDITS.md).

---

<sub>FINAL FANTASY XI is a registered trademark of Square Enix Holdings Co., Ltd. MogWatch is a fan-made tool and is not affiliated with or endorsed by Square Enix.</sub>
