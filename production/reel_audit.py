"""Check actual decoded montage frames, captions, audio and quiet intervals."""
import subprocess

import numpy as np
from PIL import Image

from .engine import audio
from .reel_cut import caption, plate
from .reel_ending import end_card, end_mix, end_voice
from .reel_voice import srt_for
from .reel_plan import FPS, check_times, require


def sound_check(movie, shots, ending=None):
    mix = audio.decode(movie.parent.parent/'voice.wav')
    output = audio.decode(movie)
    n = shots[-1]['end']*audio.STEP
    require(len(mix) == n and n <= len(output) <= n+2048, 'Audio track length mismatch')
    peak = float(np.max(np.abs(output)))
    require(0 < peak < .999, 'Silent or clipped audio')
    noise = float(np.mean((output[:n]-mix)**2))
    require(noise < np.mean(mix**2)*.025, 'Encoded audio differs from mix')
    for shot in shots:
        if 'timer' in shot or not shot['cues']:
            a = shot.get('timer', shot['start'])*audio.STEP
            b = shot['end']*audio.STEP
            require(not np.any(mix[a:b]) and np.max(abs(output[a+1024:b-1024])) < .001,
                    'Sound during timer or end card')
    if ending is not None:
        start = shots[-1]['start']*audio.STEP
        expected = end_mix(shots[-1], ending)
        require(np.max(abs(mix[start:]-expected)) < .0002, 'End voice missing or changed')
        require(np.mean((output[start:n]-expected)**2) < .025*np.mean(expected**2),
                'Encoded end voice missing or changed')
    return peak


def audit(data, profile, base, shots, folder):
    check_times(shots, profile)
    require((folder/'subtitles.srt').read_text() == srt_for(shots), 'SRT mismatch')
    movie = folder/'video.mp4'
    ending = end_voice(profile, base)
    require(shots[-1] == end_card(profile, shots[-1]['start'],
                                  shots[-2]['cues'][-1]['index']+1, ending),
            'End card cue mismatch')
    peak = sound_check(movie, shots, ending)
    # Compare the caption band and end plate against reference pixels on every frame.
    # Re-encoding introduces minor RGB rounding and chroma differences.
    expected = np.asarray(plate(data, profile, base, shots[-1]).resize((360, 640)), dtype=np.int16)
    command = ['ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-i', str(movie), '-an',
               '-vf', 'scale=360:640', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-']
    count = 360*640*3
    error = 0
    with subprocess.Popen(command, stdout=subprocess.PIPE) as reader:
        try:
            for shot in shots:
                if 'scene' in shot:
                    from .reel_montage import layout
                    frame = layout(data, profile, base, shot)[0](0)
                    def band(im):
                        return np.asarray(im.resize((360, 640)), dtype=np.int16)[524:]
                    refs = {c['index']: band(caption(frame, data, profile, c)) for c in shot['cues']}
                    blank = band(frame)
                for tick in range(shot['start'], shot['end']):
                    raw = reader.stdout.read(count)
                    require(len(raw) == count, 'Missing decoded frame')
                    actual = np.frombuffer(raw, dtype=np.uint8).reshape(640, 360, 3)
                    if 'scene' in shot:
                        index = next((c['index'] for c in shot['cues'] if c['start'] <= tick < c['end']), None)
                        delta = np.abs(actual[524:]-refs.get(index, blank))
                        require(np.mean(delta.max(axis=2) > 80) < .008, f'Caption mismatch at frame {tick}')
                    else:
                        delta = np.abs(actual-expected)
                        require(np.mean(delta) < 8, 'Unexpected end plate')
                    error = max(error, float(np.mean(delta)))
            require(not reader.stdout.read(1) and reader.wait() == 0, 'Video decode failed')
        finally:
            if reader.poll() is None:
                reader.kill()
    return dict(decodedFrames=shots[-1]['end'], peak=peak, maxMeanPixelError=error,
                quietSeconds=[(s['end']-s['timer'])/FPS for s in shots if 'timer' in s])
