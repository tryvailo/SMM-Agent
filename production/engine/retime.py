"""Align existing square presenter footage to speech. No face synthesis or network."""
import subprocess as sp
import numpy as np
from .audio import decode, FPS, STEP
from .picture import frames, mask


def features(sound):
    # One vector per output frame. Distinguish pauses, voiced sounds and fricatives.
    x = sound[:len(sound)//STEP*STEP].reshape(-1, STEP)
    if len(x)<2 or not np.any(x):
        raise ValueError('Presenter needs a reference voice track')
    spectrum = abs(np.fft.rfft(x*np.hanning(STEP)))**2
    bands = np.stack([spectrum[:,a:b].sum(axis=1) for a,b in
                      [(3,12),(12,26),(26,55),(55,110),(110,290)]],axis=1)
    power = np.sqrt(bands.sum(axis=1))
    level = np.minimum(1, np.sqrt(power/max(.001,np.percentile(power,90))))
    shape = np.sqrt(bands/(1e-9+power[:,None]**2))
    return np.column_stack((level,shape*level[:,None]*.52))


def match(source, target):
    """Select a continuous take with a bounded monotone time warp per shot."""
    n, m = len(target), len(source)
    if m < n:
        raise ValueError('Presenter reel is shorter than a shot')
    error = ((target[:,None,:]-source[None,:,:])**2).sum(axis=2)
    cost = error[0].copy()
    links = np.zeros((n,m),dtype=np.int8)
    # Limit repeats and skips so an expression cannot freeze or jump across a cut.
    for i in range(1,n):
        single = np.r_[np.inf,cost[:-1]]
        hold = cost+.042
        double = np.r_[np.inf,np.inf,cost[:-2]]+.055
        if i>1:
            hold[links[i-1]==0] = np.inf
            double[2:][links[i-1,:-2]==2] = np.inf
        options = np.stack((hold,single,double))
        links[i] = options.argmin(axis=0)
        cost = error[i] + options.min(axis=0)
    path = [int(cost.argmin())]
    for i in range(n-1,0,-1):
        path.append(path[-1]-int(links[i,path[-1]]))
    return path[::-1]


def portraits(path, blocks, sound):
    # AAC can extend past the final video frame. Match only the shared interval.
    duration = float(sp.check_output(['ffprobe','-v','error','-protocol_whitelist','file,pipe',
        '-select_streams','v:0','-show_entries','stream=duration','-of','csv=p=0',str(path)]).strip().rstrip(b','))
    if not 0 < duration <= 120:
        raise ValueError('Use a presenter reel of at most two minutes')
    source = features(decode(path)[:int(duration*FPS)*STEP])
    voice = features(sound)
    indices = []
    for b in blocks:
        left,right = (round(b[k]*FPS) for k in ('start','end'))
        target = voice[left:right]
        if b['track']=='VO':
            take = match(source,target)
            reference = source[take,0]
            b['presenter'] = dict(first=take[0],last=take[-1],
                envelopeError=round(float(np.mean(abs(reference-target[:,0]))),3))
        else:
            # Use an actual listening interval. If there is none, hide the speaker.
            n = right-left
            levels = np.convolve(source[:,0],np.ones(n)/n,mode='valid')
            start = int(levels.argmin())
            take = list(range(start,start+n)) if len(source)>=n and levels[start]<.04 else [-1]*n
            b['presenter'] = dict(listening=take[0]>=0)
        indices.extend(take)
    needed = set(indices)-{-1}
    cache = {-1:None}
    for i,frame in enumerate(frames(path,288,288,max(needed)+1)):
        if i in needed:
            face = frame.crop((21,0,267,246))
            face.putalpha(mask(246,246,123))
            cache[i] = face
    return (cache[i] for i in indices)
