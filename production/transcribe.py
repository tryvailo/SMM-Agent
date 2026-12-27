"""Local, bounded media decoding. Subtitles, spoken words and screen text stay separate."""
from collections import Counter
from difflib import SequenceMatcher
import html
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys

from .engine.audio import stamp
from . import frames

APPLE = Path(__file__).with_name('local-media.swift')
LIMIT = 2_000_000
FAILURES = (OSError, ValueError, sp.SubprocessError)
LANGS = {'en':'eng', 'ru':'rus', 'uk':'ukr', 'de':'deu', 'es':'spa', 'fr':'fra',
         'pt':'por', 'it':'ita', 'pl':'pol', 'zh':'chi_sim', 'ja':'jpn'}


def tool(command, timeout=25, data=None):
    return sp.run(command, input=data, stdout=sp.PIPE, stderr=sp.DEVNULL,
                  check=True, timeout=timeout).stdout


def native(mode, *args, data=None, timeout=180):
    if sys.platform != 'darwin' or not Path('/usr/bin/swift').is_file():
        raise FileNotFoundError('No local Apple runtime')
    raw = tool(['/usr/bin/swift', str(APPLE), mode, *args], timeout, data)
    return json.loads(raw)


def probe(path):
    data = json.loads(tool(['ffprobe','-v','error','-protocol_whitelist','file',
                            '-f','mov','-show_entries','format=duration:stream=index,codec_type,codec_name:stream_tags=language',
                            '-of','json',str(path)]))
    duration = float(data.get('format',{}).get('duration',0))
    streams = data.get('streams',[])
    if not 0.25 <= duration <= 120 or not any(s['codec_type']=='video' for s in streams):
        raise ValueError('Choose a local MP4 or MOV video between 0.25 and 120 seconds')
    return duration, streams


def ffmpeg(path):
    return ['ffmpeg','-nostdin','-v','error','-threads','2','-protocol_whitelist','file,pipe',
            '-f','mov','-i',str(path),'-t','120']


def seconds(text):
    match = re.fullmatch(r'(?:(\d{1,2}):)?([0-5]\d):([0-5]\d)[,.](\d{3})',text)
    if not match:
        raise ValueError('Invalid cue time')
    h,m,s,ms = map(int,match.groups('0'))
    return 3600*h+60*m+s+ms/1000


def checked(rows, duration):
    result = []
    for row in rows:
        start,end = row['start'],row['end']
        text = ' '.join(row['text'].split())
        if (not text or len(text)>4000 or not math.isfinite(end) or not 0<=start<end
                or start>=duration or end>duration+0.25 or (result and start<result[-1]['end'])):
            raise ValueError('Invalid or overlapping transcript')
        result.append(dict(start=start,end=min(duration,end),text=text))
    if not result:
        raise ValueError('No valid speech cues')
    return result


def parse(text, duration):
    if len(text)>LIMIT:
        raise ValueError('Oversized captions')
    rows = []
    for block in re.split(r'\n[ \t]*\n',text.lstrip('\ufeff').replace('\r\n','\n').strip()):
        lines = block.strip().splitlines()
        if not lines or lines[0].split(' ')[0] in ('WEBVTT','STYLE','REGION','NOTE'):
            continue
        if '-->' not in lines[0]:
            lines = lines[1:]
        if len(lines)<2 or '-->' not in lines[0]:
            raise ValueError('Invalid subtitles')
        start,end = lines[0].split('-->',1)
        body = html.unescape(re.sub(r'<[^>]*>','',' '.join(lines[1:])))
        rows.append(dict(start=seconds(start.strip()),end=seconds(end.strip().split(' ')[0]),text=body))
    return checked(rows,duration)


def srt(rows):
    return '\n'.join(f"{i}\n{stamp(r['start'])} --> {stamp(r['end'])}\n{r['text']}\n"
                     for i,r in enumerate(rows,1))


def sidecars(path, lang):
    for tag in ('.'+lang,''):
        for ext in ('.srt','.vtt'):
            file = path.with_suffix(tag+ext)
            if file.is_symlink():
                raise ValueError('Subtitle links are not allowed')
            if file.is_file():
                if file.stat().st_size>LIMIT:
                    raise ValueError('Subtitle file exceeds 2 MB')
                yield file


def whisper_config():
    exe = os.environ.get('SMM_WHISPER_CLI') or shutil.which('whisper-cli')
    model = os.environ.get('SMM_WHISPER_MODEL')
    if exe and model and all(Path(p).is_absolute() and Path(p).is_file() for p in (exe,model)):
        return exe,model
    return None


def decode(path, duration, lang, engine, config, work, ultra=None):
    if engine=="parakeet" and not ultra:
        return [],"needs_model"
    if engine=='auto':
        engine = 'whisper' if config else 'apple'
    if engine=='whisper' and not config:
        return [],'needs_model'
    if engine=='apple' and sys.platform!='darwin':
        return [],'needs_model'
    wav = work/'speech.wav'
    try:
        tool(ffmpeg(path)+['-map','0:a:0','-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',str(wav)],60)
        if engine=='parakeet':
            from .parakeet import phrases
            exe,models = ultra
            data = json.loads(tool([exe,'--models-dir',models,str(wav),'--language',lang],240))
            return phrases(data['segments'],duration,wav),'parakeet'
        if engine=='apple':
            data = native('speech',lang,str(wav))
            if data.get('status')=='needs_model':
                return [],'needs_model'
            segments = data['segments']
            return (checked(segments,duration) if segments else []),'apple'
        exe,model = config
        out = work/'asr'
        tool([exe,'-m',model,'-f',str(wav),'-t','2','-l',lang,'-osrt','-of',str(out)],240)
        text = out.with_suffix('.srt').read_text(encoding='utf-8-sig')
        return (parse(text,duration) if text.strip() else []),'whisper'
    finally:
        wav.unlink(missing_ok=True)


def speech(path, duration, streams, lang, engine, config, work, ultra=None):
    warnings = []
    best = dict(segments=[],source=None,status='no_audio',warnings=warnings)
    candidates = [(f.suffix[1:], f) for f in sidecars(path,lang)]
    for stream in streams:
        if stream['codec_type']=='subtitle' and stream.get('codec_name') in ('mov_text','subrip','webvtt'):
            tag = stream.get('tags',{}).get('language','und')
            if tag in ('und',lang,LANGS.get(lang)):
                candidates.append(('embedded',stream['index']))
    for kind, source in candidates:
        try:
            if kind=='embedded':
                text = tool(ffmpeg(path)+['-map',f'0:{source}','-f','srt','pipe:1']).decode('utf8')
            else:
                text = source.read_text(encoding='utf-8-sig')
            rows = parse(text,duration)
        except FAILURES:
            warnings.append('invalid_captions')
            continue
        text = ' '.join(r['text'] for r in rows)
        # Only flag a strong script mismatch. Short or bilingual captions stay usable.
        letters = sum(c.isalpha() for c in text)
        if (letters>=24 and ((lang in ('ru','uk') and not re.search('[а-яіїєё]',text,re.I))
                            or (lang=='en' and not re.search('[a-z]',text,re.I)))):
            warnings.append('caption_language_mismatch')
            continue
        span = sum(r['end']-r['start'] for r in rows)
        partial = rows[0]['start']>max(2,duration*.25) or rows[-1]['end']<duration*.75 or span<duration*.35
        if not partial or span>sum(r['end']-r['start'] for r in best['segments']):
            best.update(segments=rows,source=kind,status='partial' if partial else 'ok')
        if not partial:
            return best
        warnings.append('partial_captions')
    if not any(s['codec_type']=='audio' for s in streams) or engine=='off':
        status = 'disabled' if engine=='off' else 'no_audio'
    else:
        engines = ['parakeet','auto'] if engine=='auto' and ultra else [engine]
        for choice in engines:
            try:
                rows,source = decode(path,duration,lang,choice,config,work,ultra)
                if rows:
                    if source=='parakeet' and any(r.get('max_overlap_ms',0)>80 for r in rows):
                        warnings.append('overlap_kept')
                    return dict(segments=rows,source=source,status='ok',warnings=warnings)
                status = 'needs_model' if source=='needs_model' else 'no_speech'
            except (KeyError,TypeError,AttributeError,*FAILURES):
                status = 'asr_failed'
            if choice!=engines[-1]:
                warnings.append(choice+'_'+status)
    if best['segments']:
        warnings.append(status)
    else:
        best['status'] = status
    return best


def same_overlay(left, right):
    # Allow minor recognition jitter on long captions, never conflate numbers.
    a,b = (re.sub(r'\s+', ' ', x.casefold().strip()) for x in (left,right))
    if a==b:
        return True
    if min(len(a),len(b))<16 or re.findall(r'\d+',a)!=re.findall(r'\d+',b):
        return False
    a,b = (re.sub(r'\s+', '', x.rstrip('!.?')) for x in (a,b))
    if a==b:
        return True
    # Tolerate a noisy prefix only when a long suffix and the leading letters agree.
    return a[:2]==b[:2] and a[-12:]==b[-12:] and SequenceMatcher(None,a,b).ratio()>=.9


def merge_lines(samples):
    """Track adjacent sightings. A stable first sighting guards against drift."""
    def same_place(a,b):
        if a['zone']!=b['zone']:
            return False
        if not a.get('box') or not b.get('box'):
            return True
        return all(abs(x-y)<limit for x,y,limit in zip(a['box'],b['box'],(.09,.04)))
    rows,previous = [],[]
    for t,lines in samples:
        current = []
        for line in lines:
            text = ' '.join(line['text'].split())
            if not text or any(same_place(r,line) and r['text'].casefold()==text.casefold() for r in current):
                continue
            item = next((r for r in previous if same_place(r,line) and same_overlay(r['text'],text)),None)
            if item is None:
                item = dict(line,text=text,start=t,end=t,variants=Counter())
                rows.append(item)
            else:
                previous.remove(item)
                item.update(end=t,confidence=min(item['confidence'],line['confidence']))
            item['variants'][text] += 1
            current.append(item)
        previous=current
    for r in rows:
        variants=r['variants']
        r['text']=variants.most_common(1)[0][0]
        r['sightings']=sum(variants.values())
    return rows


def recognize(images,selected,language,mode,work):
    if mode=='apple':
        for i in selected:
            frames.Image.fromarray(images[i]).save(work/f'{i}.png')
        data=native('ocr',language,str(work),data=json.dumps(selected).encode())
        if data.get('status')=='needs_model':
            return None
        return data['frames']
    langs = LANGS.get(language,language)
    installed = tool(['tesseract','--list-langs'],5).decode().split()
    if langs not in installed:
        return None
    if langs!='eng' and 'eng' in installed:
        langs += '+eng'
    return [frames.ocr(images[i],language=langs,include_text=True)['lines'] for i in selected]


def screen(path, language, mode, work):
    _,images = frames.sample(path,local_video=True)
    changes = frames.measure(images)['change_seconds']
    result = dict(changes=changes,lines=[],samples=[],status='disabled',source=None,warnings=[])
    if mode=='off':
        return result
    fps = frames.FPS
    selected = sorted({0,len(images)-1,*range(0,min(3*fps,len(images)),fps//2),
                       *range(3*fps,len(images),2*fps),*(round(t*fps) for t in changes)})
    engines = (['apple','tesseract'] if sys.platform=='darwin' else ['tesseract']) if mode=='auto' else [mode]
    for engine in engines:
        result['source']=engine
        try:
            frames_text=recognize(images,selected,language,engine,work)
            if frames_text is None:
                result['status']='needs_language'
            elif len(frames_text)==len(selected):
                times=[i/fps for i in selected]
                return dict(result,status='ok',samples=times,lines=merge_lines(zip(times,frames_text)))
            else:
                result['status']='ocr_failed'
        except (KeyError,TypeError,AttributeError,*FAILURES):
            result['status']='ocr_failed'
        if engine!=engines[-1]:
            result['warnings'].append(engine+'_'+result['status'])
    return result
