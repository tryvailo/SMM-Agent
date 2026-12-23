"""Bounded local CTA revisions for a single verified advertising take."""
from copy import deepcopy
import re

from production import audience
from trends.collect import read
from trends.__main__ import save
from .__main__ import private_dir
from .brief import clean
from .scripts import checksum, fingerprint, media

TARGET = audience.REVIEW_THRESHOLD
LIMIT = 3


def verified(cut, folder, report):
    """Validate a saved campaign audit, including held cuts used as controls."""
    try:
        paths = audience.evidence_files(cut, folder)
        return (cut.resolve() == cut and report['version'] == audience.VERSION
                and report['mode'] == 'sales' and isinstance(report['blockers'], list)
                and type(report['passed']) is bool
                and audience.score(report['criteria'], report['blockers']) == (report['score'], report['passed'])
                and all(p.is_file() and not p.is_symlink() for p in paths)
                and report['hashes'] == {p.name: checksum(p) for p in paths}
                and read(cut/'timeline.json')['sha256'] == report['hashes']['video.mp4'])
    except (KeyError, TypeError, ValueError, OSError):
        return False


def eligible(report):
    """A valid general audience pass is necessary but insufficient for campaign ads."""
    return (report['passed'] and not report['blockers'] and report['score'] >= TARGET
            and report['criteria']['click']['score'] >= TARGET)


def baseline(folder, home, package, data, entry, voice, source):
    _, variant, layout = entry
    name = variant['id']
    if not isinstance(source, str) or not re.fullmatch(re.escape(name) + '-[a-f0-9]{20}', source):
        raise ValueError('Select the original cut for this take')
    cut = home/'cuts'/source
    if cut.resolve() != cut or not cut.is_dir():
        raise ValueError('Missing or unsafe source cut')
    origin = read(cut/'inputs.json')
    timeline = read(cut/'timeline.json')
    report = read(cut/'audience.json')
    expected = dict(package=package, revision=data['revision'], campaign=home.name,
                    variant=name, layout=layout, voice=voice, script=variant)
    if (origin != expected or not timeline or timeline['variant'] != name or
            timeline['package'] != package or timeline['brief_sha256'] != checksum(home/'scripts'/package/'briefs.json')
            or source != name+'-'+fingerprint([origin, timeline['sha256']])):
        raise ValueError('Source does not match this script, layout or voice')
    if not verified(cut, folder, report):
        raise ValueError('Missing, stale or inconsistent source audit')
    return outcome(cut, name, timeline['frames']/timeline['fps'], report)


def outcome(cut, name, seconds, report):
    click = report['criteria']['click']
    ready = eligible(report)
    return dict(variant=name, video=str(cut/'video.mp4'), seconds=seconds,
                status='ready_for_review' if ready else 'held', score=report['score'],
                blockers=report['blockers'], audit=str(cut/'audience.json'),
                click=click['score'], feedback=click['note'])


def proposals(card, destination):
    fields = ('action','benefit','moment','spoken_destination')
    required = {'source', *fields}
    optional = {'offer', 'qualifier', 'device', 'control', 'control_sha256', 'test_title'}
    if not required <= set(card) <= required | optional:
        raise ValueError('Expected source, action, benefit, moment and spoken_destination')
    if ('control' in card) != ('control_sha256' in card):
        raise ValueError('Supply the landing control and its SHA-256 together')
    for key in set(card)-{'source','control','control_sha256'}:
        value = clean(card[key],key)
        if value != card[key] or not value.isprintable() or len(value) > (48 if key=='qualifier' else 31):
            raise ValueError('Use short phrases without surrounding whitespace')
    action, benefit, moment, address = (card[k] for k in fields)
    # Allow pronunciation spacing and "dot" while keeping the visible domain locked.
    spoken = re.sub(r'\bdot\b', '.', address.lower()).replace(' ', '')
    if spoken != destination.lower() or not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+', spoken):
        raise ValueError('Use short phrases and the verified destination domain')
    # Use the demo outcome as a concrete task, even when an incentive is available.
    task = [benefit, moment+'.']
    action_line = [action, 'at '+address+'.']
    site_step = ['Visit '+address+'.', action+'.']
    incentive = [card['offer'].rstrip('.')+'.'] if 'offer' in card else []
    if 'test_title' in card and set(card) & {'device','control','offer'}:
        raise ValueError('Use a short test on its own closing card')
    if 'device' in card:
        # Guide the viewer through the actual landing page and the first useful task.
        device = card['device']
        site_step = ['On '+device+', open', address+'.', action+'.']
        return {
            'destination': site_step + task,
            'benefit': task + site_step,
            'action': [action, 'at '+address, 'on '+device+'.'] + (incentive or task),
        }
    return {
        'action': action_line + (incentive or task),
        'destination': site_step + (incentive or task),
        'benefit': task + site_step,
    }


def choose(options, feedback):
    # The note only selects a predefined structure. Never narrate the review itself.
    route = (r'miss(?:ed)? (?:the )?(?:link|url|address)|too late|specific next step|'
             r'пропущ|упущ|мельк|позд|следующ.*шаг')
    if re.search(route, feedback, re.I):
        order = ('destination', 'benefit', 'action')
    elif re.search(r'passive|benefit|motiv|пассив|выгод|мотив|польз', feedback, re.I):
        order = ('benefit', 'action', 'destination')
    else:
        order = ('action', 'benefit', 'destination')
    return next(key for key in order if key in options)


def revise(data, entry, card, phrases):
    # Keep the variant shared with the working package for plan(), never the original.
    draft, selected = deepcopy((data, entry))
    _, variant, cfg = selected
    block = variant['blocks'][-1]
    shot = cfg['scenes'][-1]
    if block['track'] != 'VO' or shot['layout'] != 'cta':
        raise ValueError('Expected a narrated closing scene')
    # Introduce the address while the result is visible, before the spoken invitation.
    if len(cfg['scenes'])>1:
        cfg['scenes'][-2]['show_destination'] = True
    moment = card['moment']
    block.update(spoken=' '.join(phrases), overlay=cfg['destination'], action=card['action'])
    shot.pop('split', None)
    shot.update(headline=moment[0].upper()+moment[1:], lines=[card['benefit']],
                button=card['action'], address=cfg['destination'], phrases=phrases)
    if 'test_title' in card:
        shot.update(headline=card['test_title'],label=card['action'],
                    lines=[card['benefit'],moment[0].upper()+moment[1:]])
    if 'offer' in card:
        shot.update(label=card['benefit'], lines=[card['offer']])
    if 'device' in card:
        shot.update(label='1. Open on '+card['device'], button='2. '+card['action'],
                    headline=card['benefit'], lines=[card.get('offer',shot['headline'])])
    if 'control' in card:
        if 'device' in card:
            shot['label'] = 'Open on '+card['device']
        shot['control'] = card['control']
        cfg['files'][card['control']] = card['control_sha256']
    if 'qualifier' in card:
        shot['qualifier'] = card['qualifier']
    return draft, selected


def improve(folder, home, package, data, entry, voice, limit, render):
    if type(limit) is not int or not 1 <= limit <= LIMIT:
        raise ValueError('Choose 1 to 3 CTA attempts')
    config = read(home/'ad-cta.json')
    name = entry[1]['id']
    if (not isinstance(config,dict) or config.get('product') != data['name']
            or config.get('package') != package or not isinstance(config.get('stories'),dict)
            or not isinstance(config['stories'].get(name),dict)):
        raise ValueError('Supply ad-cta.json for the selected product, package and take')
    card = config['stories'][name]
    current = baseline(folder, home, package, data, entry, voice, card['source'])
    history = [dict(current, strategy='original')]
    options = proposals(card, entry[2]['destination'])
    if 'control' in card and checksum(media(folder,card['control'])) != card['control_sha256']:
        raise ValueError('Landing control image changed')
    while True:
        if current.get('error'):
            reason = 'audit_unavailable'
        elif current['blockers']:
            reason = 'blocked'
        elif current['click'] >= TARGET:
            reason = 'passed' if current['status']=='ready_for_review' else 'overall_below_target'
        elif len(history)>limit:
            reason = 'attempt_limit'
        else:
            strategy = choose(options, current['feedback'])
            phrases = options.pop(strategy)
            draft, selected = revise(data, entry, card, phrases)
            current = render(folder, home, package, draft, selected, voice,
                             revision=dict(source=card['source'], strategy=strategy))
            history.append(dict(current, strategy=strategy, spoken=' '.join(phrases)))
            continue
        break
    review = dict(target=TARGET, limit=limit, reason=reason, history=history, published=False)
    path = private_dir(home/'cta-reviews')/(name+'-'+fingerprint(review)+'.json')
    save(path, review)
    return dict(current, attempts=len(history)-1, reason=reason, review=str(path))
