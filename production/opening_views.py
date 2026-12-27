"""Sample the first three seconds without moving the full-clip V IDs."""
import json
from pathlib import Path
import subprocess as sp
import sys

import numpy as np
from . import frames, transcribe

WORKER = Path(__file__).with_name('opening-hands.swift')


def hands(images, work):
    if sys.platform != 'darwin':
        return None
    folder = work/'opening'
    folder.mkdir()
    for i, image in enumerate(images):
        frames.Image.fromarray(image).save(folder/f'{i}.png')
    try:
        rows = json.loads(transcribe.tool(['/usr/bin/swift', str(WORKER), str(folder), str(len(images))], 90))
        if len(rows) == len(images) and all(len(row) <= 2 and all(
                0 <= x <= 1 and 0 <= y <= 1 for x, y in row) for row in rows):
            return rows
    except (ValueError, TypeError, OSError, sp.SubprocessError):
        pass
    return None


def summarize(images, points):
    """Keep a few observed hand locations, not an inferred hand trajectory."""
    size = len(images)
    scores = frames.measure(images)['delta'] if size > 1 else [0.]
    peak = max(range(size), key=scores.__getitem__)
    selected = {0, size//2, size-1}
    if scores[peak] >= .025:
        selected.add(peak)
    if points:
        detected = [i for i, p in enumerate(points) if p]
        if detected:
            selected.update((detected[0], detected[-1]))
    rows = []
    for i in sorted(selected):
        cues = []
        if points:
            for x, y in points[i]:
                column = ('left','center','right')[min(2,int(3*x))]
                height = ('upper','middle','lower')[min(2,int(3*y))]
                cues.append(f'possible hand at {height} {column}')
        if i == peak and scores[i] >= .025:
            cues.append('peak image change since preceding sample')
        if cues:
            rows.append(dict(start=i/frames.FPS,end=i/frames.FPS,text=', '.join(cues)))
    return dict(status='ok' if points is not None else 'motion_only',scenes=rows,
                samples=size,hand_samples=sum(bool(p) for p in points or []),delta=scores)


def describe(path, work):
    try:
        vf = (f'fps={frames.FPS},scale={frames.W}:{frames.H}:force_original_aspect_ratio=decrease,'
              f'pad={frames.W}:{frames.H}:(ow-iw)/2:(oh-ih)/2')
        raw = transcribe.tool(transcribe.ffmpeg(path)+['-an','-vf',vf,'-frames:v',str(3*frames.FPS),
                            '-f','rawvideo','-pix_fmt','rgb24','-'],60)
        images = np.frombuffer(raw,dtype=np.uint8).reshape(-1,frames.H,frames.W,3)
        if 0 < len(images) <= 3*frames.FPS:
            return summarize(images,hands(images,work))
    except (ValueError,OSError,sp.SubprocessError):
        pass
    return dict(status='unavailable',scenes=[])
