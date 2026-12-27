"""One product-local analysis and three reversible script proposals."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime,timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile

from production.build import compile_kit
from .__main__ import offline,save
from .collect import read
from .momentum import analyze
from .scripts import choose,acceptable,clean,prompt,story,PROMPT


def local_only(event,args):
    if event in ('socket.connect','socket.bind','socket.sendto'):
        address=args[-1]
        if not isinstance(address,tuple) or address[0]!='127.0.0.1':
            raise PermissionError('Only the local writer is allowed')


def write_scripts(folder,profile,plans,channel,model):
    drafts=[None]*3
    previous=[s for item in read(folder/'direction.json',[]) for s in item.get('hooks',[])]
    model_name=None
    if model:
        from production.audience import local_model
        with local_model(folder,system=PROMPT) as (model_name,generate):
            for i,plan in enumerate(plans):
                for attempt in range(2):
                    request=prompt(profile,plan,previous)
                    if attempt:
                        request['revision']='Shorten the lines and replace repeated openings.'
                    try:
                        draft=generate(request)
                    except ValueError:
                        continue
                    if acceptable(draft,profile,plan,{clean(s) for s in previous}):
                        drafts[i]=draft
                        previous.extend([draft['A'],draft['B']])
                        break
    return [story(profile,plan,channel,i+1,drafts[i]) for i,plan in enumerate(plans)],model_name


def compile_drafts(dest,profile,plans,stories):
    save(dest/'direction.json',stories)
    save(dest/'product.json',profile)
    out=dest/'production'
    out.mkdir()
    ranking={'tiktok':[],'instagram':[]}
    notes={}
    for plan in plans:
        ref=plan['ref']
        if not ref or ref['id'] in notes:
            continue
        notes[ref['id']]=[ref['level'] or 'Reviewed opening',ref['opening']]
        key='tiktok' if ref['platform']=='tiktok' else 'instagram'
        ranking[key].append(dict(id=ref['id'],creator=ref['creator'],brand=ref['brand'],
                                 views=ref['views'],url=ref['url'],source=ref['url']))
    save(dest/'visuals.json',notes)
    save(out/'ranking.json',dict(method='Trend-to-Content · draft references',ranking=ranking))
    with redirect_stdout(io.StringIO()):
        return compile_kit(dest)


def run(folder,channel='tiktok',keyword=None,model=False,library=None,from_analysis=None):
    from .content_page import page
    if channel not in ('tiktok','reels'):
        raise ValueError('Unknown channel')
    profile=read(folder/'product.json')
    if not profile or profile.get('demo') or profile.get('editorialOnly'):
        raise ValueError('Choose a real sales profile. Use the archive workflow for editorial.')
    analysis=analyze(folder,channel,datetime.now(timezone.utc),library)
    if from_analysis is not None:
        from .breakdown import selected
        from .scripts import DEVICES
        device=selected(folder,from_analysis,channel,profile)
        analysis['from_analysis']=from_analysis
        plans=choose(profile,dict(formats=[]),keyword)
        choices=list(dict.fromkeys([device,'contrast','demo','question',*DEVICES]))
        for plan,choice in zip(plans,choices):
            plan.update(device=choice)
        plans[0]['status']='experiment'
    else:
        plans=choose(profile,analysis,keyword)
    notes=read(folder/'content-cues.json',{})
    for plan in plans:
        cues=notes.get(plan['topic']['keyword'],{})
        if not isinstance(cues,dict) or not all(
                (isinstance(v,list) and all(isinstance(x,str) and x.strip() for x in v))
                if k=='anchors' else (k in ('shot','tension','reveal','task','object','overlay','demo_audio','demonstration')
                                    and isinstance(v,str) and v.strip())
                for k,v in cues.items()):
            raise ValueError('Invalid product content cues')
        plan['cues']=cues
    stories,writer=write_scripts(folder,profile,plans,channel,model)
    summary=dict(analysis=analysis,model=writer,review='draft',scripts=stories,product=profile['name'])
    fingerprint=hashlib.sha256(json.dumps([summary,profile],sort_keys=True).encode()).hexdigest()[:20]
    root=folder/'trends'/'content'
    if root.resolve()!=root:
        raise ValueError('Unexpected output link')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    dest=root/fingerprint
    if dest.is_symlink():
        raise ValueError('Unexpected draft link')
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            work=Path(tmp)/'draft'
            work.mkdir()
            compiled=compile_drafts(work,profile,plans,stories)
            save(work/'analysis.json',summary)
            save(work/'index.html',page(analysis,plans,compiled,writer))
            work.rename(dest)
    result=dict(report=str(dest/'index.html'),kit=str(dest/'production/kit.zip'),
                channel=channel,rising=sum(g['status']=='rising' for g in analysis['formats']),
                recent=analysis['recent_linked'],needs_review=len(analysis['needs_review']),
                writer=writer,scripts=[dict(topic=s['keyword'],hooks=s['hooks'],writer=s['writer'],
                evidence=p['status']) for s,p in zip(stories,plans)])
    save(root/(channel+'.json'),result)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--channel',choices=['tiktok','reels'],default='tiktok')
    parser.add_argument('--topic')
    parser.add_argument('--from-analysis')
    parser.add_argument('--library',type=Path)
    parser.add_argument('--local-model',action='store_true')
    args=parser.parse_args()
    sys.addaudithook(local_only if args.local_model else offline)
    os.umask(0o077)
    print(json.dumps(run(args.folder.resolve(),args.channel,args.topic,args.local_model,args.library,args.from_analysis),
                     ensure_ascii=False,indent=2))
