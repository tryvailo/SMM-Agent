"""Local, shot-bounded tracking. A detection is a shape, not an identity."""
import json
import re
import subprocess
import sys
from pathlib import Path
from . import frames,transcribe

WORKER=Path(__file__).with_name('track-objects.swift')


def detect(path,work):
    if sys.platform!='darwin':
        return dict(status='unavailable',frames=[])
    try:
        _,images=frames.sample(path,local_video=True)
        folder=work/'tracking'
        folder.mkdir()
        for i,image in enumerate(images):
            frames.Image.fromarray(image).save(folder/f'{i}.png')
        count=len(images)
        del images
        output=transcribe.tool(['/usr/bin/swift',str(WORKER),str(folder),str(count)],240)
        boxes=json.loads(output)
        if len(boxes)!=count:
            raise ValueError('Incomplete sequence')
        return dict(status='ok',frames=boxes)
    except (OSError,subprocess.SubprocessError,ValueError):
        return dict(status='unavailable',frames=[])


def overlap(a,b):
    x,y,w,h=a
    u,v,s,t=b
    area=max(0,min(x+w,u+s)-max(x,u))*max(0,min(y+h,v+t)-max(y,v))
    return area/max(1e-9,w*h+s*t-area)


def candidates(detections,min_height=.15):
    kept=[]
    for obj in sorted(detections,key=lambda r:-r['confidence']):
        x,y,w,h=obj['box']
        if not (.1<=h<=1.1 and .075<=w<=1.1 and 0<=x+w/2<=1 and 0<=y+h/2<=1):
            continue
        if obj['kind']=='person':
            kind='person'
        elif .32<=obj['ratio']<=.62 and h>=min_height and y+h/2>.2:
            kind='portrait'
        elif 1.15<=obj['ratio']<=2.35 and w>=.32 and h>=.13:
            kind='landscape'
        else:
            continue
        box=[round(n,4) for n in obj['box']]
        if any(k==kind and overlap(b,box)>.7 for k,b in kept):
            continue
        kept.append((kind,box))
    return kept


def link(sequence,changes,fps=frames.FPS,min_height=.15):
    """One-to-one associations by box overlap. Never infer across shot boundaries."""
    active=[]
    tracks=[]
    cuts={round(t*fps) for t in changes}
    for i,objects in enumerate(sequence):
        if i in cuts:
            active=[]
        active=[t for t in active if i-t['last']<=fps]
        boxes=candidates(objects,min_height)
        scores=[]
        for j,t in enumerate(active):
            for k,(kind,box) in enumerate(boxes):
                if t['kind']!=kind:
                    continue
                similarity=overlap(t['path'][-1][1],box)
                gap=i-t['last']-1
                if similarity>=.28+.055*gap:
                    scores.append((similarity-.05*gap,j,k))
        matched=set()
        for _,j,k in sorted(scores,reverse=True):
            t=active[j]
            if k in matched or t['last']==i:
                continue
            t['path'].append([i/fps,boxes[k][1]])
            t['last']=i
            matched.add(k)
        for k,(kind,box) in enumerate(boxes):
            if k not in matched:
                t=dict(kind=kind,last=i,path=[[i/fps,box]])
                tracks.append(t)
                active.append(t)
    return [dict(kind=t['kind'],path=t['path'],start=t['path'][0][0],end=t['path'][-1][0])
            for t in tracks if len(t['path'])>=3 and len(t['path'])>=(t['last']-t['path'][0][0]*fps)*.45]


def control(image,box):
    """A red control on a bright portrait panel is a visual cue, not proof of recording."""
    import numpy as np
    x,y,w,h=box
    crop=image[max(0,int(y*frames.H)):int((y+h)*frames.H),
               max(0,int(x*frames.W)):int((x+w)*frames.W)]
    if not crop.size or (crop.min(axis=2)>145).mean()<.32:
        return False
    r,g,b=crop[int(.56*len(crop)):].astype('int16').transpose(2,0,1)
    red=(r>145)&(r-g>65)&(r-b>40)
    return bool(int(red.sum())>=8 and .002<red.mean()<.09)


def near_track(track,time,changes):
    """A caption outside the track can support it within half a second of one end."""
    nearest=max(track['start'],min(track['end'],time))
    left,right=sorted((time,nearest))
    return right-left<=.5 and not any(left<cut<=right for cut in changes)


def describe(path,boxes,changes,scenes):
    tracks=link(boxes['frames'],changes)
    images=None
    if any(t['kind']=='portrait' for t in tracks):
        _,images=frames.sample(path,local_video=True)
    return annotate(tracks,images,changes,scenes,boxes['status'],len(boxes['frames']))


def annotate(tracks,images,changes,scenes,status,samples):
    for j,t in enumerate(tracks,1):
        t['id']='T'+str(j)
        nearby=[(i,r) for i,r in enumerate(scenes,1) if near_track(t,r['start'],changes)]
        pattern={'person':r'person|woman|man|people','portrait':r'phone|mobile',
                 'landscape':r'laptop|monitor|computer'}[t['kind']]
        t['anchors']=['V'+str(i) for i,r in nearby if re.search(pattern,r.get('wide_text','')+' '+r['text'],re.I)]
        if t['kind']=='portrait':
            t['control_hits']=sum(control(images[round(tm*frames.FPS)],b) for tm,b in t['path'])
        t['role']={'portrait':'phone_candidate','landscape':'display_candidate','person':'person'}[t['kind']] if t['anchors'] else t['kind']
        t['span']=round(t['end']-t['start'],2)
    return dict(status=status,tracks=tracks,samples=samples)
