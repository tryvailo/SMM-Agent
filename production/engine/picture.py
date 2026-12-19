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


def archive_frames(shot,cfg,media,count):
    """Use a full photograph on a soft background. Keep document edges visible."""
    from PIL import ImageOps
    with Image.open(asset(media,shot['image'])) as raw:
        photo=ImageOps.exif_transpose(raw).convert('RGB')
    bg=ImageOps.fit(photo,(216,384)).filter(ImageFilter.GaussianBlur(10)).resize((W,H))
    bg=Image.blend(bg,Image.new('RGB',(W,H),'#101b19'),.78)
    accent='#f1cc88'
    def fit(txt,max_size,width,weight):
        for size in range(max_size,18,-1):
            if font(size,weight).getlength(txt)<=width:return size
        raise ValueError('Shorten archive title or credit')
    name=cfg['name']
    label(bg,90,231,name,fit(name,39,594,680),'#fcf5e8',680,'lm')
    label(bg,922,231,shot['medium'].upper(),29,accent,630,'rm')
    d=ImageDraw.Draw(bg)
    d.line((90,281,922,281),fill='#978e73',width=2)
    heading=shot['heading']
    for size in range(78,32,-2):
        face=ImageFont.truetype('/System/Library/Fonts/Supplemental/Georgia.ttf',size)
        lines=['']
        for word in heading.split():
            more=(lines[-1]+' '+word).strip()
            if face.getlength(more)>825:lines.append(word)
            else:lines[-1]=more
        if len(lines)<=2 and max(map(face.getlength,lines))<=825:break
    else:raise ValueError('Shorten archive heading')
    for n,txt in enumerate(lines):
        d.text((90,415+(n-(len(lines)-1)/2)*size*1.12),txt,fill='#fff7e5',font=face,anchor='lm')
    credit=shot['credit']
    label(bg,90,1504,credit,fit(credit,30,820,490),accent,490,'lm')
    photo=ImageOps.contain(photo,(812,680),Image.Resampling.LANCZOS)
    for i in range(count):
        im=bg.copy()
        progress=i/max(1,count-1)
        zoom=1+.028*smooth(progress)
        w,h=round(photo.width*zoom),round(photo.height*zoom)
        x,y=506-w//2,908-h//2
        im.paste(photo.resize((w,h),Image.Resampling.BILINEAR),(x,y))
        draw=ImageDraw.Draw(im)
        draw.rectangle((x-2,y-2,x+w+1,y+h+1),outline='#e5daca',width=2)
        draw.line((90,281,90+round(832*progress),281),fill=accent,width=4)
        yield im


GENERIC = {'footage','card','cta','story','archive'}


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


def story_frames(shot,block,cfg,media,logo,count,sound):
    """Original typography and an optional product capture. Never simulate product UI."""
    role=shot['role']
    dark=role in ('hook','clip','cta')
    bg,fg,accent=('#102b29','#fffbea','#dafa81') if dark else ('#fff9eb','#102b29','#17614e')
    plate=Image.new('RGB',(W,H),bg)
    example=cfg.get('example',{})
    correction=example and role in ('hook','result')
    moving=None
    if shot.get('capture'):
        moving=frames(asset(media,shot['capture']),856,510,count)
    title=block['spoken']
    picture=None
    if shot.get('image') and not moving:
        with Image.open(asset(media,shot['image'])) as src:
            picture=src.convert('RGBA')
        if shot.get('crop'):
            picture=picture.crop(tuple(shot['crop']))
        ratio=min(856/picture.width,560/picture.height)
        picture=picture.resize((round(picture.width*ratio),round(picture.height*ratio)),Image.Resampling.LANCZOS)
        picture.putalpha(mask(*picture.size,26))
    if logo is not None:layer(plate,logo,390,344,.86)
    brand_size=64
    while brand_size>32 and font(brand_size,720).getlength(cfg['name'])>442:brand_size-=2
    label(plate,644,344,cfg['name'],brand_size,fg,720)
    if example.get('descriptor'):
        label(plate,644,424,example['descriptor'],40,fg,610)
    if picture is not None or moving:
        title=example.get('instruction' if role=='action' else 'source',cfg['keyword'])
    if role=='cta':
        title=example.get('button',title)
    if correction:
        title=example['context']
    lines=[]
    for size in range(64 if picture or moving or correction else 104,37,-2):
        lines=['']
        for word in title.split():
            value=(lines[-1]+' '+word).strip()
            if font(size,760).getlength(value)>836:lines.append(word)
            else:lines[-1]=value
        if len(lines)<=(2 if picture else 4) and all(font(size,760).getlength(v)<=836 for v in lines):break
    else:raise ValueError('Shorten the display text')
    center=536 if picture or moving or correction else 748
    if role=='cta':
        dest=cfg.get('url','')
        if dest:
            size=88
            while size>36 and font(size,680).getlength(dest)>810:size-=2
            if font(size,680).getlength(dest)>810:raise ValueError('Use a short display destination.')
            label(plate,508,1440,dest,size,accent,680)
    levels=np.array([np.max(abs(c)) for c in np.array_split(sound,68)])
    levels/=max(.001,max(levels))
    for index in range(count):
        progress=index/max(1,count-1)
        t=index/FPS
        im=plate.copy()
        d=ImageDraw.Draw(im)
        d.rounded_rectangle((84,184,934,192),4,fill='#366461' if dark else '#cdd9ce')
        fraction=(block['start']+t)/cfg['_duration']
        d.rounded_rectangle((84,184,92+round(842*fraction),192),4,fill=accent)
        for n,line in enumerate(lines):
            y=center+(n-(len(lines)-1)/2)*size*1.08+44*(1-ease((t-.04*n)/.35))
            label(im,510,y,line,size,accent if n==len(lines)-1 and role!='cta' else fg,760)
        if correction:
            rect=(82,662,938,1074)
            d.rounded_rectangle(rect,42,fill='#ffffff',outline='#dbe0dc',width=3)
            label(im,150,740,'DRAFT' if role=='hook' else 'UPDATED',42,'#47645c',700,'lm')
            changed=role=='result'
            for value in (example['before'],example['after']):
                if font(66,720).getlength(value)>760:raise ValueError('Shorten example labels')
            if not changed:
                label(im,506,856,example['before'],66,INK,720)
            if changed:
                label(im,506,856,'Was: '+example['before'],48,'#666666',650)
                label(im,506,972+36*(1-ease(t/.35)),example['after'],66,'#126845',720)
            else:
                label(im,506,972,example.get('prompt','Check this first'),52,'#c04422',650)
        if moving:
            screen=next(moving)
            im.paste(screen,(82,668),mask(856,510,28))
        if picture:
            layer(im,picture,510,932+24*(1-ease(t/.36)),.96+.04*ease(t/.36))
        if role=='clip' and (not picture or picture.height<=410):
            for j,v in enumerate(levels):
                x=100+12*j
                h=round(6+38*v)
                d.rounded_rectangle((x,1188-h,x+6,1188+h),3,fill=accent if j<=68*progress else
                                    ('#48706b' if dark else '#bdcec6'))
        yield im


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
        if s['kind']=='archive':
            back=archive_frames(s,cfg,media,z-a)
        elif s['kind']=='story':
            back=story_frames(s,b,dict(cfg,_duration=blocks[-1]['end']),media,logo,z-a,signal)
        else:
            back=frames(asset(media,s['bg']),W,H,z-a,s.get('offset',0))
        for i,frame in enumerate(back,a):
            t=(i-a)/FPS
            im=frame if s['kind'] in ('archive','story') else Image.composite(dark,frame,shade)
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
            elif s['kind'] not in ('footage','story','archive'):
                if not plugin:raise ValueError('Missing scene renderer')
                plugin.render(im,s,t,media,logo,cfg,signal,head)
            if portrait is not None:host(im,portrait,voice[i] if b['track']=='VO' else 0)
            captions(im,b,i/FPS)
            yield im
