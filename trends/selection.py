"""Local editorial decisions and query yield. Never infer an answer from a view count."""
from collections import Counter
import hashlib
import re
import unicodedata

from .storage import read


def normalize(text):
    return ' '.join(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', text).casefold()))


def term_key(term):
    return ('#' if term.strip().startswith('#') else '') + normalize(term)


def key(hit):
    return hit['platform'] + ':' + hit['id']


def load(path, profile, scope):
    data = read(path, dict(version=1, profile=profile, scope=scope, events=[], searches=[], sources={}))
    if data.get('version') != 1 or data.get('profile') != profile or data.get('scope') != scope:
        raise ValueError('Wrong discovery memory version, product, market or scope')
    return data


def answers(memory):
    active = {}
    for event in memory['events']:
        if event['decision'] == 'reset':
            active.pop(event['key'], None)
        else:
            active[event['key']] = event
    return active


def remember(memory, report):
    """Count distinct text matches, not impressions or assumed acquisition sources."""
    groups = {(net, term_key(t)): set() for net in report['channels']
              for t in report['terms'] + report['related'] if normalize(t)}
    for row in report['hits']:
        uid = key(row)
        source = [row['creator'], row['url']]
        if memory['sources'].setdefault(uid, source) != source:
            raise ValueError('Discovery post changed identity')
        for t in row['terms']:
            groups[row['platform'], term_key(t)].add(uid)
    # Keep zero-result queries. Repeated identical daily scans are idempotent.
    batch = dict(date=report['as_of'], matches=[
        dict(platform=net, term=term, ids=sorted(ids)) for (net, term), ids in sorted(groups.items())
    ])
    if not memory['searches'] or memory['searches'][-1] != batch:
        memory['searches'].append(batch)


def decide(memory, report, uid, decision, reason, cue, now):
    row = next((r for r in report['hits'] if key(r) == uid), None)
    if not row or memory['sources'].get(uid) != [row['creator'], row['url']]:
        raise ValueError('Choose a key from the current discovery report')
    reason = (reason or '').strip()
    cue = (cue or '').strip()
    if decision not in ('yes', 'no', 'reset'):
        raise ValueError('Use yes, no or reset')
    if decision == 'reset':
        if cue or reason or uid not in answers(memory):
            raise ValueError('Reset an active decision without a cue or reason')
    elif not normalize(reason) or len(reason) > 500:
        raise ValueError('Give the owner’s reason in 1–500 characters')
    if cue and (len(cue) > 90 or not normalize(cue) or
                ' ' + normalize(cue) + ' ' not in ' ' + normalize(row['excerpt']) + ' '):
        raise ValueError('Use a short phrase from the displayed excerpt as the cue')
    event = dict(key=uid, decision=decision, reason=reason, cue=cue, excerpt=row['excerpt'])
    if all(answers(memory).get(uid, {}).get(k) == v for k, v in event.items()):
        return
    memory['events'].append(dict(event, at=now.isoformat()))


def yield_by_term(memory):
    """One current vote per post per query. Pending is never a negative."""
    groups = {}
    for batch in memory['searches']:
        for entry in batch['matches']:
            groups.setdefault((entry['platform'], entry['term']), set()).update(entry['ids'])
    votes = answers(memory)
    rows = []
    for (platform, term), ids in groups.items():
        tally = Counter(votes[x]['decision'] for x in ids if x in votes)
        yes, no = tally['yes'], tally['no']
        creators = {memory['sources'][x][0] for x in ids if x in votes}
        n = yes + no
        rows.append(dict(platform=platform, term=term, matched=len(ids), yes=yes, no=no,
                         reviewed_creators=len(creators), pending=len(ids)-n, rate=yes/n if n else None,
                         priority=(yes+1)/(n+2) if n >= 3 and len(creators) >= 2 else 0.5))
    return sorted(rows, key=lambda row: (row['platform'], -row['priority'], row['term']))


def order_queries(terms, channels, stats):
    scores = {(r['platform'], r['term']): r['priority'] for r in stats}
    return {net: sorted(terms, key=lambda t: -scores.get((net, term_key(t)), 0.5)) for net in channels}


def pairs(text):
    words = normalize(text).split()
    return {a + ' ' + b for a, b in zip(words, words[1:]) if len(a) + len(b) >= 7}


def blind_rank(excerpts, votes):
    """Only stable keys, excerpts and prior answers enter this pass. No finder rank or metrics."""
    rules = []
    for uid, vote in votes.items():
        # Never generalize an entire topic from a no. Use only an explicit cue
        # or a phrase repeated in the explanation AND the original example.
        cue = normalize(vote['cue'])
        features = {cue} if cue else pairs(vote['reason']) & pairs(vote['excerpt'])
        if features:
            rules.append((uid, vote['decision'], features))
    queue = []
    for uid, excerpt in excerpts.items():
        if uid in votes:
            continue
        text = ' ' + normalize(excerpt) + ' '
        evidence = []
        for source, direction, features in rules:
            if source.split(':')[0] != uid.split(':')[0]:
                continue
            matched = sorted(f for f in features if ' ' + f + ' ' in text)
            if matched:
                evidence.append(dict(source=source, decision=direction, cues=matched))
        signals = {item['decision'] for item in evidence}
        label = ('mixed' if len(signals) == 2 else 'similar_yes' if 'yes' in signals
                 else 'similar_no' if 'no' in signals else 'unseen')
        queue.append(dict(key=uid, fit=label, evidence=evidence))
    # A neutral tie must not recover the original popularity order.
    order = {'similar_yes': 0, 'mixed': 1, 'unseen': 1, 'similar_no': 2}
    return sorted(queue, key=lambda r: (order[r['fit']], hashlib.sha256(r['key'].encode()).hexdigest()))


def project(memory, report):
    votes = answers(memory)
    stats = yield_by_term(memory)
    excerpts = {key(row): row['excerpt'] for row in report['hits']}
    return dict(scope=memory['scope'], decisions=votes, queue=blind_rank(excerpts, votes),
                queries=stats, next_queries=order_queries(report['terms'], report['channels'], stats))


def blind_packet(report):
    """A separate editor can assess the viewer benefit without the automatic suggestions."""
    votes = report['selection']['decisions']
    return dict(scope=report['selection']['scope'],
                examples=[dict(channel=uid.split(':')[0], excerpt=v['excerpt'],
                               decision=v['decision'], reason=v['reason']) for uid,v in sorted(votes.items())],
                candidates=[dict(key=key(r), excerpt=r['excerpt']) for r in sorted(report['hits'], key=key)
                            if key(r) not in votes])
