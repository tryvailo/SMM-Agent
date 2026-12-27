"""Local clip evidence, optional model hypotheses and explicit device selection."""
from datetime import datetime, timezone
import json
import re
import subprocess

from campaign.scripts import fingerprint
from .alerts import growth
from . import hook_lab, clip_review, media_signals, evidence_review, story_mechanics, ending, opening as hook_review
from .collect import collect, account
from .score import rank
from .scripts import DEVICES
from .storage import read
from .breakdown_page import render, markdown


def context(folder, post, library):
    if post is None:
        return None
    if not re.fullmatch(r'(tiktok|reels):[A-Za-z0-9_-]+', post):
        raise ValueError('Use platform:id from this product')
    now = datetime.now(timezone.utc)
    posts, _ = collect(folder, library, now)
    rows = rank(posts)
    def matches(p):
        return p['platform']+':'+p['id']==post and p['type']=='video'
    target = next(filter(matches, posts), None)
    if not target:
        raise ValueError('Video outside this product archive')
    row = next(filter(matches, rows))
    source = {k:row[k] for k in ('url','creator','brand','placement','published','latest','measured',
                                  'score','confidence','baseline_n','reason')}
    source.update(comparison=None, growth=growth(target,now) if row['placement']!='paid' else None)
    notes = read(folder/'hook-audit.json',{}).get('records',{})
    legacy = sum(p['id']==target['id'] for p in posts)==1
    note = notes.get(post,notes.get(target['id']) if legacy else None)
    if (note and note.get('visual') is True and account(note)==(target['platform'],target['creator'])
            and note.get('brand',target['brand'])==target['brand']):
        source['editor_opening'] = note.get('scene')
    # Only organic posts with a precise origin can have checkpoints.
    for h, value in sorted(target['checkpoints'].items(), reverse=True):
        peers = [p for p in posts if all(p[k]==target[k] for k in ('creator','type','placement','platform'))
                 and h in p['checkpoints'] and p['start']<target['start'] and p['checkpoints'][h]<value]
        if peers:
            peer = max(peers,key=lambda p:(p['start'],p['id']))
            source['comparison'] = dict(id=peer['id'],url=peer['url'],hour=h,
                                        target=value,value=peer['checkpoints'][h])
            break
    return source


END_KINDS=('structure','hypothesis')
SECTIONS=('hook','claim','conflict',*END_KINDS,'test')
KINDS=set(SECTIONS)


def review_schema(sample):
    """Ask about each part of the story once. An empty slot means abstention."""
    if sample.get('draft_hooks'):
        return hook_lab.DRAFT_SCHEMA
    if sample.get('hook_only'):
        return hook_review.schema(sample)
    ids=sorted(row[0] for row in sample['evidence'])
    fields=dict(device=dict(enum=[*DEVICES,None] if sample['opening'] else [None]))
    sections=SECTIONS
    if sample.get('ending_only'):
        fields={}
        sections=END_KINDS
    for kind in sections:
        allowed=ids
        if kind in END_KINDS and sample.get('ending_pair'):
            # Keep the visual comparison local to the pair. The writer may
            # abstain or add supporting speech, overlay and screen references.
            allowed=[k for k in ids if not k.startswith('V') or k in sample['last_frames']]
        if kind=='claim':
            allowed=[k for k in ids if k.startswith(('S','O'))] or ids
        fields[kind]=dict(type='object',additionalProperties=False,required=['text','refs'],
                          properties=dict(text=dict(type='string',maxLength=320),
                                          refs=dict(type='array',items=dict(type='string',enum=allowed),
                                                    maxItems=1 if kind=='claim' else 4)))
    return dict(type='object',additionalProperties=False,required=list(fields),properties=fields)


def unpack(answer):
    # Older local adapters may still return the flat list.
    if not isinstance(answer,dict) or 'findings' in answer:
        return answer
    findings=unpack_sections(answer,SECTIONS)
    return dict(device=answer['device'],findings=findings)


def unpack_sections(answer,sections):
    findings=[]
    for kind in sections:
        if kind=='conflict' and kind not in answer:
            continue
        slot=answer[kind]
        if slot==dict(text='',refs=[]):
            continue
        if not isinstance(slot,dict) or set(slot)!={'text','refs'}:
            raise ValueError('Malformed clip section')
        findings.append(dict(kind=kind,**slot))
    return findings


def validate(answer, ids):
    if not isinstance(answer,dict):
        raise ValueError()
    device = answer.get('device')
    if device is not None and (not isinstance(device,str) or device not in DEVICES):
        raise ValueError()
    items = answer.get('findings')
    if not isinstance(items,list) or len(items)>6:
        raise ValueError()
    clean = []
    for item in items:
        if not isinstance(item,dict):
            raise ValueError()
        kind,text,refs = (item.get(k) for k in ('kind','text','refs'))
        if (not isinstance(kind,str) or kind not in KINDS or not isinstance(text,str)
                or not 1<=len(text.strip())<=400 or re.search(r'https?://|\d+:\d\d',text,re.I)
                or not isinstance(refs,list) or not 1<=len(refs)<=4
                or any(not isinstance(r,str) or r not in ids for r in refs)):
            raise ValueError()
        clean.append(dict(kind=kind,text=' '.join(text.split()),refs=refs))
    return device, clean


def batches(evidence):
    """Reconstruct legacy reports for local comparisons only."""
    group, size = [], 0
    for row in evidence:
        text = row.get('text','')
        while True:
            part = text[:270]
            line = [row['id'],row['start'],row['end'],part or 'frame change']
            cost = len(json.dumps(line,ensure_ascii=False).encode())+2
            if group and size+cost>1750:
                yield group
                group, size = [], 0
            group.append(line)
            size += cost
            text = text[len(part):]
            if not text:
                break
    if group:
        yield group


def instructions(sample):
    if sample.get('draft_hooks'):
        return hook_lab.WRITER
    if sample.get('hook_only'):
        return hook_review.RULES
    return ending.RETRY_RULES if sample.get('ending_only') else clip_review.RULES


def retry_ending(generate, sample, data):
    """One restricted retry. A failure cannot invalidate a usable primary review."""
    request=ending.retry_sample(sample)
    try:
        answer=generate(request)
        if not isinstance(answer,dict) or set(answer)!=set(END_KINDS):
            raise ValueError()
        items=unpack_sections(answer,END_KINDS)
        _,items=validate(dict(findings=items),set(request['last_frames']))
        accepted,excluded=clip_review.check(items,sample,data)
        return accepted,excluded,'ok' if accepted else 'insufficient_evidence'
    except (ValueError,KeyError,TypeError,IndexError):
        return [],[],'invalid_response'
    except (RuntimeError,OSError,subprocess.SubprocessError):
        return [],[],'unavailable'


def review_opening(generate, data, language):
    rows=hook_review.window(data['evidence'],data['duration'])
    request=hook_review.request(rows,language,data['duration'])
    if request is None:
        return None,None
    request,tracks=hook_lab.separate(request,rows,data.get('opening_details',{}))
    try:
        response=generate(request)
        if not isinstance(response,dict):
            raise ValueError('Invalid opening')
        response=response.copy()
        question=response.pop('viewer_question','')
        item,review=hook_review.evaluate(response,request,rows,data.get('checks',[]))
    except (ValueError,KeyError,TypeError,IndexError):
        item,review=None,dict(status='invalid_response')
    except (RuntimeError,OSError,subprocess.SubprocessError):
        item,review=None,dict(status='unavailable')
    if item and not hook_lab.supported(item['text'],item['refs'],request['evidence']):
        item,review=None,dict(status='rejected',reason='uncertain_object')
    if item:
        review['retention']=hook_lab.hypothesis(review['technique'],item,question,request['evidence'])
    return item,dict(review,**tracks,included=[c[0] for c in request['evidence']])


def assess(folder, data, language, engine, profile=None):
    result = dict(status='disabled',engine=None,findings=[],device=None,reviewed=0)
    if engine=='off':
        return result
    evidence = [r for r in data['evidence'] if r.get('prominent') is not False]
    result['omitted_quieter'] = [r['id'] for r in data['evidence'] if r.get('prominent') is False]
    if not any(r.get('text') for r in evidence):
        return dict(result,status='no_text')
    if engine=='auto':
        from production.audience import model_paths
        try:
            engine = 'llama' if all(p.is_file() for p in model_paths(folder)) else 'apple'
        except (OSError,RuntimeError,ValueError):
            engine = 'apple'
    result['engine'] = engine
    rules = clip_review.RULES
    def review(generate):
        sample,shortened=clip_review.timeline(data,language)
        ids=[row[0] for row in sample['evidence']]
        result.update(scope='clip' if not data['partial'] else 'excerpt',
                      included=ids,shortened=shortened,last_frames=sample['last_frames'],
                      omitted_count=len(evidence)-len(ids),excluded=[])
        answer=generate(sample)
        if isinstance(answer,dict) and answer.get('status')=='needs_model':
            return 'needs_model'
        device,items=validate(unpack(answer),set(ids))
        clean,excluded=clip_review.check(items,sample,data)
        if (engine=='llama' and sample.get('ending_pair')
                and all(cues for _,cues in sample['ending_pair'])
                and any(e['kind'] in END_KINDS for e in excluded)
                and not any(f['kind'] in END_KINDS for f in clean)):
            extra,failed,status=retry_ending(generate,sample,data)
            result['ending_retry']=dict(status=status,accepted=[e['kind'] for e in extra])
            clean.extend(extra)
            excluded.extend(failed)
        if engine=='llama' and sample['opening'] and data.get('opening',{}).get('visual'):
            hook,review_meta=review_opening(generate,data,language)
            if review_meta:
                result['opening_review']=review_meta
            if hook:
                clean=[hook]+[f for f in clean if f['kind']!='hook']
                device=hook_review.device(review_meta['technique'])
                review_meta['experiment']=hook_lab.drafts(generate,profile or {},review_meta)
            elif review_meta:
                # A rejected detail must not re-enter via the full-clip fallback.
                visual=[(r['ref'],r['time'],r['text']) for r in review_meta['tracks']['scene']]
                clean=[f for f in clean if f['kind']!='hook' or (
                    not ({k[0] for k in f['refs']} >= {'S','O'}) and
                    hook_lab.supported(f['text'],f['refs'],visual))]
        if sample['opening'] and any(item['kind']=='hook' for item in clean):
            result['device']=device
        result.update(findings=clean,excluded=excluded,reviewed=1)
        return 'ok' if clean else 'insufficient_evidence'

    try:
        if engine=='apple':
            from production.transcribe import native
            def generate(sample):
                request = dict(rules=rules,prompt=json.dumps(sample,ensure_ascii=False))
                return native('analysis',data=json.dumps(request).encode())
            result['status'] = review(generate)
        else:
            from production.audience import local_model, model_paths
            try:
                configured = all(p.is_file() for p in model_paths(folder))
            except RuntimeError:
                configured = False
            if not configured:
                return dict(result,status='needs_model')
            with local_model(folder,system=instructions,response_schema=review_schema) as (name,generate):
                result['model']=name
                result['status'] = review(generate)
    except (ValueError,KeyError,TypeError,IndexError):
        result['status'] = 'invalid_response'
    except (RuntimeError,OSError,subprocess.SubprocessError):
        result['status'] = 'unavailable'
    if result['status'] not in ('ok','insufficient_evidence'):
        result.update(device=None,findings=[],reviewed=0)
    return result


def classify(text):
    if '?' in text or '？' in text:
        return 'question'
    if re.search(r'\b(before|after|instead|раньше|теперь|вместо)\b',text,re.I):
        return 'contrast'
    if re.search(r'\b\d+\s+(ways|tips|steps|шаг\w*|способ\w*)\b',text,re.I):
        return 'list'
    if re.search(r'\b(watch|look|show|смотри\w*|покажу)\b',text,re.I):
        return 'demo'
    return None


def analyze(folder, data, profile, engine):
    evidence = []
    for prefix,rows in [('S',data['speech']['segments']),('O',data['screen']['lines']),
                        ('V',data.get('vision',{}).get('scenes',[])),
                        ('D',data.get('focus',{}).get('screens',[])),
                        ('M',[dict(start=t,end=t) for t in data['screen']['changes']])]:
        for i,r in enumerate(rows,1):
            if not 0<=r['start']<=r['end']<=data['duration']:
                raise ValueError('Evidence outside clip')
            evidence.append(dict(r,id=prefix+str(i)))
    evidence.sort(key=lambda r:r['start'])
    signals=media_signals.enrich(data,evidence,profile,folder)
    for i,view in enumerate(data.get('opening_views',{}).get('scenes',[]),1):
        if not 0<=view['start']<=view['end']<min(3,data['duration']):
            raise ValueError('Hook frame outside opening')
        evidence.append(dict(view,id='H'+str(i)))
    evidence.sort(key=lambda r:r['start'])
    opening = {k:[r['id'] for r in evidence if r['start']<3 and r['id'][0] in p
                   and r.get('role') not in ('background','interface')]
               for k,p in [('speech','S'),('screen','O'),('visual','VH'),('changes','M')]}
    result = dict(data,evidence=evidence,opening=opening,**signals)
    result['screen']=dict(data['screen'],lines=[{k:v for k,v in r.items() if k!='id'}
                                             for r in evidence if r['id'][0]=='O'])
    result['checks']=evidence_review.inspect(result)
    ai = assess(folder,result,profile.get('language','en'),engine,profile)
    text = ' '.join(r['text'] for r in hook_review.window(evidence,data['duration'])
                    if r['id'][0] in 'SO')
    device = None if data['partial'] else ai['device'] or classify(text)
    result.update(ai=ai,device=device)
    result['story']=story_mechanics.build(result,profile)
    return result


def selected(folder, key, channel, profile):
    if not re.fullmatch('[0-9a-f]{20}',key):
        raise ValueError('Invalid analysis ID')
    path = folder/'trends'/'analysis'/key/'analysis.json'
    if path.resolve()!=path:
        raise ValueError('Unexpected report link')
    item = read(path)
    if (not isinstance(item,dict) or fingerprint(item)!=key or item.get('partial') is not False
            or item.get('product')!=profile['name'] or item.get('market')!=profile.get('market')
            or (item.get('post') and item['post'].split(':')[0]!=channel)
            or item.get('device') not in DEVICES):
        raise ValueError('Choose a full matching report with a classified opening')
    return item['device']
