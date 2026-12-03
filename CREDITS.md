# MogWatch credits

## MogWatch
- **MogWatch** (the Windower addon and the companion viewer), **Counter** (item/gil tracker, now merged into MogWatch), and **LootPopup** (the separate in-game loot popup addon Counter triggers): **wisdomcheese4**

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

## Features inspired by other Windower addons
These addons inspired MogWatch features. MogWatch's versions are its own code, built from Windower's game data and resource files; nothing was copied:
- **battlemod** by **Byrth, SnickySnacks and Kenshi**: the battle log (battle text built from the game's message templates, colour coded by message type).
- **scoreboard** by **Suji**: the damage meter.
- **Debuffed** by **Xathe (Asura)**: showing the debuffs on your target with time left.
- **skillchains** by **Ivaar**: the skillchain helper (window timer and which weapon skills close it). If the skillchains addon is installed, MogWatch also **reads its skill table** (`addons/skillchains/skills.lua`) at run time for the skillchain properties and window delays of trust, monster and pet skills, which the game data Windower provides doesn't include. That file isn't copied into or shipped with MogWatch, and none of its code is run: it's read as data only.
- **targetinfo** by **Arcon**: showing what your target is casting or readying.

## Platform and tools
- **Windower** and its Lua libraries, including the packets library's field definitions (Windower team and contributors).
- The viewer is written in **Python** with **Tkinter**, uses **Pillow** for map images, and is packaged into `MogWatch.exe` with **PyInstaller**.

## Disclaimer
FINAL FANTASY XI is a registered trademark of Square Enix Holdings Co., Ltd. MogWatch is a fan-made tool and is not affiliated with or endorsed by Square Enix.
