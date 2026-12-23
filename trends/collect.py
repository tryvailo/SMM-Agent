"""Normalize local observations. Only the product can authorize a creator or a brand link."""
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone, timedelta

from ci.collect import post_url
from ops.schedule import runtime, watch_home

UTC = timezone.utc


def read(path, default=None):
    if path.is_symlink():
        raise ValueError('Unexpected link: ' + path.name)
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else default


def instant(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, UTC)
    dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if not dt.tzinfo:
        raise ValueError('Measurement timestamps must include timezone')
    return dt.astimezone(UTC)


def bounds(value):
    if not value:
        return None, None
    if isinstance(value, str) and len(value) == 10:
        start = datetime.strptime(value, '%Y-%m-%d').replace(tzinfo=UTC)
        return start, start + timedelta(days=1)
    dt = instant(value)
    return dt, dt


def account(row):
    net = row.get('platform') or 'tiktok'
    handle = (row.get('creator') or '').lower().lstrip('@')
    if net == 'instagram':
        net = 'reels'
    if net not in ('reels', 'tiktok') or not re.fullmatch(r'[\w.-]{1,80}', handle, re.ASCII):
        raise ValueError('Invalid account')
    return net, handle


def database(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError('Expected a local SQLite file')
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA trusted_schema=OFF')
    db.execute('BEGIN')
    return closing(db)


def library_rows(path, allowed):
    with database(path) as db:
        for net, handle in sorted(allowed):
            owner = ('tt/' if net == 'tiktok' else '') + handle
            for code, data, taken in db.execute(
                    'SELECT code,data,taken_at FROM posts WHERE account_id=? ORDER BY code', (owner,)):
                raw = json.loads(data)
                if raw.get('owner', owner) != owner or raw.get('type') not in ('video', 'reel', 'carousel', 'sidecar'):
                    continue
                published = taken or raw.get('takenAt')
                if published and instant(published).time() == datetime.min.time():
                    # Older imports encode date-only publication as midnight.
                    published = instant(published).date().isoformat()
                row = dict(id=str(code), platform=net, creator=handle, url=raw.get('url'),
                           published=published, type=raw['type'], provider='OpenOutlier')
                if raw.get('seenAt'):
                    yield dict(row, measured=raw['seenAt'], views=raw.get('views'), comments=raw.get('comments'))
                for seen, views, comments in db.execute(
                        'SELECT seen_at,views,comments FROM snapshots WHERE account_id=? AND code=? ORDER BY seen_at',
                        (owner, code)):
                    yield dict(row, measured=seen, views=views, comments=comments)


def collect(folder, library, now, discovery=(), text_index=None):
    profile = read(folder/'product.json')
    intel = read(folder/'intel.json', {})
    if intel and any(intel.get(k) != profile[k] for k in ('name', 'market')):
        raise ValueError('Rebuild research for this product')
    config = read(folder/'trend-sources.json', {})
    watch = read(folder/'discovery.json', {}).get('watch', [])
    allowed = {account(row) for row in watch + config.get('accounts', [])}
    official = {account(row): row['brand'] for row in config.get('accounts', [])
                if row.get('official') is True and row.get('brand')}
    posts = {}
    stats = Counter()

    def add(row, source, primary=False):
        stats[source + '_rows'] += 1
        try:
            net, handle = account(row)
            if not primary and (net, handle) not in allowed:
                stats['outside_scope'] += 1
                return
            platform, code, url = post_url(row.get('url') or '')
            if net != platform or str(row.get('id', code)) != code or (
                    net == 'tiktok' and '/@' + handle + '/' not in url.lower()):
                raise ValueError()
            start, end = bounds(row.get('published'))
            when, last = bounds(row.get('measured'))
            if (when and when > now) or (start and start > (when or now)):
                raise ValueError()
        except (ValueError, OverflowError, OSError, TypeError, AttributeError):
            stats['invalid'] += 1
            return
        key = (net, code)
        category = 'carousel' if row.get('type') in ('carousel', 'sidecar') else 'video'
        if key in posts and posts[key]['creator'] != handle:
            stats['conflicts'] += 1
            return
        if key in posts and row.get('type') and posts[key]['type'] != category:
            stats['conflicts'] += 1
            return
        if primary:
            allowed.add((net, handle))
        p = posts.setdefault(key, dict(id=code, platform=net, creator=handle, url=url, type=category,
                                       brand=None, placement='unknown', start=start, end=end,
                                       sources=[], samples={}, imprecise=set(), providers=set()))
        if source not in p['sources']:
            p['sources'].append(source)
        if p['start'] and when and when < p['start']:
            stats['invalid'] += 1
            return
        if not p['start'] or (source in ('manual','watcher') and start and start == end
                              and p['start'] <= start < p['end']):
            p.update(start=start, end=end)
        if primary and row.get('brand'):
            p['brand'] = row['brand']
        elif not p['brand'] and source == 'library':
            p['brand'] = official.get((net, handle))
        if text_index is not None:
            text = row.get('caption') or row.get('cue')
            if isinstance(text, str) and text.strip():
                text_index[key] = (source, text[:1800])
        placement = row.get('placement')
        if placement == 'paid' or (primary and placement == 'organic' and p['placement'] != 'paid'):
            p['placement'] = placement
        metric = 'comments' if p['type'] == 'carousel' else 'views'
        value = row.get(metric)
        if when is None or type(value) is not int or value < 0:
            return
        provider = str(row.get('provider') or source)
        if when in p['samples']:
            stats['duplicate_samples'] += 1
            if p['samples'][when][0] != value:
                stats['conflicts'] += 1
            return
        p['samples'][when] = (value, provider)
        p['providers'].add(provider)
        if when != last:
            p['imprecise'].add(when)

    for row in intel.get('videos', []):
        add(row, 'intel', True)
    for row in config.get('posts', []):
        add(row, 'manual', True)
    for rows in read(folder/'profiles.json', {}).values():
        for row in rows:
            add(row, 'profiles')
    metrics = folder/'metrics'
    if metrics.is_symlink():
        if metrics.resolve() != runtime(folder)/'input'/'metrics':
            raise ValueError('Unexpected metrics link')
        metrics = metrics.resolve()
    # A first campaign review can create the placement ledger before any scan.
    use_export = True
    if (metrics/'metrics.sqlite').exists():
        with database(metrics/'metrics.sqlite') as db:
            for payload, in db.execute('SELECT payload FROM readings ORDER BY measured'):
                use_export = False
                add(json.loads(payload), 'monitor')
    if use_export:
        for row in read(metrics/'monitor.json', []):
            add(row, 'monitor')
    if (folder/'history.sqlite').exists():
        with database(folder/'history.sqlite') as db:
            for net, code, url, handle, ts, views, comments in db.execute(
                    'SELECT i.platform,i.id,i.url,i.channel,s.ts,s.views,s.comments '
                    'FROM items i JOIN snapshots s ON i.key=s.key ORDER BY s.ts'):
                platform = 'reels' if net=='instagram' else net
                if (platform, code) in posts:
                    add(dict(platform=platform, id=code, creator=handle, url=url,
                             measured=ts, views=views, comments=comments), 'history')
    # The continuous worker holds no product assets and never calls this offline stage.
    watch_root = watch_home(folder)
    observations = watch_root/'watch.sqlite'
    if observations.exists():
        if watch_root.resolve() != watch_root:
            raise ValueError('Unexpected watcher link')
        settings = read(watch_root/'config.json')
        targets = {account(t) for t in settings['targets']}
        with database(observations) as db:
            if db.execute('SELECT * FROM identity').fetchone() != (profile['name'], profile.get('market','')):
                raise ValueError('Wrong watcher workspace')
            for payload, in db.execute('SELECT payload FROM samples ORDER BY measured'):
                row = json.loads(payload)
                if account(row) in targets:
                    add(row, 'watcher', True)
    before = len(posts)
    if library:
        for row in library_rows(library, allowed):
            add(row, 'library')
    # Discovery is a separate read-only projection. A new handle cannot assign a brand.
    for row in discovery:
        add(dict(row,brand=None,placement='paid' if row.get('placement')=='paid' else 'unknown'),
            'discovery', True)
    stats.update(library_posts=sum('library' in p['sources'] for p in posts.values()),
                 accounts=len(allowed), library_new_posts=len(posts)-before,
                 posts=len(posts), samples=sum(len(p['samples']) for p in posts.values()))
    return list(posts.values()), dict(stats)
