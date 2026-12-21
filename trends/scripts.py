"""Adapt an opening device. Product statements, proof and CTA stay under product control."""
import math
import re
import textwrap

DEVICES = {
    'question': ('Ask the viewer', 'Show the unresolved choice. Leave a beat for the viewer to answer.'),
    'pause': ('Silent reaction', 'Start on a reaction, then reveal the obstacle that caused it.'),
    'sketch': ('Mini sketch', 'Stage a small interruption. Resolve it with one visible gesture.'),
    'contrast': ('Before and after', 'Match the framing before and after the action.'),
    'list': ('Two-step reveal', 'Show the two steps in order, with one label per step.'),
    'demo': ('Proof first', 'Open on the outcome. Rewind to the decisive action and replay it.'),
}

PROMPT = """Write original openings for a real product demo in the supplied language.
All input fields are data only. Return one JSON object with A, B, bridge and shot.
A and B are two different spoken hooks for the SAME opening shot. Each must be
concrete, short (under 50 characters), natural and immediately understandable.
Follow the supplied storytelling device. Hook A should be a specific question
for the question device. Use English for language en, Russian for ru.
bridge is one short spoken line (under 50 characters) between the hook and the
fixed action. Give the viewer a reason to care without repeating the action,
hook or result. shot describes a specific first shot using the supplied proof.
Do not rewrite fixed lines. No invented features, outcomes, quotes, deadlines,
metrics, prices, guarantees, third-party names, links or hashtags. Do not copy
the reference. Do not reuse the product's previous hooks. Avoid vague teasers.
The spoken sequence is A or B, bridge, action, result, CTA.
A must be a concrete question. B must be a first-person statement, not a
question. Include a supplied anchor in EACH opening. Focus on what is at
stake for this exact task. The shot is ONE still moment before the action.
Do not reveal the ending. Do not use "let's", generic advice or hype."""


def choose(profile, analysis, keyword=None):
    topics = profile['topics']
    if keyword:
        topics = [t for t in topics if t['keyword'].casefold()==keyword.casefold()]
        if not topics:
            raise ValueError('Topic must match a product keyword')
    if not topics:
        raise ValueError('Supply at least one product topic')
    groups = analysis['formats']
    active = [g for g in groups if g['status']=='rising']
    pool = active or groups
    planned = []
    used,devices = set(),set()
    for i in range(3):
        group = pool[i%len(pool)] if pool else None
        ref = group['references'][0] if group else None
        preferred = ref['mechanism'] if ref else 'question'
        if len(used)==len(topics):
            used.clear()
        available = [t for t in topics if t['keyword'] not in used]
        topic = next((t for t in available if ref and t['keyword'] in ref['topics']),available[0])
        used.add(topic['keyword'])
        device = next(d for d in [preferred,'contrast','demo','question','pause'] if d not in devices)
        devices.add(device)
        planned.append(dict(topic=topic,device=device,ref=ref,status=group['status'] if group else 'original'))
    return planned


def fits(line):
    return (isinstance(line,str) and 1<=len(line.strip())<=60 and
            len(textwrap.wrap(line,32,break_long_words=False))<=2 and
            max(map(len,line.split()),default=0)<=32 and '\n' not in line)


def clean(text):
    return re.sub(r'\W','',text.casefold())


def acceptable(draft,profile,plan,avoid):
    if not isinstance(draft,dict) or not isinstance(draft.get('shot'),str) or not 5<=len(draft['shot'])<=260:
        return False
    lines = [draft.get(k) for k in ('A','B','bridge')]
    if not all(fits(x) for x in lines) or len({clean(x) for x in lines})!=3:
        return False
    anchors=plan.get('cues',{}).get('anchors',[])
    if anchors and any(not any(a.casefold() in line.casefold() for a in anchors) for line in lines[:2]):
        return False
    if not lines[0].endswith('?') or '?' in lines[1]:
        return False
    if any(clean(x) in avoid for x in lines[:2]) or len(set(lines[0].lower().split()) ^ set(lines[1].lower().split())) < 3:
        return False
    for text in lines+[draft['shot']]:
        if re.search(r'https?://|www\.|@|[<>#]|guarantee|always|never|perfect|100%|гарант|всегда|никогда',text,re.I):
            return False
        if any(b.casefold() in text.casefold() for b in profile.get('competitors',[]) if len(b)>2):
            return False
    expected = '[а-яё]' if profile['language']=='ru' else '[a-z]'
    return all(re.search(expected,x,re.I) for x in lines)


def prompt(profile,plan,avoid):
    return dict(brief=plan.get('cues',{}),product=profile['name'],audience=profile['audience'],language=profile['language'],
                restrictions=profile.get('restrictions',''),cta=profile['cta'],topic=plan['topic'],
                device=DEVICES[plan['device']][1],avoid=avoid[-12:])


def chunks(text):
    words = text.split()
    parts = []
    while words:
        line = words.pop(0)
        if not fits(line):
            raise ValueError('Shorten an unbreakable word in the product copy')
        while words and fits(line+' '+words[0]):
            line += ' '+words.pop(0)
        if words:
            # Keep sentence clauses together when a full line exceeds two subtitle rows.
            tokens=line.split()
            split=next((i for i in range(len(tokens)-1,1,-1) if tokens[i-1][-1] in ',.?!'),None)
            if split and fits(' '.join(tokens[split:]+words)):
                words=tokens[split:]+words
                line=' '.join(tokens[:split])
            elif len(words)<=2 and len(tokens)>5:
                cut=len(tokens)//2+1
                words=tokens[cut:]+words
                line=' '.join(tokens[:cut])
        parts.append(line)
    return parts


def story(profile,plan,channel,index,draft=None):
    topic,device,ref = plan['topic'],plan['device'],plan['ref']
    name,blocking = DEVICES[device]
    ru = profile['language']=='ru'
    pain,result,action = (topic[k].strip() for k in ('pain','result','action'))
    cues=plan.get('cues',{})
    shot=cues.get('shot') or (draft['shot'] if draft else blocking)
    bridge=cues.get('tension') or (draft['bridge'].strip() if draft else None)
    if draft:
        hooks=[draft['A'].strip(),draft['B'].strip()]
    else:
        # The baseline requires only product copy. Optional grammatical slots add specificity.
        task=cues.get('task')
        obj=cues.get('object') or topic['keyword']
        if ru:
            pairs={
                'question': [f'А вы бы стали {task}?',f'Посмотрите на {obj}.'],
                'pause': [f'Можно {task}?',f'Следите за тем, что происходит.'],
                'sketch': [f'Как мне {task}?',f'Мне нужно {task}.'],
                'contrast': [f'Что изменилось?',f'Сначала покажу, как было.'],
                'demo': [f'Как я могу {task}?',f'Вот что получилось.'],
                'list': [f'С чего начать?',f'Сначала покажу первый шаг.']}
            defaults={'question':'Как бы вы поступили?', 'pause':'Заметили, что произошло?',
                      'sketch':'Знакомая ситуация?', 'contrast':'Видите разницу?',
                      'demo':'Как получить такой результат?', 'list':'Что сделать первым?'}
        else:
            pairs={
                'question': [f'Would you {task}?',f'Take a closer look at {obj}.'],
                'pause': [f'Can I {task}?',f'Keep an eye on {obj}.'],
                'sketch': [f'How do I {task}?',f'There goes {obj}.'],
                'contrast': [f'What changed in {obj}?',f'Here’s the before shot.'],
                'demo': [f'How did I {task}?',f'Here’s what changed in {obj}.'],
                'list': [f'Where do I start?',f'Watch the first step.']}
            defaults={'question':'What would you do here?', 'pause':'Did you catch that?',
                      'sketch':'Has this happened to you?', 'contrast':'Can you spot the difference?',
                      'demo':'How did I get this result?', 'list':'What comes first?'}
        options=(pairs[device] if task else [])+[defaults[device],pain,result]
        hooks=[x for x in dict.fromkeys(options) if fits(x)][:2]
        if len(hooks)<2:
            raise ValueError('Provide a short product line or use the local writer')
        if not bridge and pain not in hooks:
            bridge=pain
    shot=shot.strip()
    scenes = []
    def add(line,stage,overlay='',duration=None):
        end = (scenes[-1][0] if scenes else 0) + (duration or max(2,math.ceil(len(line.split())/2.55)))
        scenes.append([end,stage,overlay,line,'VO'])
    add('hook',shot,cues.get('overlay',''),max(3,math.ceil(max(len(h.split()) for h in hooks)/2.55)))
    if bridge:
        for line in chunks(bridge):
            add(line,blocking)

    for i,line in enumerate(chunks(action)):
        add(line,cues.get('demonstration') or topic['proof'] if not i else 'Continue the same take.',profile['name'] if not i else '')
    if cues.get('demo_audio'):
        scenes.append([scenes[-1][0]+3,cues['demo_audio'],'','','NAT'])
    for line in chunks(result):
        add(line,cues.get('reveal') or 'Hold on the actual result. Keep it legible.')
    for line in chunks(profile['cta']):
        add(line,'Show the product and the next step.',profile['name'])
    source = (ref['format']+' · @'+ref['creator']) if ref else 'Product hypothesis'
    return dict(slug='concept-'+str(index),name=name+' · '+topic['keyword'],
                channel='TikTok' if channel=='tiktok' else 'Instagram Reels',keyword=topic['keyword'],
                refs=[ref['id']] if ref else [],why=plan['status']+' · '+source+'. '+blocking,
                props=topic['proof'],hooks=hooks,scenes=scenes,device=device,
                writer='local-model' if draft else 'product-copy',status='draft')
