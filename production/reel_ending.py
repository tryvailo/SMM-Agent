"""One approved, profile-local voice clip on the existing montage end card."""
import hashlib
import io
import math
from pathlib import Path
import re
import wave

import numpy as np

from .engine import audio
from .reel_plan import FPS, require, words


def end_voice(profile, base):
    cfg = profile.get('montage', {})
    if 'endVoice' not in cfg:
        return None
    spec = cfg['endVoice']
    require(isinstance(spec, dict) and set(spec) == {'file', 'sha256', 'text', 'credit'},
            'Expected endVoice file, sha256, text and credit')
    words(spec['text'])
    words(spec['credit'])
    name = Path(words(spec['file']))
    path = base / name
    require(len(name.parts) == 1 and name.suffix == '.wav' and not path.is_symlink()
            and path.is_file() and path.stat().st_size <= 2_000_000,
            'Expected a local endVoice WAV beside the profile')
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == spec['sha256'], 'End voice digest mismatch')
    try:
        with wave.open(io.BytesIO(raw)) as f:
            require((f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, audio.SR),
                    'Use mono 16-bit PCM end voice at 48 kHz')
            data = f.readframes(f.getnframes())
            require(len(data) == 2*f.getnframes(), 'Incomplete end voice')
    except (EOFError, wave.Error) as exc:
        raise ValueError('Invalid end voice WAV') from exc
    samples = np.frombuffer(data, dtype='<i2').astype(np.float32)/32768
    require(len(samples) and .001 < np.max(abs(samples)) < .95, 'Silent or overloaded end voice')
    return samples


def end_card(profile, start, index, samples):
    shot = dict(start=start, end=start+math.ceil(FPS*profile['outro']), cues=[])
    if 'endVoice' not in profile.get('montage', {}):
        return shot
    require(samples is not None, 'Missing end voice')
    spec = profile['montage']['endVoice']
    text = words(spec['text'])
    lead = start + round(.32*FPS)
    finish = lead + math.ceil(len(samples)/audio.STEP)
    stop = max(finish, lead + math.ceil(FPS*len(text)/profile['cps']))
    require(stop + math.ceil(.25*FPS) <= shot['end'], 'End voice or caption exceeds end card')
    shot['cues'].append(dict(start=lead, speechEnd=finish, end=stop, text=text, index=index))
    return shot


def check_duplicate(shots, text):
    def tokens(line):
        return re.findall(r'\w+', line.casefold())
    target = tokens(text)
    spoken = ' '.join(c['text'] for s in shots for c in s['cues'])
    require(target and (' '+' '.join(target)+' ') not in (' '+' '.join(tokens(spoken))+' '),
            'End voice already in the script. Remove it from the scenes.')


def end_mix(shot, samples):
    clip = np.zeros((shot['end']-shot['start'])*audio.STEP, dtype=np.float32)
    if samples is not None:
        offset = (shot['cues'][0]['start']-shot['start'])*audio.STEP
        clip[offset:offset+len(samples)] = samples
    return clip
