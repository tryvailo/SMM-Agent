"""Generate a portrait performance for actual narration; inputs stay in the offline context."""
import argparse, hashlib, json, shutil, time, wave
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

BASE='https://ampixa.com/talkinghead/'
ENGINE='16c6aab0d746ef81750b253cc212f6cd40ee25950c1f39d7e89e7a59d3e6579a'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def drive(folder,path,scenes=None):
    meta={'scenes':scenes} if scenes else json.loads((folder/'timeline.json').read_text())
    with wave.open(str(folder/'voice.wav'),'rb') as f:
        rate=f.getframerate()
        if f.getsampwidth()!=2 or f.getnchannels()!=1:raise ValueError('Expected mono PCM16')
        tracks=np.frombuffer(f.readframes(f.getnframes()),'<i2')
    clean=np.zeros_like(tracks)
    for s in meta['scenes']:
        if s['track']!='VO':continue
        span=slice(round(rate*s['start']),round(rate*s['end']))
        clean[span]=tracks[span]
    if not np.any(clean):raise ValueError('No host narration')
    with wave.open(str(path),'wb') as w:
        w.setparams((1,2,rate,0,'NONE','not compressed'))
        w.writeframes(clean.tobytes())
    return len(clean)/rate

def guard():
    if shutil.disk_usage(Path.home()).free < 2*1024**3:
        raise RuntimeError('Insufficient disk reserve')

def setup(p):
    def assets(route):
        url=urlsplit(route.request.url)
        if route.request.method!='GET' or url.scheme!='https':
            return route.abort()
        if url.hostname=='ampixa.com' and url.path=='/talkinghead/studio.html':
            return route.fulfill(content_type='text/html',body="""<!doctype html><title>Local presenter</title>
<input type="file" id="portrait"><input type="file" id="voice"><a id="save" download="host.mp4">Save</a>
<script src="https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.webgpu.min.js"></script>""")
        if url.hostname=='ampixa.com' and url.path=='/talkinghead/engine.js':
            res=route.fetch()
            if hashlib.sha256(res.body()).hexdigest()!=ENGINE:
                return route.abort()
            return route.fulfill(response=res)
        if url.hostname in ('ampixa.com','cdn.jsdelivr.net','huggingface.co') or (url.hostname or '').endswith(('.hf.co','.huggingface.co')):
            return route.continue_()
        return route.abort()
    p.context.route('**/*',assets)
    p.on('pageerror',lambda e: print('Page error',str(e)[:160],flush=True))
    p.on('response',lambda r:print('HTTP',r.status,r.url.split('?')[0][:130],flush=True) if r.status>=400 else None)
    p.goto(BASE+'studio.html',wait_until='load',timeout=60000)
    p.evaluate("""async () => {
      const {Engine}=await import('./engine.js');
      window.engine=new Engine({onStatus:t=>window.msg=t,onDownload:(x,z)=>window.msg='models '+Math.round(x/1e6)+' MB'});
      window.done=false;engine.init().then(()=>window.done=true).catch(e=>window.problem=String(e));
    }""")
    wait(p,300)
    # No media is selected until the network has been disconnected.
    p.context.set_offline(True)
    p.context.route('**/*',lambda route:route.abort())
    if p.evaluate('navigator.onLine'):raise RuntimeError('Not offline')

def wait(p,timeout):
    until=time.monotonic()+timeout
    previous=''
    while time.monotonic()<until:
        guard()
        state=p.evaluate('({done:window.done,err:window.problem,msg:window.msg})')
        if state.get('err'):raise RuntimeError(state['err'][:530])
        if state.get('done'):return
        if state.get('msg')!=previous:
            previous=state['msg'];print(previous,flush=True)
        p.wait_for_timeout(1700)
    raise TimeoutError('Presenter generation timed out')

def render(p,folder,out,photo,seed,emotion,motion,scenes=None):
    out.mkdir(exist_ok=True,parents=True)
    driver=out/'narration.wav'
    seconds=drive(folder,driver,scenes)
    p.locator('#voice').set_input_files(driver)
    p.evaluate("""opts=>{
       window.done=false;window.msg='Preparing';window.problem='';
       window.engine.speak(document.querySelector('#voice').files[0],opts).then(blob=>{
         const a=document.querySelector('#save');a.href=URL.createObjectURL(blob);
         window.done=true;
       }).catch(e=>window.problem=String(e))
    }""",dict(seed=seed,emotion=emotion,headMotion=motion))
    wait(p,900)
    with p.expect_download(timeout=20000) as dl:p.locator('#save').click()
    dl.value.save_as(out/'host.mp4')
    p.evaluate('URL.revokeObjectURL(document.querySelector("#save").href)')
    timings=p.evaluate("engine.timings.speak")
    if abs(timings['clip_s']-seconds)>=.1:raise ValueError('Duration mismatch')
    report=dict(engine='Ampixa talkinghead',engineHash=ENGINE,seed=seed,emotion=emotion,headMotion=motion,
                narration=sha(driver),sourceVoice=sha(folder/'voice.wav'),face=sha(photo),seconds=seconds,
                frames=timings['frames'],host=sha(out/'host.mp4'))
    (out/'sync.json').write_text(json.dumps(report,indent=2))
    print(out,timings,flush=True)

def generate(photo, folder, out, opts, scenes):
    from playwright.sync_api import sync_playwright
    guard()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--use-angle=metal','--disable-background-networking'])
        try:
            p=browser.new_page(service_workers='block',accept_downloads=True)
            setup(p)
            p.locator('#portrait').set_input_files(photo)
            p.evaluate("async()=>{await engine.register(document.querySelector('#portrait').files[0])}")
            render(p,folder,out,photo,opts['seed'],opts['emotion'],opts['headMotion'],scenes)
        finally:browser.close()


def validate(take,photo,voice,driver,opts,seconds):
    report=json.loads((take/'sync.json').read_text())
    expected=dict(engineHash=ENGINE,sourceVoice=sha(voice),narration=sha(driver),face=sha(photo),
                  host=sha(take/'host.mp4'),seconds=seconds,**opts)
    if any(report.get(k)!=v for k,v in expected.items()):
        raise ValueError('Stale host performance. Regenerate from this narration.')
    if abs(report['frames']/25-seconds)>.041:
        raise ValueError('Presenter does not cover the narration')
    return report


def prepare(cfg,media,out,scenes,*,allow_download=False):
    import tempfile
    from .audio import asset
    opts=cfg['performance']
    photo=asset(media,opts['portrait'])
    settings={k:opts[k] for k in ('seed','emotion','headMotion')}
    parent=media/'performances'
    parent.mkdir(exist_ok=True)
    asset(media,'performances')
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        driver=Path(tmp)/'expected.wav'
        duration=drive(out,driver,scenes)
        key=hashlib.sha256(json.dumps([ENGINE,sha(driver),sha(photo),sha(out/'voice.wav'),settings],sort_keys=True).encode()).hexdigest()
        take=parent/key
        if not take.exists():
            if not allow_download:
                raise ValueError('No cached portrait performance. Use a local avatar clip or a screen-only edit.')
            draft=Path(tmp)/'take'
            generate(photo,out,draft,settings,scenes)
            validate(draft,photo,out/'voice.wav',driver,settings,duration)
            draft.rename(take)
        asset(media,'performances/'+key+'/host.mp4')
        report=validate(take,photo,out/'voice.wav',driver,settings,duration)
        cfg['_performance']=take/'host.mp4'
        return dict(report,cacheKey=key)


def main():
    from playwright.sync_api import sync_playwright
    parser=argparse.ArgumentParser()
    parser.add_argument('photo',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('folders',nargs='+',type=Path)
    parser.add_argument('--motion',type=float,default=.78)
    parser.add_argument('--seed',type=int,default=14)
    parser.add_argument('--emotion',default='neutral')
    args=parser.parse_args()
    guard()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--use-angle=metal','--disable-background-networking'])
        try:
            p=browser.new_page(service_workers='block',accept_downloads=True)
            setup(p)
            p.locator('#portrait').set_input_files(args.photo)
            p.evaluate("async()=>{await engine.register(document.querySelector('#portrait').files[0])}")
            for i,folder in enumerate(args.folders):
                render(p,folder,args.output/folder.name,args.photo,args.seed+i,args.emotion,args.motion)
        finally:browser.close()

if __name__=='__main__':main()

