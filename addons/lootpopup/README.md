# LootPopup - README

## What this is

An in-game overlay addon for Windower 4 that shows a small fading toast (icon + item name on a styled background panel) whenever you get a drop. Multiple drops at once stack vertically. It's already wired into your `mogwatch.lua` Counter code, so real drops trigger it automatically - you shouldn't need to touch Counter again for this to work.

## Install

1. Copy this whole `lootpopup` folder into:

   ```
   Windower4/addons/
   ```

   **IMPORTANT:** the folder itself must be named exactly `lootpopup` (all lowercase, matching `lootpopup.lua`) and sit directly inside `addons/` - not nested inside another folder of the same name. The final layout should look like:

   ```
   addons/lootpopup/lootpopup.lua
   addons/lootpopup/assets/white_pixel.png
   addons/lootpopup/icons/<item_id>.png   (see below)
   ```

2. In game:

   ```
   //lua load lootpopup
   ```

3. Whenever you edit or replace `lootpopup.lua`, reload it with:

   ```
   //lua reload lootpopup
   ```

   (Windower does not pick up file changes automatically.)

## Item icons

The `icons` folder is populated separately using the two helper scripts (`extract_icons.py` / `fetch_wiki_icons.py`) - not part of this addon itself. Icons are just PNG files named by item ID, e.g.:

```
addons/lootpopup/icons/4102.png
```

If an item's icon file doesn't exist, LootPopup just shows the name with no icon - it won't error or break anything. Coverage will never be 100% (some items just don't have a findable icon), and that's fine.

## Commands

| Command | Description |
|---|---|
| `//lootpopup test [count]` | Shows fake test popup(s), useful for checking how things look without needing a real drop. e.g. `//lootpopup test 4` shows four stacked popups. |
| `//lootpopup show <item_id> <item name...>` | Manually trigger a popup. This is also how Counter talks to LootPopup behind the scenes (via `windower.send_command`), so you normally won't need to type this yourself. |
| `//lootpopup move` | Shows a draggable yellow handle. Left-click and drag it with the mouse to wherever you want the popup list to appear, then run `//lootpopup move` again to lock it in. Position is saved automatically and persists across game restarts. |
| `//lootpopup mousedebug` | Toggles a diagnostic print of raw mouse-event data. Only useful if dragging ever stops responding correctly - turn it on, try dragging again, and the console output will show what's actually happening. |
| `//lootpopup style [name]` | With no name: lists the current style and all available options. With a name: switches to that style (saved automatically). Options: `steel` (default), `gold`, `shadow`, `royal`, `emerald`. Each style has its own border/fill colors plus a small accent stripe down the left edge of the panel. |

## Appearance settings

A few things aren't exposed as commands (to avoid over-complicating things) but can be hand-edited in the `CONFIG` block near the top of `lootpopup.lua` if you want to fine-tune them:

| Setting | Description |
|---|---|
| `ROW_HEIGHT` | vertical spacing between stacked popups |
| `ICON_SIZE` | displayed icon size in pixels |
| `FADE_IN` | fade-in duration (seconds) |
| `HOLD` | how long a popup stays fully visible (seconds) |
| `FADE_OUT` | fade-out duration (seconds) |
| `FONT_SIZE` | text size |
| `PADDING` | space between the panel edge and its contents |

Remember to `//lua reload lootpopup` after editing.

## How it's triggered (for reference)

`mogwatch.lua`'s Counter code calls this addon whenever it detects a drop, across several different in-game message formats:

- Enemy loot (`"<Player> obtains <item>."`)
- Personal drops (`"You obtain (x) <item>."`)
- Chest/NPC drops (`"Obtained: <item>"`)
- A separate personal-drop message channel (mode 121, same `"<Player> obtains <item>"` phrasing as enemy loot but routed to the Personal tab instead of Drops)
- Temporary-item personal drops (`"obtains the temporary item: <item>"`)

Each of these calls:

```lua
windower.send_command('lootpopup show ' .. item_id .. ' ' .. item_name)
```

If you ever run into a drop type that still doesn't trigger a popup, turn on `//counter debugall`, trigger it again, and check what mode number and raw message text show up - that's the fastest way to track down a new message format that needs its own handling in `mogwatch.lua`.
