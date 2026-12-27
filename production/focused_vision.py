"""Bounded P2 pass over P1 evidence. Reuse original captions, never resample a timestamp."""
from copy import deepcopy
from pathlib import Path
import re
import subprocess as sp

import numpy as np
from PIL import Image
from . import frames, optical_flow, tracking, transcribe, vision

WORKER=Path(__file__).with_name('focus_worker.py')
PHONE=re.compile(r'\b(?:smartphone|mobile phone|phone|iphone)s?\b',re.I)
DISPLAY=re.compile(r'\b(?:laptop|display|screen|monitor|settings|interface|tablet)\b',re.I)


def caption(row):
    return row.get('wide_text','')+' '+row['text']


def adaptive(images,scenes,changes):
    """First post-change view plus the strongest unsampled motion away from it."""
    taken={round(r['start']*frames.FPS) for r in scenes}
    delta=frames.measure(images)['delta']
    selected=[]
    def add(i,reason):
        if 0<=i<len(images) and taken and min(abs(i-j) for j in taken)>=2:
            selected.append((i,reason))
            taken.add(i)
            return True
        return False
    for t in changes:
        if add(round(t*frames.FPS)+2,'after_change'):
            break
    for i in sorted(range(1,len(images)),key=lambda i:-delta[i]):
        if delta[i]<.025:
            break
        if add(i,'motion_peak'):
            break
    return sorted(selected)


def proposals(cv,images,tracks,changes,scenes):
    """Allow an auxiliary rectangle only near a phone caption, with repeated support."""
    anchors=[s['start'] for s in scenes if PHONE.search(caption(s))]
    if not anchors:
        return []
    seq=[]
    for i,img in enumerate(images):
        tm=i/frames.FPS
        options=[]
        if min(abs(t-tm) for t in anchors)<=1.25:
            for fill,b in optical_flow.panels(cv,img):
                if b[2]<.1 or b[3]<.11 or (fill<.68 and b[2]<.35):
                    continue
                if any(t['kind']=='portrait' and any(abs(time-tm)<=.25 and tracking.overlap(box,b)>.3
                        for time,box in t['path']) for t in tracks):
                    continue
                options.append(dict(kind='panel',box=b,ratio=.5,confidence=fill))
        seq.append(options)
    extra=[]
    for t in tracking.link(seq,changes,min_height=.11):
        if any(tracking.near_track(t,a,changes) for a in anchors):
            t['origin']='contour'
            extra.append(t)
    return extra


def follow(images,boxes,changes,scenes):
    cv=optical_flow.backend()
    tracks=tracking.link(boxes['frames'],changes)
    status='unavailable'
    if cv is not None and boxes['status']=='ok':
        try:
            trial=deepcopy(tracks)
            trial.extend(proposals(cv,images,trial,changes,scenes))
            optical_flow.extend(cv,images,trial,changes,tracking.overlap)
            tracks=trial
            status='ok'
        except cv.error:
            status='failed'
    result=tracking.annotate(tracks,images,changes,scenes,boxes['status'],len(boxes['frames']))
    result['flow']=dict(status=status,version=cv.__version__ if cv is not None else None,
                        estimated=sum(len(t.get('estimated',[])) for t in tracks))
    return result


def screens(tracks,scenes):
    # Prefer directly observed panels and sample at most two different moments.
    options=[]
    for t in tracks:
        if t['role'] not in ('phone_candidate','display_candidate'):
            continue
        for time,box in t['path']:
            if time in t.get('estimated',[]):
                continue
            score=(t['role']=='phone_candidate',box[2]*box[3],time)
            options.append((score,dict(time=time,box=box,track=t['id'],kind=t['role'])))
    views=[]
    for _,candidate in sorted(options,key=lambda p:p[0],reverse=True):
        if any(v['track']==candidate['track'] or abs(v['time']-candidate['time'])<1 for v in views):
            continue
        views.append(candidate)
        if len(views)==2:
            break
    if not views:
        # A screen recording or an occluded device can lack a reliable rectangle.
        rows=[r for r in scenes if DISPLAY.search(caption(r)) or PHONE.search(caption(r))]
        if rows:
            row=max(rows,key=lambda r:(bool(PHONE.search(caption(r))),r['start']))
            views.append(dict(time=row['start'],box=[0,0,1,1],kind='scene',track=None))
    return sorted(views,key=lambda r:r['time'])


def crop_frames(path,views,folder):
    # Same padded coordinate space as Vision, at four times the linear resolution.
    indices=[round(v['time']*frames.FPS) for v in views]
    select='+'.join(f'eq(n\\,{i})' for i in indices)
    w,h=4*frames.W,4*frames.H
    vf=(f'fps={frames.FPS},select={select},scale={w}:{h}:force_original_aspect_ratio=decrease,'
        f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2')
    transcribe.tool(transcribe.ffmpeg(path)+['-an','-vf',vf,'-fps_mode','passthrough','-start_number','0',
        '-frames:v',str(len(indices)),str(folder/'source-%d.png')],120)
    for i,r in enumerate(views):
        x,y,bw,bh=r['box']
        left=max(0,int((x-.035)*w))
        top=max(0,int((y-.025)*h))
        with Image.open(folder/f'source-{i}.png') as frame:
            patch=frame.crop((left,top,min(w,int((x+bw+.035)*w)),min(h,int((y+bh+.025)*h))))
            patch.thumbnail((720,900))
            patch.save(folder/f'frame-{i}.png')
    return indices


def infer(runtime,folder,indices,mode):
    python,model=runtime
    cache=vision.LOCAL/'vision-cache'
    if cache.is_symlink():
        raise ValueError('Unexpected model cache link')
    cache.mkdir(exist_ok=True,mode=0o700)
    cmd=[str(python),'-I','-B',str(WORKER),str(model),str(cache),str(folder),str(len(indices)),mode]
    return vision.parse(transcribe.tool(cmd,600),indices)


def inspect(path,boxes,changes,scenes,runtime,work,preflight):
    _,images=frames.sample(path,local_video=True)
    selected=adaptive(images,scenes,changes)
    result=dict(status='ok',extra=[],screens=[],warnings=[])
    if selected:
        preflight()
        try:
            folder=work/'adaptive'
            folder.mkdir()
            for i,(j,_) in enumerate(selected):
                Image.fromarray(images[j]).save(folder/f'frame-{i}.png')
            extra=infer(runtime,folder,[j for j,_ in selected],'scene')
            result['extra']=[dict(r,adaptive=reason) for r,(_,reason) in zip(extra,selected)]
        except (ValueError,OSError,sp.SubprocessError):
            result['warnings'].append('adaptive_unavailable')
    combined=sorted(scenes+result['extra'],key=lambda r:r['start'])
    result['tracking']=follow(images,boxes,changes,combined)
    del images
    views=screens(result['tracking']['tracks'],combined)
    if views:
        preflight()
        try:
            folder=work/'screens'
            folder.mkdir()
            indices=crop_frames(path,views,folder)
            rows=infer(runtime,folder,indices,'screen')
            result['screens']=[dict(row,**view) for row,view in zip(rows,views)]
        except (ValueError,OSError,sp.SubprocessError):
            result['warnings'].append('screens_unavailable')
    if result['warnings'] or result['tracking']['flow']['status']=='failed':
        result['status']='partial'
    return result
