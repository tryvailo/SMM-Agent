"""Product-neutral portrait layout for campaign drafts, evidence and closing cards."""
from PIL import Image, ImageDraw
from .audio import asset, FPS
from .picture import (W,H,frames,mask,layer,blank,label,font,ease,shadow,captions,cursor)
from .retime import portraits

INK='#16232f'
TEAL='#116957'
MINT='#abf2ce'
GOLD='#ffda76'


def line(im,x,y,text,size,limit,colour=INK,weight=680,anchor='lm'):
    while size>30 and font(size,weight).getlength(text)>limit:
        size-=2
    if font(size,weight).getlength(text)>limit:
        raise ValueError('Shorten ad display text')
    label(im,x,y,text,size,colour,weight,anchor)


def plate(w,h,color):
    p=blank(w,h)
    ImageDraw.Draw(p).rounded_rectangle((0,0,w-1,h-1),36,fill=color)
    return p


def panel(shot,media):
    p=plate(840,530,'#fffefa')
    d=ImageDraw.Draw(p)
    if shot.get('address') and len(shot['lines'])==2:
        line(p,420,86,shot['address'],78,758,TEAL,770,'mm')
        d.rounded_rectangle((42,158,798,278),60,fill=GOLD)
        line(p,420,216,shot['button'],55,706,INK,745,'mm')
        return p
    d.line((42,105,798,105),'#e0e4e2',3)
    line(p,42,57,shot['label'],37,750,TEAL)
    if shot.get('control'):
        with Image.open(asset(media,shot['control'])) as im:
            if not 1.5 <= im.width/im.height <= 5:
                raise ValueError('Use a wide crop of the landing control')
            scale=min(740/im.width,248/im.height)
            size=(round(im.width*scale),round(im.height*scale))
            p.paste(im.convert('RGB').resize(size,Image.Resampling.LANCZOS),((840-size[0])//2,365-size[1]//2))
    if shot.get('image'):
        with Image.open(asset(media,shot['image'])) as im:
            x,y,r,b=shot['crop']
            if not 0<=x<r<=im.width or not 0<=y<b<=im.height:
                raise ValueError('Crop outside source image')
            crop=im.convert('RGB').crop((x,y,r,b))
            scale=min(776/crop.width,241/crop.height)
            crop=crop.resize((max(1,round(crop.width*scale)),max(1,round(crop.height*scale))),Image.Resampling.LANCZOS)
            p.paste(crop,((840-crop.width)//2,229-crop.height//2))
    return p


def paint(base,shot,t,screen):
    p=base.copy()
    d=ImageDraw.Draw(p)
    mode=shot['layout']
    lines=shot['lines']
    if mode=='message':
        corrected=shot.get('corrected',False)
        for i,text in enumerate(lines):
            y=178+84*i
            if i==len(lines)-1:
                width=round(740*ease((t-.18)/.46))
                if width>5:
                    d.rounded_rectangle((40,y-36,40+width,y+39),12,fill='#c8f5de' if corrected else '#ffe6ae')
            line(p,55,y,text,63,713)
        d.line((40,406,800,406),'#d9dfde',2)
        d.rounded_rectangle((43,426,292,508),41,fill=TEAL if corrected else '#265ed8')
        line(p,168,465,shot['button'],39,210,'white',650,'mm')
        if corrected:
            line(p,770,465,shot['note'],36,455,TEAL,670,'rm')
        else:
            k=ease(t/.64)
            cursor(p,round(518-266*k),round(369+57*k))
    elif mode=='evidence':
        if screen is not None:
            p.paste(screen,(36,116))
        if lines:
            d.rounded_rectangle((31,357,809,507),18,fill='#ddf7eb')
            for j,text in enumerate(lines):
                y=429+(j-(len(lines)-1)/2)*62
                line(p,420,y,text,51,737,TEAL,720,'mm')
    elif shot.get('control'):
        line(p,420,170,shot['address'],78,758,TEAL,770,'mm')
        cursor(p,round(735-119*ease((t-.38)/.62)),round(416-77*ease((t-.38)/.62)))
    elif shot.get('address') and len(lines)==2:
        for j,text in enumerate(lines):
            y=350+94*j
            d.ellipse((40,y-28,96,y+28),fill=TEAL)
            line(p,68,y,str(j+1),36,46,'white',725,'mm')
            line(p,118,y,text,51,685,INK,700)
    elif shot.get('address'):
        line(p,420,186,lines[0],59,750,INK,700,'mm')
        line(p,420,288,shot['address'],80,760,TEAL,770,'mm')
        d.rounded_rectangle((42,368,798,493),62,fill=GOLD)
        line(p,420,428,shot['button'],55,706,INK,745,'mm')
    else:
        for j,text in enumerate(lines):
            line(p,420,185+84*j,text,65,748,INK,730,'mm')
        d.rounded_rectangle((42,349,798,477),62,fill=TEAL)
        line(p,420,410,shot['button'],56,700,'white',715,'mm')
    return p


def movie(blocks,cfg,media,sound):
    faces=portraits(asset(media,cfg['presenter']),blocks,sound) if cfg.get('presenter') else None
    logo=None
    if cfg.get('logo'):
        with Image.open(asset(media,cfg['logo'])) as icon:
            logo=icon.convert('RGBA').resize((84,84),Image.Resampling.LANCZOS)
    total=round(blocks[-1]['end']*FPS)
    veil=Image.new('RGB',(W,H),'#061622')
    for b,s in zip(blocks,cfg['scenes']):
        a,z=(round(b[key]*FPS) for key in ('start','end'))
        n=z-a
        backdrop=frames(asset(media,s['bg']),W,H,n,seconds=s['bg_seconds']) if s.get('bg') else None
        base=panel(s,media)
        capture=None
        if s.get('capture'):
            capture=frames(asset(media,s['capture']),768,round(768*s['capture_height']/s['capture_width']),
                           n,offset=s['offset'],seconds=s['seconds'])
        for j in range(n):
            t=j/FPS
            im=Image.blend(next(backdrop),veil,.56) if backdrop else veil.copy()
            d=ImageDraw.Draw(im)
            d.rounded_rectangle((90,178,926,186),4,fill='#536368')
            d.rounded_rectangle((90,178,98+round(828*(a+j)/total),186),4,fill=MINT)
            face=next(faces) if faces else None
            if face:
                d.ellipse((82,225,338,481),fill=MINT if b['track']=='VO' else 'white')
                layer(im,face,210,353)
            if logo:layer(im,logo,438,310)
            line(im,500,310,cfg['name'],66,425,'white',760)
            if s.get('show_destination'):
                line(im,403,405,cfg['destination'],51,525,GOLD,740)
            else:
                line(im,403,405,cfg['descriptor'],40,525,MINT,650)
            line(im,84,567,s['headline'],78,843,'white',770)
            p=paint(base,s,t,next(capture) if capture else None)
            y=922+32*(1-ease(t/.24))
            layer(im,shadow(840,530),507,y)
            layer(im,p,507,y)
            if s.get('qualifier'):
                line(im,507,1441,s['qualifier'],37,825,'white',620,'mm')
            elif s['layout']=='cta' and not s.get('address'):
                line(im,507,1441,cfg['destination'],57,812,GOLD,720,'mm')
            else:
                line(im,507,1441,cfg['disclosure'],32,825,'#edf7f6',570,'mm')
            captions(im,b,(a+j)/FPS)
            yield im
