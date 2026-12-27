"""Private per-workspace decisions and threshold crossings for the offline review."""
from datetime import datetime, timedelta
from hashlib import sha256
import re

from .alerts import crossing, growth
from .momentum import project
from .storage import read, save

DECISIONS = ('save','snooze','hide','reset')


def report_id(dest, key, profile):
    root = dest/'analysis'
    if not root.exists() or root.is_symlink() or not re.fullmatch(r'(tiktok|reels):[A-Za-z0-9_-]+',key):
        return None
    from campaign.scripts import fingerprint
    try:
        pointer = read(root/(key.replace(':','-')+'.json'),{})
        code = pointer.get('report')
        if not isinstance(code,str) or not re.fullmatch('[0-9a-f]{20}',code):
            return None
        path = root/code
        if path.is_symlink() or (path/'index.html').is_symlink() or not (path/'index.html').is_file():
            return None
        item = read(path/'analysis.json',{})
        if (fingerprint(item)==code and item.get('post')==key and item.get('product')==profile['name']
                and item.get('market')==profile.get('market')):
            return code
    except (AttributeError,OSError,ValueError):
        return None


def update(dest, profile, posts, rows, index, stats, now, review=None, decision=None):
    identity = [profile['name'],profile.get('market'),stats.get('library_scope')]
    scope = sha256(repr(identity).encode()).hexdigest()[:20]
    path = dest/('radar-'+scope+'.json')
    state = read(path, dict(posts={}, history=[]))
    signals = state['posts']
    saved = []
    cards, formats = [], []
    fresh = insufficient = checked = 0
    eligible = set()
    by_id = {(r['platform'],r['id']):r for r in rows}
    for p in posts:
        if not p['brand'] or p['type']!='video' or p['placement']=='paid':
            continue
        net, code = p['platform'],p['id']
        key = net+':'+code
        eligible.add(key)
        item = signals.setdefault(key, {})
        if key == review:
            if decision not in DECISIONS:
                raise ValueError('Choose save, snooze, hide or reset')
            item['decision'] = None if decision=='reset' else decision
            item['until'] = (now+timedelta(days=1)).isoformat() if decision=='snooze' else None
        if item.get('until') and now >= datetime.fromisoformat(item['until']):
            item.update(decision=None, until=None)
        if item.get('decision') == 'save':
            saved.append(dict(key=key, platform=net, creator=p['creator'], url=p['url']))
        if p['start'] and p['start'] < now-timedelta(days=7):
            continue
        g = growth(p,now)
        if not g:
            insufficient += 1
            continue
        checked += 1
        crossed = crossing(item,g)
        if not g['accelerating']:
            continue
        muted = item.get('decision') in ('hide','snooze')
        if crossed and not muted:
            fresh += 1
            state['history'].append(dict(key=key, at=g['times'][-1], ratio=g['ratio']))
        row = by_id[net,code]
        cards.append(dict(key=key, platform=net, creator=p['creator'], url=p['url'],
                          published=row['published'], age_hours=round((max(p['samples'])-p['start']).total_seconds()/3600,1),
                          placement=p['placement'], score=row['score'], confidence=row['confidence'],
                          growth=g, new=crossed and not muted, decision=item.get('decision'), until=item.get('until')))
    if review not in eligible and (review is not None or decision is not None):
        raise ValueError('Select a current in-scope video using platform:id')
    for net in ('tiktok','reels'):
        for group in project(posts,stats,rows,index,net,now)['formats']:
            if group['status']!='archive':
                formats.append(dict(platform=net, **{k:v for k,v in group.items() if k!='references'}))
    for entry in cards+saved:
        entry['analysis'] = report_id(dest,entry['key'],profile)
    cards.sort(key=lambda c:(not c['new'], -c['growth']['after'], c['key']))
    state['history'] = sorted((r for r in state['history'] if r['key'] in eligible),
                              key=lambda r:r['at'], reverse=True)[:100]
    state['posts'] = {k:v for k,v in signals.items() if k in eligible and v}
    save(path,state)
    return dict(as_of=now.date().isoformat(), cards=cards, saved=saved, formats=formats, new=fresh,
                history=state['history'], insufficient=insufficient, checked=checked)
