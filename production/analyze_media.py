"""Inspect one owner-selected short video inside an isolated product workspace."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess as sp
import sys
import tempfile

from campaign.__main__ import private_dir
from campaign.scripts import checksum, fingerprint, media
from trends.storage import read, save
from trends.content import local_only
from . import transcribe as tr
from . import parakeet, media_models, vision, vision_detail, tracking, focused_vision, optical_flow, opening_views, opening_objects


@contextmanager
def worker():
    runtime = private_dir(Path(__file__).resolve().parents[1]/'.local')
    lock = runtime/'media.lock'
    if lock.is_symlink():
        raise ValueError('Unexpected lock link')
    with lock.open('a') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        preflight()
        yield


def preflight():
    runtime = media_models.LOCAL
    guard = os.environ.get('SMM_MEDIA_PREFLIGHT') or read(runtime/'media-preflight.json',{}).get('script')
    if guard:
        if not Path(guard).is_absolute():
            raise ValueError('Use an absolute preflight script path')
        if sp.run(['/bin/bash',guard],timeout=15,stdout=sp.DEVNULL).returncode:
            raise ValueError('Local preflight paused media analysis')


def revision(name):
    path = Path(name) if name and Path(name).is_absolute() else None
    if path and path.is_file():
        stat = path.stat()
        return [str(path),stat.st_size,stat.st_mtime_ns]
    return None


def extract(folder, path, lang, asr, ocr, refresh=False, vlm='off'):
    cache = private_dir(private_dir(folder/'production')/'media-cache')
    digest = checksum(path)
    config = tr.whisper_config()
    ultra,visual = media_models.config(folder)
    ultra_versions = []
    if ultra and asr in ('auto','parakeet'):
        ultra_versions = [revision(ultra[0]),checksum(Path(parakeet.__file__))]
        ultra_versions.extend(revision(p) for p in sorted(Path(ultra[1]).rglob('*')) if p.is_file())
    common = [digest,lang,platform.mac_ver()[0],checksum(tr.APPLE),checksum(Path(tr.__file__)),
              revision(shutil.which('ffmpeg')),revision(shutil.which('ffprobe'))]
    def captions():
        return [(p.suffix,checksum(p)) for p in tr.sidecars(path,lang)]
    subs = captions()
    speech_key = fingerprint([common,subs,asr,ultra_versions,[revision(p) for p in config or ()]])
    visual_key = fingerprint([common,ocr,revision(shutil.which('tesseract')),checksum(Path(tr.frames.__file__))])
    duration,streams = tr.probe(path)
    cached = []
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        work = Path(tmp)
        def stage(label, key, compute):
            file = cache/(label+'-'+key+'.json')
            result = None if refresh else read(file)
            if result is not None:
                cached.append(label)
                return result
            result = compute()
            if checksum(path)!=digest or captions()!=subs:
                raise ValueError('Media changed during analysis')
            if result['status'] in ('ok','disabled','no_audio') and not any(
                    flag.startswith(('parakeet_','apple_')) for flag in result.get('warnings',[])):
                save(file,result)
            return result
        speech = stage('speech',speech_key,lambda: tr.speech(path,duration,streams,lang,asr,config,work,ultra))
        screen = stage('screen',visual_key,lambda: tr.screen(path,lang,ocr,work))
        details = dict(status='disabled', scenes=[])
        opening = dict(status='disabled',scenes=[])
        focus = dict(status='disabled',extra=[],screens=[],warnings=[])
        motion = dict(status='disabled' if vlm=='off' else 'unavailable',tracks=[],samples=0)
        scenes = dict(status='disabled' if vlm=='off' else 'needs_model',source=None,scenes=[])
        if vlm!='off' and visual:
            def run_vision():
                preflight()
                return vision.describe(path,screen['changes'],visual,work)
            vision_key = fingerprint([digest,screen['changes'],revision(visual[0]),revision(visual[1]),
                                      checksum(vision.WORKER),checksum(Path(vision.__file__)),
                                      checksum(Path(tr.frames.__file__)),revision(shutil.which('ffmpeg'))])
            scenes = stage('vision',vision_key,run_vision)
            times = vision_detail.positions(scenes['scenes'])
            if times:
                def run_detail():
                    preflight()
                    return vision_detail.describe(path,times,visual,work)
                detail_key = fingerprint([vision_key,times,checksum(Path(vision_detail.__file__))])
                scenes = vision_detail.combine(scenes,stage('detail',detail_key,run_detail))
            if scenes.get('scenes'):
                preflight()
                key=fingerprint([digest,checksum(tracking.WORKER),checksum(Path(tr.frames.__file__)),
                                 platform.mac_ver()[0],revision(shutil.which('ffmpeg'))])
                boxes=stage('boxes',key,lambda: tracking.detect(path,work))
                cv=optical_flow.backend()
                focus_key=fingerprint([vision_key,scenes,key,boxes,cv.__version__ if cv else None,
                        checksum(focused_vision.WORKER),*[checksum(Path(m.__file__)) for m in
                        (tracking,focused_vision,optical_flow)]])
                try:
                    result=stage('focus',focus_key,lambda: focused_vision.inspect(
                        path,boxes,screen['changes'],scenes['scenes'],visual,work,preflight))
                    motion=result['tracking']
                    focus={k:v for k,v in result.items() if k!='tracking'}
                    scenes=dict(scenes,scenes=sorted(scenes['scenes']+focus['extra'],key=lambda r:r['start']))
                except (OSError,ValueError,sp.SubprocessError):
                    focus=dict(status='unavailable',extra=[],screens=[],warnings=['focus_unavailable'])
                    # A failed recording/disk guard must also prevent fallback decoding.
                    preflight()
                    try:
                        motion=tracking.describe(path,boxes,screen['changes'],scenes['scenes'])
                    except (OSError,ValueError,sp.SubprocessError):
                        motion=dict(status='unavailable',tracks=[],samples=0)
                def run_opening():
                    preflight()
                    return opening_views.describe(path,work)
                opening_key=fingerprint([digest,platform.mac_ver()[0],revision(shutil.which('ffmpeg')),
                    checksum(opening_views.WORKER),checksum(Path(opening_views.__file__)),
                    checksum(Path(tr.frames.__file__))])
                opening=stage('opening',opening_key,run_opening)
                times=opening_objects.positions(scenes['scenes'])
                if times:
                    def check_objects():
                        preflight()
                        return opening_objects.describe(path,times,visual,work)
                    detail_key=fingerprint([vision_key,times,checksum(Path(vision_detail.__file__)),
                                            checksum(Path(opening_objects.__file__))])
                    details=stage('opening-objects',detail_key,check_objects)
                else:
                    details=dict(status='not_needed',scenes=[])
    return dict(opening_details=details,opening_views=opening,media_sha256=digest,duration=duration,language=lang,speech=speech,
                screen=screen,vision=scenes,tracking=motion,focus=focus),cached


def export(dest, data):
    speech = data['speech']
    rows = speech['segments']
    save(dest/'segments.json',speech)
    save(dest/'scenes.json',data['vision'])
    save(dest/'focus.json',data.get('focus',{}))
    save(dest/'tracks.json',data['tracking'])
    save(dest/'screen-text.json',data['screen'])
    save(dest/'transcript.srt',tr.srt(rows))
    save(dest/'transcript.txt',''.join(row['text']+'\n' for row in rows))


def run(folder, file, *, post=None, language=None, asr='auto', ocr='auto', ai='auto',
        partial=False, library=None, refresh=False, vlm='auto'):
    from trends.breakdown import analyze, context, render, markdown
    profile = read(folder/'product.json')
    if not profile or not profile.get('name') or profile.get('demo'):
        raise ValueError('Choose a product workspace')
    lang = language or profile.get('language','en')
    if not re.fullmatch('[a-z]{2}',lang):
        raise ValueError('Choose a two-letter video language')
    path = media(folder,file)
    if path.suffix.lower() not in ('.mov','.mp4','.m4v') or path.stat().st_size>1024**3:
        raise ValueError('Choose one MP4, M4V or MOV up to 1 GiB')
    if post and path.stem not in (post.partition(':')[2],post.replace(':','-')):
        raise ValueError('For linked media use <id>.mp4 or <platform>-<id>.mp4')
    source = context(folder,post,library)
    with worker():
        data,cached = extract(folder,path,lang,asr,ocr,refresh,vlm)
        data.update(post=post,partial=partial,source=source,
                    product=profile['name'],market=profile.get('market'))
        if ai!='off':
            preflight()
        analysis = analyze(folder,data,profile,ai)
        if checksum(path)!=data['media_sha256']:
            raise ValueError('Video changed during analysis')
        root = private_dir(private_dir(folder/'trends')/'analysis')
        key = fingerprint(analysis)
        dest = root/key
        if dest.is_symlink():
            raise ValueError('Unexpected analysis link')
        if not dest.exists():
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                draft = private_dir(Path(tmp)/'report')
                export(draft,analysis)
                save(draft/'analysis.json',analysis)
                save(draft/'index.html',render(analysis))
                save(draft/'analysis.md',markdown(analysis))
                draft.rename(dest)
        if post:
            save(root/(post.replace(':','-')+'.json'),dict(report=key,post=post))
        return dict(report=str(dest/'index.html'),analysis=key,post=post,cached=cached,
                    speech=data['speech']['status'],transcript_source=data['speech']['source'],
                    warnings=data['speech']['warnings'],ocr=data['screen']['status'],
                    screen_lines=len(data['screen']['lines']),segments=len(data['speech']['segments']),
                    ocr_source=data['screen']['source'],vlm=data['vision']['status'],
                    detail=data['vision'].get('detail_status'),scenes=len(data['vision']['scenes']),
                    focus=data['focus']['status'],extra_views=len(data['focus']['extra']),
                    screen_views=len(data['focus']['screens']),focus_warnings=data['focus']['warnings'],
                    flow=data['tracking'].get('flow',{}).get('status',data['tracking']['status']),
                    checks=len(analysis['checks']),story_parts=list(analysis['story']['parts']),
                    adaptation=analysis['story']['adaptation'] is not None,
                    ai=analysis['ai']['status'],device=analysis['device'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--file',required=True)
    parser.add_argument('--post')
    parser.add_argument('--library',type=Path)
    parser.add_argument('--language')
    parser.add_argument('--asr',choices=('auto','parakeet','whisper','apple','off'),default='auto')
    parser.add_argument('--ocr',choices=('auto','tesseract','apple','off'),default='auto')
    parser.add_argument('--vlm',choices=('auto','litert','off'),default='auto')
    parser.add_argument('--ai',choices=('auto','apple','llama','off'),default='auto')
    parser.add_argument('--partial',action='store_true')
    parser.add_argument('--refresh',action='store_true')
    args=parser.parse_args()
    args.folder=args.folder.resolve()
    sys.addaudithook(local_only)
    os.umask(0o077)
    try:
        print(json.dumps(run(**vars(args)),indent=2,ensure_ascii=False))
    except BlockingIOError:
        parser.error('A local media job is already running')
    except (sp.SubprocessError,OSError):
        parser.error('Local preflight or media processing unavailable. Check the input and local tools.')
    except ValueError as error:
        parser.error(str(error))


if __name__=='__main__':
    main()
