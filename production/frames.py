"""Local frame sampling for authorised clips. Never write media into the report."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from io import BytesIO

FPS, W, H = 4, 270, 480


def sample(file,fps=FPS,*,local_video=False):
    demux = ['-f','mov'] if local_video else []
    probe = subprocess.check_output(['ffprobe', '-v', 'error','-protocol_whitelist','file,pipe', '-show_entries',
        'format=duration', '-of', 'json', *demux, str(file)], timeout=15, stderr=subprocess.DEVNULL)
    duration = float(json.loads(probe)['format']['duration'])
    if not 0.25 <= duration <= 120:
        raise ValueError('Use clips from 0.25 to 120 seconds')
    vf = f'fps={fps},scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2'
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-nostdin', '-threads', '2',
        '-protocol_whitelist','file,pipe',*demux,'-i', str(file), '-t', '120', '-an', '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], timeout=90, stderr=subprocess.DEVNULL)
    return duration, np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W, 3)


def measure(frames,fps=FPS):
    # Block averages suppress codec noise. Large motion can resemble a cut.
    low = frames[:,::4,::3].astype('float32').reshape(len(frames),24,5,18,5,3).mean(axis=(2,4))
    difference = np.abs(np.diff(low,axis=0))/255
    delta = difference.mean(axis=(1,2,3))
    # Coarse, anonymous spatial measurements. Rows are top/middle/bottom.
    grid = difference.reshape(len(delta),3,8,3,6,3).mean(axis=(2,4,5))
    activity = [[round(float(x),4) for x in row.flatten()] for row in grid]
    mid = np.median(delta) if len(delta) else 0
    threshold = max(.105,mid+4*np.median(abs(delta-mid))) if len(delta) else .105
    peaks = []
    for i in np.argsort(-delta):
        if delta[i] < threshold:
            break
        if all(abs(i+1-j)>=round(.75*fps) for j in peaks):
            peaks.append(int(i+1))
    return {'activity_3x3':activity,'change_seconds':[j/fps for j in sorted(peaks)],'median_delta':round(float(mid),4),
            'threshold':round(float(threshold),4),'delta':[0.0]+[round(float(v),4) for v in delta]}


def brand_hits(text,names):
    text=text.casefold()
    return sorted({n.casefold() for n in names if n.strip() and
                   re.search(r'(?<!\w)'+re.escape(n.casefold())+r'(?!\w)',text)})


def ocr(frame,names=(),language='eng',*,include_text=False):
    buf=BytesIO()
    Image.fromarray(frame).resize((540,960)).save(buf,format='PNG')
    text=subprocess.run(['tesseract','stdin','stdout','-l',language,'--psm','11','tsv'],
        input=buf.getvalue(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=20)
    tokens=[]
    lines={}
    for line in text.stdout.decode().splitlines()[1:]:
        row=line.split('\t')
        if len(row)!=12 or not float(row[10])>=65:
            continue
        if include_text and row[11].strip():
            lines.setdefault(tuple(row[1:5]),[]).append(row)
        if any(c.isalpha() for c in row[11]):
            tokens.append((int(row[7])/960,row[11]))
    result={'words':len(tokens),'zones':[sum(a<=y<b for y,_ in tokens)
            for a,b in [(0,1/3),(1/3,2/3),(2/3,1)]],
            'brand_hits':brand_hits(' '.join(t for _,t in tokens),names)}

    if include_text:
        result['lines']=[]
        for words in lines.values():
            y=sum(int(w[7])+int(w[9])/2 for w in words)/len(words)/960
            result['lines'].append(dict(text=' '.join(w[11] for w in words),
                zone=('top','middle','bottom')[max(0,min(2,int(3*y)))],
                confidence=round(min(float(w[10]) for w in words)/100,3)))
    return result


def contact(frames,indices,path,fps=FPS):
    sheet=Image.new('RGB',(6*144,((len(indices)+5)//6)*276),'#151515')
    draw=ImageDraw.Draw(sheet)
    for i,k in enumerate(indices):
        x,y=i%6*144,i//6*276
        sheet.paste(Image.fromarray(frames[k]).resize((144,256)),(x,y))
        draw.text((x+4,y+258),f'{k/fps:g}s',fill='white')
    sheet.save(path,quality=90)


def scan(file,sheets=None,names=(),language='eng',face_tool=None,fps=FPS):
    duration,frames=sample(file,fps)
    stats=measure(frames,fps)
    indices=sorted(set([0, min(2,len(frames)-1),len(frames)-1,*range(fps,len(frames),fps),
        *(round(t*fps) for t in stats['change_seconds'])]))
    if sheets:
        sheets.mkdir(parents=True,exist_ok=True)
        contact(frames,indices,sheets/(file.stem+'.jpg'),fps)
    check=set([0,len(frames)-1,*range(fps,len(frames),2*fps)])
    if fps>FPS:
        check.update(range(0,min(len(frames),3*fps),fps//2))
    extra={}
    if face_tool:
        sample_frames=frames[::fps]
        rgba=np.pad(sample_frames,((0,0),(0,0),(0,0),(0,1)),constant_values=255)
        zones=subprocess.check_output([str(face_tool)],input=rgba.tobytes(),timeout=120).decode().splitlines()
        if len(zones)!=len(sample_frames):
            raise ValueError('Incomplete face placement scan')
        extra['face_zones']=zones
    return dict(seconds=round(duration,3),fps=fps,frames=len(frames),**extra,
        sha256=hashlib.sha256(file.read_bytes()).hexdigest(),**stats,
        ocr=[dict(t=k/fps,**ocr(frames[k],names,language)) for k in sorted(check)])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('product', type=Path)
    p.add_argument('media',type=Path)
    p.add_argument('--sheets',type=Path)
    args=p.parse_args()
    out=args.product/'production'
    ranking=json.loads((out/'ranking.json').read_text())['ranking']
    dest=out/'signals'
    dest.mkdir(exist_ok=True)
    profile=json.loads((args.product/'product.json').read_text())
    names=[profile['name'],*profile.get('competitors',[]),*profile.get('ocrAliases',[])]
    language=profile.get('ocrLanguage') or ('rus+eng' if profile.get('language')=='ru' else 'eng')
    if not re.fullmatch('[a-zA-Z0-9_+]+',language):p.error('Invalid OCR language')
    count=0
    for rows in ranking.values():
        for row in rows:
            key=row['id']
            if not re.fullmatch(r'[-\w]+',key):
                raise ValueError('Bad id')
            file=args.media/(key+'.mp4')
            if not file.is_file():
                continue
            data=scan(file,args.sheets,names,language)
            (dest/(key+'.json')).write_text(json.dumps(data,indent=2))
            print(key,data['frames'],data['change_seconds'],flush=True)
            count+=1
    if not count:
        p.error('No <ranked video id>.mp4 files')
