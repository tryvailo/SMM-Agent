"""Private, offline Remotion adapter. Only prepared local pixels reach Chromium."""
import os
from pathlib import Path
import subprocess as sp

import numpy as np
from PIL import Image

from production.engine.audio import FPS, STEP, asset
from production.engine.picture import frames
from production.engine.retime import portraits
from trends.__main__ import save

HERE=Path(__file__).resolve().parent


def check_runtime():
    if not (HERE/'node_modules'/'@remotion'/'renderer'/'package.json').is_file():
        raise ValueError('Install the locked local renderer in production/motion first')
    browser=Path(os.environ.get('SMM_CHROME',''))
    if not browser.is_absolute() or not browser.is_file() or not os.access(browser,os.X_OK):
        raise ValueError('Set SMM_CHROME to a local Chrome Headless Shell executable')


def still(path, output, crop=None):
    with Image.open(path) as im:
        if crop is not None:
            left,top,right,bottom=crop
            if not (0<=left<right<=im.width and 0<=top<bottom<=im.height):
                raise ValueError('Evidence crop out of bounds')
            im=im.crop(crop)
        im.thumbnail((1400,1400))
        im.convert('RGBA').save(output)


def prepare(job,board,blocks,cfg,media,signal):
    public=job/'public'
    public.mkdir()
    count=round(blocks[-1]['end']*FPS)
    face=portraits(asset(media,cfg['presenter']),blocks,signal) if cfg.get('presenter') else None
    # A fixed asset namespace prevents unreviewed files, URLs and private paths entering the bundle.
    if cfg.get('logo'):
        still(asset(media,cfg['logo']),public/'logo.png')
    shots=[]
    for i,(direction,b,s) in enumerate(zip(board['shots'],blocks,cfg['scenes'])):
        a,z=(round(b[k]*FPS) for k in ('start','end'))
        n=z-a
        art={k:s[k] for k in ('label','lines','button','note','corrected','qualifier','address') if k in s}
        if s.get('image'):
            still(asset(media,s['image']),public/f'proof{i}.png',s['crop'])
            art['image']=True
        if s.get('control'):
            still(asset(media,s['control']),public/f'control{i}.png')
            art['control']=True
        if s.get('capture'):
            reel=frames(asset(media,s['capture']),946,round(946*s['capture_height']/s['capture_width']),
                        n,offset=s['offset'],seconds=s['seconds'])
            for j,img in enumerate(reel):
                img.save(public/f'proof{a+j}.jpg',quality=97)
            art['capture']=True
        if s.get('bg') and board.get('concept')!='paper':
            for j,img in enumerate(frames(asset(media,s['bg']),360,640,n,seconds=s['bg_seconds'])):
                img.save(public/f'bg{a+j}.jpg',quality=83)
            art['background']=True
        if face:
            for j in range(n):
                img=next(face)
                if img is not None:
                    img.convert('RGB').save(public/f'person{a+j}.jpg',quality=96)
                    art['portrait']=True
        cues=[(round(x*FPS),round(y*FPS),text) for x,y,text in b.get('cues',[])]
        shots.append(dict(**{k:v for k,v in direction.items() if k!='evidence'},**art,
                          first=a,last=z,cues=cues,index=i,captionY=b.get('caption_y',1296)))
    levels=np.sqrt(np.mean(signal[:count*STEP].reshape(count,STEP)**2,axis=1))
    return dict(frames=count,shots=shots,concept=board.get('concept'),name=cfg['name'],logo=bool(cfg.get('logo')),fps=FPS,
                descriptor=cfg['descriptor'],destination=cfg['destination'],disclosure=cfg['disclosure'],
                levels=np.minimum(1,levels*6).round(3).tolist())


def movie(job,board):
    def compositor(blocks,cfg,media,signal):
        check_runtime()
        save(job/'motion.json',prepare(job,board,blocks,cfg,media,signal))
        sequence=job/'sequence'
        sequence.mkdir()
        sp.run(['node','render.mjs',str(job)],cwd=HERE,check=True,timeout=900)
        for i in range(round(blocks[-1]['end']*FPS)):
            with Image.open(sequence/f'{i}.jpg') as im:
                if im.size!=(1080,1920):
                    raise ValueError('Unexpected Remotion frame size')
                yield im.convert('RGB')
    return compositor
