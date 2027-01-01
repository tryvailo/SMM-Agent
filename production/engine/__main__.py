import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import tempfile

from campaign.jtbd import production_review
from . import narration
from .audio import FPS, asset, produce
from .picture import movie, renderer, GENERIC


def plan(briefs,variant,recipe):
    matches=[v for item in briefs['items'] for v in item['variants'] if v['id']==variant]
    if len(matches)!=1:raise ValueError('Select one existing variant')
    blocks=matches[0]['blocks']
    cfg=recipe
    if any(k.startswith('_') for k in cfg):raise ValueError('Reserved recipe key')
    if not blocks or len(blocks)!=len(cfg['scenes']):raise ValueError('Storyboard and media do not match')
    previous=0
    cfg['name']=briefs['name']
    for b,s in zip(blocks,cfg['scenes']):
        start,end=b['start'],b['end']
        if start!=previous or not start<end<=120 or abs(end*FPS-round(end*FPS))>1e-6:
            raise ValueError('Invalid or discontinuous timeline')
        if s['kind'] not in GENERIC and (s['kind']=='replay')!=(b['track']=='CLIP'):
            raise ValueError('Missing verified replay clip')
        if b['track']=='VO' and not b['spoken'].strip():raise ValueError('Empty voice-over')
        b['focus']=cfg.get('focus',[])
        b['caption_y']=s.get('caption_y',1270)
        if variant in s.get('splitByVariant',{}):s['split']=s['splitByVariant'][variant]
        if 'recordingByVariant' in s:
            s['recording']=s['recordingByVariant'][variant]
            if not s['recording']:raise ValueError('Missing recording for selected variant')
        s.update(duration=end-start,brand=cfg['name'])
        previous=end
    return blocks,cfg


def encode(blocks,cfg,media,signal,tmp,out,*,compositor=movie,audio_source=None):
    # loudnorm can introduce timestamp gaps on fractional-second cuts.
    # Use the contiguous output samples as the AAC clock after resampling.
    cmd=['ffmpeg','-v','error','-nostdin','-y','-f','rawvideo','-s','1080x1920','-pix_fmt','rgb24',
         '-framerate',str(FPS),'-i','pipe:0','-i',str(audio_source or tmp/'mix.wav'),'-map','0:v','-map','1:a',
         '-filter_threads','1','-vf','scale=out_color_matrix=bt709,format=yuv420p',
         '-color_primaries','bt709','-colorspace','bt709','-color_trc','bt709','-c:v','libx264',
         '-threads','2','-preset','veryfast','-crf','17','-af','loudnorm=I=-15:TP=-1.8:LRA=6,aresample=48000,aformat=channel_layouts=mono,asetpts=N/SR/TB',
         '-ar','48000','-c:a','aac','-b:a','192k','-movflags','+faststart',str(out/'video.mp4')]
    if audio_source:
        # Concept comparisons preserve the verified original AAC stream exactly.
        cmd[cmd.index('-af'):cmd.index('-movflags')]=['-c:a','copy']
    with sp.Popen(cmd,stdin=sp.PIPE) as proc:
        try:
            for i,frame in enumerate(compositor(blocks,cfg,media,signal)):
                if i==min(round(FPS*1.54),round(blocks[-1]["end"]*FPS)-1):frame.save(out/'cover.jpg',quality=94)
                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():raise RuntimeError('Video encode failed')


def verify(file,seconds):
    probe=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(file)]))
    video,audio=probe['streams']
    if (video['width'],video['height'],video['codec_name'],video['pix_fmt'],int(video['nb_frames']),
        audio['codec_name'],audio['sample_rate'])!=(1080,1920,'h264','yuv420p',round(seconds*FPS),'aac','48000'):
        raise ValueError('Bad export profile')
    if max(abs(float(t['duration'])-seconds) for t in [audio,video])>.04:
        raise ValueError('Track duration mismatch')
    return dict(frames=int(video['nb_frames']),fps=FPS,width=1080,height=1920,audio='AAC 48 kHz')


def previous_cut(parent,run,variant,week):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',run):
        raise ValueError('Expected a run folder name')
    old=asset(parent,run)
    meta=json.loads(asset(old,'timeline.json').read_text())
    digest=hashlib.sha256(asset(old,'video.mp4').read_bytes()).hexdigest()
    if meta.get('week')!=week or meta.get('variant')!=variant or meta.get('sha256')!=digest:
        raise ValueError('Previous cut does not match this story')
    return dict(run=run,sha256=digest)


def main():
    p=argparse.ArgumentParser()
    narration.arguments(p)
    p.add_argument('product',type=Path)
    p.add_argument('variant')
    p.add_argument('--output',type=Path)
    p.add_argument('--allow-portrait-download',action='store_true',
                   help='Allow external engine and model downloads for an uncached portrait')
    p.add_argument('--recipe',type=Path)
    p.add_argument('--week',help='Use the immutable weekly brief YYYY-MM-DD')
    p.add_argument('--supersedes',help='An earlier local cut of the same story to replace after audit')
    args=p.parse_args()
    if not re.fullmatch('[a-z0-9-]+-[AB]',args.variant):p.error('Invalid variant ID')
    try:build(args)
    except ValueError as error:p.exit(1,str(error)+'\n')


def build(args, job=None, *, pipeline=None):
    product=args.product.resolve()
    root=Path(__file__).resolve().parents[2]
    brief=(pipeline or product)/'production/briefs.json'
    if args.week:
        if not re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}',args.week):p.error('Invalid week')
        brief=product/'production/weeks'/(args.week+'.json')
    recipe=args.recipe or product/'recipes'/(args.variant[:-2]+'.json')
    raw=brief.read_bytes()
    instructions=recipe.read_bytes()
    data=json.loads(raw)
    if job:
        if (hashlib.sha256(raw).hexdigest()!=job['brief'] or
            hashlib.sha256(instructions).hexdigest()!=job['recipe']):
            raise ValueError('Production sources changed')
        for item in data['items']:
            for v in item['variants']:
                if v['id']==args.variant:
                    # Audio production annotates the working copy with alignment and cues.
                    v['blocks']=[dict(b) for b in job['blocks']]
    blocks,cfg=plan(data,args.variant,json.loads(instructions))
    needs_voice=any(b['track']=='VO' and not s.get('recording') for b,s in zip(blocks,cfg['scenes']))
    selected=narration.selection(args) if needs_voice else None
    if not needs_voice and not pipeline:
        cfg['voice']='recorded'
    narration.configure(cfg,selected)
    profile=json.loads((product/'product.json').read_text())
    if profile['name']!=cfg['name']:raise ValueError('Brief belongs to another product')
    # The resumable runner checks its root before voice work. Direct and weekly
    # cuts have no campaign card. A recipe flag cannot make them editorial.
    if pipeline is None:
        reviews = cfg.pop('jtbd_reviews', None)
        scope = dict(product=profile['name'], story=args.variant, profile=profile, blocks=blocks,
                     recipe=cfg, week=args.week)
        production_review(product, scope, reviews=reviews)
    cfg['_renderer']=renderer(product,cfg)
    if cfg.get('mode')!='editorial' and profile.get('site') and not cfg.get('url'):cfg['url']=profile['site']
    media=asset(product,cfg['media'])
    parent=(args.output or product/'renders').resolve()
    parent.mkdir(parents=True,exist_ok=True)
    previous=previous_cut(parent,args.supersedes,args.variant,args.week) if args.supersedes else None
    # Publish a local run directory only after checking both streams.
    with tempfile.TemporaryDirectory(dir=parent) as work:
        tmp=Path(work)
        out=tmp/'draft'
        out.mkdir()
        if selected and selected['provider']=='openai':
            signal=produce(blocks,cfg,media,root/'.local/voice',tmp,out,paid=(product,selected))
        else:
            signal=produce(blocks,cfg,media,root/'.local/voice',tmp,out)
        performance=None
        if cfg.get('performance'):
            from .performance import prepare
            performance=prepare(cfg,media,out,blocks,allow_download=getattr(args,'allow_portrait_download',False))
        encode(blocks,cfg,media,signal,tmp,out)
        verified=verify(out/'video.mp4',blocks[-1]['end'])
        log=dict(variant=args.variant,state='local_draft',voice=cfg.get('voice','recorded'),scenes=blocks,
            recipe_sha256=hashlib.sha256(instructions).hexdigest(),
            brief_sha256=hashlib.sha256(raw).hexdigest(),**verified)
        if selected or (pipeline and cfg.get('narration')):
            log['narration']=selected or cfg['narration']
        if pipeline:
            log['pipeline']=pipeline.name
            if cfg.get('mode')=='editorial':
                log['mode']='editorial'
        if job:
            log['production']={k:v for k,v in job.items() if k!='blocks'}
            (out/'script.json').write_text(json.dumps(job,ensure_ascii=False,indent=2))
        if performance:log['performance']=performance
        if previous:log['supersedes']=previous
        if args.week:log['week']=args.week
        log['sha256']=hashlib.sha256((out/'video.mp4').read_bytes()).hexdigest()
        (out/'timeline.json').write_text(json.dumps(log,ensure_ascii=False,indent=2))
        target=parent/(args.variant+'-'+tmp.name[3:])
        if pipeline:
            # The resumable runner audits this private checkpoint before admission.
            out.rename(parent/'encoded')
            return
        # A failed or interrupted audit must never admit a clip to the review queue.
        from production.audience import evaluate, save
        from ops.feedback import publish_cut
        if job:
            from ops.studio import finish, pending
            staged=pending(parent.parent,job)
            staged.parent.mkdir(exist_ok=True)
            out.rename(staged)
            return finish(product,parent.parent,job)
        try:
            audit=evaluate(out,product)
            save(out,audit)
        except Exception:
            publish_cut(product,args.week,args.variant,out,target)
            print('Audit unavailable. Held outside review:',target)
            raise
        publish_cut(product,args.week,args.variant,out,target)
        print('Audience',audit['score'],'/ 10', 'review' if audit['passed'] else 'held')
        if not audit['passed']:
            raise SystemExit('Held outside review: '+str(target))
        print(target)


if __name__=='__main__':
    main()
