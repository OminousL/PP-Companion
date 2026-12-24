#!/usr/bin/env python3
"""Fetch Petit Planet code listings from Game8 and Gameta and merge them safely.

A source that fails or returns an unparseable page keeps its last successful snapshot.
The script exits non-zero only when neither source can be refreshed and no usable
previous feed exists. Uses requests + BeautifulSoup (installed by the workflow).
"""
from __future__ import annotations
import json, re, sys
from datetime import datetime, timezone
from pathlib import Path
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'petit-planet-codes.json'
SOURCES = {
    'game8': ('Game8', 'https://game8.co/games/Petit-Planet/archives/636577'),
    'gameta': ('Gameta', 'https://gameta.gg/petit-planet/codes/'),
}
CODE_RE = re.compile(r'\b(?=[A-Z0-9]{8,16}\b)(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{8,16}\b')
MONTHS = r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
DATE_PATTERNS = [
    re.compile(r'(?i)(?:added|posted|published|updated)(?:\s+on)?\s*:?[ \t]*(\d{1,2})\s+(' + MONTHS + r')\s*,?\s*(20\d{2})'),
    re.compile(r'(?i)(?:added|posted|published|updated)(?:\s+on)?\s*:?[ \t]*(' + MONTHS + r')\s+(\d{1,2}),?\s*(20\d{2})'),
    re.compile(r'(?i)\b(\d{1,2})\s+(' + MONTHS + r')\s*,?\s*(20\d{2})'),
    re.compile(r'(?i)\b(' + MONTHS + r')\s+(\d{1,2}),?\s*(20\d{2})'),
]


def parse_date(text: str) -> str | None:
    for pat in DATE_PATTERNS:
        matches = list(pat.finditer(text))
        if not matches:
            continue
        m = matches[-1]
        groups = m.groups()
        if groups[0].isdigit():
            day, month, year = groups
        else:
            month, day, year = groups
        try:
            dt = datetime.strptime(f'{day} {month} {year}', '%d %b %Y')
        except ValueError:
            try: dt = datetime.strptime(f'{day} {month} {year}', '%d %B %Y')
            except ValueError: continue
        return dt.date().isoformat()
    return None


def parse_added_date(text: str) -> str | None:
    for pat in DATE_PATTERNS[:2]:
        matches = list(pat.finditer(text))
        if not matches:
            continue
        groups = matches[-1].groups()
        if groups[0].isdigit():
            day, month, year = groups
        else:
            month, day, year = groups
        for fmt in ('%d %b %Y', '%d %B %Y'):
            try: return datetime.strptime(f'{day} {month} {year}', fmt).date().isoformat()
            except ValueError: pass
    return None


def clean(text: str) -> str:
    return re.sub(r'\s+', ' ', text).strip(' |·\t\n')


def extract_codes(html: str, source_key: str) -> list[dict]:
    soup = BeautifulSoup(html, 'html.parser')
    text = clean(soup.get_text(' ', strip=True))
    lower_text = text.lower()
    found = {}

    def in_expired_section(position: int) -> bool:
        expired_heading = lower_text.rfind('expired codes', 0, position)
        active_heading = max(lower_text.rfind('working codes', 0, position), lower_text.rfind('active codes', 0, position))
        return expired_heading >= 0 and expired_heading > active_heading

    # Prefer semantic table rows when available (Gameta presents Code / Rewards / Ends).
    current_added_date = None
    for tr in soup.find_all('tr'):
        cells = [clean(cell.get_text(' ', strip=True)) for cell in tr.find_all(['th', 'td'])]
        row_text = clean(' '.join(cells))
        row_added_date = parse_added_date(row_text)
        if row_added_date:
            current_added_date = row_added_date
        row_codes = CODE_RE.findall(row_text)
        for code in row_codes:
            pos = lower_text.find(code.lower())
            if pos >= 0 and in_expired_section(pos):
                continue
            try: code_index = next(i for i, cell in enumerate(cells) if code in cell)
            except StopIteration: code_index = 0
            reward = cells[code_index + 1] if code_index + 1 < len(cells) else ''
            expiry = cells[code_index + 2] if code_index + 2 < len(cells) else ''
            if reward.lower() in {'copy', 'new', 'active'}: reward = ''
            if expiry.lower() in {'copy', 'new', 'active'}: expiry = ''
            found[code] = {
                'code': code,
                'reward': reward or 'Reward details not parsed; check source listing.',
                'addedDate': row_added_date or current_added_date,
                'expires': expiry or None,
                'source': source_key,
                'sourceUrl': SOURCES[source_key][1],
            }

    # Fallback for sites (or page redesigns) that render code cards rather than table rows.
    matches = list(CODE_RE.finditer(text))
    for index, match in enumerate(matches):
        code = match.group(0)
        if code in found or in_expired_section(match.start()):
            continue
        before = text[max(0, match.start()-850):match.start()]
        after_end = matches[index+1].start() if index+1 < len(matches) else min(len(text), match.end()+420)
        after = text[match.end():min(after_end, match.end()+420)]
        context = (before[-260:] + ' ' + after[:260]).lower()
        if not re.search(r'dough|whistle|lucasprout|quartz|stone|timber|wood|ore|seashell|flamewood|code|added|expires|ends', context):
            continue
        added = parse_added_date(before)
        reward = clean(after)
        reward = re.split(r'(?i)\b(?:expires?|ends?|valid until|no end date|no expiry)\b', reward)[0]
        reward = re.sub(r'\bNew\b', '', reward, flags=re.I)
        reward = clean(reward)
        if len(reward) > 150: reward = reward[:147].rstrip() + '…'
        expiry_match = re.search(r'(?i)(?:expires?|ends?|valid until)\s*:?[ ]*(.{0,100}?)(?=\s{2,}|\b(?:copy|new|added)\b|$)', text[max(0,match.start()-80):min(len(text),match.end()+350)])
        expiry = clean(expiry_match.group(1)) if expiry_match else None
        if expiry and len(expiry) > 90: expiry = expiry[:87] + '…'
        found[code] = {
            'code': code,
            'reward': reward or 'Reward details not parsed; check source listing.',
            'addedDate': added,
            'expires': expiry,
            'source': source_key,
            'sourceUrl': SOURCES[source_key][1],
        }
    return list(found.values())


def fetch_source(key: str) -> list[dict]:
    _, url = SOURCES[key]
    response = requests.get(url, timeout=35, headers={
        'User-Agent': 'Mozilla/5.0 (compatible; PetitPlanetCompanionCodeUpdater/1.0; +https://github.com/)'
    })
    response.raise_for_status()
    if len(response.text) < 3000:
        raise RuntimeError(f'Unexpectedly short response ({len(response.text)} chars)')
    items = extract_codes(response.text, key)
    if not items:
        raise RuntimeError('Page loaded, but no code rows could be parsed; preserving previous snapshot')
    return items


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    previous = {}
    if OUT.exists():
        try: previous = json.loads(OUT.read_text(encoding='utf-8'))
        except Exception: previous = {}
    previous_sources = previous.get('sourceResults', {})
    source_results = dict(previous_sources)
    source_status = {}
    now = datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
    successes = 0
    for key, (label, url) in SOURCES.items():
        try:
            items = fetch_source(key)
            source_results[key] = items
            source_status[key] = {'status':'ok','label':label,'url':url,'lastSuccessAt':now,'count':len(items)}
            successes += 1
            print(f'{label}: refreshed {len(items)} code entries')
        except Exception as exc:
            old_status = previous.get('sources', {}).get(key, {})
            source_status[key] = {
                'status':'stale' if source_results.get(key) else 'error',
                'label':label,'url':url,
                'lastSuccessAt':old_status.get('lastSuccessAt'),
                'count':len(source_results.get(key, [])),
                'message':str(exc)[:220],
            }
            print(f'{label}: refresh failed; keeping previous data if available: {exc}', file=sys.stderr)
    if successes == 0 and not any(source_results.values()):
        raise RuntimeError('Neither trusted source could be read; no prior data exists, so refusing to publish an empty feed')

    merged = {}
    for key, items in source_results.items():
        for item in items:
            code = item['code']
            if code not in merged:
                merged[code] = {**item, 'sources': []}
            entry = merged[code]
            if key not in entry['sources']:
                entry['sources'].append(SOURCES[key][0])
            if item.get('addedDate') and (not entry.get('addedDate') or item['addedDate'] > entry['addedDate']):
                entry['addedDate'] = item['addedDate']
            if item.get('reward') and (not entry.get('reward') or 'not parsed' in entry['reward'].lower()):
                entry['reward'] = item['reward']
            if item.get('expires') and not entry.get('expires'):
                entry['expires'] = item['expires']
    codes = sorted(merged.values(), key=lambda x: (x.get('addedDate') or '', x['code']), reverse=True)
    latest = codes[0] if codes else None
    payload = {
        'schemaVersion': 1,
        'updatedAt': now,
        'sources': source_status,
        'sourceResults': source_results,
        'latest': latest,
        'codes': codes,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {len(codes)} unique codes to {OUT.relative_to(ROOT)}')
    return 0

if __name__ == '__main__':
    try: raise SystemExit(main())
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        raise SystemExit(1)
