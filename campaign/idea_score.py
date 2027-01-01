"""Pre-script review. Editorial judgments are explicit. Research support is calculated."""
from collections import Counter
from datetime import date
from hashlib import sha256
import json

from trends.collect import read
from .brief import clean
from . import jtbd
from .router import COMPARISON_CHECK

WEIGHTS = dict(problem=20, hook=20, value=15, proof=15, motivation=15, research=10, feasibility=5)
THRESHOLD = 8
ACTIONS = dict(unassessed='complete_assessment', verify='verify_sources',
               rework='revise_idea', shortlist='request_owner_selection')


PAIR_FIELDS = ('date', 'conditions', 'product_source', 'competitor_source',
               'official_source', 'checked_on', 'tradeoff')


def review_template(brief, plan):
    shared = {k:v for k,v in brief.items() if k != 'assignments'}
    cards = []
    for s in plan['slots']:
        fields = {k:s.get(k) for k in ('slot','topic','angle','competitor','proof','format')}
        for key in ('complaint', 'comparison_max_age_days'):
            if key in s:
                fields[key] = s[key]
        raw = json.dumps([shared, fields], sort_keys=True).encode()
        cards.append(dict(slot=s['slot'], key=sha256(raw).hexdigest()[:20], angle=s.get('angle'),
                          support='', verified=False, improvement='', jtbd=jtbd.template(),
                          ratings={k:[None,''] for k in WEIGHTS if k != 'research'}))
        if s.get('competitor'):
            cards[-1]['comparison'] = dict.fromkeys(PAIR_FIELDS, '')
            cards[-1]['jtbd']['alternative'] = s['competitor']
    return dict(product=brief['product'], market=brief['market'], cards=cards)


def assessment(card, as_of, competitor=None):
    expected = set(WEIGHTS) - {'research'}
    ratings = card['ratings']
    if not isinstance(ratings,dict) or set(ratings) != expected or type(card['verified']) != bool:
        raise ValueError('Check editorial ratings and the verification flag')
    if all(v == [None,''] for v in ratings.values()):
        return None
    result = {}
    for name, pair in ratings.items():
        if (not isinstance(pair,list) or len(pair) != 2 or type(pair[0]) != int
                or not 0 <= pair[0] <= 10):
            raise ValueError('Use whole editorial scores from 0 to 10 and include reasons')
        result[name] = dict(points=pair[0],reason=clean(pair[1],name))
    comparison = card.get('comparison', {})
    if not isinstance(comparison, dict):
        raise ValueError('Expected comparison evidence fields')
    pair = None
    if comparison.keys() - set(PAIR_FIELDS):
        raise ValueError('Unknown comparison evidence field')
    if any(comparison.values()):
        # Keep partial research visible. Only complete independent tests can clear the hold.
        pair = {key: clean(comparison[key], key) if comparison.get(key, '') != '' else ''
                for key in PAIR_FIELDS}
        for key in ('date', 'checked_on'):
            if pair[key]:
                day = date.fromisoformat(pair[key])
                if day.isoformat() != pair[key] or day > date.fromisoformat(as_of):
                    raise ValueError('Use YYYY-MM-DD. Comparison evidence cannot be dated in the future')
    return dict(comparison=pair, jtbd=jtbd.check(card.get('jtbd'), card['support'], card['verified'], as_of, competitor),
                ratings=result, support=clean(card['support'],'support'), verified=card['verified'],
                improvement=clean(card['improvement'],'improvement'))


def comparison_gaps(slot, pair, as_of):
    if not pair:
        return [COMPARISON_CHECK]
    gaps = []
    missing = [key for key in PAIR_FIELDS if not pair.get(key)]
    if missing:
        gaps.append('Complete the comparison evidence for ' + ', '.join(missing) + '.')
    sources = [pair.get(key) for key in ('product_source', 'competitor_source', 'official_source')]
    if 'complaint' in slot:
        sources.append(slot['complaint']['source'])
    locators = [value.casefold() for value in sources if value]
    if len(locators) != len(set(locators)):
        gaps.append('Keep the complaint, official guidance and each test in distinct sources.')
    days = slot.get('comparison_max_age_days')
    if days and not as_of:
        gaps.append('Set the assessment date before checking evidence freshness.')
    elif days:
        for key in ('date', 'checked_on'):
            if pair.get(key) and (date.fromisoformat(as_of) - date.fromisoformat(pair[key])).days > days:
                gaps.append(f'Refresh {key} within the {days}-day comparison window.')
    return gaps


def evaluate(slot, target, evidence, review, as_of=None):
    blockers = list(target['missing'])
    if not slot.get('angle'):
        blockers.append('Write a specific angle before scoring.')
    if not slot.get('proof'):
        blockers.append('Identify the proposed product proof.')
    if review is None:
        return dict(decision='unassessed', score=None, blockers=blockers, ratings={})
    ratings = dict(review['ratings'], research={k:evidence[k] for k in ('points','reason')})
    score = sum(ratings[k]['points'] * weight for k,weight in WEIGHTS.items()) / 100
    if slot.get('competitor') or COMPARISON_CHECK in blockers:
        if COMPARISON_CHECK in blockers:
            blockers.remove(COMPARISON_CHECK)
        blockers.extend(comparison_gaps(slot, review.get('comparison'), as_of))
    if 'complaint' in slot and review['support'].casefold() == slot['complaint']['source'].casefold():
        blockers.append('Show separate product evidence for the reported problem.')
    if not review['verified']:
        blockers.append('Verify the central claim and the supporting material.')
    gate = review['jtbd']
    blockers.extend(gate['blockers'])
    decision = 'verify' if blockers else 'shortlist' if score >= THRESHOLD else 'rework'
    if gate['status'] == 'rework':
        decision = 'rework'
    return dict(review, ratings=ratings, score=score, decision=decision, blockers=blockers)


def score(home, brief, plan, ads):
    template = review_template(brief,plan)
    data = read(home/'ad-review.json', dict(product=brief['product'],market=brief['market'],cards=[]))
    if (not isinstance(data,dict) or not isinstance(data.get('cards'),list)
            or any(data.get(k) != template[k] for k in ('product','market'))):
        raise ValueError('Advertising review must match this product and market')
    reviews = {}
    stale = []
    for card in data['cards']:
        if not isinstance(card,dict):
            raise ValueError('Expected an advertising review card')
        n = card.get('slot')
        if type(n) != int or n in reviews or n in stale or n < 1:
            raise ValueError('Invalid or duplicate review slot')
        if n > len(template['cards']) or card['key'] != template['cards'][n-1]['key']:
            stale.append(n)
            continue
        if card.get('angle') != template['cards'][n-1]['angle']:
            raise ValueError('Change the angle in the campaign request and reassess')
        reviews[n] = assessment(card, plan['as_of'], plan['slots'][n-1].get('competitor'))

    for item in ads['ideas']:
        n = item['slot']
        slot = plan['slots'][n-1]
        target = next(t for t in slot['targets'] if t['channel']==item['channel'])
        item.update(evaluate(slot,target,item['evidence'],reviews.get(n),plan['as_of']))
        item['next_action'] = ACTIONS[item['decision']]
        if item['decision'] != 'unassessed':
            target.update(missing=item['blockers'], state='needs_evidence' if item['decision']=='verify' else item['decision'])
    ranked = sorted((i for i in ads['ideas'] if i['decision']=='shortlist'),
                    key=lambda i:(-i['score'],i['slot'],i['channel']))
    ads.update(weights=WEIGHTS, threshold=THRESHOLD, stale_slots=stale,
               counts=dict(Counter(i['decision'] for i in ads['ideas'])),
               shortlist=[{k:i[k] for k in ('slot','channel','score')} for i in ranked])
    return template
