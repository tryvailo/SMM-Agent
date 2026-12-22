"""Validation and timing for private story and quiz review cuts."""
import math
from pathlib import Path

WEIGHTS = dict(interest=25, intrigue=20, payoff=20, visual=15, retell=10, evidence=10)
FORMATS = ('story', 'challenge', 'decade', 'price')
FPS = 30


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, low, high):
    require(type(value) in (int, float) and low <= value <= high, f'Expected {low} to {high}')
    return value


def words(value):
    require(isinstance(value, str) and value.strip() and value.isprintable(), 'Missing or invalid text')
    return value.strip()


def asset(base, name):
    path = (base / words(name)).resolve()
    require(not Path(name).is_absolute() and path.is_relative_to(base.resolve())
            and path.is_file() and path.suffix.lower() in ('.jpg', '.jpeg', '.png'), 'Invalid image')
    return path


def assess(data, profile):
    card = data['idea']
    for key in ('question', 'guess', 'payoff', 'risk', 'fix'):
        words(card[key])
    total = 0
    for key, weight in WEIGHTS.items():
        rating, reason = card['ratings'][key]
        words(reason)
        total += number(rating, 0, 10) * weight
    sources = data['sources']
    require(isinstance(sources, dict) and sources, 'Missing evidence')
    for source in sources.values():
        for key in ('locator', 'claim', 'limits', 'rights', 'credit'):
            words(source[key])
        require(source['rights'] in ('demo', 'review', 'cleared'), 'Unsupported rights')
    ready = all(s.get('verified') is True for s in sources.values())
    decision = 'Draft' if total >= 100 * number(profile['threshold'], 0, 10) else 'Rework'
    return dict(score=round(total / 100, 2), decision=decision if ready else 'Verify')


def validate(data, profile, base):
    require(assess(data, profile)['decision'] == 'Draft', 'Resolve evidence or rework idea first')
    for key in ('name', 'audience', 'language', 'endText'):
        words(profile[key])
    if profile.get('endImage'):
        asset(base, profile['endImage'])
    for key in ('minShot', 'proofHold', 'gap', 'outro', 'cps', 'limit', 'breath'):
        number(profile[key], 0.1, 600)
    require(data['format'] in FORMATS, 'Invalid format')
    catalog = profile['catalog']
    words(catalog['lang'])
    words(catalog['notice'])
    words(catalog['formats'][data['format']])
    for key in ('title', 'post', 'turn', 'resolution'):
        words(data[key])
    require(len(data['openings']) == 2 and len({words(x) for x in data['openings']}) == 2,
            'Supply two distinct openings')
    scenes = data['scenes']
    require(isinstance(scenes, list) and scenes, 'Missing scenes')
    quiz = data['format'] != 'story'
    if quiz:
        require(len(scenes) == 3, 'Expected three rounds')
    else:
        require(len(scenes) >= 3 and any(s.get('proof') is True for s in scenes), 'Missing story proof')
    used = set()
    for scene in scenes:
        ref = words(scene['source'])
        require(ref in data['sources'], 'Missing source')
        used.add(ref)
        source = data['sources'][ref]
        for field in (['title', 'detail', 'reveal'] if quiz else ['title', 'detail']):
            words(scene[field])
        for key in (['speech', 'explain'] if quiz else ['speech']):
            cues = scene[key]
            require(isinstance(cues, list) and cues, 'Missing speech')
            for cue in cues:
                words(cue)
        require(quiz or 'proofImage' not in scene, 'Use image for documentary proof')
        for key in ('image', 'proofImage'):
            if scene.get(key):
                asset(base, scene[key])
        if quiz:
            options = scene['choices']
            require(len(options) == 3 and isinstance(options, list)
                    and len({' '.join(words(x).casefold().split()) for x in options}) == 3,
                    'Need three distinct choices')
            key = scene['answer']
            require(key in ('A', 'B', 'C') and options['ABC'.index(key)] == words(source['answer']),
                    'Key disagrees with source')
            number(profile['wait'][scene['difficulty']], 1, 60)
    require(used == set(data['sources']), 'Unused source')
    require(data['scenes'][0]['speech'][0] in data['openings'], 'Opening does not match script')


def check_times(timeline, profile):
    previous = 0
    for shot in timeline:
        require(shot['start'] == previous < shot['end'], 'Invalid shot boundaries')
        last = previous
        for cue in shot['cues']:
            require(last <= cue['start'] < cue['speechEnd'] <= cue['end'] <= shot['end'],
                    'Speech or caption outside shot')
            last = cue['end']
        if 'timer' in shot:
            require(last <= shot['timer'] < shot['end'], 'Timer overlaps speech or caption')
        previous = shot['end']
    require(previous <= profile['limit'] * FPS, 'Duration exceeds project limit')


def schedule(data, profile, lengths=None):
    """Integer frames. Use estimates for preview and actual samples for final timing."""
    shots = []
    cursor = 0
    index = 0
    quiz = data['format'] != 'story'
    for i, scene in enumerate(data['scenes']):
        for field in (('speech', 'explain') if quiz else ('speech',)):
            reveal = field == 'explain'
            proof = reveal or (not quiz and scene.get('proof'))
            start = cursor
            cues = []
            for line in scene[field]:
                cursor += math.ceil(FPS * (profile['breath'] if cues else 0.4))
                speech = lengths[index] if lengths is not None else math.ceil(FPS * len(line) / 13)
                end = cursor + max(speech, math.ceil(FPS * len(line) / profile['cps']))
                cues.append(dict(start=cursor, speechEnd=cursor+speech, end=end, text=line, index=index))
                index += 1
                cursor = end
            shot = dict(scene=i, reveal=reveal, start=start, cues=cues)
            hold = profile['proofHold'] if proof else profile['minShot']
            if quiz and not reveal:
                shot['timer'] = cursor
                cursor += math.ceil(FPS * profile['wait'][scene['difficulty']])
            else:
                cursor += math.ceil(FPS * (profile['gap'] if reveal else profile['breath']))
            cursor = max(cursor, start + math.ceil(hold * FPS))
            shots.append(dict(shot, end=cursor))
    shots.append(dict(start=cursor, end=cursor+math.ceil(FPS*profile['outro']), cues=[]))
    check_times(shots, profile)
    return shots
