"""
TinySafe — "What to do" aftercare text for the app's expanded recall card.

Recall remedies are written for a press release ("Consumers should
immediately stop using ... Consumers will be asked to ..."), and the firm's
phone, hours, email and website sit in a separate consumer-contact field.
Parents skim, and the steps they most often miss are buried: what to send,
what not to do (sell, give away, keep using), how to dispose of it, and who
to call and when.

compose() turns the official remedy + contact into:

    Immediately stop using the high chairs and contact Harppa for a
    replacement high chair. Email recall@harppababy.com with the order
    number, order date, or a photo of the tracking label on the seatback.
    Do not sell or give away these hazardous products.

    Phone: 844-796-8168 (Mon–Fri, 10 a.m.–7 p.m. ET)
    Email: recall@harppababy.com
    Website: https://harppababy.com/pages/...

Rules: nothing actionable is dropped and nothing is invented. Only the
press-release voice is rewritten into direct instructions, and only
non-actionable sentences (when letters were mailed, when the recall began)
are removed. Contact details are taken verbatim from the agency's text.
"""
import re

PHONE = re.compile(
    r'(?<![\d-])(?:1[-.\s])?(?:\(\d{3}\)\s?|\d{3}[-.\s])\d{3}[-.\s](?:\d{4}|[A-Z]{4,7})\b')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}')
URL = re.compile(
    r'(?:https?://[^\s,;)]+|www\.[^\s,;)]+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|gov|us)'
    r'(?:/[^\s,;)]*)?)', re.I)
_TIME = r'\d{1,2}(?::\d{2})?\s*(?:a\.?\s?m\.?|p\.?\s?m\.?|noon)'
HOURS = re.compile(
    rf'(?:from\s+|between\s+)?({_TIME})\s*(?:to|until|-|–|and)\s*({_TIME})'
    r'\s*\(?((?:[ECMP][SD]?T|ET|CT|MT|PT))?\)?\s*,?\s*(?:on\s+)?'
    r'((?:Monday|Mon\.?|Sunday|Sun\.?)\s*(?:through|thru|to|-|–)\s*(?:Friday|Fri\.?|Saturday|Sat\.?|Sunday|Sun\.?)'
    r'|daily|seven days a week|7 days a week)?', re.I)
ANYTIME = re.compile(r'\b(anytime|24 hours a day|24/7)\b', re.I)

_DAYS = {'monday': 'Mon', 'mon': 'Mon', 'friday': 'Fri', 'fri': 'Fri', 'saturday': 'Sat',
         'sat': 'Sat', 'sunday': 'Sun', 'sun': 'Sun'}

# Press-release voice -> direct instruction. Order matters.
_REWRITE = [
    (r'^CPSC (?:urges|is urging|warns) consumers (?:to|not to)\s+', lambda m: '' if 'not to' not in m.group(0) else 'Do not '),
    (r'^(?:Consumers|Owners|Pool owners(?:,| and| or)?[\w\s,/]*?(?:and consumers)?|Parents and caregivers) (?:should|must) ', ''),
    (r'^(?:Consumers|Owners|Parents) are (?:advised|urged|asked) (?:to|not to) ', lambda m: 'Do not ' if 'not to' in m.group(0) else ''),
    (r'^(?:Consumers|Owners) (?:will|would) be asked to ', "You'll be asked to "),
    (r'^(?:Consumers|Owners) will (receive|need to|be provided|be able to|get) ', r"You'll \1 "),
    (r'^(?:Consumers|Owners) (?:can|may) (also )?', r'You can \1'),
    (r'^Consumers who (?:purchased|bought|own|have)\b', 'If you bought'),
    (r'^Consumers ', 'You '),
]
_DROP = re.compile(
    r'^(?:Owner notification letters|The recall began|Recall began|Dealers will|'
    r'This recall (?:expands|replaces)|NHTSA campaign number)', re.I)


def _cap(s):
    return s[:1].upper() + s[1:] if s else s


def _sentences(text):
    text = ' '.join(str(text or '').split())
    if not text:
        return []
    # Split on sentence ends, but not inside "a.m.", "p.m.", "Inc.", "www.x.com".
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z"“(])', text)
    out = []
    for p in parts:
        if out and re.search(r'\b(?:a\.m|p\.m|Inc|Co|Ltd|No|U\.S)\.$', out[-1]):
            out[-1] += ' ' + p
        else:
            out.append(p)
    return [p.strip() for p in out if p.strip()]


def rewrite(sentence):
    s = re.sub(r',\s+(?:consumers|owners) (?:should|must) ', ', ', sentence.strip(), flags=re.I)
    for pat, rep in _REWRITE:
        new = re.sub(pat, rep, s, count=1, flags=re.I)
        if new != s:
            s = new
            break
    return _cap(s.strip())


def _fmt_time(t):
    t = re.sub(r'\s+', ' ', t.lower()).replace('a.m', 'a.m').strip()
    t = re.sub(r'([ap])\.?\s?m\.?', r'\1.m.', t)
    return t


def parse_contact(text):
    """Phones, hours, emails and URLs stated in a contact or remedy text."""
    text = ' '.join(str(text or '').split())
    phones = []
    for m in PHONE.finditer(text):
        p = m.group(0).strip()
        if p not in phones:
            phones.append(p)
    emails = []
    for m in EMAIL.finditer(text):
        e = m.group(0).rstrip('.')
        if e.lower() not in (x.lower() for x in emails):
            emails.append(e)
    email_domains = {e.split('@', 1)[1].lower() for e in emails}
    urls = []
    for m in URL.finditer(EMAIL.sub(' ', text)):
        u = m.group(0).rstrip('.,;:)"\'')
        bare = re.sub(r'^https?://', '', u, flags=re.I).lower()
        if bare in email_domains or len(bare) < 5:
            continue
        if not any(re.sub(r'^https?://', '', x, flags=re.I).lower().rstrip('/') == bare.rstrip('/')
                   for x in urls):
            urls.append(u)
    hours = ''
    m = HOURS.search(text)
    if m:
        a, b, tz, days = m.groups()
        hours = f'{_fmt_time(a)}–{_fmt_time(b)}'
        if tz:
            hours += f' {tz.upper()}'
        if days:
            d = re.split(r'\s*(?:through|thru|to|-|–)\s*', days.strip(), flags=re.I)
            if len(d) == 2:
                hours = f"{_DAYS.get(d[0].lower().rstrip('.'), d[0])}–{_DAYS.get(d[1].lower().rstrip('.'), d[1])}, " + hours
            else:
                hours = f'{days.strip().lower()}, ' + hours
    elif ANYTIME.search(text):
        hours = 'anytime'
    return {'phones': phones[:2], 'hours': hours, 'emails': emails[:2], 'urls': urls[:2]}


def _is_contact_only(sentence, c):
    """A sentence that only repeats how to reach the firm, already in the block."""
    if not (c['phones'] or c['emails'] or c['urls']):
        return False
    low = sentence.lower()
    if not re.search(r'\b(contact|call|reach|visit|for more information|questions?)\b', low):
        return False
    rest = EMAIL.sub('', PHONE.sub('', sentence))
    rest = URL.sub('', rest)
    rest = HOURS.sub('', rest)
    # What is left is only connective words and the firm name.
    rest = re.sub(r"\b(owners?|consumers?|you|may|can|also|should|contact|call|reach|visit|at|or|"
                  r"by|email|e-mail|phone|telephone|toll[- ]free|online|website|via|the|for|more|"
                  r"information|questions?|with|and|customer|service|services|click|on|of|its|"
                  r"their|page|top|bottom|recall|recalls|product|safety|in|to|from|is|a|an|"
                  r"monday|friday|through|et|ct|pt|mt|daily)\b", ' ', rest, flags=re.I)
    rest = re.sub(r"[^A-Za-z]+", ' ', rest).split()
    return len(rest) <= 4


def compose(remedy_text, contact_text=''):
    """(action, fields) — the aftercare text for the card and its parts."""
    combined = f'{contact_text} {remedy_text}'
    c = parse_contact(contact_text) if contact_text else {'phones': [], 'hours': '', 'emails': [], 'urls': []}
    # Fill whatever the contact field lacks from the remedy text itself.
    r = parse_contact(remedy_text)
    for k in ('phones', 'emails', 'urls'):
        for v in r[k]:
            if v not in c[k] and len(c[k]) < 2:
                c[k].append(v)
    if not c['hours']:
        c['hours'] = parse_contact(combined)['hours']

    steps = []
    for s in _sentences(remedy_text):
        if _DROP.match(s) or _is_contact_only(s, c):
            continue
        s = rewrite(s)
        if s and s not in steps:
            steps.append(s)
    body = ' '.join(steps)

    lines = []
    if c['phones']:
        ph = ' or '.join(c['phones'])
        lines.append(f"Phone: {ph}" + (f" ({c['hours']})" if c['hours'] else ''))
    if c['emails']:
        lines.append('Email: ' + ' or '.join(c['emails']))
    if c['urls']:
        lines.append('Website: ' + ' or '.join(c['urls']))
    if not lines and contact_text.strip():
        lines.append('Contact: ' + ' '.join(contact_text.split()))

    action = body
    if lines:
        action = (body + '\n\n' if body else '') + '\n'.join(lines)
    fields = {
        'contact_phone': c['phones'][0] if c['phones'] else '',
        'contact_hours': c['hours'],
        'contact_email': c['emails'][0] if c['emails'] else '',
        'contact_url': c['urls'][0] if c['urls'] else '',
    }
    return action.strip(), fields
