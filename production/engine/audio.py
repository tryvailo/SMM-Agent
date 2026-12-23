from pathlib import Path
import json, subprocess as sp, wave
import numpy as np

SR=48000
FPS=30
STEP=SR//FPS


def decode(path):
    return np.frombuffer(sp.check_output(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
        '-i',str(path),'-vn','-ar',str(SR),'-ac','1','-f','f32le','-']),dtype='<f4')


def wav(path,signal):
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,SR,0,'NONE','not compressed'))
        f.writeframes((signal.clip(-1,1)*32765).astype('<i2').tobytes())


def asset(root,name):
    p=(root/name).resolve()
    if not name or not p.is_relative_to(root.resolve()) or not p.exists():
        raise ValueError(f'Unavailable media: {name}')
    return p


def timed_cues(block,shot,start,end):
    if 'phrases' in shot:
        phrases=shot['phrases']
        if not phrases or not all(phrases) or ' '.join(phrases)!=block['spoken']:
            raise ValueError('Caption phrases must match the speech')
        weights=np.cumsum([0]+[len(p) for p in phrases])
        edges=start+(end-start)*(weights/weights[-1])
        edges[-1]=end
        return [(float(a),float(z),p) for a,z,p in zip(edges,edges[1:],phrases)]
    words=block['spoken'].split()
    n=shot.get('split',len(words))
    if n<1 or n>=len(words):
        return [(start,end,block['spoken'])]
    pivot=(block['start']+shot['breakAt'] if 'breakAt' in shot else
           start+(end-start)*len(' '.join(words[:n]))/len(block['spoken']))
    if not start<pivot<end:
        raise ValueError('Caption split outside sound')
    return [(start,pivot,' '.join(words[:n])),(pivot,end,' '.join(words[n:]))]


def stamp(t):
    m,ms=divmod(round(t*1000),60000)
    return f'00:{m:02}:{ms//1000:02},{ms%1000:03}'


def soundtrack(blocks,shots,length):
    rng=np.random.default_rng(718)
    audio=np.zeros(length)
    def add(at,s):
        k=round(at*SR)
        if 0<=k<length:
            n=min(length-k,len(s))
            audio[k:k+n]+=s[:n]
    def time(d):
        return np.arange(round(SR*d))/SR
    def chime(at,hz,a):
        t=time(.55)
        add(at,a*(1-np.exp(-300*t))*np.exp(-8*t)*(np.sin(2*np.pi*hz*t)+.19*np.sin(4*np.pi*hz*t)))
    # Original muted electric-piano pattern. Leave the recorded voice exposed.
    for beat,at in enumerate(np.arange(.04,length/SR,.5)):
        root=[146.83,110,123.47,98][(beat//4)%4]
        t=time(.44)
        if beat%2==0:
            add(at,.04*np.sin(2*np.pi*(58*t+1.7*(1-np.exp(-50*t))))*np.exp(-15*t))
            add(at,.027*np.sin(2*np.pi*root*t)*np.exp(-5*t)*np.minimum(1,t*120))
        for r in [2,3,4.5]:
            chime(at+(.22 if beat%2 else 0),root*r,.009)
        t=time(.08)
        h=rng.standard_normal(len(t))
        add(at+.255,.006*np.diff(h,prepend=0)*np.exp(-40*t))
    for b,s in zip(blocks,shots):
        for at,kind in s.get('fx',[]):
            at+=b['start']
            if kind=='tap':
                t=time(.09)
                add(at,.095*np.exp(-70*t)*(.65*rng.standard_normal(len(t))+np.sin(2*np.pi*rng.uniform(280,540)*t)))
            elif kind in ['confirm','sign']:
                chime(at,659 if kind=='confirm' else 587,.058)
                chime(at+.11,988 if kind=='confirm' else 880,.048)
            elif kind in ['brush','swish']:
                t=time(.22)
                noise=np.convolve(rng.standard_normal(len(t)),np.hanning(22)/11,'same')
                add(at-.075,.09*noise*np.sin(t*np.pi/.22)**2)
    for b in blocks:
        if b['track']=='CLIP':
            a,z=round(b['start']*SR),round(b['end']*SR)
            audio[a:z]=0
            fade=min(960,a)
            if fade:audio[a-fade:a]*=np.linspace(1,0,fade)
    n=min(length,round(.45*SR))
    audio[-n:]*=np.linspace(1,0,n)
    return audio


def synthesize(tasks,voice_home):
    if tasks:
        sp.run(['node',str(Path(__file__).with_name('speak.mjs')),str(voice_home)],
               input=json.dumps(tasks).encode(),check=True)


def produce(blocks,cfg,media,voice_home,tmp,out,*,paid=None):
    shots=cfg['scenes']
    tasks=[]
    paths={}
    for i,(b,s) in enumerate(zip(blocks,shots)):
        if b['track']=='VO':
            if s.get('recording'):
                paths[i]=asset(media,s['recording'])
                continue
            p=tmp/f'{i}.wav'
            tasks.append(dict(text=b['spoken'],voice=cfg['voice'],speed=cfg['speed'],output=str(p)))
            paths[i]=p
        elif b['track']=='CLIP':
            paths[i]=asset(media,s['clip'])
            source=json.loads(asset(media,s['transcript']).read_text())[s['row']]
            b['planned']=b['spoken']
            b['spoken']=source['text']
            b['source_seconds']=source['start']
        elif b['track']!='NAT' or b['spoken']:
            raise ValueError('Unrecognised track')
    if tasks and paid:
        from .narration import remote
        remote(tasks,*paid)
    else:
        synthesize(tasks,voice_home)
    sound=np.zeros(round(blocks[-1]['end']*SR))
    for i,p in paths.items():
        b,s=blocks[i],shots[i]
        clip=b['track']=='CLIP'
        x=decode(p)
        active=np.flatnonzero(np.abs(x)>.012)
        if not len(active): raise ValueError('Empty cue')
        if not clip:
            x=x[max(0,active[0]-2400):active[-1]+5500]
        k=round(SR*(b['start']+s.get('delay',0)))
        if k<round(b['start']*SR) or k+len(x)>round(b['end']*SR):
            raise ValueError(f'Audio outside scene {i+1}. Extend the scene or shorten the script.')
        rms=np.sqrt(np.mean(x*x))
        x=x*min(.113/rms,.88/np.max(np.abs(x)))
        active=np.flatnonzero(np.abs(x)>.012)
        sound[k:k+len(x)]=x
        on=(k+active[0])/SR
        off=(k+active[-1]+1)/SR
        b['audio']=[round(on,3),round(off,3)]
        b['cues']=timed_cues(b,s,max(b['start'],on-(.2 if not i else .1)),min(b['end'],off+.26))
    cues=[c for b in blocks for c in b.get('cues',[])]
    (out/'subtitles.srt').write_text('\n\n'.join(
        f'{i+1}\n{stamp(a)} --> {stamp(z)}\n{text}' for i,(a,z,text) in enumerate(cues))+'\n')
    wav(out/'voice.wav',sound)
    wav(tmp/'mix.wav',sound+soundtrack(blocks,shots,len(sound)))
    return sound
