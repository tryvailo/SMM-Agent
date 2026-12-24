"""One take per thought, timed captions and a private, reusable take sheet."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import wave

import numpy as np

from .engine import audio, narration
from .reel_ending import end_card, end_mix
from .reel_plan import FPS, check_times, number, require, words


def tasks_for(timeline, out, voice):
    return [dict(text=' '.join(c['text'] for c in shot['cues']),
                 captions=[c['text'] for c in shot['cues']],
                 output=str(out/f'take-{i}.wav'), voice=voice, speed=1.0)
            for i, shot in enumerate(timeline[:-1])]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reuse(sheet, tasks):
    """Only explicit CLI paths can opt into offline replay."""
    root = sheet.resolve().parent
    saved = json.loads(sheet.read_text(encoding='utf-8'))
    takes = saved['takes']
    require(len(takes) == len(tasks), 'Wrong take count')
    for task, row in zip(tasks, takes):
        name = words(row['file'])
        path = (root/name).resolve()
        require(Path(name).name == name and path.parent == root and path.suffix == '.wav'
                and path.is_file() and path.stat().st_size <= 16_000_000,
                'Expected a local WAV beside takes.json')
        require(task['text'] == row['text'] and digest(path) == row['sha256'],
                'Recording or spoken text changed')
        with wave.open(str(path), 'rb') as stream:
            require(stream.getnchannels() == 1 and stream.getsampwidth() == 2
                    and stream.getframerate() in (24000, 48000)
                    and stream.getnframes() <= stream.getframerate()*60,
                    'Use mono 16-bit PCM WAV at 24 or 48 kHz, up to one minute')
            require(len(stream.readframes(stream.getnframes())) == 2*stream.getnframes(),
                    'Incomplete WAV')
        shutil.copyfile(path, task['output'])
        if row.get('marks') is not None:
            require(row.get('captions') == task['captions'], 'Caption split changed. Remove stale marks')
        task['marks'] = row.get('marks')
    return dict(provider=words(saved['provider']), voice=words(saved['voice']),
                reused=len(tasks), requests=0)


def boundaries(track, texts, marks=None):
    """Estimate breaks near word-weighted positions. Explicit seconds override estimates."""
    length = len(track)/audio.SR
    if marks is not None:
        require(isinstance(marks, list) and len(marks) == len(texts)-1, 'Wrong mark count')
        points = [number(t, 0, length) for t in marks]
        require(all(a < b for a, b in zip([0]+points, points+[length])), 'Marks out of order')
        return points
    step = audio.SR//100
    energy = np.mean(track[:len(track)//step*step].reshape(-1, step)**2, axis=1)
    edges = np.diff(np.r_[0, energy < .007**2, 0])
    gaps = [(a+b)/200 for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1))
            if b-a >= 12 and a and b < len(energy)]
    weights = np.cumsum([len(t.split()) + .65*(t[-1] in '.?!') for t in texts])
    expected = [0, *(length*weights[:-1]/weights[-1]), length]
    points = []
    for left, mid, right in zip(expected, expected[1:], expected[2:]):
        radius = min(.6, .44*(mid-left), .44*(right-mid))
        points.append(float(min((g for g in gaps if abs(g-mid) < radius),
                                default=mid, key=lambda g: abs(g-mid))))
    return points


def space(track, texts, marks, breath):
    """Lengthen genuine pauses only. Keep all samples and the original speech rate."""
    cuts = []
    added = 0
    pieces = []
    last = 0
    for i, seconds in enumerate(marks):
        pos = round(seconds*audio.SR)
        pad = 0
        if texts[i][-1] in '.?!':
            near = np.flatnonzero(abs(track[max(0, pos-audio.SR):pos]) > .018)
            after = np.flatnonzero(abs(track[pos:pos+audio.SR]) > .018)
            left = min(pos, audio.SR) - near[-1] - 1 if near.size else 0
            right = after[0] if after.size else 0
            if min(left, right) >= .045*audio.SR:
                pad = max(0, round(breath*audio.SR)-left-right)
        cuts.append(round((pos+added+pad/2)/audio.STEP))
        pieces.extend([track[last:pos], np.zeros(pad, dtype=np.float32)])
        last = pos
        added += pad
    return np.concatenate([*pieces, track[last:]]), cuts


def score(clip, i, volume):
    """Sparse original motif. The caller excludes thinking time and the outro."""
    chord = ((50, 57, 65), (46, 53, 62), (43, 50, 58), (45, 52, 64))[i % 4]
    for delay, note in zip((0, .24 + i % 3*.43, 2.2 + i % 2, 4.8), (*chord, chord[1]+12)):
        start = round(delay*audio.SR)
        part = clip[start:start+4*audio.SR]
        if len(part) < audio.SR//2:
            continue
        t = np.arange(len(part))/audio.SR
        phase = 2*np.pi*440*2**((note-69)/12)*t
        envelope = (1-np.exp(-18*t))*np.exp(-1.08*t)*np.minimum(1, (len(part)/audio.SR-t)*4)
        part += volume*envelope*(np.sin(phase)+.32*np.sin(phase*2.001))


def srt_for(shots):
    return ''.join(f"{c['index']+1}\n{audio.stamp(c['start']/FPS)} --> "
                   f"{audio.stamp(c['end']/FPS)}\n{c['text']}\n\n"
                   for shot in shots for c in shot['cues']).rstrip()+'\n'


def assemble(profile, timeline, tasks, out, selected, ending=None):
    takes, clips = [], []
    start = 0
    for i, (shot, task) in enumerate(zip(timeline[:-1], tasks)):
        path = Path(task['output'])
        track = audio.decode(path)
        require(audio.STEP <= len(track) <= 60*audio.SR and np.isfinite(track).all()
                and np.max(abs(track)) > .001, 'Empty, invalid or oversized recording')
        texts = [c['text'] for c in shot['cues']]
        marks = boundaries(track, texts, task.get('marks'))
        takes.append(dict(file=path.name, text=task['text'], sha256=digest(path), captions=texts, marks=marks))
        track, cuts = space(track, texts, marks, profile['breath'])
        rms = np.sqrt(np.mean(track**2))
        track *= min(.105/rms, .82/np.max(abs(track)))
        lead = round(.4*FPS)
        cursor = start+lead
        speech = math.ceil(len(track)/audio.STEP)
        for cue, stop in zip(shot['cues'], cuts+[speech]):
            end = start+lead+stop
            require(end > cursor, 'Caption lags speech. Shorten text or adjust take marks')
            cue.update(start=cursor, speechEnd=end,
                       end=max(end, cursor+math.ceil(FPS*len(cue['text'])/profile['cps'])))
            cursor = cue['end']
        minimum = shot['minFrames']
        if 'timer' in shot:
            wait = shot['end']-shot['timer']
            shot['timer'] = max(cursor+3, start+minimum-wait)
            end = shot['timer']+wait
        else:
            gap = (profile['gap'] if shot['reveal'] or i == len(tasks)-1
                   else profile['montage'].get('storyGap', profile['breath']))
            end = max(start+minimum, cursor+math.ceil(gap*FPS))
        require(end <= profile['limit']*FPS, 'Duration exceeds project limit')
        shot.update(start=start, end=end)
        clip = np.zeros((end-start)*audio.STEP, dtype=np.float32)
        clip[lead*audio.STEP:lead*audio.STEP+len(track)] = track
        level = profile['montage'].get('music', 0)
        if level:
            score(clip[:(shot.get('timer', end)-start)*audio.STEP], i, level)
        clips.append(clip)
        start = end
    timeline[-1] = end_card(profile, start, timeline[-2]['cues'][-1]['index']+1, ending)
    check_times(timeline, profile)
    clips.append(end_mix(timeline[-1], ending))
    audio.wav(out/'voice.wav', np.concatenate(clips))
    sheet = dict(provider=selected['provider'], voice=selected['voice'], takes=takes)
    (out/'takes.json').write_text(json.dumps(sheet, indent=2, ensure_ascii=False)+'\n')
    return timeline, selected, srt_for(timeline)


def connected(profile, timeline, out, args, root, *, ending=None):
    sheet = getattr(args, 'takes', None)
    if sheet:
        require(not args.voice_provider and not args.voice, 'Choose takes or synthesis')
        tasks = tasks_for(timeline, out, None)
        selected = reuse(sheet, tasks)
    else:
        require(args.voice_provider, 'Choose --voice-provider local or openai explicitly')
        require(profile['language'] == 'en', 'Current speech adapters support English only')
        args.voice = words(args.voice or profile['voices'][args.voice_provider])
        selected = narration.selection(args)
        tasks = tasks_for(timeline, out, args.voice)
        if args.voice_provider == 'openai':
            require(narration.available(Path.cwd()), 'Missing OpenAI key')
            for task in tasks:
                task['documentary'] = True
            selected['requests'] = narration.remote(tasks, Path.cwd(), selected)
            selected['cached'] = len(tasks)-selected['requests']
        else:
            audio.synthesize(tasks, root/'.local'/'voice')
    return assemble(profile, timeline, tasks, out, selected, ending)
