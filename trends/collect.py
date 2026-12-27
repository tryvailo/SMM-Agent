"""Normalize local observations. Only the product can authorize a creator or a brand link."""
import json
import re
from collections import Counter
from datetime import datetime, timedelta

from ci.collect import post_url
from ops.schedule import runtime, watch_home

from .openoutlier import import_library
from .storage import UTC, database, instant, read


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


def collect(folder, library, now, discovery=(), text_index=None, *, remember=False):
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
        # Return None for a rejected row, () for metadata only, or a dated counter.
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
        if source == 'library':
            p['promotion_flags'] = row['promotion_flags']
        if text_index is not None:
            text = row.get('caption') or row.get('cue')
            if isinstance(text, str) and text.strip():
                if source != 'library' or key not in text_index:
                    text_index[key] = (source, text[:1800])
        placement = row.get('placement')
        if placement == 'paid' or (primary and placement == 'organic' and p['placement'] != 'paid'):
            p['placement'] = placement
        metric = 'comments' if p['type'] == 'carousel' else 'views'
        value = row.get(metric)
        if when is None or type(value) is not int or value < 0:
            return ()
        provider = str(row.get('provider') or source)
        if when in p['samples']:
            stats['duplicate_samples'] += 1
            if p['samples'][when][0] != value:
                stats['conflicts'] += 1
                p.setdefault('disputed', set()).add(when)
            return ()
        p['samples'][when] = (value, provider)
        p['providers'].add(provider)
        if when != last:
            p['imprecise'].add(when)
            return ()
        return when, value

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
        import_library(folder, library, profile, allowed, stats, add, remember)
    # Discovery is a separate read-only projection. A new handle cannot assign a brand.
    for row in discovery:
        add(dict(row,brand=None,placement='paid' if row.get('placement')=='paid' else 'unknown'),
            'discovery', True)
    stats.update(library_posts=sum('library' in p['sources'] for p in posts.values()),
                 accounts=len(allowed), library_new_posts=len(posts)-before,
                 posts=len(posts), samples=sum(len(p['samples']) for p in posts.values()))
    return list(posts.values()), dict(stats)
