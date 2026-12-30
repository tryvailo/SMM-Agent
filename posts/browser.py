"""Bounded native search and local trend discovery. Screened leads stay outside verified evidence."""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import fcntl
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from campaign.__main__ import digest, private_dir
from trends.__main__ import offline
from trends.storage import UTC, instant, read, save
from .__main__ import identifier, validate, run as posts
from .report import page
from .research import add_post, collect, field, identity, keywords, matches, search


STATES = ('read', 'partial', 'no_results', 'login_required', 'blocked', 'limited', 'unrecognized', 'failed')
MAX_ROWS = 40


def plan_for(product, request, batch, today):
    if product.get('demo') or product['language'] not in ('en', 'ru'):
        raise ValueError('Select a connected product')
    by_channel = defaultdict(dict)
    for slot in validate(request, product['language']):
        field(slot['topic'], 'topic', 160)
        for term in keywords(slot['keywords']):
            if re.search(r'[:@/]|https?|\bwww\.', term, re.I):
                raise ValueError('Only public keyword phrases are allowed in browser search')
            by_channel[slot['channel']].setdefault(term, None)
    queries = []
    for channel, unique in by_channel.items():
        for offset in range(0, len(unique), 4):
            terms = list(unique)[offset:offset+4]
            group = '(' + ' OR '.join('"' + term + '"' for term in terms) + ')'
            if channel == 'x':
                query = (f'{group} since:{today-timedelta(days=13)} until:{today+timedelta(days=1)} '
                         f'lang:{product["language"]} -filter:retweets -filter:replies')
                url = 'https://x.com/search?' + urlencode({'q': query, 'f': 'live'})
            else:
                url = 'https://www.linkedin.com/search/results/content/?' + urlencode({
                    'keywords': group, 'sortBy': '"date_posted"'})
            queries.append(dict(id=f'{channel}-{offset//4+1}', channel=channel, terms=terms, url=url))
    if len(queries) > 8:
        raise ValueError('Split this search into smaller batches (maximum eight searches)')
    return dict(plan_id=digest([product, request, batch, today.isoformat(), queries]),
                date=today.isoformat(), queries=queries)


def published_day(value, observed):
    """Do not assign a relative time to a UTC date if the displayed interval crosses midnight."""
    relative = re.fullmatch(r'([0-9]{1,3})(m|h|d|w)', value)
    if relative:
        unit = timedelta(seconds={'m': 60, 'h': 3600, 'd': 86400, 'w': 604800}[relative[2]])
        latest = observed - int(relative[1])*unit
        if (latest-unit).date() != latest.date():
            return None
        return latest.date()
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return date.fromisoformat(value)
    moment = instant(value)
    return moment.date() if moment <= observed else None


def inspect_capture(plan, capture, now):
    if capture['plan_id'] != plan['plan_id']:
        raise ValueError('The search plan changed. Start a new browser search.')
    results = capture['results']
    if not isinstance(results, list) or len(results) != len(plan['queries']):
        raise ValueError('Record a result or explicit failure for every search')
    skipped, stats, fresh = Counter(), [], []
    for query, result in zip(plan['queries'], results):
        state, cards = result['status'], result['cards']
        if (query['id'] != result['id'] or state not in STATES or not isinstance(cards, list)
                or len(cards) > MAX_ROWS or (cards and state not in ('read', 'partial'))):
            raise ValueError('Unexpected browser result')
        observed = instant(result['observed_at'])
        if observed.date() != now.date() or observed > now + timedelta(seconds=30):
            raise ValueError('Use current UTC capture times')
        before = len(fresh)
        for card in cards:
            try:
                if card.get('marked') is not False:
                    skipped['ad_repost_or_unknown'] += 1
                    continue
                day = published_day(field(card['when'], 'when', 40), observed)
                if not day or not 0 <= (now.date()-day).days < 14:
                    skipped['uncertain_or_outside_dates'] += 1
                    continue
                text = field(card['excerpt'], 'excerpt')
                if not matches(text, query['terms']):
                    skipped['unrelated'] += 1
                    continue
                author, url, _ = identity(dict(channel=query['channel'], author=card['author'], url=card['url']))
                fresh.append(dict(channel=query['channel'], author=author, url=url, published=day.isoformat(),
                                  excerpt=text, observed_at=observed.isoformat(), time_label=card['when']))
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                skipped['invalid_card'] += 1
        stats.append(dict(id=query['id'], status=state, cards=len(cards), matched=len(fresh)-before))
    return fresh, stats, dict(skipped)


def summarize(request, fresh, previous, today):
    pool, ids, texts, retained = defaultdict(list), set(), set(), []
    # Keep a bounded rolling sample so the next run can compare visible posts with earlier finds.
    for row in fresh + previous:
        age = (today-date.fromisoformat(row['published'])).days
        if 0 <= age < 14 and len(retained) < 2000 and add_post(pool, ids, texts, row, age):
            retained.append(row)
    items = []
    for slot in request['posts']:
        item = search(slot, pool, today)
        item['status'] = 'unverified'
        item['reason'] = ('Repeated in the browser sample. Verify sources before using this phrase.'
                          if item['keyword'] else 'No phrase from two distinct recent authors in this sample.')
        items.append(item)
    return retained, items


def approve(base, current, review, plan, today, product):
    if (current['plan_id'] != plan['plan_id'] or review['snapshot'] != digest(current)
            or not isinstance(review['accept'], list) or not review['accept']):
        raise ValueError('Review a current snapshot and select verified links')
    candidates = {row['url']: row for row in current['candidates']}
    path = base/'observations.json'
    rows = read(path, [])
    collect(rows, product, today)
    existing = {(r['channel'], identity(r)[2]) for r in rows if r.get('placement') == 'organic'}
    additions = []
    for item in review['accept']:
        row = candidates[item['url']]
        if (item['market'] != product['market'] or item['language'] != product['language']
                or item['placement'] != 'organic' or item['original'] is not True):
            raise ValueError('Verify the original, market, language and organic placement')
        key = row['channel'], identity(row)[2]
        if key not in existing:
            additions.append(dict(row, market=item['market'], language=item['language'], placement='organic',
                                  verification=field(item['basis'], 'verification basis')))
            existing.add(key)
    if additions:
        collect(rows+additions, product, today)
        if read(path, []) != rows:
            raise ValueError('The sample changed during review. Retry.')
        save(path, rows+additions)
    return len(additions)


def run(root, name, action, login=False, copy_links=False, now=None):
    today = (now or datetime.now(UTC)).date()
    base = private_dir(root/'posts')
    batch = base/identifier(name)
    if not batch.is_dir() or batch.resolve() != batch:
        raise ValueError('Run posts init first and keep batches local')
    product, request = read(root/'product.json'), read(batch/'request.json')
    plan = plan_for(product, request, name, today)
    folder = private_dir(batch/'browser')
    latest, preview = folder/'latest.json', folder/'index.html'
    source = folder/'capture.json'
    if action == 'plan':
        save(folder/'plan.json', plan)
        return dict(plan, capture=str(source))
    if action == 'review':
        current = read(latest)
        if not current:
            raise ValueError('No browser sample to review')
        review = read(folder/('review-'+digest(current)[:16]+'.json'))
        fd = os.open(base/'.browser.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'r+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            added = approve(base, current, review, plan, today, product)
        return dict(added=added, research=posts(root, 'research', name, today=today))
    if action == 'public':
        from .native import scan
        capture = scan(plan, login, copy_links)
    elif action == 'capture':
        if source.is_symlink() or not source.is_file() or source.stat().st_size > 2_000_000:
            raise ValueError('Use a small local browser/capture.json')
        capture = read(source)
    else:
        raise ValueError('Select a browser action')
    if read(root/'product.json') != product or read(batch/'request.json') != request:
        raise ValueError('The brief changed during the search. Retry.')
    now = now or datetime.now(UTC)
    if now.date() != today:
        raise ValueError('UTC day changed. Refresh the search plan.')
    fresh, stats, skipped = inspect_capture(plan, capture, now)
    prior = read(latest, {})
    scope = digest([product['name'], product['market'], product['language'], name, request['posts']])
    previous = prior.get('candidates', []) if prior.get('scope') == scope else []
    retained, items = summarize(request, fresh, previous, today)
    fresh_ids = {(r['channel'], identity(r)[2]) for r in fresh}
    hits = sum((r['channel'], identity(r)[2]) in fresh_ids for r in retained)
    if len(fresh) > hits:
        skipped['duplicate'] = len(fresh)-hits
    incomplete = any(s['status'] not in ('read', 'no_results') for s in stats)
    status = ('partial' if hits else 'access_or_layout_issue') if incomplete else ('leads' if hits else 'no_matches')
    report = dict(scope=scope, date=plan['date'], plan_id=plan['plan_id'], status=status, hits=hits,
                  searches=stats, excluded=skipped, candidates=retained, posts=items)
    review = folder/('review-'+digest(report)[:16]+'.json')
    if not review.exists() and not review.is_symlink():
        save(review, dict(snapshot=digest(report), accept=[]))
    save(latest, report)
    save(preview, page(product, report, browser=True))
    return dict(status=status, hits=hits, searches=stats, excluded=skipped, report=str(latest),
                preview=str(preview), review=str(review), research=posts(root, 'research', name, today=today))


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('name')
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ('plan', 'public', 'capture', 'review'):
        modes.add_argument('--'+mode, action='store_const', const=mode, dest='action')
    parser.add_argument('--login', action='store_true')
    parser.add_argument('--copy-links', action='store_true')
    args = parser.parse_args()
    if args.action != 'public':
        if args.login or args.copy_links:
            parser.error('Browser interaction requires --public')
        sys.addaudithook(offline)
    try:
        print(json.dumps(run(args.root, args.name, args.action, args.login, args.copy_links),
                         ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, ImportError, RuntimeError) as exc:
        sys.exit('Browser search: ' + str(exc))
