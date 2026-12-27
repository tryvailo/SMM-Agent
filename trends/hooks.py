"""Index reviewed evidence and count each creator once within each pattern."""
import re
from collections import Counter, defaultdict
from statistics import median

from .collect import read, account


def opening_signals(folder, code, platform, legacy):
    directory = folder/'production'/'signals'
    if directory.is_symlink() or directory.parent.is_symlink():
        raise ValueError('Unexpected signals link')
    data = read(directory/(platform+'-'+code+'.json'))
    if data is None:
        if not legacy:
            return None
        data = read(directory/(code+'.json'), {})
    frames = [x for x in data.get('ocr', []) if 0 <= x.get('t', -1) < 3]
    cuts = [t for t in data.get('change_seconds', []) if 0 < t < 3]
    if not frames and not cuts:
        return None
    return dict(changes=cuts, words=median(x['words'] for x in frames) if frames else None,
                brand_seen=any(x.get('brand_hits') for x in frames))


def query_terms(folder):
    aliases = read(folder/'trend-sources.json', {}).get('topicTerms', {})
    terms = {}
    for topic in read(folder/'product.json', {}).get('topics', []):
        name = topic['keyword']
        extra = aliases.get(name, [])
        if not isinstance(extra, list) or not all(isinstance(x, str) and x.strip() for x in extra):
            raise ValueError('topicTerms values must be lists of search phrases')
        terms[name] = list(dict.fromkeys([name, *extra]))
    return terms


def build(folder, rows):
    search = query_terms(folder)
    audits = read(folder/'hook-audit.json', {}).get('records', {})
    topics = defaultdict(set)
    for story in read(folder/'direction.json', []):
        for code in story.get('refs', []):
            if story.get('keyword'):
                topics[str(code)].add(story['keyword'])
    counts = Counter(row['id'] for row in rows)
    hooks, patterns = [], defaultdict(lambda: defaultdict(list))
    for row in rows:
        if not row['brand']:
            continue
        code = row['id']
        scoped = row['platform']+':'+code
        legacy = counts[code] == 1
        note = audits.get(scoped, audits.get(code, {}) if legacy else {})
        if note and (account(note) != (row['platform'], row['creator']) or
                     note.get('brand', row['brand']) != row['brand']):
            note = {}
        visual = note.get('visual') is True
        evidence = 'visual' if visual else ('caption' if note else 'unreviewed')
        hook = dict(id=code, platform=row['platform'], creator=row['creator'], url=row['url'],
                    evidence=evidence, level=note.get('level'), hook=note.get('hook') or note.get('kind'),
                    format=note.get('format') or note.get('kind'), topics=sorted(topics[scoped] | (topics[code] if legacy else set())),
                    opening=note.get('scene') if visual else None, lesson=note.get('lesson'),
                    placement=row['placement'], score=row['score'], confidence=row['confidence'])
        text = ' '.join(str(note.get(k) or '') for k in ('caption','scene','hook','kind'))
        hook['matches'] = {name:found for name, terms in search.items()
                           if (found := [t for t in terms if re.search(r'(?<!\w)'+re.escape(t)+r'(?!\w)', text, re.I)])}
        hook['first_3s'] = opening_signals(folder, code, row['platform'], legacy)
        hooks.append(hook)
        if not visual or not row['score'] or not hook['hook']:
            continue
        # Keep single hits and ordinary executions in the denominator.
        for topic in [None] + hook['topics']:
            key = (row['confidence'], row['platform'], row['type'], row['placement'],
                   hook['hook'], hook['format'], topic)
            patterns[key][row['creator']].append(row)
    groups = []
    for key, authors in patterns.items():
        confidence, platform, category, placement, label, style, topic = key
        ratios = {k: median(r['score']['ratio'] for r in v) for k, v in authors.items()}
        supporters = [k for k, v in ratios.items() if v >= 1.5]
        groups.append(dict(platform=platform, type=category, placement=placement, hook=label, format=style,
                           topic=topic, confidence=confidence, creators=ratios, supporting=sorted(supporters),
                           median=median(ratios.values()), refs=[r['id'] for rs in authors.values() for r in rs],
                           repeated=len(supporters)>=2, confirmed=confidence=='matched_72h' and len(supporters)>=2))
    groups.sort(key=lambda g: (g['confirmed'], g['repeated'], g['median']), reverse=True)
    return dict(hooks=hooks, patterns=groups, search=search)


def review_window(index, rows, days):
    """Recompute creator support inside the date window, never reuse all-time votes."""
    current = {(r['platform'],r['id']):r for r in rows if r.get('window_days') is not None
               and r['window_days'] <= days and r['type']=='video'}
    candidates = []
    votes = defaultdict(lambda: defaultdict(list))
    for h in index['hooks']:
        row = current.get((h['platform'],h['id']))
        if not row or row['placement']=='paid':
            continue
        topics = sorted((set(h['topics']) & set(index['search'])) | set(h['matches']))
        reason = row['reason']
        score = row['score']
        if not topics:
            reason = 'topic unverified'
        elif h['evidence']!='visual' or not h['opening'] or not h['format']:
            reason = 'review opening'
        elif score:
            reason = 'above baseline' if score['ratio']>=1.5 else 'below threshold'
            for topic in topics:
                key = (topic,h['platform'],h['format'],h['placement'],h['confidence'])
                votes[key][h['creator']].append(score['ratio'])
        candidates.append(dict(platform=h['platform'],id=h['id'],topics=topics,reason=reason))
    repeated = []
    for key, creators in votes.items():
        supporters = sorted(c for c,lifts in creators.items() if median(lifts)>=1.5)
        if len(supporters)>=2:
            repeated.append(dict(zip(('topic','platform','format','placement','confidence'),key),
                                 supporters=supporters))
    return dict(days=days,found=len(current),context=sum(not r['brand'] for r in current.values()),
                candidates=candidates,repeated=repeated)
