"""Separate current acceleration, single-creator leads and older creative references."""
from collections import defaultdict
from datetime import timedelta
import re

from .collect import collect
from .hooks import build
from .score import rank
from .alerts import growth


def mechanism(hook):
    label = ' '.join(str(hook.get(k) or '') for k in ('hook','format')).casefold()
    if re.search(r'вопрос|question|quiz|загад',label):
        return 'question'
    if re.search(r'скетч|sketch|conflict|конфликт|pov|reaction|реакц',label):
        return 'sketch'
    if re.search(r'звон|встреч|situation|suspense|интриг|silent|тревог',label):
        return 'pause'
    if re.search(r'before|after|до и после|сравн|contrast',label):
        return 'contrast'
    if re.search(r'list|список|подборк',label):
        return 'list'
    return 'demo'


def structural(hook):
    """Automatic editing cues from a local frame scan, never inferred speech or subject matter."""
    scan = hook['first_3s']
    if not scan:
        return None
    words, changes = scan['words'], scan['changes']
    if words is not None and words >= 10:
        label,device = 'Text-led opening','question'
    elif len(changes) >= 2:
        label,device = 'Fast visual changes','contrast'
    elif words is not None and words < 4 and not changes:
        label,device = 'Steady low-text opening','pause'
    else:
        return None
    return dict(hook,format=label,hook=label,evidence='structure',level='First three seconds · local scan',
                opening=f"{len(changes)} detected visual changes. Median word count per sample: {words if words is not None else 'unavailable'}.",
                mechanism=device)


def analyze(folder, channel, now, library=None, *, include_creatives=False):
    posts,stats = collect(folder,library,now)
    rows = rank(posts)
    return project(posts, stats, rows, build(folder,rows), channel, now, include_creatives)


def project(posts, stats, rows, indexed, channel, now, include_creatives=False):
    raw = {(p['platform'],p['id']):p for p in posts}
    by_id = {r['id']:r for r in rows if r['platform']==channel}
    groups = defaultdict(list)
    queue = []
    creatives = []
    for h in indexed['hooks']:
        if h['platform'] != channel:
            continue
        r = by_id[h['id']]
        if include_creatives and r['type'] == 'video':
            creatives.append(dict(h, brand=r['brand'], published=r['published'], measured=r['measured'],
                                  views=r['latest'], reason=r['reason'], baseline_ids=r['baseline_ids']))
        if r['type'] != 'video' or r['placement']=='paid':
            continue
        p = raw[channel,r['id']]
        evidence = growth(p,now)
        if not (h['evidence']=='visual' and h['opening'] and h['format']):
            inferred = structural(h)
            queue.append(dict(id=r['id'],url=r['url'],evidence=h['evidence'],
                              published=r['published'],growth=evidence,
                              structure=inferred['format'] if inferred else None))
            if not inferred:
                continue
            h = inferred
        ref = dict(h, brand=r['brand'], published=r['published'], views=r['latest'],
                   growth=evidence, mechanism=h.get('mechanism') or mechanism(h))
        groups[(h['format'].strip().casefold(),r['placement'],h['evidence'])].append(ref)

    formats = []
    for (_,placement,evidence), refs in groups.items():
        authors = defaultdict(list)
        for ref in refs:
            if ref['growth']:
                authors[ref['creator']].append(ref['growth'])
        # A creator with several ordinary posts and one hit gets a single vote.
        supporters = sorted(k for k,readings in authors.items()
                            if sum(s['accelerating'] for s in readings)>len(readings)/2)
        status = 'rising' if len(supporters)>=2 else ('lead' if supporters else 'archive')
        def priority(ref):
            g = ref['growth']
            return (bool(g and g['accelerating'] and ref['creator'] in supporters),
                    (g or {}).get('ratio') or 0 if supporters else 0,
                    (ref['score'] or {}).get('ratio',0),ref['published'] or '')
        refs.sort(key=priority,reverse=True)
        if status=='archive' and (refs[0]['score'] or {}).get('ratio',0)<1.5:
            continue
        formats.append(dict(format=refs[0]['format'],placement=placement,status=status,evidence=evidence,
                            supporters=supporters,measurable_authors=len(authors),
                            references=refs))
    formats.sort(key=lambda g:(len(g['supporters']),
                 (g['references'][0]['growth'] or {}).get('ratio') or 0 if g['supporters'] else 0,
                 (g['references'][0]['score'] or {}).get('ratio',0)),reverse=True)
    queue.sort(key=lambda r:(bool(r['growth'] and r['growth']['accelerating']),r['published'] or ''),reverse=True)
    result = dict(channel=channel,as_of=now.date().isoformat(),posts=len(by_id),
                recent_linked=sum(bool(r['brand'] and r['published'] and raw[channel,r['id']]['start']
                                  >= now-timedelta(days=7)) for r in by_id.values()),
                watcher_samples=stats.get('watcher_rows',0),formats=formats,needs_review=queue)
    if include_creatives:
        result['creatives'] = creatives
    return result
