"""Independent within-account comparisons. No extrapolation between time windows."""
from collections import defaultdict
from statistics import median
from itertools import islice

N = 12
HOURS = (6, 24, 48, 72)


def age(p, when):
    return (when - p['end']).total_seconds()/3600 if p['end'] else -1


def checkpoints(p):
    result = {}
    if p['start'] and p['start'] == p['end'] and p['placement'] == 'organic':
        for t in sorted(p['samples']):
            h = int(age(p, t))
            if t not in p['imprecise'] and t not in p.get('disputed', ()) and h in HOURS:
                result.setdefault(h, p['samples'][t][0])
    return result


def velocity(p):
    times = sorted(p['samples'])
    if not times or times[-1] in p['imprecise'] or times[-1] in p.get('disputed', ()):
        return None
    end = times[-1]
    value, provider = p['samples'][end]
    for t in reversed(times[:-1]):
        if t in p.get('disputed', ()):
            return None
        previous, source = p['samples'][t]
        hours = (end - t).total_seconds()/3600
        if source == provider and hours >= 1 and t not in p['imprecise']:
            if value < previous:
                return None
            return dict(per_hour=round((value-previous)/hours, 3), hours=round(hours, 2),
                        delta=value-previous, since=t.isoformat(), provider=provider)
    return None


def tier(ratio):
    return next((str(x)+'x' for x in (10, 5, 2, 1.5) if ratio >= x), 'ordinary')


def compare(values, target):
    if len(values) < N or target is None or any(v is None for v in values):
        return None
    base = median(values)
    if not base:
        return None
    ratio = target/base
    return dict(value=target, median=base, ratio=ratio, tier=tier(ratio))


def evaluate(p, history):
    time = max(p['samples'], default=None)
    prior = list(islice((r for r in history if r['end'] and p['start'] and
                         r['end'] <= p['start'] and r['start'] < p['start']), N))
    row = {k: p[k] for k in ('id','url','platform','creator','brand','type','placement','sources')}
    row.update(metric='comments' if p['type']=='carousel' else 'views',
               published=(p['start'].isoformat() if p['start']==p['end'] else p['start'].date().isoformat())
               if p['start'] else None,
               measured=(time.date().isoformat() if time in p['imprecise'] else time.isoformat()) if time else None,
               latest=p['samples'][time][0] if time else None, providers=sorted(p['providers']),
               velocity=velocity(p), baseline_ids=[r['id'] for r in prior],
               baseline_n=len(prior), checkpoints={}, confidence='none', score=None)
    if p.get('promotion_flags'):
        row['promotion_flags'] = p['promotion_flags']
    if p['placement']=='paid':
        return dict(row, reason='paid')
    if not p['start'] or not time:
        return dict(row, reason='missing_data')
    for h, value in p['checkpoints'].items():
        match = compare([r['checkpoints'].get(h) for r in prior], value)
        if match:
            row['checkpoints'][str(h)] = match
    if '72' in row['checkpoints']:
        return dict(row, confidence='matched_72h', score=row['checkpoints']['72'], reason=None)
    if age(p, time) < 72:
        return dict(row, reason='too_fresh')
    if len(prior) < N:
        return dict(row, reason='short_history')
    values = []
    for r in prior:
        t = max(r['samples'], default=None)
        if t is None or age(r, t) < 72:
            return dict(row, reason='missing_baseline')
        values.append(r['samples'][t][0])
    score = compare(values, row['latest'])
    if not score:
        return dict(row, reason='zero_median')
    return dict(row, confidence='screen', score=score, reason=None)


def rank(posts):
    groups = defaultdict(list)
    for p in posts:
        p['checkpoints'] = checkpoints(p)
        groups[p['platform'], p['creator'], p['type'], p['placement']].append(p)
    rows = []
    for group in groups.values():
        group.sort(key=lambda p: (p['start'] is not None, p['start'], p['id']), reverse=True)
        for i, p in enumerate(group):
            rows.append(evaluate(p, (group[j] for j in range(i+1, len(group)))))
    return sorted(rows, key=lambda r: (not bool(r['brand']), r['confidence']!='matched_72h',
                                       -(r['score'] or {}).get('ratio', -1), r['id']))
