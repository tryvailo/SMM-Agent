"""Sample rendered portraits with local MediaPipe. A/V diagnostic only, not a phoneme score."""
import argparse
import base64
from io import BytesIO
import json
from pathlib import Path
import subprocess as sp
from urllib.parse import urlsplit

from PIL import Image
import numpy as np

from .audio import decode, FPS, SR
from .performance import guard, sha


def detector(browser):
    page=browser.new_page(service_workers='block')
    def route(r):
        url=urlsplit(r.request.url)
        if url.hostname=='ampixa.com' and url.path=='/local-face-check':
            return r.fulfill(content_type='text/html',body='<!doctype html><title>Offline face check</title>')
        if (url.hostname=='cdn.jsdelivr.net' or url.hostname=='huggingface.co' or
                (url.hostname or '').endswith(('.hf.co','.huggingface.co'))) and r.request.method=='GET':
            return r.continue_()
        return r.abort()
    page.context.route('**/*',route)
    page.goto('https://ampixa.com/local-face-check')
    page.evaluate("""async()=>{
       const root='https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.3';
       const {FaceLandmarker,FilesetResolver}=await import(root+'/vision_bundle.mjs');
       const wasm=await FilesetResolver.forVisionTasks(root+'/wasm');
       const modelAssetPath='https://huggingface.co/ampixa/talkinghead/resolve/4e02c982dae1924c907ea22ecd2d7fe7f1b79e3a/common/face_landmarker.task';
       const model=await FaceLandmarker.createFromOptions(wasm,{baseOptions:{modelAssetPath,delegate:'CPU'},runningMode:'IMAGE',numFaces:1});
       window.scan=async data=>{
         const img=await createImageBitmap(await (await fetch('data:image/jpeg;base64,'+data)).blob());
         const canvas=new OffscreenCanvas(256,256);
         const ctx=canvas.getContext('2d',{willReadFrequently:true});
         const rows=[];
         for(let y=0;y<img.height;y+=256){
           ctx.drawImage(img,0,y,256,256,0,0,256,256);
           const f=model.detect(ctx.getImageData(0,0,256,256)).faceLandmarks[0];
           if(!f){rows.push(null);continue}
           const d=(a,b)=>Math.hypot(f[a].x-f[b].x,f[a].y-f[b].y);
           const eye=(d(159,145)+d(386,374))/(d(33,133)+d(362,263));
           rows.push([d(13,14)/d(61,291),eye,d(61,291)/d(33,263)]);
         }
         img.close();
         return rows;
       };
    }""")
    page.context.set_offline(True)
    page.context.route('https://**/*',lambda r:r.abort())
    if page.evaluate('navigator.onLine'):raise RuntimeError('Network not off')
    return page


def crops(folder,scenes):
    for i,b in enumerate(scenes):
        d=b['end']-b['start']
        crop='780:780:118:174' if i in (0,len(scenes)-1) else '232:232:62:224'
        cmd=['ffmpeg','-nostdin','-v','error','-threads','1','-ss',str(b['start']),'-i',str(folder/'video.mp4'),
             '-filter_threads','1','-vf','crop='+crop+',scale=256:256','-frames:v',str(round(d*FPS)),
             '-pix_fmt','rgb24','-f','rawvideo','-']
        with sp.Popen(cmd,stdout=sp.PIPE) as pr:
            for n in range(round(d*FPS)):
                frame=pr.stdout.read(256*256*3)
                yield Image.frombytes('RGB',(256,256),frame)
            if pr.wait():raise RuntimeError('Decode error')


def estimate(folder,page):
    meta=json.loads((folder/'timeline.json').read_text())
    assert sha(folder/'video.mp4')==meta['sha256']
    scenes=meta['scenes']
    rows=[]
    batch=[]
    for n,im in enumerate(crops(folder,scenes)):
        batch.append(im)
        if len(batch)==16 or n+1==meta['frames']:
            strip=Image.new('RGB',(256,len(batch)*256))
            for j,img in enumerate(batch):strip.paste(img,(0,j*256))
            raw=BytesIO()
            strip.save(raw,quality=94,format='JPEG')
            rows.extend(page.evaluate('data=>window.scan(data)',base64.b64encode(raw.getvalue()).decode()))
            batch=[]
    signal=decode(folder/'voice.wav')
    for b in scenes:
        if b['track']!='VO':
            lo,hi=[round(b[k]*SR) for k in ('start','end')]
            signal=signal.copy()
            signal[lo:hi]=0
    energy=np.sqrt(np.mean(signal.reshape(-1,SR//FPS)**2,axis=1))
    amp=np.log1p(energy*100)
    mouth=np.array([r[0] if r else np.nan for r in rows])
    if np.isfinite(mouth).mean()<.94:raise ValueError('Too few faces detected')
    mouth=np.interp(np.arange(len(mouth)),np.flatnonzero(np.isfinite(mouth)),mouth[np.isfinite(mouth)])
    def corr(lag):
        a=mouth[max(lag,0):len(amp)+min(0,lag)]
        b=amp[-min(0,lag):len(amp)-max(lag,0)]
        return round(float(np.corrcoef(a,b)[0,1]),3)
    values={k:corr(k) for k in range(-6,7)}
    windows=[]
    for b in scenes:
        lo,hi=[round(b[k]*FPS) for k in ('start','end')]
        m=mouth[lo:hi]
        windows.append(dict(start=b['start'],track=b['track'],medianGap=round(float(np.median(m)),3),
                            maxGap=round(float(np.max(m)),3)))
    return dict(sha256=meta['sha256'],frames=len(rows),missing=rows.count(None),
                correlation=values[0],peakLagFrames=max(values,key=values.get),correlations=values,
                meanGapVoiced=round(float(np.mean(mouth[energy>.035])),3),
                meanGapQuiet=round(float(np.mean(mouth[energy<.002])),3),
                scenes=windows,landmarks=rows)


if __name__=='__main__':
    from playwright.sync_api import sync_playwright
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    parser.add_argument('folders',nargs='+',type=Path)
    args=parser.parse_args()
    args.output.mkdir(exist_ok=True,parents=True)
    guard()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True)
        try:
            page=detector(browser)
            for path in args.folders:
                data=estimate(path,page)
                (args.output/(path.name+'.json')).write_text(json.dumps(data))
                print(path.name,{k:v for k,v in data.items() if k not in ('landmarks','correlations','scenes')},flush=True)
        finally:browser.close()

