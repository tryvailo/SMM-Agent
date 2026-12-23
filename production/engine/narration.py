"""Paid narration is selected only by explicit command flags, never by a recipe."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import wave

MODEL='gpt-realtime-2.1-mini'
VOICES=('cedar','marin','ash')
ADAPTER=Path(__file__).with_name('openai')/'speak.mjs'


def arguments(parser):
    parser.add_argument('--voice-provider',choices=['local','openai'])
    parser.add_argument('--voice')


def selection(args):
    provider=getattr(args,'voice_provider',None) or 'local'
    voice=getattr(args,'voice',None)
    if provider=='openai':
        voice='cedar' if voice is None else voice
        if voice not in VOICES:
            raise ValueError('Choose an OpenAI voice: '+', '.join(VOICES))
        return dict(provider=provider,voice=voice,model=MODEL,adapter=hashlib.sha256(ADAPTER.read_bytes()).hexdigest()[:16])
    if provider!='local' or (voice is not None and not re.fullmatch('[ab][fm]_[a-z0-9]+',voice)):
        raise ValueError('Use a local English voice such as bm_george or select --voice-provider openai')
    return dict(provider=provider,voice=voice) if voice else None


def identify(identity,args):
    selected=selection(args)
    if selected:
        identity['narration']=selected


def configure(recipe,selected):
    if selected:
        recipe.update(voice=selected['voice'],narration=selected)
        recipe.setdefault('speed',1.0)


def project(product):
    return product.parents[2] if product.parent.name=='products' and product.parent.parent.name=='.smm-agent' else product


def available(product):
    status=subprocess.run(['node',str(ADAPTER),str(project(product)),'--available'],
                          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL).returncode
    if status not in (0,2):raise ValueError('Cannot check OpenAI configuration. Use --voice-provider local or check .env.')
    return status==0


def remote(tasks,product,selected):
    # Only speech, voice and model go to the adapter. Never forward media paths.
    root=project(product)
    cache=product/'voice-cache'
    if cache.is_symlink():raise ValueError('Unexpected voice cache link')
    cache.mkdir(mode=0o700,exist_ok=True)
    requests=0
    for index,task in enumerate(tasks):
        payload=dict(text=task['text'],voice=selected['voice'],model=MODEL)
        if task.get('documentary'):
            payload['documentary']=True
        request=json.dumps(payload).encode()
        path=cache/(hashlib.sha256(ADAPTER.read_bytes()+request).hexdigest()+'.wav')
        if path.is_symlink():raise ValueError('Unexpected audio link')
        if not path.exists():
            requests+=1
            result=subprocess.run(['node',str(ADAPTER),str(root)],input=request,stdout=subprocess.PIPE)
            if result.returncode or not result.stdout or len(result.stdout)%2:
                if task.get('documentary'):
                    hits=index+1-requests
                    raise ValueError(
                        f'OpenAI narration failed at group {index+1} of {len(tasks)} '
                        f'(take-{index}.wav). Adapter attempts in this run: {requests}. '
                        f'Cache hits: {hits}. Check that group in brief.json. '
                        'No fallback or automatic retry.')
                raise ValueError('OpenAI narration failed. No fallback or automatic retry.')
            with tempfile.TemporaryDirectory(dir=cache) as tmp:
                part=Path(tmp)/'cue.wav'
                with wave.open(str(part),'wb') as w:
                    w.setparams((1,2,24000,0,'NONE','not compressed'))
                    w.writeframes(result.stdout)
                part.replace(path)
        output=Path(task['output'])
        if output.is_symlink():raise ValueError('Unexpected narration output link')
        output.write_bytes(path.read_bytes())
    return requests
