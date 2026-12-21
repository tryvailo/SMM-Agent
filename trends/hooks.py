"""Index reviewed evidence and count each creator once within each pattern."""
from collections import defaultdict
from statistics import median

from .collect import read, account


def opening_signals(folder, code):
    directory = folder/'production'/'signals'
    if directory.is_symlink() or directory.parent.is_symlink():
        raise ValueError('Unexpected signals link')
    data = read(directory/(code+'.json'), {})
    frames = [x for x in data.get('ocr', []) if 0 <= x.get('t', -1) < 3]
    cuts = [t for t in data.get('change_seconds', []) if 0 < t < 3]
    if not frames and not cuts:
        return None
    return dict(changes=cuts, words=median(x['words'] for x in frames) if frames else None,
                brand_seen=any(x.get('brand_hits') for x in frames))


def build(folder, rows):
    audits = read(folder/'hook-audit.json', {}).get('records', {})
    topics = defaultdict(set)
    for story in read(folder/'direction.json', []):
        for code in story.get('refs', []):
            if story.get('keyword'):
                topics[str(code)].add(story['keyword'])
    hooks, patterns = [], defaultdict(lambda: defaultdict(list))
    for row in rows:
        if not row['brand']:
            continue
        code = row['id']
        note = audits.get(code, {})
        if note and (account(note) != (row['platform'], row['creator']) or
                     note.get('brand', row['brand']) != row['brand']):
            note = {}
        visual = note.get('visual') is True
        evidence = 'visual' if visual else ('caption' if note else 'unreviewed')
        hook = dict(id=code, platform=row['platform'], creator=row['creator'], url=row['url'],
                    evidence=evidence, level=note.get('level'), hook=note.get('hook') or note.get('kind'),
                    format=note.get('format') or note.get('kind'), topics=sorted(topics[code]),
                    opening=note.get('scene') if visual else None, lesson=note.get('lesson'),
                    placement=row['placement'], score=row['score'], confidence=row['confidence'])
        hook['first_3s'] = opening_signals(folder, code)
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
    return dict(hooks=hooks, patterns=groups)
