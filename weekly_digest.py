"""
TinySafe — weekly "your home check" digest.

The daily notifier (notify_new_matches.py) only speaks when something is
wrong. Most weeks nothing a parent follows is recalled, and that is news
worth hearing too. Once a week, every parent who follows at least one brand
gets one calm summary:

    Your weekly recall check ✓
    12 new baby product recalls this week. None match the 8 brands you follow.

or, when something did match (they already got the alert that day):

    Your weekly recall check
    12 new baby product recalls this week. 1 matches a brand you follow. Tap to review.

Wording rules (TinySafe never vouches for a product):
  - say "no recall matches" / "none match", never "safe" or "all clear".
  - counts come only from records in the feed (in_feed_scope, not retired).

Sending is gated. Unless DIGEST_ENABLED=true is in the environment the script
runs as a dry run and only prints what it would send, so the schedule can
exist before the app's tap handling for this notification is confirmed.

    python weekly_digest.py .                      dry run (or real if enabled)
    python weekly_digest.py . --test-uid <uid>     send one digest to one person

Secrets (GitHub Actions): ONESIGNAL_APP_ID, ONESIGNAL_REST_API_KEY,
FIREBASE_SERVICE_ACCOUNT. Reuses matching + delivery from notify_new_matches.
"""
import json
import os
import re
import sys
from collections import defaultdict

from notify_new_matches import (STORE, BATCH, _age_days, _firestore_users,
                                _matches, _push)

WINDOW_DAYS = 7
PROJECT = 'tinysafe-9b632'


def _week_recalls(recs):
    return [r for r in recs
            if r.get('in_feed_scope') and not r.get('feed_retired')
            and _age_days(r) <= WINDOW_DAYS]


def _notices(recs):
    """A grouped FDA card stands for several recall notices; count notices."""
    return sum(int(r.get('product_count') or 1) for r in recs)


def _message(n_week, n_brands, n_match):
    recalls = f"{n_week} new baby product recall{'s' if n_week != 1 else ''} this week."
    if n_week == 0:
        recalls = 'No new baby product recalls this week.'
    if n_match == 0:
        brands = f"{n_brands} brand{'s' if n_brands != 1 else ''} you follow"
        if n_week == 0:
            return 'Your weekly recall check ✓', f'{recalls} Nothing new for the {brands}.'
        return 'Your weekly recall check ✓', f'{recalls} None match the {brands}.'
    verb = 'matches' if n_match == 1 else 'match'
    one = 'a brand' if n_match == 1 else 'brands'
    return ('Your weekly recall check',
            f'{recalls} {n_match} {verb} {one} you follow. Tap to review.')


def _send(uids, title, body, dry):
    if dry:
        print(f'  [dry run] would send to {len(uids)}: {title} | {body}')
        return
    for i in range(0, len(uids), BATCH):
        _push(uids[i:i + BATCH], title, body, 'weekly_digest')


def main(repo):
    os.chdir(repo)
    recs = json.load(open(STORE, encoding='utf-8'))['recalls']
    week = _week_recalls(recs)
    n_week = _notices(week)
    print(f'=== weekly digest ===\n  in-feed recalls in the last {WINDOW_DAYS} days: '
          f'{len(week)} cards / {n_week} notices')

    if '--test-uid' in sys.argv:
        uid = sys.argv[sys.argv.index('--test-uid') + 1]
        title, body = _message(n_week, 8, 0)
        out = _push([uid], title, body, 'weekly_digest',
                    alias_field='subscription'
                    if re.fullmatch(r'[0-9a-fA-F-]{36}', uid) else 'external_id')
        print('  test digest ->', out)
        return

    dry = os.environ.get('DIGEST_ENABLED', '').lower() != 'true'
    try:
        users = list(_firestore_users(PROJECT))
    except Exception as e:
        print(f'  firestore unavailable ({e}); skipped this week')
        return

    # Users with the same (brand count, match count) get the identical text,
    # so they share one OneSignal call.
    groups = defaultdict(list)
    for uid, keys in users:
        n_match = sum(1 for r in week if _matches(keys, r))
        groups[_message(n_week, len(keys), n_match)].append(uid)

    for (title, body), uids in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        try:
            _send(uids, title, body, dry)
        except Exception as e:
            print(f'  send failed ({len(uids)} users): {e}')
    print(f'  {len(users)} parent(s) with brands; '
          f'{"DRY RUN, nothing sent" if dry else "sent"}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
