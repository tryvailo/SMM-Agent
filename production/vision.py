"""Sample bounded keyframes locally. Only the host assigns times and evidence IDs."""
import json
from pathlib import Path
import subprocess as sp

from . import frames
from .media_models import LOCAL

WORKER = Path(__file__).with_name('vision_worker.py')


def indices(count, changes):
    if count<1:
        return []
    last=count-1
    chosen={round(last*q/4) for q in range(5)}
    # Pick a frame just after a visual change, away from the existing samples.
    candidates=[min(last,round(t*frames.FPS)+2) for t in changes]
    if candidates:
        extra=max(candidates,key=lambda i:min(abs(i-j) for j in chosen))
        if min(abs(extra-i) for i in chosen)>=frames.FPS//2:
            chosen.add(extra)
    return sorted(chosen)


def parse(raw, selected):
    lines=raw.decode().splitlines()
    if not selected or len(lines)!=len(selected):
        raise ValueError('Incomplete visual evidence')
    rows=[]
    for i,(line,index) in enumerate(zip(lines,selected)):
        record=json.loads(line)
        if not isinstance(record,dict) or record.get('index')!=i or not isinstance(record.get('text'),str):
            raise ValueError('Invalid frame response')
        text=' '.join(record['text'].split())
        if not 1<=len(text)<=400:
            raise ValueError('Invalid frame caption')
        rows.append(dict(start=index/frames.FPS,end=index/frames.FPS,text=text))
    return rows


def describe(path, changes, runtime, work):
    python,model=runtime
    cache=LOCAL/'vision-cache'
    if cache.is_symlink():
        raise ValueError('Unexpected model cache link')
    cache.mkdir(exist_ok=True,mode=0o700)
    result=dict(status='unavailable',source='litert',model=model.name,scenes=[])
    try:
        _,images=frames.sample(path,local_video=True)
        selected=indices(len(images),changes)
        for i,j in enumerate(selected):
            frames.Image.fromarray(images[j]).save(work/f'frame-{i}.png')
        del images
        raw=sp.check_output([str(python),'-I','-B',str(WORKER),str(model),str(cache),
                             str(work),str(len(selected))],timeout=900,stderr=sp.DEVNULL)
        return dict(result,status='ok',scenes=parse(raw,selected))
    except sp.TimeoutExpired:
        return dict(result,status='timeout')
    except (OSError,sp.SubprocessError):
        return result
    except ValueError:
        return dict(result,status='invalid_response')
