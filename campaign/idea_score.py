"""Pre-script review. Editorial judgments are explicit. Research support is calculated."""
from collections import Counter
from datetime import date
from hashlib import sha256
import json

from trends.collect import read
from .brief import clean
from .router import COMPARISON_CHECK

WEIGHTS = dict(problem=20, hook=20, value=15, proof=15, motivation=15, research=10, feasibility=5)
THRESHOLD = 8
ACTIONS = dict(unassessed='complete_assessment', verify='verify_sources',
               rework='revise_idea', shortlist='request_owner_selection')


def review_template(brief, plan):
    shared = {k:v for k,v in brief.items() if k != 'assignments'}
    cards = []
    for s in plan['slots']:
        fields = {k:s.get(k) for k in ('slot','topic','angle','competitor','proof','format')}
        raw = json.dumps([shared, fields], sort_keys=True).encode()
        cards.append(dict(slot=s['slot'], key=sha256(raw).hexdigest()[:20], angle=s.get('angle'),
                          support='', verified=False, improvement='',
                          ratings={k:[None,''] for k in WEIGHTS if k != 'research'}))
        if s.get('competitor'):
            cards[-1]['comparison'] = dict(date='', conditions='', product_source='', competitor_source='')
    return dict(product=brief['product'], market=brief['market'], cards=cards)


def assessment(card, as_of):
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
    if any(comparison.values()):
        pair = {k:clean(comparison.get(k),k) for k in ('date','conditions','product_source','competitor_source')}
        if date.fromisoformat(pair['date']) > date.fromisoformat(as_of):
            raise ValueError('Comparison evidence cannot be dated in the future')
        if pair['product_source'] == pair['competitor_source']:
            raise ValueError('Identify separate evidence for each side')
    return dict(comparison=pair, ratings=result, support=clean(card['support'],'support'), verified=card['verified'],
                improvement=clean(card['improvement'],'improvement'))


def evaluate(slot, target, evidence, review):
    blockers = list(target['missing'])
    if not slot.get('angle'):
        blockers.append('Write a specific angle before scoring.')
    if not slot.get('proof'):
        blockers.append('Identify the proposed product proof.')
    if review is None:
        return dict(decision='unassessed', score=None, blockers=blockers, ratings={})
    ratings = dict(review['ratings'], research={k:evidence[k] for k in ('points','reason')})
    score = sum(ratings[k]['points'] * weight for k,weight in WEIGHTS.items()) / 100
    if review['verified'] and review.get('comparison') and COMPARISON_CHECK in blockers:
        blockers.remove(COMPARISON_CHECK)
    if not review['verified']:
        blockers.append('Verify the central claim and the supporting material.')
    decision = 'verify' if blockers else 'shortlist' if score >= THRESHOLD else 'rework'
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
        reviews[n] = assessment(card, plan['as_of'])

    for item in ads['ideas']:
        n = item['slot']
        slot = plan['slots'][n-1]
        target = next(t for t in slot['targets'] if t['channel']==item['channel'])
        item.update(evaluate(slot,target,item['evidence'],reviews.get(n)))
        item['next_action'] = ACTIONS[item['decision']]
        if item['decision'] != 'unassessed':
            target.update(missing=item['blockers'], state='needs_evidence' if item['blockers'] else item['decision'])
    ranked = sorted((i for i in ads['ideas'] if i['decision']=='shortlist'),
                    key=lambda i:(-i['score'],i['slot'],i['channel']))
    ads.update(weights=WEIGHTS, threshold=THRESHOLD, stale_slots=stale,
               counts=dict(Counter(i['decision'] for i in ads['ideas'])),
               shortlist=[{k:i[k] for k in ('slot','channel','score')} for i in ranked])
    return template
