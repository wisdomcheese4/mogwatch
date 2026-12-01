"""
FFXI Item Icon Extractor (v2 - corrected)
-------------------------------------------
The first version of this script read the wrong file (that one turned out
to be STATUS EFFECT icons, not item icons). This version uses the actual
resolution algorithm from Windower's own open-source ResourceExtractor
tool (the tool that builds items.lua), so it should be pulling from the
right place this time.

USAGE:
    1. pip install pillow
    2. Run: python extract_icons.py
       It will try to auto-find your FFXI install; if it can't, it will
       ask you to drag the FFXI install FOLDER onto this script, or type
       the path in in when prompted.

You need your own legitimate FFXI install for this - it reads directly
from your game files, nothing is downloaded.
"""

import os
import struct
import sys
from PIL import Image

OUTPUT_DIR = "icons"

# --- Known install locations to try automatically ---
# These are FFXI ROOT folders (the one that directly contains FTABLE.DAT
# and the ROM folder) - NOT a path to a specific .DAT file this time.
CANDIDATE_ROOTS = [
    r"C:\Program Files (x86)\PlayOnline\SquareEnix\FINAL FANTASY XI",
    r"C:\Program Files\PlayOnline\SquareEnix\FINAL FANTASY XI",
    r"C:\Program Files (x86)\Steam\steamapps\common\FFXINA\SquareEnix\FINAL FANTASY XI",
    r"C:\Program Files\Steam\steamapps\common\FFXINA\SquareEnix\FINAL FANTASY XI",
    r"C:\Program Files (x86)\Steam\steamapps\common\ffxi\SquareEnix\FINAL FANTASY XI",
    r"C:\Program Files\Steam\steamapps\common\ffxi\SquareEnix\FINAL FANTASY XI",
]

STEAM_COMMON_ROOTS = [
    r"C:\Program Files (x86)\Steam\steamapps\common",
    r"C:\Program Files\Steam\steamapps\common",
    r"D:\Steam\steamapps\common",
    r"D:\SteamLibrary\steamapps\common",
    r"E:\Steam\steamapps\common",
    r"E:\SteamLibrary\steamapps\common",
]

# The 10 "file ids" that together hold every item's name/description/icon
# data, taken directly from Windower/ResourceExtractor's LoadItemData().
ITEM_FILE_IDS = [0x0049, 0x004A, 0x004D, 0x004C, 0x004B, 0x005B, 0xD973, 0xD974, 0xD977, 0xD975]

# --- Per-item record layout (from the community FFXI-IconChange tool) ---
RECORD_SIZE = 0x1800          # 6144 bytes per item entry
ID_OFFSET = 0x0
IMAGE_DATA_OFFSET = 0x2BD     # where the raw pixel bytes start within a record
IMAGE_SIZE = 32                # icons are 32x32
IMAGE_BYTES = IMAGE_SIZE * IMAGE_SIZE * 4  # BGRA, 4 bytes/pixel = 4096 bytes


def is_ffxi_root(path):
    return os.path.isfile(os.path.join(path, "FTABLE.DAT")) and os.path.isdir(os.path.join(path, "ROM"))


def scan_steam_libraries():
    for root in STEAM_COMMON_ROOTS:
        if not os.path.isdir(root):
            continue
        try:
            game_folders = [os.path.join(root, d) for d in os.listdir(root)]
        except OSError:
            continue
        for game_folder in game_folders:
            candidate = os.path.join(game_folder, "SquareEnix", "FINAL FANTASY XI")
            if is_ffxi_root(candidate):
                return candidate
    return None


def find_ffxi_root():
    if len(sys.argv) > 1 and is_ffxi_root(sys.argv[1]):
        return sys.argv[1]

    for path in CANDIDATE_ROOTS:
        if is_ffxi_root(path):
            return path

    found = scan_steam_libraries()
    if found:
        return found

    print("Couldn't auto-find your FFXI install.")
    print("It's the folder that directly contains FTABLE.DAT and a ROM folder")
    print("(e.g. '...\\SquareEnix\\FINAL FANTASY XI').")
    print("Either drag that folder onto this .py script's icon and re-run it,")
    print("or paste its full path below.")
    typed = input("Path to FFXI install folder: ").strip().strip('"')
    return typed


def resolve_dat_path(ffxi_root, file_id):
    """Reproduces Program.GetPath() from Windower/ResourceExtractor."""
    ftable_path = os.path.join(ffxi_root, "FTABLE.DAT")
    with open(ftable_path, "rb") as f:
        f.seek(file_id * 2)
        raw = f.read(2)
        if len(raw) < 2:
            return None
        file_val = struct.unpack("<H", raw)[0]
    folder = file_val >> 7
    filename = f"{file_val & 0x7F}.DAT"
    return os.path.join(ffxi_root, "ROM", str(folder), filename)


def extract_icons_from_file(dat_path, output_dir):
    if not os.path.isfile(dat_path):
        print(f"  (skipping, not found: {dat_path})")
        return 0, 0

    saved = 0
    skipped = 0
    file_size = os.path.getsize(dat_path)
    record_count = file_size // RECORD_SIZE

    with open(dat_path, "rb") as f:
        for _ in range(record_count):
            record = f.read(RECORD_SIZE)
            if len(record) < RECORD_SIZE:
                break

            item_id = struct.unpack_from("<H", record, ID_OFFSET)[0]
            if item_id == 0:
                skipped += 1
                continue

            pixel_data = record[IMAGE_DATA_OFFSET:IMAGE_DATA_OFFSET + IMAGE_BYTES]
            if len(pixel_data) < IMAGE_BYTES:
                skipped += 1
                continue

            out_path = os.path.join(output_dir, f"{item_id}.png")
            if os.path.exists(out_path):
                continue  # already got this one from an earlier file

            try:
                img = Image.frombytes("RGBA", (IMAGE_SIZE, IMAGE_SIZE), pixel_data, "raw", "BGRA")
                img = img.transpose(Image.FLIP_TOP_BOTTOM)
                img.save(out_path)
                saved += 1
            except Exception:
                skipped += 1

    return saved, skipped


def main():
    ffxi_root = find_ffxi_root()
    if not is_ffxi_root(ffxi_root):
        print(f"\nERROR: '{ffxi_root}' doesn't look like an FFXI install")
        print("(expected to find FTABLE.DAT and a ROM folder directly inside it).")
        return

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    total_saved = 0
    total_skipped = 0
    for file_id in ITEM_FILE_IDS:
        dat_path = resolve_dat_path(ffxi_root, file_id)
        print(f"Reading file id 0x{file_id:04X} -> {dat_path}")
        saved, skipped = extract_icons_from_file(dat_path, OUTPUT_DIR)
        print(f"  saved {saved}, skipped {skipped}")
        total_saved += saved
        total_skipped += skipped

    print(f"\nDone. Saved {total_saved} icons total to '{OUTPUT_DIR}/'.")
    print("Spot-check a few PNGs against known items before wiring them in.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\nERROR: {e}")
    input("\nPress Enter to close this window...")
