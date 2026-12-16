"""
TinySafe — CPSC consumer contacts (phone, email, website) for every CPSC recall.

The recall feed's "What to do" text came from the first entry of CPSC's
`Remedies` list only. CPSC publishes the firm's contact details (toll-free
number, hours, email, recall website) in a separate consumer-contact field,
and some remedies run over several entries, so the app never showed a phone
number for a single CPSC recall. This script collects, per recall number:

    contact   - the consumer-contact text, cleaned
    remedies  - every Remedies entry, in order

and writes cpsc_contacts.json. merge_sources.py appends the contact to the
record's `action`, so the app's expanded "What to do" (which links phones,
emails and URLs since build 103) shows it with no app change.

    python fetch_cpsc_contacts.py .          incremental (last 730 days), or a
                                             full backfill if the file is missing
    python fetch_cpsc_contacts.py . --full   refetch everything (1970 to today)

Never fails the sync: on any error it keeps the existing file.
"""
import datetime
import json
import os
import sys
import time

import requests

import tinysafe_curate as tc

OUT = 'cpsc_contacts.json'
API = 'https://www.saferproducts.gov/RestWebServices/Recall'
UA = 'TinySafe/1.0 (+https://tinysafe.app; recall data sync)'


def _rid(raw):
    rid = str(raw or '').strip()
    if len(rid) == 5 and rid.isdigit():
        rid = rid[:2] + '-' + rid[2:]
    return rid


def _texts(val):
    """All human text inside a field that may be a string, a dict or a list."""
    if isinstance(val, str):
        return [val]
    if isinstance(val, dict):
        out = []
        for k, v in val.items():
            if 'id' == k.lower()[-2:] and not isinstance(v, str):
                continue
            out += _texts(v)
        return out
    if isinstance(val, list):
        out = []
        for v in val:
            out += _texts(v)
        return out
    return []


def _contact(item):
    parts = []
    for k, v in item.items():
        if 'contact' in k.lower():
            parts += _texts(v)
    seen, out = set(), []
    for p in (tc.clean(x) for x in parts):
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return ' '.join(out)


def _remedies(item):
    return [t for t in (tc.clean(x) for x in _texts(item.get('Remedies') or [])) if t]


def _get(start, end):
    params = {'format': 'json', 'RecallDateStart': start, 'RecallDateEnd': end}
    for attempt in range(3):
        try:
            r = requests.get(API, params=params, headers={'User-Agent': UA}, timeout=90)
            r.raise_for_status()
            data = r.json()
            if isinstance(data, list):
                return data
        except Exception as e:
            print(f'  [!] {start}..{end} attempt {attempt + 1}: {e}', file=sys.stderr)
        time.sleep(4 * (attempt + 1))
    raise RuntimeError(f'CPSC API failed for {start}..{end}')


def main(repo):
    os.chdir(repo)
    try:
        have = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        have = {}
    full = '--full' in sys.argv or not have
    today = datetime.date.today()
    if full:
        # The last window runs to today: an earlier version stopped at the end
        # of the last full 5-year block and skipped the newest recalls.
        windows = [(datetime.date(y, 1, 1),
                    datetime.date(y + 4, 12, 31) if y + 4 < today.year else today)
                   for y in range(1970, today.year + 1, 5)]
    else:
        # Two years, so a late edit to a recent recall's contact is picked up.
        windows = [(today - datetime.timedelta(days=730), today)]
    print(f'=== CPSC contacts ({"full backfill" if full else "incremental"}) ===')

    fetched, shown_keys = 0, False
    try:
        for a, b in windows:
            items = _get(a.isoformat(), b.isoformat())
            for it in items:
                if not shown_keys:
                    print('  API fields:', sorted(it.keys()))
                    shown_keys = True
                rid = _rid(it.get('RecallNumber'))
                if not rid:
                    continue
                entry = {'contact': _contact(it), 'remedies': _remedies(it)}
                if entry['contact'] or entry['remedies']:
                    have[rid] = entry
                    fetched += 1
            print(f'  {a}..{b}: {len(items)} recalls')
            time.sleep(1)
    except Exception as e:
        print(f'  [!] stopped early, keeping what we have: {e}', file=sys.stderr)

    if fetched:
        json.dump(have, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False,
                  sort_keys=True, indent=0)
    with_contact = sum(1 for v in have.values() if v.get('contact'))
    print(f'  updated {fetched}; file now {len(have)} recalls, {with_contact} with a contact')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else '.')
