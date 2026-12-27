"""A reusable sequence with source IDs and a separate product-local test brief."""
import re
from .evidence_review import PHONE, tags, screen_cues

LABELS={'conflict':'Конфликт или задача','action':'Действие','demo':'Что показано',
        'payoff':'Развязка'}
ADAPT={'opening':'Начало','pain':'Задача','action':'Действие','proof':'Показать в кадре',
       'result':'Проверяемый результат','cta':'Призыв','restrictions':'Ограничения'}
TENSION=re.compile(r"\b(?:no|don't|can't|cannot|not working|stopped|deadline|never|missed|instead|forget|"
                   r"won't|problem|struggle|without|accused|sorry|не работает|забыл\w*|срок\w*|проблем\w*)\b",re.I)
GESTURE=re.compile(r'\b(?:tap\w*|press\w*|typ\w*|click\w*|hold\w*|attach\w*|clip\w*|'
                   r'wear\w*|plac\w*|show\w*|display\w*|demonstrat\w*)\b',re.I)


def scene_text(row):
    return row.get('wide_text') or row['text']


def adaptation(profile,rows,device,parts):
    topics=[t for t in (profile.get('topics') or []) if isinstance(t,dict) and all(
        isinstance(t.get(k),str) and t[k].strip() for k in ('action','pain','result','proof'))]
    if not topics or not parts:
        return None
    def tokens(text):
        return set(re.findall(r'[^\W\d_]{4,}',text.casefold()))-{'this','that','with','your','have','from','then','what'}
    def weight(t):
        words=tokens(str(t.get('keyword','')))
        rest=tokens(' '.join(t[k] for k in ('action','pain','result')))
        return sum(3*len(words&line)+len(rest&line) for line in vocabulary)
    vocabulary=[tokens(scene_text(r)) for r in rows if r['id'][0] in 'SOVD' and
                r.get('role') not in ('interface','background') and r.get('prominent') is not False]
    topic=max(topics,key=weight)
    opening={'sketch':'Разыграйте короткий спор. Разрешите его через проверяемое действие в продукте.',
             'demo':'Начните с результата на экране и повторите действие без склейки.',
             'contrast':'Покажите одну задачу до и после действия в продукте.',
             'question':'Задайте вопрос и покажите ответ на экране.'}.get(device)
    if not opening:
        opening=('Начните с реплики о проблеме. Затем покажите действие и его результат.'
                 if 'conflict' in parts else 'Покажите действие крупным планом и вернитесь к общему плану с результатом.')
    plan={k:topic[k] for k in ('pain','action','proof','result')}
    for k in ('cta','restrictions'):
        if isinstance(profile.get(k),str) and profile[k]:
            plan[k]=profile[k]
    return dict(opening=opening,**plan,topic=topic.get('keyword'),selection='overlap' if weight(topic) else 'profile_default')


def spatial_sequence(data,frames,parts):
    """Report visible transitions separately when a stronger interpretation failed."""
    if not frames:
        return
    tracks={t['id']:t for t in data.get('tracking',{}).get('tracks',[])}
    preview={x['track'] for x in data['checks'] if x['code']=='embedded_preview'}
    phones=[t for key,t in tracks.items() if key not in preview and t['role']=='phone_candidate']
    if not phones:
        return
    calls=[r for r in frames if 'call' in tags(scene_text(r))]
    if 'action' not in parts or parts['action']['source']=='caption':
        # A frame can establish the setting, a track when a shape was detected.
        # Do not assign a device to a person based on proximity.
        for t in sorted(phones,key=lambda obj:obj['start']):
            seen=[tm for tm,_ in t['path'] if tm not in t.get('estimated',[])]
            if not seen or not t['anchors']:
                continue
            before=[v for v in calls if v['start']<seen[0]]
            if before:
                refs=list(dict.fromkeys([before[-1]['id'],*t['anchors']]))
                parts['action']=dict(source='track',refs=refs,
                    text=f"После кадра с видеосвязью виден возможный телефон. Первое наблюдение {t['id']} на {seen[0]:g} с.")
                break
    if data['partial'] or 'payoff' in parts:
        return
    last=frames[-1]
    for c in data['checks']:
        if c['code']=='separate_boxes' and last['start'] in c['times']:
            parts['payoff']=dict(source='track',refs=list(dict.fromkeys([*c['refs'],last['id']])),
                text=f"В последнем кадре области человека ({c['person']}) и возможного телефона ({c['track']}) не пересекаются.")
            return
    for r in data['evidence']:
        if r['id'][0]!='D' or r['start']!=last['start'] or r.get('track') not in tracks:
            continue
        if r['track'] in preview or not screen_cues(r['text']):
            continue
        parts['payoff']=dict(source='elements',refs=[last['id'],r['id']],
                             text='Последний кадр · '+', '.join(screen_cues(r['text'])))
        return


def build(data,profile):
    rows=data['evidence']
    findings={f['kind']:f for f in data['ai']['findings']}
    frames=[r for r in rows if r['id'].startswith('V')]
    speech=[r for r in rows if r['id'][0] in 'SO' and r.get('role') not in ('interface','background')
            and r.get('prominent') is not False]
    blocked={k for x in data['checks'] if x['code'] in ('ambiguous_ui','view_disagreement','screen_mismatch')
             for k in x['refs']}
    parts={}
    def use(name,row,source='source'):
        if row:
            parts[name]=dict(text=scene_text(row),refs=row.get('refs') or [row['id']],source=source)
    if not data['partial']:
        first=next((s['id'] for s in speech if s['id'].startswith('S')),None)
        conflict=next((s for s in speech if (s['id']==first or s['start']<=max(3,data['duration']*.5))
                       and TENSION.search(s['text'])),None)
        if 'conflict' in findings:
            use('conflict',findings['conflict'],'hypothesis')
        elif conflict:
            use('conflict',conflict,'quote')
    if 'structure' in findings:
        use('action',findings['structure'],'hypothesis')
    else:
        use('action',next((v for v in frames[1:-1] if v['id'] not in blocked and
                          GESTURE.search(scene_text(v))),None),'caption')
    reliable=[r for r in rows if r['id'][0]=='V' and r['id'] not in blocked
              and not re.search(r'\b(?:unclear|illegible|unreadable)\b',r['text'],re.I)]
    def value(row):
        text=scene_text(row)
        return (bool(tags(text)&{'audio','text'}),row['id'][0]=='D',bool(tags(text)),
                bool(re.search(PHONE,text,re.I)),row['start'])
    demo=next(iter(sorted((r for r in reliable if tags(scene_text(r))
                          or re.search(PHONE,scene_text(r),re.I)),key=value,reverse=True)),None)
    screens=[r for r in rows if r['id'][0]=='D' and screen_cues(r['text'])]
    if screens:
        screen=max(screens,key=lambda r:('waveform' in screen_cues(r['text']),len(screen_cues(r['text']))))
        parts['demo']=dict(text=', '.join(screen_cues(screen['text'])),refs=[screen['id']],source='elements')
    elif demo and demo['id'][0]=='V':
        use('demo',demo,'caption')
    if not data['partial'] and frames:
        # A spoken closing request is more specific than a generic guess
        # about the background. Keep the model's reading in its own section.
        last_speech=next((s for s in reversed(speech) if s['id'][0]=='S'),None)
        if (last_speech and last_speech['id'] in data.get('cta',[])
                and last_speech['end']>=max(data['duration']*.8,data['duration']-4)):
            use('payoff',last_speech,'quote')
        elif 'hypothesis' in findings:
            use('payoff',findings['hypothesis'],'hypothesis')
        elif frames[-1]['id'] not in blocked and not re.search(
                r'\b(?:watching|watches|looking at|смотрит)\b',scene_text(frames[-1]),re.I):
            use('payoff',frames[-1],'last_view')
    spatial_sequence(data,frames,parts)
    return dict(parts=parts,adaptation=adaptation(profile,rows,data.get('device'),parts)
                if not data['partial'] else None)


def lines(data):
    story=data.get('story',{})
    sources=dict(track='по координатам и кадрам',elements='возможные элементы интерфейса',hypothesis='гипотеза',quote='слова из ролика',caption='описание модели',
                 last_view='только последний кадр')
    for field,label in LABELS.items():
        part=story.get('parts',{}).get(field)
        if part:
            yield f"{label} · {sources[part['source']]} · {part['text']}",part['refs']
        else:
            yield f"{label} · недостаточно данных",[]
    plan=story.get('adaptation')
    if plan:
        yield 'Идея для '+data['product']+' · черновик по профилю продукта',[]
        for k,label in ADAPT.items():
            if k in plan:
                yield label+' · '+plan[k],[]
