"""Screen complete profile feeds independently of editorial preferences and keyword rank."""
from collections import Counter, defaultdict
from datetime import timedelta

from .collect import bounds
from .score import N, compare

DEFAULTS = dict(min_views=5000, min_likes=100, view_lift=3, like_lift=2)


def policy(options):
    if not isinstance(options, dict) or set(options) - set(DEFAULTS):
        raise ValueError('Invalid performance policy')
    rules = dict(DEFAULTS, **options)
    if any(type(x) is not int or x < 2 for x in rules.values()):
        raise ValueError('Use integer performance thresholds of at least two')
    return rules


def precedes(older, newer):
    # A calendar date spans a half-open day. Adjacent dates never overlap.
    start, end = bounds(older['published'])
    later = bounds(newer['published'])[0]
    return end < later or (start < end and end == later)


def screen(rows, now, channels, eligible, options=None, *, days=30):
    """Use only observed counters. Never substitute the next older post for missing metrics."""
    if type(days) is not int or days not in (30, 90):
        raise ValueError('Choose a 30 or 90 day window')
    rules = policy({} if options is None else options)
    seen = {}
    groups = defaultdict(list)
    for row in rows:
        if row['platform'] not in channels or row['provider'] != 'public profile':
            continue
        key = row['platform'], row['id']
        if key in seen:
            if seen[key] != row:
                raise ValueError('Conflicting observations in profile sample')
            continue
        seen[key] = row
        groups[row['platform'], row['creator'], row['placement']].append(row)

    candidates = []
    counts = Counter()
    for (net, creator, placement), group in groups.items():
        dated = [r for r in group if r['published']]
        dated.sort(key=lambda r: bounds(r['published'])[0], reverse=True)
        for i, row in enumerate(dated):
            start, end = bounds(row['published'])
            if start < now - timedelta(days=days) or (net, row['id']) not in eligible:
                continue
            counts[net] += 1
            prior = dated[i+1:i+1+N]
            sample = [row] + prior
            times = [bounds(r['measured'])[0] for r in sample]
            result = dict(key=net+':'+row['id'], platform=net, creator=creator, url=row['url'],
                          published=row['published'], measured=row['measured'], excerpt=row['caption'][:200],
                          placement=placement, coauthor=row.get("coauthor"), baseline_ids=[r['id'] for r in prior],
                          views=row.get('views'), likes=row.get('likes'), comments=row.get('comments'),
                          shares=row.get('shares'), comparisons={})
            if placement in ('paid', 'partner'):
                reason = placement
            elif not times[0] or times[0]-end < timedelta(hours=72):
                reason = 'too_fresh_or_undated'
            elif len(prior) < N or len(group) != len(dated):
                reason = 'incomplete_history'
            elif (not precedes(prior[0], row)
                  or (i > 0 and not precedes(row, dated[i-1]))
                  or (i+1+N < len(dated) and not precedes(dated[i+1+N], prior[-1]))):
                reason = 'ambiguous_order'
            elif (None in times or max(times)-min(times) > timedelta(days=1)
                  or now-min(times) > timedelta(days=7)):
                reason = 'refresh_profile'
            else:
                uncertain = False
                for metric in ('views','likes'):
                    values = [r.get(metric) for r in sample]
                    if all(type(v) is int and v >= 0 for v in values):
                        comparison = compare(values[1:], values[0])
                        if comparison:
                            margins = [r.get(metric+'_margin', 0) for r in sample]
                            if any(margins):
                                high = [v+m for v,m in zip(values[1:],margins[1:])]
                                low = max(0, values[0]-margins[0])
                                floor = compare(high, low)['ratio']
                                comparison.update(approximate=True, lower_ratio=floor)
                                threshold = rules['view_lift' if metric=='views' else 'like_lift']
                                uncertain |= low < rules['min_'+metric] or floor < threshold
                            result['comparisons'][metric] = comparison
                c = result['comparisons']
                if len(c) < 2:
                    reason = 'missing_counter_or_zero_median'
                elif row['views'] < rules['min_views'] or row['likes'] < rules['min_likes']:
                    reason = 'below_minimum_counts'
                elif c['views']['ratio'] < rules['view_lift'] or c['likes']['ratio'] < rules['like_lift']:
                    reason = 'below_relative_lift'
                elif uncertain:
                    reason = 'rounding_uncertainty'
                else:
                    reason = 'breakout_screen'
                    result['baseline'] = [{k:r[k] for k in ('url','published','views','likes','measured')}
                                          for r in prior]
            candidates.append(dict(result, status=reason))

    passed = [r for r in candidates if r['status']=='breakout_screen']
    passed.sort(key=lambda r: (-r['comparisons']['views']['ratio'], -r['likes'], r['key']))
    return dict(as_of=now.isoformat(), days=days, policy=rules, baseline_n=N, profiles=len({k[:2] for k in groups}),
                indexed=len(seen), recent={net:counts[net] for net in channels},
                shortlist=passed, held=[r for r in candidates if r['status']!='breakout_screen'])
