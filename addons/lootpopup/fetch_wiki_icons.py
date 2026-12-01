"""
BG-Wiki Icon Fetcher
----------------------
Reads item ID -> name pairs from Windower's own res/items.lua (already on
your machine), then fetches each item's page on bg-wiki.com and tries to
save its icon image as icons/<item_id>.png.

This is a BEST-EFFORT heuristic for finding the right image on each page,
since I can't preview bg-wiki's raw HTML from where I'm working. Run
TEST MODE first on a handful of known items and check the results before
committing to a full run.

Respectful-scraping notes:
- Rate limited to ~1 request/second by default - please don't lower this.
- Sends a plain, honest User-Agent identifying this as a personal script.
- Skips items that already have a saved icon, so it's safe to stop and
  resume any time (just run it again).
- This will take HOURS for the full item list (tens of thousands of
  items, 1 request/second). That's expected - let it run in the
  background or overnight. Ctrl+C any time to stop; re-running picks up
  where it left off.

USAGE:
    1. pip install requests beautifulsoup4 pillow
    2. python fetch_wiki_icons.py --test        (try ~15 known items first)
    3. python fetch_wiki_icons.py                (full run, once test looks good)
"""

import argparse
import io
import os
import re
import sys
import time

try:
    import requests
    from bs4 import BeautifulSoup
    from PIL import Image
except ImportError as e:
    print(f"Missing a required package: {e}\n")
    print("Run this first, then try again:")
    print("    pip install requests beautifulsoup4 pillow\n")
    input("Press Enter to close this window...")
    sys.exit(1)

OUTPUT_DIR = "icons"
USER_AGENT = "MogWatch-personal-icon-cache/1.0 (personal use, one-time run)"
REQUEST_DELAY_SECONDS = 1.0

CANDIDATE_ITEMS_LUA_PATHS = [
    r"C:\Program Files (x86)\Windower\res\items.lua",
    r"C:\Program Files (x86)\Windower4\res\items.lua",
    r"C:\Program Files\Windower\res\items.lua",
    r"C:\Program Files\Windower4\res\items.lua",
]

# A handful of well-known items for --test mode, so we can eyeball results
# fast before committing to a multi-hour run.
TEST_ITEMS = {
    4102: "Chocobo Feather",
    849: "Beastman's Seal",
    1: "San d'Orian Tea",
    17762: "Wootz Ingot",
    4096: "Fire Crystal",
}


def find_items_lua():
    for path in CANDIDATE_ITEMS_LUA_PATHS:
        if os.path.isfile(path):
            return path
    print("Couldn't auto-find your Windower res/items.lua file.")
    print("It's usually at <Windower install>\\res\\items.lua")
    typed = input("Path to items.lua: ").strip().strip('"')
    return typed


def parse_items_lua(path):
    """Pulls {id: name} pairs out of the generated Lua resource file.
    Doesn't do a full Lua parse - just regexes each '[id]={...}' entry,
    which is safe here since we only need two string fields out of it."""
    items = {}
    entry_re = re.compile(r'\[(\d+)\]\s*=\s*\{(.*?)\}(?:,|\s*$)')
    name_re = re.compile(r'en\s*=\s*"((?:[^"\\]|\\.)*)"')
    name_log_re = re.compile(r'enl\s*=\s*"((?:[^"\\]|\\.)*)"')

    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = entry_re.search(line)
            if not m:
                continue
            item_id = int(m.group(1))
            body = m.group(2)
            name_m = name_re.search(body)
            log_m = name_log_re.search(body)
            name = log_m.group(1) if log_m else (name_m.group(1) if name_m else None)
            if name:
                items[item_id] = name.replace('\\"', '"')

    return items


from urllib.parse import quote

# FFXI stacks/quantities many items with a leading descriptive phrase that
# the wiki page doesn't use (e.g. "chunk of iron ore" -> page is "Iron Ore").
# Stripped from the start of the name (case-insensitive) before searching.
QUANTITY_PREFIXES = [
    "chunk of", "handful of", "piece of", "spool of", "ball of", "square of",
    "set of", "vial of", "jar of", "lump of", "pinch of", "bag of",
    "lock of", "bottle of", "plate of", "slice of", "bowl of", "dish of",
    "skewer of", "wedge of", "head of", "jug of", "stick of", "serving of",
    "cluster of", "sachet of", "satchet of", "pair of", "creel of", "tube of",
    "frayed pouch of", "phial of", "clump of", "cup of", "branch of",
    "sprig of", "dose of",
]

# FFXI item names sometimes contain the male/female gender symbols rather
# than the letters the wiki uses in its page titles (e.g. "HM Mannequin").
GENDER_SYMBOL_MAP = {
    "\u2642": "M",  # ♂
    "\u2640": "F",  # ♀
}


def normalize_for_search(name):
    normalized = name.strip()
    for symbol, letter in GENDER_SYMBOL_MAP.items():
        normalized = normalized.replace(symbol, letter)

    lowered = normalized.lower()
    for prefix in QUANTITY_PREFIXES:
        if lowered.startswith(prefix + " "):
            normalized = normalized[len(prefix):].strip()
            break

    return normalized


def title_case_preserve(name):
    """Fallback only, used if the wiki's search API is unavailable.
    Capitalizes the first letter of each space-separated word without
    touching the rest - so "noble's" becomes "Noble's", not "Noble'S"."""
    words = name.split(' ')
    result = []
    for w in words:
        if w:
            result.append(w[0].upper() + w[1:])
        else:
            result.append(w)
    return ' '.join(result)


def resolve_title_via_search(session, name):
    """Ask the wiki's own search what the real page title is, instead of
    guessing capitalization/prefixes ourselves. Returns None if the API
    is unavailable or returns nothing, so callers can fall back."""
    query = normalize_for_search(name)
    try:
        resp = session.get(
            "https://www.bg-wiki.com/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": 1,
                "format": "json",
            },
            timeout=10,
        )
        data = resp.json()
        results = data.get("query", {}).get("search", [])
        if results:
            return results[0]["title"]
    except Exception:
        pass
    return None


def wiki_url_for(session, name):
    resolved_title = resolve_title_via_search(session, name)
    if resolved_title:
        title = resolved_title.replace(" ", "_")
    else:
        # Fallback: best-effort guess if search didn't work
        title = title_case_preserve(normalize_for_search(name)).replace(" ", "_")
    return f"https://www.bg-wiki.com/ffxi/{quote(title, safe='_()')}"


def find_icon_url(html, base_url, debug=False):
    """Best-effort: look for the first content image that looks like an
    icon (small, from the wiki's upload path) rather than a nav/logo
    graphic. This is the part most likely to need adjusting."""
    soup = BeautifulSoup(html, "html.parser")
    content = soup.find(id="mw-content-text") or soup

    candidates = []
    for img in content.find_all("img"):
        src = img.get("src", "")
        width = img.get("width")
        cls = img.get("class")
        candidates.append((src, width, cls))

        if not src or "/images/" not in src:
            continue
        try:
            if width and int(width) > 128:
                continue
        except ValueError:
            pass
        if src.startswith("//"):
            return "https:" + src, candidates
        if src.startswith("/"):
            return base_url.split("/ffxi/")[0] + src, candidates
        return src, candidates

    return None, candidates


def fetch_icon(session, name, item_id, output_dir, debug_limit=[0]):
    out_path = os.path.join(output_dir, f"{item_id}.png")
    if os.path.exists(out_path):
        return "skipped (already have it)"

    url = wiki_url_for(session, name)
    try:
        resp = session.get(url, timeout=10)
    except requests.RequestException as e:
        return f"request failed: {e}"

    if resp.status_code != 200:
        return f"page not found (status {resp.status_code})"

    icon_url, candidates = find_icon_url(resp.text, url)

    if not icon_url:
        # Print up to 5 diagnostic dumps total across the whole run, so we
        # get real data on why the filter is missing real icons without
        # flooding the console for every single miss.
        if debug_limit[0] < 5:
            debug_limit[0] += 1
            print(f"    [debug] no icon matched on {url} - found {len(candidates)} <img> tags:")
            for src, width, cls in candidates[:8]:
                print(f"        src={src!r} width={width!r} class={cls!r}")
        return "no icon image found on page"

    try:
        img_resp = session.get(icon_url, timeout=10)
        img = Image.open(io.BytesIO(img_resp.content)).convert("RGBA")
        img.save(out_path)
        return f"saved ({icon_url})"
    except Exception as e:
        return f"download/save failed: {e}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="Only try a handful of known items")
    parser.add_argument("--items-lua", help="Path to items.lua (skips auto-detect)")
    args = parser.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    if args.test:
        item_map = TEST_ITEMS
        print(f"TEST MODE: trying {len(item_map)} known items.\n")
    else:
        items_lua_path = args.items_lua or find_items_lua()
        print(f"Reading item names from: {items_lua_path}")
        item_map = parse_items_lua(items_lua_path)
        print(f"Found {len(item_map)} named items. This will take roughly "
              f"{len(item_map) * REQUEST_DELAY_SECONDS / 3600:.1f} hours at "
              f"{REQUEST_DELAY_SECONDS}s/request. Ctrl+C any time to stop; "
              f"re-run later to resume.\n")

    for item_id, name in item_map.items():
        result = fetch_icon(session, name, item_id, OUTPUT_DIR)
        print(f"[{item_id}] {name}: {result}")
        if "skipped" not in result:
            time.sleep(REQUEST_DELAY_SECONDS)

    print("\nDone with this run. Check the icons/ folder (or icons_test/ output above) and let me know how it looks.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped early - just run the script again later to pick up where you left off.")
    except Exception as e:
        print(f"\nERROR: {e}")
    input("\nPress Enter to close this window...")
