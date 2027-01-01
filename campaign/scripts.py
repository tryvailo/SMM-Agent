"""Compile owner-selected ad concepts into private, offline A/B script packages."""
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import tempfile
import wave
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from production.build import compile_take
from trends.collect import read
from trends.scripts import chunks, clean as normalized, fits
from .brief import clean
from .report import CHANNEL


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()[:20]


def copy_template(sheet, ads):
    cards = []
    for slot in sheet['cards']:
        n = slot['slot']
        eligible = [i for i in ads['ideas'] if i['slot']==n and i['decision']=='shortlist']
        if not eligible:
            continue
        question, mark, _ = slot['angle'].partition('?')
        first = question+mark if mark and fits(question+mark) else ''
        openings = {i['channel']:dict(hooks=[first,''], shot='', overlay='', rationale='') for i in eligible}
        cards.append(dict(slot=n, key=fingerprint([slot['key'],eligible]), angle=slot['angle'],
                          openings=openings, action=dict(line='',shot='',overlay=''),
                          proof=dict(line='',shot='',overlay=''), result=dict(line='',shot='',overlay=''),
                          assets=[]))
    return dict(product=sheet['product'],market=sheet['market'],cards=cards)


def media(folder, name):
    root = folder/'media'
    path = root/clean(name,'asset')
    if (name!=name.strip() or Path(name).is_absolute() or '..' in path.parts or path.resolve()!=path
            or not path.is_file() or not path.stat().st_size):
        raise ValueError('Use a nonempty local file under the product media directory')
    return path


def checksum(path):
    h = sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda:source.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def excerpt(folder, clip, line):
    if (not isinstance(clip,dict) or set(clip)!={'wav','transcript','row'}
            or type(clip['row'])!=int or clip['row']<0):
        raise ValueError('A clip requires a WAV excerpt, transcript and zero-based row')
    wav = media(folder,clip['wav'])
    rows = read(media(folder,clip['transcript']))
    if (not isinstance(rows,list) or clip['row']>=len(rows)
            or not isinstance(rows[clip['row']],dict)):
        raise ValueError('Missing transcript row')
    row = rows[clip['row']]
    if line != row['text'] or not fits(line):
        raise ValueError('Use the exact short transcript line for the original audio')
    try:
        with wave.open(str(wav),'rb') as track:
            duration = track.getnframes()/track.getframerate()
            track.setpos(max(0,track.getnframes()-1))
            if not track.readframes(1):
                raise ValueError('Incomplete audio excerpt')
    except (wave.Error,EOFError,ZeroDivisionError) as exc:
        raise ValueError('Use a PCM WAV excerpt') from exc
    if (not 0.25 <= duration <= 15 or not 0 <= row['start'] < row['end']
            or not abs(row['end']-row['start']-duration) <= 0.1):
        raise ValueError('The excerpt must match the duration of one transcript row')
    return round(duration,3)


def speaking_time(text):
    return max(len(text.split())/2.55, len(text)/16)


def timing(card, channel, brief, clip_seconds):
    opening = card['openings'][channel]
    hooks = opening['hooks']
    if (not isinstance(hooks,list) or len(hooks)!=2 or not all(fits(h) for h in hooks)
            or not all(normalized(h) for h in hooks)
            or normalized(hooks[0])==normalized(hooks[1]) or max(map(speaking_time,hooks))>3):
        raise ValueError('Supply two distinct spoken hooks that fit the first three seconds')
    scenes = []
    def add(line, cue, duration, track='VO'):
        shot = clean(cue['shot'],'shot')
        overlay = cue.get('overlay','')
        if not isinstance(overlay,str) or (overlay and not fits(overlay)):
            raise ValueError('Use a short on-screen label')
        end = round((scenes[-1][0] if scenes else 0)+duration,3)
        scenes.append([end,shot,overlay,line,track])

    add('hook',opening,max(2,math.ceil(max(map(speaking_time,hooks))*4)/4))
    for part in ('action','proof','result'):
        cue = card[part]
        if part=='proof' and cue.get('line')=='' and not clip_seconds:
            add('',cue,2,'NAT')
            continue
        text = clean(cue['line'],part)
        if part=='proof' and clip_seconds:
            add(text,cue,clip_seconds,'CLIP')
            continue
        for i,line in enumerate(chunks(text)):
            if line in ('hook','cta'):
                raise ValueError('Reserved production token in copy')
            add(line,cue if not i else dict(shot=cue['shot']),max(2,math.ceil(speaking_time(line)*4)/4))
    if not fits(brief['cta']):
        raise ValueError('Shorten the campaign CTA before scripting')
    add('cta',dict(shot='Hold the outcome and show the next step.',overlay=brief['product']),
        max(2.5,math.ceil(speaking_time(brief['cta'])*4)/4))
    if scenes[-1][0]>30:
        raise ValueError('Shorten the script to 30 seconds or less')
    return scenes


def story(folder, brief, slot, review, card):
    channel = review['channel']
    opening = card['openings'][channel]
    if (not isinstance(opening,dict) or set(opening)-{'hooks','shot','overlay','rationale'}
            or any(not isinstance(card[k],dict) or set(card[k])-{'line','shot','overlay'}
                   for k in ('action','proof','result'))):
        raise ValueError('Check the opening and scene objects')
    assets = card['assets']
    if not isinstance(assets,list) or not all(isinstance(a,str) for a in assets):
        raise ValueError('List the approved local assets')
    assets = assets.copy()
    clip = card.get('clip')
    seconds = None
    if clip is not None:
        seconds = excerpt(folder,clip,card['proof']['line'])
        assets.extend([clip['wav'],clip['transcript']])
    if clip is not None and card['proof']['line'] in ('cta','hook'):
        raise ValueError('Reserved production token in clip')
    scenes = timing(card,channel,brief,seconds)
    return dict(slug=f"ad-{slot['slot']:02}-{channel}", name=slot['angle'], slot=slot['slot'],
                keyword=slot['topic'], channel=CHANNEL[channel], format=slot['format'],
                hooks=opening['hooks'], scenes=scenes, refs=[], why=clean(opening['rationale'],'rationale'),
                props=slot['proof'], method=slot['method'], support=review['support'], jtbd=review['jtbd']['answers'],
                comparison=review['comparison'], improvement=review['improvement'],
                **({'complaint': slot['complaint']} if 'complaint' in slot else {}),
                score=review['score'], evidence=review['evidence'], clip=clip,
                assets={name:checksum(media(folder,name)) for name in dict.fromkeys(assets)})


def package(dest, brief, stories, plan):
    from .script_report import render
    files = {}
    def encode(value):
        return (json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
    files['direction.json'] = encode(stories)
    for item in stories:
        item['variants'] = []
        for letter,hook in zip('AB',item['hooks']):
            slug = item['slug']+'-'+letter
            blocks,voice,subs,_ = compile_take(item['scenes'],hook,brief,balance=True)
            files[slug+'.txt'] = voice.encode()
            files[slug+'.srt'] = subs.encode()
            item['variants'].append(dict(id=slug,blocks=blocks))
    model = dict(campaign=dest.parent.name, revision=dest.name, name=brief['product'],
                 status='script_draft', production_allowed=False, timings='estimated',
                 measurement=plan['measurement'], brief={k:v for k,v in brief.items() if k!='assignments'},
                 items=stories)
    files['briefs.json'] = encode(model)
    files['index.html'] = render(model).encode()
    buffer = io.BytesIO()
    with ZipFile(buffer,'w') as archive:
        for name,data in files.items():
            archive.writestr(ZipInfo(name),data,compress_type=ZIP_DEFLATED)
    files['scripts.zip'] = buffer.getvalue()
    root = dest.parent/'scripts'
    if root.is_symlink():
        raise ValueError('Unexpected script directory link')
    root.mkdir(mode=0o700, exist_ok=True)
    out = root/fingerprint({name:sha256(data).hexdigest() for name,data in files.items()})
    if out.is_symlink():
        raise ValueError('Unexpected script revision link')
    if out.exists():
        for name,data in files.items():
            path = out/name
            if path.is_symlink() or not path.is_file() or path.read_bytes()!=data:
                raise ValueError('Script package changed. Restore the original revision.')
    else:
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            for name,data in files.items():
                (Path(tmp)/name).write_bytes(data)
            Path(tmp).rename(out)
    return dict(status=model['status'],revision=dest.name,package=out.name,production_allowed=False,
                report=str(out/'index.html'),kit=str(out/'scripts.zip'),briefs=str(out/'briefs.json'),
                scripts=[dict(id=s['slug'],hooks=s['hooks'],seconds=s['scenes'][-1][0]) for s in stories])


def profile_copy(profile, brief, plan, template):
    """Reuse approved language only where a single product situation maps to one idea."""
    slot = plan['slots'][template['slot']-1]
    if ('complaint' in slot or slot['format'] not in ('product_demo','problem_solution','before_after','feature_demo')
            or brief['language']!=profile['language'] or brief['market']!=profile['market']
            or sum(s['topic']==slot['topic'] for s in plan['slots'])!=1):
        return None
    topic = next((t for t in profile['topics'] if t['keyword']==slot['topic']),None)
    if not topic or topic['proof']!=slot['proof'] or not all(topic.get(k) for k in ('pain','action','result')):
        return None
    hook = slot['angle'].partition('?')
    hooks = [hook[0]+hook[1],topic['pain']]
    if (not all(fits(h) and speaking_time(h)<=3 and normalized(h) for h in hooks)
            or normalized(hooks[0])==normalized(hooks[1])):
        return None
    openings = {}
    for c in template['openings']:
        shot = ('Start on the unresolved task. Keep the action in the center.' if c=='tiktok'
                else 'Freeze the starting state. Keep the task legible without sound.')
        openings[c] = dict(hooks=hooks,shot=shot,overlay='',
                           rationale='Test the campaign angle against the original product opening.')
    return dict(template, openings=openings,
                action=dict(line=topic['action'],shot=slot['method'],overlay=brief['product']),
                proof=dict(line='',shot=slot['proof']),
                result=dict(line=topic['result'],shot='Hold on the visible outcome.'))


def draft(folder, dest, profile, brief, plan, ads, template, slots, channel):
    channels = brief['platforms'] if channel is None else [channel]
    selected = {(i['slot'],i['channel']):i for i in ads['ideas'] if i['decision']=='shortlist'}
    for n in slots:
        for c in channels:
            if (n,c) not in selected:
                raise ValueError(f'Slot {n} is not shortlisted for {c}')
    path = dest.parent/'script-copy.json'
    data = read(path,dict(template,cards=[]))
    if (not isinstance(data,dict) or not isinstance(data.get('cards'),list)
            or any(data.get(k)!=template[k] for k in ('product','market'))):
        raise ValueError('Script copy must match the campaign product and market')
    cards = {}
    for card in data['cards']:
        if not isinstance(card,dict) or type(card.get('slot'))!=int or card['slot'] in cards:
            raise ValueError('Invalid or duplicate script card')
        cards[card['slot']] = card
    expected = {card['slot']:card for card in template['cards']}
    automatic = set()
    for n in slots:
        if n not in cards:
            generated = profile_copy(profile,brief,plan,expected[n])
            if generated:
                cards[n] = generated
                automatic.add(n)
    missing = [n for n in slots if n not in cards or cards[n]==expected[n]]
    if missing:
        return dict(status='needs_copy',slots=missing,template=str(dest/'script-template.json'),
                    copy=str(path),production_allowed=False)
    stories = []
    for n in slots:
        card = cards[n]
        if (any(card.get(k)!=expected[n][k] for k in ('key','angle'))
                or set(card)-set(expected[n])-{'clip'}):
            raise ValueError('Stale or unexpected script fields. Review the current template.')
        for c in channels:
            item = story(folder,brief,plan['slots'][n-1],selected[n,c],card)
            item['copy_source'] = 'profile' if n in automatic else 'campaign'
            item['examples'] = [dict(id=k,url=ads['channels'][c]['posts'][k]['url'])
                                for k in item['evidence']['examples']]
            stories.append(item)
    return package(dest,brief,stories,plan)
