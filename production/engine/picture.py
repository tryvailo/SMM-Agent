"""Streaming 9:16 compositor for prepared art, app captures, type and presenter footage."""
from functools import lru_cache
from math import sin,pi
import subprocess as sp

from PIL import Image, ImageFont, ImageDraw, ImageFilter
import numpy as np
from .audio import FPS,SR,asset,decode

W,H=1080,1920
INK='#201f20'
RED='#ff5927'
CREAM='#fffcf4'
LIME='#c6f895'
YELLOW='#ffdd6f'


def clamp(t):
    return min(1,max(0,t))


def smooth(t):
    t=clamp(t)
    return t*t*(3-2*t)


def ease(t):
    return 1-(1-clamp(t))**3


@lru_cache(90)
def font(size,weight):
    f=ImageFont.truetype('/System/Library/Fonts/SFNS.ttf',size)
    f.set_variation_by_axes([100,60,400,weight])
    return f


def label(im,x,y,txt,size,colour=INK,weight=660,anchor='mm',stroke=0):
    ImageDraw.Draw(im).text((round(x),round(y)),txt,fill=colour,font=font(size,weight),
        anchor=anchor,stroke_width=stroke,stroke_fill='#201912')


def blank(w,h):
    return Image.new('RGBA',(w,h))


def layer(im,p,x,y,zoom=1,angle=0):
    if zoom<=.01:return
    if zoom!=1:p=p.resize((round(p.width*zoom),round(p.height*zoom)),Image.Resampling.LANCZOS)
    if angle:p=p.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True)
    im.paste(p,(round(x-p.width/2),round(y-p.height/2)),p)


@lru_cache(20)
def mask(w,h,r):
    m=Image.new('L',(w*2,h*2))
    ImageDraw.Draw(m).rounded_rectangle((0,0,w*2-1,h*2-1),2*r,fill=255)
    return m.resize((w,h),Image.Resampling.LANCZOS)


@lru_cache(12)
def shadow(w,h):
    m=blank(w+112,h+112)
    ImageDraw.Draw(m).rounded_rectangle((56,66,w+55,h+68),46,fill=(0,0,0,114))
    return m.filter(ImageFilter.GaussianBlur(24))


def frames(path,w,h,count,offset=0,seconds=None):
    rate=count/seconds if seconds else FPS
    graph=(f'fps={rate},scale={w}:{h}:force_original_aspect_ratio=increase:flags=bicubic,'
           f'crop={w}:{h},setsar=1')
    cmd=['ffmpeg','-nostdin','-loglevel','error','-threads','1','-ss',str(offset),
         '-protocol_whitelist','file,pipe','-i',str(path),'-an','-filter_threads','1','-vf',graph,
         '-frames:v',str(count),'-pix_fmt','rgb24','-f','rawvideo','-']
    with sp.Popen(cmd,stdout=sp.PIPE) as pipe:
        for i in range(count):
            raw=pipe.stdout.read(w*h*3)
            if len(raw)!=w*h*3:
                raise ValueError(f'Not enough frames for {path.name} at {i}')
            yield Image.frombytes('RGB',(w,h),raw)
        if pipe.wait(): raise ValueError('Video decode failed')


def amplitude(samples,fps):
    chunks=np.array_split(samples,round(len(samples)*fps/SR))
    x=np.array([np.sqrt(np.mean(c*c)) for c in chunks])
    return np.minimum(1,x/max(.001,np.percentile(x,90)))


def align(original,target,start,end):
    # Constrained time warp. Match vocal energy with monotonic source frames.
    n=len(target)
    seq=original[start:end+1]
    m=len(seq)
    if n<2 or m<2 or m>3*n: return np.linspace(start,end,n).astype(int)
    cost=np.full((n,m),np.inf)
    links=np.zeros((n,m),int)
    cost[0,0]=0
    for i in range(1,n):
        for j in range(m):
            opts=[cost[i-1,j-d]+.05*(d-1)**2 for d in range(min(3,j)+1)]
            k=int(np.argmin(opts))
            cost[i,j]=opts[k]+(seq[j]-target[i])**2+.03*(j-i*(m-1)/(n-1))**2
            links[i,j]=j-k
    result=[m-1]
    for i in range(n-1,0,-1):result.append(links[i,result[-1]])
    return np.array(result[::-1])+start


def avatar_track(blocks,shots,path,sound):
    old=amplitude(decode(path),24)
    voice=amplitude(sound,FPS)
    ids=[]
    for b,s in zip(blocks,shots):
        a,z=[round(b[k]*FPS) for k in ('start','end')]
        start,end,rest=[round(t*24) for t in s['perform']]
        if b['track']!='VO':
            ids.extend(np.linspace(start,rest,z-a).astype(int))
            continue
        lo=max(a,round(b['audio'][0]*FPS)-2)
        hi=min(z,round(b['audio'][1]*FPS)+2)
        ids.extend([start]*(lo-a))
        ids.extend(align(old,voice[lo:hi],start,end))
        ids.extend(np.linspace(end,rest,z-hi).astype(int))
    return ids,voice


def presenter(path,ids):
    cache={}
    needed=set(ids)
    for j,p in enumerate(frames(path,252,448,max(ids)+1,seconds=(max(ids)+1)/24)):
        if j not in needed:continue
        rgb=np.array(p.crop((0,8,252,260)),dtype=np.float32)
        r,g,b=rgb.transpose(2,0,1)
        key=((np.minimum(g-r,g-b)-5)/37).clip(0,1)
        g[:]=np.minimum(g,np.maximum(r,b)+2)
        plate=Image.new('RGB',(252,252),'#edc9a0')
        matte=Image.fromarray(((1-key)*255).astype('uint8')).filter(ImageFilter.GaussianBlur(.55))
        plate.paste(Image.fromarray(rgb.astype('uint8')),mask=matte)
        plate=plate.resize((206,206),Image.Resampling.LANCZOS)
        plate.putalpha(mask(206,206,103))
        cache[j]=plate
    return cache


def host(im,portrait,level):
    d=ImageDraw.Draw(im)
    d.ellipse((70,232,288,450),fill=CREAM)
    layer(im,portrait,179,341)
    if level>.065:
        d.ellipse((229,382,292,445),fill=RED)
        for j,k in enumerate([.38,.82,1,.64,.34]):
            h=int(3+13*level*k)
            x=244+8*j
            d.rounded_rectangle((x-2,414-h,x+2,414+h),radius=2,fill='white')


def cursor(p,x,y):
    d=ImageDraw.Draw(p)
    points=[(x+a,y+b) for a,b in [(0,0),(1,76),(20,59),(34,91),(50,84),(36,53),(63,53),(0,0)]]
    d.polygon(points,'white')
    d.line(points,fill='#121315',width=6,joint='curve')


def captions(im,b,t):
    for a,z,text in b.get('cues',[]):
        if not a<=t<z:continue
        size=76
        while size>42 and font(size,770).getlength(text)>826:size-=2
        f=font(size,770)
        if f.getlength(text)>826:raise ValueError('Caption too long, split the phrase')
        w=round(f.getlength(text))+66
        p=blank(w,124)
        ImageDraw.Draw(p).rounded_rectangle((0,0,w-1,123),32,fill=(15,16,19,235))
        x=33
        for word in text.split():
            focus=word.strip('.,?!').lower() in b['focus']
            label(p,x,59,word,size,YELLOW if focus else '#ffffff',770,'lm')
            x+=f.getlength(word+' ')
        layer(im,p,508,b.get('caption_y',1270)+10*(1-ease((t-a)/.12)))
        return


GENERIC = {'footage','card','cta'}


def renderer(product,cfg):
    """Only trusted, machine-local extensions may implement nonstandard shots.

    Never load Python from a product checkout, a recipe, or a downloaded asset.
    """
    from pathlib import Path
    import importlib.util
    import sys
    import hashlib
    import re
    if all(s['kind'] in GENERIC for s in cfg['scenes']):
        return None
    root=Path(__file__).resolve().parents[2]
    product=product.resolve()
    if product.parent!=root/'products' or not re.fullmatch('[a-z0-9-]+',product.name):
        raise ValueError('Custom scene unavailable. Use footage, card or cta.')
    base=root/'.local'/'renderers'/product.name
    file=base/'__init__.py'
    if not file.is_file() or file.resolve()!=file:
        raise ValueError('No trusted renderer for this product')
    key='_local_renderer_'+hashlib.sha256(str(base).encode()).hexdigest()
    if key not in sys.modules:
        spec=importlib.util.spec_from_file_location(key,file)
        plugin=importlib.util.module_from_spec(spec)
        sys.modules[key]=plugin
        try:spec.loader.exec_module(plugin)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]


def card(im,shot,block,logo,cfg):
    title=shot.get('headline') or block.get('overlay') or cfg['name']
    action=shot.get('message') or (cfg.get('url') if shot['kind']=='cta' else '')
    if logo is not None:layer(im,logo,506,510,1.6)
    for text,y,size,color in [(cfg['name'],657,44,CREAM),(title,808,78,'white'),(action,961,56,YELLOW)]:
        if not text or (y==657 and title==text):continue
        while size>32 and font(size,730).getlength(text)>860:size-=2
        if font(size,730).getlength(text)>860:raise ValueError('Shorten scene label')
        label(im,506,y,text,size,color,730,stroke=1)


def movie(blocks,cfg,media,sound):
    plugin=cfg.get('_renderer')
    close=plugin.CLOSE if plugin else set()
    direct=cfg.get('_performance')
    if cfg.get('performance') and direct is None:
        raise ValueError('Generate the synced presenter before encoding')
    if direct is not None:
        count=round(blocks[-1]['end']*FPS)
        synced=frames(direct,512,512,count)
        voice=amplitude(sound,FPS)
    elif cfg.get('avatar'):
        avatar=asset(media,cfg['avatar'])
        ids,voice=avatar_track(blocks,cfg['scenes'],avatar,sound)
        faces=presenter(avatar,ids)
        close_ids={ids[i] for b,s in zip(blocks,cfg['scenes']) if s['kind'] in close
                   for i in range(round(b['start']*FPS),round(b['end']*FPS))}
        heads=plugin.headshots(avatar,close_ids) if plugin else {}
    logo=None
    if cfg.get('logo'):
        logo=Image.open(asset(media,cfg['logo'])).convert('RGBA').resize((84,84),Image.Resampling.LANCZOS)
    dark=Image.new('RGB',(W,H),'#130f0f')
    shade=Image.fromarray(np.interp(np.arange(H),[0,370,950,1340,H],[135,72,60,122,173]).astype('uint8')[:,None]).resize((W,H))
    for b,s in zip(blocks,cfg['scenes']):
        a,z=round(b['start']*FPS),round(b['end']*FPS)
        signal=sound[round(b['start']*SR):round(b['end']*SR)]
        back=frames(asset(media,s['bg']),W,H,z-a,s.get('offset',0))
        for i,frame in enumerate(back,a):
            t=(i-a)/FPS
            im=Image.composite(dark,frame,shade)
            head=portrait=None
            if direct is not None:
                shot=next(synced)
                if s['kind'] in close:
                    head=shot
                    head.putalpha(mask(512,512,61))
                else:
                    portrait=shot.crop((47,1,465,419)).resize((206,206),Image.Resampling.LANCZOS)
                    portrait.putalpha(mask(206,206,103))
            elif cfg.get('avatar'):
                head=heads.get(ids[i])
                if s['kind'] not in close:portrait=faces[ids[i]]
            if s['kind'] in ('card','cta'):
                card(im,s,b,logo,cfg)
            elif s['kind']!='footage':
                if not plugin:raise ValueError('Missing scene renderer')
                plugin.render(im,s,t,media,logo,cfg,signal,head)
            if portrait is not None:host(im,portrait,voice[i] if b['track']=='VO' else 0)
            captions(im,b,i/FPS)
            yield im
