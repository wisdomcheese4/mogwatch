"""Checks the map's mob facts (aggressive, links, how it detects you) against BG-Wiki,
and writes the mobs where BG-Wiki says otherwise to tools/mobdata_bgwiki.json, which
tools/build_mobdata.py applies on top of LandSandBoat's data (MogWatch 1.12.1).

    python tools/check_mobdata_bgwiki.py fetch <pages.jsonl>
        reads every BG-Wiki mob page (pages using Template:Adversary Description) through
        BG-Wiki's API, 50 pages a request, one request a second
    python tools/check_mobdata_bgwiki.py compare <LandSandBoat checkout> <pages.jsonl> [report.md]
        compares and writes tools/mobdata_bgwiki.json (and a list of what changed)

How a mob is matched: by its name and zone. BG-Wiki lists each zone a mob is in on its
own row, with Aggro and Link (Yes / No); its Detects line is for the mob as a whole.
BG-Wiki's Detects line is used only for mobs found in one zone, and never removes
true detection (some places give every mob true detection). Only clear answers are used: a row or Detects line marked "verification needed" or
"information needed", empty, or saying different things for the same zone is skipped,
and the mob keeps LandSandBoat's value. Scent is kept where LandSandBoat has it (BG-Wiki's
Detects lines rarely list it), and added where BG-Wiki does. Only facts are taken from BG-Wiki (yes / no,
sight / sound ...), no text.
"""
import glob
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API = 'https://www.bg-wiki.com/api.php'
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'mobdata_bgwiki.json')
DETECTS = ['sight', 'hearing', 'magic', 'scent', 'lowhp', 'ability']


# ------------------------------------------------------------------ fetch

def _get(params):
    url = API + '?' + urllib.parse.urlencode(dict(params, format='json', formatversion=2))
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'MogWatch-data-check/1.0'})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:     # network hiccup: wait and try again
            print('retry', attempt, e, flush=True)
            time.sleep(5 * (attempt + 1))
    raise SystemExit('BG-Wiki did not answer')


def fetch(out_path):
    params = {'action': 'query', 'generator': 'embeddedin', 'geititle': 'Template:Adversary Description',
              'geinamespace': 0, 'geilimit': 50, 'prop': 'revisions', 'rvprop': 'content', 'rvslots': 'main'}
    cont, n = {}, 0
    with open(out_path, 'w', encoding='utf-8') as out:
        while True:
            d = _get(dict(params, **cont))
            for p in d.get('query', {}).get('pages', []):
                revs = p.get('revisions') or []
                if revs:
                    out.write(json.dumps({'title': p['title'], 'text': revs[0]['slots']['main']['content']}) + '\n')
                    n += 1
            if 'continue' not in d:
                break
            cont = d['continue']
            time.sleep(1)
    print(n, 'pages ->', out_path)


# ------------------------------------------------------------------ reading BG-Wiki's pages

def norm(text):
    text = re.sub(r'\(.*?\)|\[.*?\]', lambda m: m.group(0)[1:-1], text or '')    # "(S)" / "[S]" -> "S"
    return re.sub(r'[^a-z0-9]', '', text.lower())


def _clean(value):
    value = re.sub(r'<!--.*?-->', '', value or '', flags=re.S)
    return value.strip()


def _uncertain(value):
    return bool(re.search(r'\{\{\s*(verification|question|info|needed|unverified)', value or '', re.I))


def yes_no(value):
    if _uncertain(value):
        return None
    v = _clean(value).lower()
    if v in ('yes', 'y', 't', 'true'):
        return True
    if v in ('no', 'n', 'f', 'false'):
        return False
    return None


def detects(value):
    """(set of detection methods, true detection) from a Detects line, or None when it isn't clear."""
    if _uncertain(value):
        return None
    v = _clean(value).lower()
    if not v:
        return None
    out, true = set(), False
    for part in re.split(r',|\band\b|/', v):
        p = part.strip()
        if not p:
            continue
        if p.startswith('true '):
            true = True
            p = p[5:].strip()
        if p in ('sight', 'vision'):
            out.add('sight')
        elif p in ('sound', 'hearing'):
            out.add('hearing')
        elif p == 'magic':
            out.add('magic')
        elif p == 'scent':
            out.add('scent')
        elif p in ('low hp', 'hp', 'blood', 'lowhp'):
            out.add('lowhp')
        elif p.startswith('job abilit') or p == 'ja':
            out.add('ability')
        elif p.startswith('weaponskill') or p.startswith('weapon skill'):
            continue                        # not something the map shows
        else:
            return None                     # a word we don't know: don't guess
    return (out, true) if out else None


def _field(block, name):
    m = re.search(r'\|\s*%s\s*=(.*?)(?=\n\s*\||\n?\}\})' % re.escape(name), block, re.S)
    return m.group(1) if m else None


def parse_page(text):
    """{'detects': ..., 'zones': {norm(zone): (aggro, link)}} (None where unclear)."""
    desc = re.search(r'\{\{\s*Adversary Description(.*?)\n\}\}', text, re.S)
    det = detects(_field(desc.group(1), 'Detects')) if desc else None
    zones = {}
    for row in re.split(r'\{\{\s*Adversary Row', text)[1:]:
        zone = _clean(re.sub(r'\[\[|\]\]', '', _field(row, 'Zone') or ''))
        if not zone:
            continue
        z = norm(zone.split('|')[-1])
        val = (yes_no(_field(row, 'Aggro')), yes_no(_field(row, 'Link')))
        if z in zones and zones[z] != val:
            zones[z] = (zones[z][0] if zones[z][0] == val[0] else None,
                        zones[z][1] if zones[z][1] == val[1] else None)
        else:
            zones[z] = val
    return {'detects': det, 'zones': zones}


def load_pages(path):
    pages = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            p = json.loads(line)
            key = norm(p['title'])
            if key in pages:            # two pages with the same name: can't tell which is meant
                pages[key] = None
            else:
                pages[key] = parse_page(p['text'])
    return pages


# ------------------------------------------------------------------ comparing

def _load_yaml(path):
    import yaml
    with open(path, encoding='utf-8') as f:
        return yaml.load(f, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader))


def _species(lsb):
    d = _load_yaml(os.path.join(lsb, 'data', 'ecosystems.yaml'))
    out = {}
    for eco in (d.get('ecosystems') or {}).values():
        for fam in (eco.get('families') or {}).values():
            fa = fam.get('attributes') or {}
            for name, sp in (fam.get('species') or {}).items():
                out[name] = (fa, sp.get('attributes') or {})
    return out


def _lsb_detects(layers):
    d = None
    for a in layers:
        if isinstance(a, dict) and isinstance(a.get('detects'), list):
            d = list(a['detects'])
    return set(d or [])


def mob_name(key, template):
    name = template.get('display_name') or key
    return re.sub(r'(_bv\d+|_\d+|_nm)$', '', str(name), flags=re.I).replace('_', ' ')


def find_page(pages, name):
    """The BG-Wiki page for a LandSandBoat name. LandSandBoat adds zone tags to tell copies
    apart ("Funnel Bats BO", "Dire Bat UDT TC SSG", "Ancient Bat LDT MoS"): drop them one at a
    time from the end until a page matches."""
    words = name.split()
    while words:
        page = pages.get(norm(' '.join(words)))
        if page:
            return page
        last = words[-1]
        if len(words) > 1 and len(last) <= 4 and sum(ch.isupper() for ch in last) >= 2:
            words = words[:-1]
        else:
            return None
    return None


def compare(lsb, pages_path, report=None):
    pages = load_pages(pages_path)
    species = _species(lsb)
    fixes, lines, counts = {}, [], {'templates': 0, 'matched': 0}
    for path in sorted(glob.glob(os.path.join(lsb, 'data', 'zones', '*', 'mobs.yaml'))):
        zone = os.path.basename(os.path.dirname(path))
        d = _load_yaml(path) or {}
        spawns = d.get('spawns') or {}
        used = {}
        for sp in spawns.values():
            if isinstance(sp, dict):
                used[sp.get('template')] = used.get(sp.get('template'), 0) + 1
        for key, t in (d.get('templates') or {}).items():
            if not isinstance(t, dict) or not used.get(key):
                continue                        # nothing on the map uses it
            counts['templates'] += 1
            page = find_page(pages, mob_name(key, t))
            if not page:
                continue
            row = page['zones'].get(norm(zone))
            ta = t.get('attributes') or {}
            beh = ta.get('behaviors') or {}
            fa, sa = species.get(t.get('species'), ({}, {}))
            fix = {}
            if row:
                counts['matched'] += 1
                aggro, link = row
                if aggro is not None and aggro != bool(beh.get('aggressive')):
                    fix['aggressive'] = aggro
                if link is not None and link != bool(beh.get('links')):
                    fix['links'] = link
            # BG-Wiki's Detects line is for the mob everywhere, and some places give every mob
            # true detection (Salvage, Campaign, Assault...): use it only for mobs found in one
            # zone, and only ever to add true detection
            if page['detects'] and row and len(page['zones']) == 1:
                want, true = page['detects']
                have = _lsb_detects([fa, sa, ta])
                if 'scent' in have:
                    want = want | {'scent'}     # BG-Wiki's Detects lines rarely list scent: keep it
                if want != have:
                    fix['detects'] = sorted(want, key=DETECTS.index)
                if true and not beh.get('true_detection'):
                    fix['true_detection'] = true
            if fix:
                fixes['%s/%s' % (zone, key)] = fix
                was = {k: (bool(beh.get(k)) if k != 'detects' else sorted(_lsb_detects([fa, sa, ta]))) for k in fix}
                lines.append((zone, mob_name(key, t), used[key], was, fix))
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'source': 'BG-Wiki (www.bg-wiki.com) mob pages, checked by tools/check_mobdata_bgwiki.py',
                   'fixes': fixes}, f, indent=0, sort_keys=True)
        f.write('\n')
    print('%d templates on maps, %d matched to a BG-Wiki row, %d corrected -> %s' % (
        counts['templates'], counts['matched'], len(fixes), OUT))
    if report:
        with open(report, 'w', encoding='utf-8') as f:
            for zone, name, n, was, fix in lines:
                f.write('%s | %s | %d | %s | %s\n' % (zone, name, n, json.dumps(was), json.dumps(fix)))
    return fixes, lines


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == 'fetch':
        fetch(sys.argv[2])
    elif len(sys.argv) >= 4 and sys.argv[1] == 'compare':
        compare(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
