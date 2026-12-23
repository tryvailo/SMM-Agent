"""Offline creative evidence. Keep topic matches, format support and sales distinct."""
from collections import Counter, defaultdict
from datetime import timedelta
from statistics import median

from trends.collect import read, bounds
from trends.hooks import query_terms
from .brief import DIRECTIONS, PROMOTIONAL, clean, items

AD_FORMATS = {fmt for kind in PROMOTIONAL for fmt in DIRECTIONS[kind]}
FIELDS = ('visual_hook', 'spoken_hook', 'promise', 'reveal', 'demonstration', 'cta', 'adaptation')


def observations(folder, brief, records):
    """Only accept notes bound to a known reviewed video. Missing fields stay missing."""
    source = read(folder/'ad-observations.json', {})
    if source == {}:
        return
    if not isinstance(source,dict) or not isinstance(source.get('records'), list):
        raise ValueError('Expected a list of advertising observations')
    if any(source.get(k) != brief[k] for k in ('product', 'market')):
        raise ValueError('Advertising notes belong to a different product or market')
    seen = set()
    for note in source['records']:
        if not isinstance(note,dict):
            raise ValueError('Expected an advertising observation')
        key = clean(note.get('platform'),'platform'), clean(note.get('id'),'id')
        if key in seen:
            raise ValueError('Duplicate advertising observation')
        seen.add(key)
        if key not in records:
            continue
        ref = records[key]
        if (ref['creator'] != note['creator'] or ref['brand'] != note['brand']
                or ref['evidence'] != 'visual'):
            raise ValueError('Check the author, brand and visual evidence for the advertising note')
        ref['treatments'] = items(note['treatments'], 'treatments')
        if not set(ref['treatments']) <= AD_FORMATS:
            raise ValueError('Unknown advertising treatment')
        ref['observations'] = {key: clean(note[key], key) for key in FIELDS if key in note}
        ref['locator'] = clean(note['locator'], 'locator')


def recent(ref, now, days):
    start, _ = bounds(ref['published'])
    return bool(start and now - timedelta(days=days) <= start <= now)


def coverage(refs, now):
    return dict(videos=len(refs), creators=len({r['creator'] for r in refs}),
                visual=sum(r['evidence']=='visual' for r in refs),
                paid=sum(r['placement']=='paid' for r in refs),
                comparable=sum(bool(r['score']) for r in refs),
                matched_72h=sum(r['confidence']=='matched_72h' for r in refs),
                outliers=sum(lift(r) >= 1.5 for r in refs),
                week=sum(recent(r, now, 7) for r in refs),
                month=sum(recent(r, now, 30) for r in refs),
                brands=dict(sorted(Counter(r['brand'] for r in refs).items())))


def lift(ref):
    return (ref['score'] or {}).get('ratio', 0)


def patterns(refs, now, days=None):
    """Vote once per creator. Include ordinary posts in each creator's median."""
    groups = defaultdict(lambda: defaultdict(list))
    for r in refs:
        if (r['evidence']!='visual' or r['placement']=='paid' or not r['score'] or not r['format'] or not r['opening']
                or (days and not recent(r, now, days))):
            continue
        key = (r['format'], r['placement'], r['confidence'])
        groups[key][r['creator']].append(r)
    out = []
    for (name, placement, confidence), creators in groups.items():
        votes = {key:median(lift(r) for r in group) for key,group in creators.items()}
        supporters = sorted(key for key,ratio in votes.items() if ratio >= 1.5)
        if not supporters:
            continue
        pool = [r for group in creators.values() for r in group]
        best = max((r for r in pool if r['creator'] in supporters), key=lift)
        ordinary = min((r for r in pool if lift(r) < 1.5), key=lift, default=None)
        out.append(dict(format=name, placement=placement, confidence=confidence, days=days,
                        supporters=supporters, creator_medians=votes, example=best['id'],
                        counterexample=ordinary['id'] if ordinary else None))
    return sorted(out, key=lambda g:(-len(g['supporters']), g['format']))


def assess_evidence(slot, target, refs, now):
    """Only verified treatment matches may contribute performance votes."""
    topic, fmt = slot['topic'], slot['format']
    pool = [r for r in refs if r['evidence']=='visual' and r['placement'] != 'paid' and r['opening']
            and (not slot.get('competitor') or r['brand'].casefold()==slot['competitor'].casefold())
            and (topic in r['topics'] or any(len(t.split()) >= 2 for t in r['matches'].get(topic, [])))]
    aligned = [r for r in pool if fmt in r['treatments']]
    groups = patterns(aligned, now)
    recent_groups = patterns(aligned, now, 30)
    repeated = next((g for g in recent_groups if len(g['supporters']) >= 2), None)
    if fmt == 'trend_adaptation' and target['references']:
        points, reason = 10, 'Current acceleration for this topic from at least two creators.'
    elif repeated:
        points = 10 if repeated['confidence']=='matched_72h' else 8
        reason = 'Multiple supporting creators in the past 30 days.'
    elif groups:
        points, reason = 6, 'Above-baseline execution without recent replication.'
    elif aligned:
        points, reason = 4, 'Reviewed treatment with insufficient performance support.'
    elif pool:
        points, reason = 2, 'Topic context only. No verified matching treatment.'
    else:
        points, reason = 0, 'No eligible reviewed examples for this topic and channel.'
    selected = repeated or (groups[0] if groups else None)
    examples = [selected['example']] if selected else []
    for r in sorted(pool, key=lambda r:(fmt in r['treatments'],topic in r['topics'],
                                         bool(r['observations']),lift(r)), reverse=True):
        if len(examples) >= 2:
            break
        if r['id'] not in examples and (not selected or r['id'] != selected['counterexample']):
            examples.append(r['id'])
    return dict(points=points, reason=reason, topic_examples=len(pool), aligned=len(aligned),
                examples=examples, pattern=selected)


def analyze_ads(folder, brief, plan, context, now):
    channels = brief['platforms']
    records = {}
    for channel in channels:
        for r in context.get(channel, {}).get('creatives', []):
            name = (r['format'] or '').strip().casefold().replace(' ', '_')
            tags = [name] if r['evidence']=='visual' and name in AD_FORMATS else []
            records[channel,r['id']] = dict(r, treatments=tags, observations={})
    if records:
        observations(folder, brief, records)
    library = {}
    for channel in channels:
        posts = {pid:r for (net,pid),r in records.items() if net == channel}
        refs = list(posts.values())
        library[channel] = dict(coverage=coverage(refs,now), posts=posts,
                                patterns=patterns(refs,now), month=patterns(refs,now,30),
                                week=patterns(refs,now,7))
    ideas = []
    for slot in plan['slots']:
        for target in slot['targets']:
            c = target['channel']
            evidence = assess_evidence(slot,target,library[c]['posts'].values(),now)
            ideas.append(dict(slot=slot['slot'], channel=c, evidence=evidence))
    aliases = query_terms(folder) if context else {}
    return dict(as_of=plan['as_of'], product=brief['product'], market=brief['market'],
                keywords={topic:aliases.get(topic,[topic]) for topic in brief['topics']},
                channels=library, ideas=ideas)
