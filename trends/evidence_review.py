"""Cross-check local evidence. Agreement within one model never counts as independent proof."""
import re

UI={
    'map':r'\b(?:maps?|gps|navigation(?! (?:buttons?|bars?|controls?|menus?))|directions|геолокаци\w*|карт[ауые]|навигаци\w*)\b',
    'health':r'\b(?:health|fitness|heart rate|medical|healthcare|фитнес\w*|здоровь\w*|пульс\w*)\b',
    'audio':r'\b(?:waveforms?|sound waves?|audio recording|audio recorder|voice recorder|audio waves?|звуков\w+ волн\w*|аудиозапис\w*)\b',
    'call':r'\b(?:video (?:call|conference|meeting)|zoom meeting|video feeds|видеозвон\w*|видеосвяз\w*)',
    'text':r'\b(?:transcri\w+|meeting summary|расшифров\w*|транскрип\w*|конспект\w*)\b',
    'settings':r'\b(?:settings|preferences|настройк\w*)\b',
}
PHONE=r'\b(?:(?:smart|cell|mobile )?phone|iphone|телефон\w*|смартфон\w*)\b'
ACTIVE=r'\b(?:is recording|keeps recording|records (?:the |a )?(?:meeting|call|audio)|recording (?:the |a )?(?:call|meeting)|записывает|пишет звук)\b'
WARNINGS={
    'unsupported_promise':'Обещание результата нельзя подтвердить по ролику.',
    'embedded_preview':'Возможное превью внутри приложения. Физический телефон не подтверждён.',
    'ambiguous_ui':'Назначение экрана не подтверждено независимым текстом.',
    'view_disagreement':'Общий план и деталь расходятся в назначении одного экрана.',
    'quantity_mismatch':'В речи и титре в один момент указаны разные проценты.',
    'inferred_use':'Раздельное положение человека и устройства не доказывает использование.',
    'separate_boxes':'В кадре есть раздельные области человека и телефона. Нельзя установить владельца или направление взгляда.',
    'unverified_recording':'По кнопке, таймеру или волне нельзя подтвердить работающую запись.',
    'screen_mismatch':'В описании телефона и в его увеличенном фрагменте разные признаки интерфейса.',
}


def tags(text):
    return {name for name,pattern in UI.items() if re.search(pattern,text,re.I)}


def mismatch(a,b):
    incompatible=({'map','audio'},{'health','audio'},{'call','audio'},{'map','text'},{'health','text'})
    return any(pair<=(a|b) and pair&a and pair&b and not (pair<=a or pair<=b) for pair in incompatible)


def inspect(data):
    rows=data['evidence']
    tracks={t['id']:t for t in data.get('tracking',{}).get('tracks',[])}
    panels=[r for r in rows if r['id'][0]=='D']
    speech=[r for r in rows if r['id'][0]=='S']
    ocr=[r for r in rows if r['id'][0]=='O' and r.get('role')!='background']
    warnings=[]
    def warn(code,refs,**extra):
        warnings.append(dict(code=code,refs=refs,**extra))
    for r in rows:
        if r['id'][0] not in 'VD':
            continue
        t=r['start']
        detail=r['text']
        wide=r.get('wide_text','')
        guesses=tags(detail+' '+wide)&{'health','map'}
        if guesses:
            support=set()
            for x in speech+ocr:
                if x['start']-.5<=t<=x['end']+.5:
                    support.update(tags(x['text']))
            if guesses-support:
                warn('ambiguous_ui',[r['id']],terms=sorted(guesses-support))
        if not re.search(PHONE,wide+' '+detail,re.I):
            continue
        if mismatch(tags(wide),tags(detail)):
            warn('view_disagreement',[r['id']])
        for screen in panels:
            track=tracks.get(screen.get('track'))
            if not track or track['role']!='phone_candidate' or r['id'] not in track['anchors']:
                continue
            if mismatch(tags(detail),tags(screen['text'])):
                warn('screen_mismatch',[r['id'],screen['id']],track=track['id'])
    percent=lambda s:set(re.findall(r'\d+(?:[.,]\d+)?(?=\s*%)',s))
    for s in speech:
        spoken=percent(s['text'])
        if not spoken:
            continue
        for o in ocr:
            if o.get('role') not in ('overlay','subtitle') or o['end']<s['start'] or s['end']<o['start']:
                continue
            visible=percent(o['text'])
            if visible and not spoken.intersection(visible):
                warn('quantity_mismatch',[s['id'],o['id']])
    captions={r['id']:r.get('wide_text') or r['text'] for r in rows if r['id'][0]=='V'}
    for t in tracks.values():
        if t['role']!='phone_candidate':
            continue
        if t['anchors'] and all(re.search(r'\b(?:preview|screenshot|app store|превью|скриншот)\b',
                                           captions.get(k,''),re.I) for k in t['anchors']):
            warn('embedded_preview',t['anchors'],track=t['id'])
            continue
        if t.get('control_hits',0)>=3:
            warn('unverified_recording',t['anchors'],track=t['id'])
        for person in tracks.values():
            if person['role']!='person' or not person.get('anchors'):
                continue
            points=dict(person['path'])
            times=[]
            for tm,(x,y,w,h) in t['path']:
                if tm not in points or tm in t.get('estimated',[]) or tm in person.get('estimated',[]):
                    continue
                a,b,u,v=points[tm]
                if (x+w<a or a+u<x or y+h<b or b+v<y) and h>1.4*v:
                    times.append(tm)
            if len(times)>=3:
                warn('separate_boxes',list(dict.fromkeys(t['anchors']+person['anchors'])),
                     track=t['id'],person=person['id'],times=times)
    return warnings


def unsupported(item,index,checks):
    if item['kind'] in ('test','claim'):
        return None
    text=item['text']
    ids=set(item['refs'])
    words=' '.join(index[k]['text'] for k in ids if k[0] in 'SO')
    # A spoken appointment with a doctor supports 'medical appointment',
    # never a medical interface, diagnosis, or the purpose of a device.
    ui_text=text
    if item['kind']=='hook' and any(
        k.startswith('S') and re.search(r'\b(?:meeting|appointment|visit) with (?:\w+ ){0,3}doctor\b',
                                       index[k]['text'],re.I) for k in ids):
        ui_text=re.sub(r'\bmedical (?:meeting|appointment|visit)\b','',text,flags=re.I)
    if (tags(ui_text)&{'map','health'})-tags(words):
        return 'ambiguous_ui'
    # An ad may *say* this. Only a literal attributed quote may preserve it.
    if re.search(r'\b(?:guarantee[sd]?|never (?:again )?(?:miss|lose|forget)\w*|'
                 r'always (?:captures?|records?|detects?)|гарантиру\w*|никогда не (?:пропуст|потеря|забуд)\w*)\b',text,re.I):
        return 'unsupported_promise'
    if re.search(ACTIVE,text,re.I):
        return 'unverified_recording'
    for check in checks:
        if not ids.intersection(check['refs']):
            continue
        code=check['code']
        if code=='embedded_preview' and re.search(PHONE,text,re.I):
            return code
        if code=='quantity_mismatch' and '%' in text:
            return code
        if code in ('screen_mismatch','view_disagreement') and re.search(PHONE,text,re.I) and tags(text):
            return code
        if code=='separate_boxes' and re.search(
                r'\b(?:device (?:use|usage)|using (?:the |a )?(?:device|phone|laptop)|использу\w+ устройство)\b',
                text,re.I):
            return 'inferred_use'
        if code=='separate_boxes' and re.search(r'\b(?:holds?|holding|carries|carrying|держит|несёт)\b',text,re.I) and re.search(PHONE,text,re.I):
            return code
    return None


# Collapse a VLM interpretation to interface elements. Keep the verbatim caption
# in the timeline for inspection. Never propagate a guessed timer or app name.
ELEMENTS={
    'waveform':r'\b(?:waveforms?|sound waves?|audio waves?)\b',
    'timer':r'\b(?:timer|countdown|stopwatch|elapsed time)\b',
    'buttons':r'\b(?:buttons?|controls?)\b',
    'text':r'\b(?:text|paragraphs?|numbered list|action items?|transcript\w*|headings?|lines of text)\b',
    'video tiles':r'\b(?:video tiles?|video feeds?|video grid|grid of (?:people|participants))\b',
    'menu':r'\b(?:settings|menu|options|preferences)\b',
    'keyboard':r'\bkeyboard\b',
}


def screen_cues(text):
    if re.search(r"\b(?:no|not|without|unclear|cannot|can't|illegible|unreadable)\b",text,re.I):
        return []
    return [label for label,pattern in ELEMENTS.items() if re.search(pattern,text,re.I)]
