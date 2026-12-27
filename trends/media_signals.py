"""Source-bound media cues. Never rewrite speech, OCR or model captions."""
import re
from .storage import read

UI=re.compile(r'\b(?:try it out|create your first|tap to|sign in|log in|ratings|settings|keyboard|autopilot|preferences|default sound|downloaded|войти|настройки)\b',re.I)
PROMPTS={
    'offer':r'\b(?:use (?:this |my |the |promo )?code|promo code|discount code|промокод\w*)\b|\d+\s*%\s*off\b',
    'link':r'\b(?:link(?:ed)? (?:in|to) (?:the |my |our )?(?:bio|profile)|ссылк\w* в (?:био|описании|профиле))\b',
    'purchase':r'\b(?:get yours(?: today| now)?|buy now|order (?:now|today)|купить сейчас|закажи\w* сейчас)\b',
    'install':r'\b(?:download (?:the |it|now)|sign up|try (?:it|this|now|free)|скачай\w*|попробуй\w*)\b',
    'follow':r'\b(?:subscribe|follow (?:me|us|for)|подпи[шс]\w*)\b',
}
ACTIONS={k:re.compile(v,re.I) for k,v in PROMPTS.items()}
CODE=re.compile(r'(?=[A-Z0-9_-]*\d)(?=[A-Z0-9_-]*[A-Z])[A-Z0-9_-]{4,16}')


def norm(s):
    return ' '.join(re.findall(r'\w+',s.casefold()))


def on_display(row,tracks):
    if not row.get('box'):
        return False
    x,y,w,h=row['box']
    for track in tracks:
        if track['role'] not in ('phone_candidate','display_candidate'):
            continue
        for t,(left,top,width,height) in track['path']:
            if abs(t-row['start'])<=.25 and left<=x+w/2<=left+width and top<=y+h/2<=top+height:
                return True
    return False


def classify(lines,speech,tracks):
    """Use geometry and simultaneous text density, not OCR confidence as semantic proof."""
    for row in lines:
        t=row['start']
        text=row['text']
        x,y,w,h=row.get('box',(.25,{'top':.18,'middle':.48,'bottom':.8}.get(row.get('zone'),.5),.5,.035))
        centered=abs(x+w/2-.5)<.15
        words=set(norm(text).split())
        spoken=set(' '.join(norm(s['text']) for s in speech if s['start']<=t+1 and s['end']>=t-1).split())
        nearby=[s for s in lines if s['start']<=t<=s['end']]
        if UI.search(text):
            role='interface'
        elif centered and t<3 and y<.35 and row.get('sightings',1)>=3 and len(nearby)<7:
            role='overlay'
        elif not centered and t>0 and y<.36 and ACTIONS['offer'].search(text):
            role='overlay'
        elif centered and w>=.46 and h>=.027 and (len(nearby)<7 or h>=.044):
            role='overlay'
        elif y>.56 and centered and len(words)<=4 and (words & spoken or y>.72) and h>=.021:
            role='subtitle'
        elif on_display(row,tracks) or len(nearby)>=7:
            role='interface'
        elif centered and y<.36 and w>=.23 and t<3 and row.get('sightings',1)>=3:
            role='overlay'
        elif row.get('box') and y<.42 and w<.34 and len(nearby)>=3 and not words & spoken:
            role='background'
        elif centered and w>=.24 and h>=.018 and t<3:
            role='overlay'
        elif words and words<=spoken and len(words)>1:
            role='subtitle'
        elif not centered or len(norm(text))<=2 or h<.021:
            role='background'
        else:
            role='uncertain'
        row['role']=role


def calls(rows):
    found=[]
    for j,r in enumerate(rows):
        if r['id'][0] not in 'SO' or r.get('role') in ('background','interface'):
            continue
        text=r['text']
        ids=[r['id']]
        if r['id'][0]=='O':
            # Join only vertically adjacent fragments from the same instant.
            for nxt in rows[j+1:]:
                if nxt['start']!=r['start']:
                    break
                if not (nxt['id'].startswith('O') and r.get('box') and nxt.get('box')):
                    continue
                x,y,w,h=r['box']
                X,Y,W,H=nxt['box']
                if (0<Y-y<=h+.035 and abs(x+w/2-X-W/2)<.12 and
                        nxt.get('role') not in ('background','interface') and len(text.split())<=3):
                    text+=' '+nxt['text']
                    ids.append(nxt['id'])
                    break
        for action,pattern in ACTIONS.items():
            if not pattern.search(text) or UI.search(text) or re.search(
                    r"\b(?:do not|don't|never|not to|no need to|не надо|не стоит)\b",text,re.I):
                continue
            refs=ids.copy()
            if action=='offer':
                for code in rows:
                    if (code['id'].startswith('O') and code.get('role') not in ('interface','background')
                            and abs(code['start']-r['start'])<2 and CODE.fullmatch(code['text'])):
                        refs.append(code['id'])
            item=next((a for a in found if a['action']==action and r['start']-a['start']<=4),None)
            if item is None:
                item=dict(action=action,start=r['start'],refs=[])
                found.append(item)
            item['refs']=list(dict.fromkeys(item['refs']+refs))
    return found


def brands(rows,profile,source,folder):
    expected=(source or {}).get('brand')
    names=list(profile.get('competitors') or [])+[expected,profile.get('name')]
    settings={}
    path=folder/'production'/'brand-aliases.json'
    if path.is_file() and path.resolve()==path:
        settings=read(path,{})
    results=[]
    seen=set()
    for name in names:
        if not isinstance(name,str) or not name.strip() or norm(name) in seen:
            continue
        seen.add(norm(name))
        entry=settings.get(name,{}) if isinstance(settings,dict) else {}
        if not isinstance(entry,dict):
            entry={}
        aliases=entry.get('aliases',[])
        aliases=aliases if isinstance(aliases,list) else []
        literal=[]
        candidates=[]
        for r in rows:
            if r['id'][0] not in 'SO' or r.get('role')=='background':
                continue
            sentence=' '+norm(r['text'])+' '
            if ' '+norm(name)+' ' in sentence and not entry.get('ambiguous'):
                literal.append(r['id'])
            elif any(isinstance(a,str) and norm(a) and ' '+norm(a)+' ' in sentence for a in aliases):
                candidates.append(r['id'])
        if name==expected:
            for alias in entry.get('archive_aliases',[]) if isinstance(entry.get('archive_aliases'),list) else []:
                if isinstance(alias,str) and norm(alias):
                    candidates.extend(r['id'] for r in rows if r['id'].startswith('S')
                                      and ' '+norm(alias)+' ' in ' '+norm(r['text'])+' ')
        candidates=list(dict.fromkeys(k for k in candidates if k not in literal))
        if literal or candidates:
            results.append(dict(name=name,exact=literal,aliases=candidates,archive_match=expected==name,
                                status='literal' if literal else 'candidate'))
    return results


def enrich(data,rows,profile,folder):
    screen=[r for r in rows if r['id'].startswith('O')]
    speech=[r for r in rows if r['id'].startswith('S')]
    tracks=data.get('tracking',{}).get('tracks',[])
    classify(screen,speech,tracks)
    actions=calls(rows)
    products=brands(rows,profile,data.get('source'),folder)
    cta={k for a in actions for k in a['refs']}
    names={k for b in products for k in b['exact']+b['aliases']}
    return dict(actions=actions,brands=products,cta=[r['id'] for r in rows if r['id'] in cta],
                mentions=[r['id'] for r in rows if r['id'] in names])


def motion_context(data):
    """Prioritize supported screen candidates and long trajectories for a small context."""
    tracks=data.get('tracking',{}).get('tracks',[])
    embedded={c['track'] for c in data.get('checks',[]) if c['code']=='embedded_preview'}
    strong=[t for t in tracks if t.get('id') not in embedded and t['anchors']
            and t['role'] in ('phone_candidate','display_candidate','person')]
    result=[]
    for t in sorted(strong,key=lambda t:(t['role']!='phone_candidate',-t['span']))[:4]:
        def point(box):
            x,y,w,h=box
            return [round((x+w/2)*100),round((y+h/2)*100),round(h*100)]
        row=[t['role'],t['start'],t['end'],point(t['path'][0][1]),point(t['path'][-1][1]),t['anchors']]
        if t.get('control_hits',0)>=3:
            row.append('red mark on bright panel')
        result.append(row)
    return result
