"""Render explicitly selected campaign takes privately, with local speech and local QA."""
import argparse
from functools import partial
import subprocess
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile

from production import audience, motion, patterns
from production.engine import ad_picture
from production.engine.__main__ import plan, encode, verify
from production.engine.audio import FPS, SR, decode, synthesize, produce
from production.engine.narration import selection
from trends.collect import read
from trends.__main__ import save
from .__main__ import run, private_dir
from .scripts import media, checksum, fingerprint
from .brief import clean
from . import cta, storyboard

ROOT = Path(__file__).resolve().parents[1]
SHOT_FIELDS = {'layout','bg','bg_seconds','headline','label','lines','button','note','corrected',
               'capture','offset','seconds','capture_width','capture_height','image','crop','split'}


def select(folder, name, package, slots, channel, take):
    if (not re.fullmatch('[a-z0-9][a-z0-9-]{0,62}',name) or not re.fullmatch('[a-f0-9]{20}',package)
            or not slots or len(set(slots))!=len(slots) or channel not in ('tiktok','reels') or take not in ('A','B')):
        raise ValueError('Select a campaign, script package, distinct slots, channel and take')
    home=folder/'campaigns'/name
    path=home/'scripts'/package/'briefs.json'
    if path.resolve()!=path or not path.is_file():
        raise ValueError('Use a local script package from this campaign')
    raw=path.read_bytes()
    data=json.loads(raw)
    items=data['items']
    # Rebuild the exact selection in memory and compare the immutable package, including media hashes.
    order=list(dict.fromkeys(i['slot'] for i in items))
    if not order or not all(type(n)==int for n in order):
        raise ValueError('Invalid package slots')
    scope=channel if len(order)==len(items) else None
    checked=run(folder,'scripts',name,slot=order,channel=scope)
    if checked.get('briefs')!=str(path) or raw!=path.read_bytes():
        raise ValueError('Stale script package. Review the latest scripts first.')
    if data['brief']['language']!='en':
        raise ValueError('Local campaign narration currently requires English')
    cfg=read(home/'ad-production.json')
    if (not isinstance(cfg,dict) or (cfg.get('package'),cfg.get('product'))!=(package,data['name'])
            or set(cfg)-{'product','package','descriptor','destination','disclosure','stories','presenter','logo'}
            or not isinstance(cfg.get('stories'),dict)):
        raise ValueError('Supply ad-production.json for this product and package')
    batch=[]
    for n in slots:
        slug=f'ad-{n:02}-{channel}'
        item=next((i for i in items if i['slug']==slug),None)
        if not item or slug not in cfg['stories']:
            raise ValueError('Missing selected script or production layout for '+slug)
        variant=next(v for v in item['variants'] if v['id']==slug+'-'+take)
        batch.append((item,variant,recipe(folder,item,variant,cfg)))
    return home,data,batch


def recipe(folder, item, variant, config):
    layout=config['stories'][item['slug']]
    if not isinstance(layout,dict) or set(layout)-{'focus','scenes'}:
        raise ValueError('Only focus and scenes may be supplied in a layout')
    shots=deepcopy(layout['scenes'])
    if not isinstance(shots,list) or len(shots)!=len(variant['blocks']):
        raise ValueError('Supply exactly one visual layout per script scene')
    cfg={key:clean(config[key],key) for key in ('descriptor','destination','disclosure')}
    cfg['focus']=layout.get('focus',[])
    if not isinstance(cfg['focus'],list) or not all(isinstance(k,str) for k in cfg['focus']):
        raise ValueError('Expected a list of caption keywords')
    paths=set(item['assets'])
    for key in ('presenter','logo'):
        if config.get(key):
            cfg[key]=clean(config[key],key)
            paths.add(cfg[key])
    for i,(s,b) in enumerate(zip(shots,variant['blocks'])):
        if not isinstance(s,dict) or set(s)-SHOT_FIELDS or s.get('layout') not in ('message','evidence','cta'):
            raise ValueError('Unknown ad shot or override')
        kind=s['layout']
        if (kind=='cta') != (i==len(shots)-1):
            raise ValueError('End the story with one CTA')
        for field in ['label','headline']+(['button'] if kind!='evidence' else []):
            clean(s[field],field)
        lines=s.get('lines')
        if (not isinstance(lines,list) or len(lines)>(3 if kind=='message' else 2)
                or (not lines and kind!='evidence')):
            raise ValueError('Check visual line count')
        for line in lines:
            clean(line,'display line')
        if s.get('bg'):
            paths.add(s['bg'])
            if not 0<float(s['bg_seconds'])<=120:
                raise ValueError('Invalid background length')
        if kind=='evidence':
            if bool(s.get('capture'))==bool(s.get('image')):
                raise ValueError('Use one verified still or recording for the evidence')
            if (s.get('image') or s.get('capture')) not in item['assets']:
                raise ValueError('Evidence must belong to the script asset list')
            if s.get('capture'):
                if (not 0<s['seconds']<=120 or not 0<=s['offset']<=7200 or
                        not 0<s['capture_height']<=s['capture_width'] or lines):
                    raise ValueError('Check capture bounds and leave the screen unobstructed')
        elif s.get('capture') or s.get('image'):
            raise ValueError('Only evidence scenes accept a capture')
        s.update(kind='story',delay=.07,caption_y=1296,fx=[[.12,'confirm' if s.get('corrected') else 'tap']])
        if b['track']=='CLIP':
            clip=item['clip']
            s.update(clip=clip['wav'],transcript=clip['transcript'],row=clip['row'],delay=0,fx=[])
        if 'split' in s and (type(s['split'])!=int or not 0<=s['split']<len(b['spoken'].split())):
            raise ValueError('Invalid caption split')
        if 'split' not in s and len(b['spoken'])>23:
            s['split']=len(b['spoken'].split())//2
    cfg['scenes']=shots
    cfg['files']={k:checksum(media(folder,k)) for k in sorted(paths)}
    if any(cfg['files'][k]!=v for k,v in item['assets'].items()):
        raise ValueError('Script evidence changed')
    return cfg


def prepare(job, folder, variant, cfg, voice):
    # Only copy approved inputs. Recipe fields never select a speech or portrait service.
    for key,digest in cfg['files'].items():
        dest=job/key
        dest.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(media(folder,key),dest)
        if checksum(dest)!=digest:
            raise ValueError('Source changed during assembly')
    cache=Path(tempfile.mkdtemp(dir=job))
    cfg.update(voice=voice,speed=1.02)
    tasks=[]
    blocks=variant['blocks']
    for i,(b,s) in enumerate(zip(blocks,cfg['scenes'])):
        if b['track']=='VO':
            file=cache/f'{i}.wav'
            s['recording']=str(file.relative_to(job))
            tasks.append(dict(text=b['spoken'],voice=voice,speed=cfg['speed'],output=str(file)))
    synthesize(tasks,ROOT/'.local/voice')
    frame=0
    for b,s in zip(blocks,cfg['scenes']):
        if b['track']=='NAT':
            duration=b['end']-b['start']
        else:
            duration=len(decode(job/(s.get('clip') or s['recording'])))/SR
            if b['track']=='VO':
                duration=max(1.8,duration+.22,2.7 if s['layout']=='cta' else 0)
        b['start']=frame/FPS
        frame+=math.ceil(duration*FPS-1e-8)
        b['end']=frame/FPS
    if frame>30*FPS:
        raise ValueError('Actual speech exceeds 30 seconds. Shorten the script.')


def make_cut(folder, home, package, data, entry, voice, revision=None, *, visual=None, experiment=None):
    item,variant,cfg=entry
    name=variant['id']
    parent=private_dir(experiment.parent if experiment else home/'cuts')
    origin=dict(package=package,revision=data['revision'],campaign=home.name,variant=name,
                layout=deepcopy(cfg),voice=voice,script=deepcopy(variant))
    if revision:
        origin['cta_revision']=revision
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        job=Path(temp)
        out=job/'output'
        out.mkdir()
        assets=job/'media'
        assets.mkdir()
        prepare(assets,folder,variant,cfg,voice)
        blocks,cfg=plan(data,name,cfg)
        sound=produce(blocks,cfg,assets,ROOT/'.local/voice',job,out)
        compositor=ad_picture.movie
        if visual:
            board=storyboard.direct(visual,entry,timed=True)
            origin['motion']=dict(engine='remotion',patterns=visual['id'],board=fingerprint(board))
            save(out/'storyboard.json',board)
            compositor=motion.movie(job,board)
        encode(blocks,cfg,assets,sound,job,out,compositor=compositor)
        verified=verify(out/'video.mp4',blocks[-1]['end'])
        video=checksum(out/'video.mp4')
        save(out/'inputs.json',origin)
        save(out/'timeline.json',dict(variant=name,voice=voice,scenes=blocks,sha256=video,**verified,
             state='local_draft',package=package,brief_sha256=checksum(home/'scripts'/package/'briefs.json'),
             presenter='retimed_local_video' if cfg.get('presenter') else None,
             narration=dict(provider='local',voice=voice)))
        target=experiment or parent/(name+'-'+fingerprint([origin,video]))
        if target.is_symlink():
            raise ValueError('Invalid output link')
        if target.exists():
            for file in out.iterdir():
                existing=target/file.name
                if existing.is_symlink() or not existing.is_file() or checksum(file)!=checksum(existing):
                    raise ValueError('Existing campaign cut has changed')
        else:
            out.rename(target)
    # The cut is private even if the evaluator fails. Never enqueue or publish here.
    result=dict(variant=name,video=str(target/'video.mp4'),seconds=blocks[-1]['end'],status='held')
    try:
        report=audience.evaluate(target,folder)
        audience.save(target,report)
        if revision or visual:
            result=cta.outcome(target,name,blocks[-1]['end'],report)
            if visual:
                result.update(storyboard=str(target/'storyboard.json'),engine='remotion')
            return result
        result.update(score=report['score'],blockers=report['blockers'],audit=str(target/'audience.json'),
                      status='ready_for_review' if report['passed'] else 'held')
    except Exception as exc:
        result.update(error='Quality audit failed: '+str(exc))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument('folder',type=Path)
    p.add_argument('name')
    p.add_argument('--package',required=True)
    p.add_argument('--channel',choices=['tiktok','reels','instagram'],required=True)
    p.add_argument('--take',choices=['A','B'],required=True)
    p.add_argument('--slot',type=int,action='append',required=True)
    p.add_argument('--voice-provider',choices=['local'])
    p.add_argument('--visual-engine',choices=['classic','remotion'],default='classic')
    p.add_argument('--storyboard-only',action='store_true')
    p.add_argument('--voice',default='af_heart')
    p.add_argument('--improve-cta',action='store_true')
    p.add_argument('--max-attempts',type=int,choices=range(1,cta.LIMIT+1))
    args=p.parse_args()
    if args.storyboard_only:
        if args.voice_provider or args.improve_cta:
            p.error('Storyboard preview does not generate speech or revise a CTA')
    elif not args.voice_provider:
        p.error('Choose --voice-provider local')
    if args.max_attempts and not args.improve_cta:
        p.error('--max-attempts requires --improve-cta')
    os.umask(0o077)
    try:
        folder=args.folder.resolve()
        home,data,batch=select(folder,args.name,args.package,args.slot,
                               'reels' if args.channel=='instagram' else args.channel,args.take)
        if args.storyboard_only:
            print(json.dumps(storyboard.preview(folder,home,args.package,batch),indent=2))
            return
        voice=selection(args)['voice']
        render=make_cut
        if args.visual_engine=='remotion':
            motion.check_runtime()
            report,_=patterns.snapshot(folder)
            render=partial(make_cut,visual=report)
        if args.improve_cta:
            results=[cta.improve(folder,home,args.package,data,entry,voice,args.max_attempts or cta.LIMIT,render)
                     for entry in batch]
        else:
            results=[render(folder,home,args.package,data,entry,voice) for entry in batch]
        print(json.dumps(dict(cuts=results,published=False),ensure_ascii=False,indent=2))
        if not all(r['status']=='ready_for_review' for r in results):
            raise SystemExit(2)
    except (ValueError,OSError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError) as exc:
        p.exit(1,f'Campaign render stopped: {exc}\n')


if __name__=='__main__':
    main()
