"""Turn Ultra word spans into short clauses, preserving the entire transcript."""
import math
from statistics import median
import wave

import numpy as np


def phrases(words, duration, wav):
    with wave.open(str(wav),'rb') as stream:
        if (stream.getframerate(),stream.getnchannels(),stream.getsampwidth())!=(16000,1,2):
            raise ValueError('Expected mono 16 kHz PCM')
        samples = np.frombuffer(stream.readframes(stream.getnframes()),dtype='<i2').astype(float)
    groups = []
    current = []
    previous = 0
    for word in words:
        start,end = round(float(word['start']),3),round(float(word['end']),3)
        text = word['text'].strip()
        # Adjacent word spans can share up to two 80 ms encoder ticks. Retain both
        # words and the original spans. Never split a cue inside this overlap.
        overlap = round(previous-start,3)
        if (not text or not 0<=start<end<=duration+.25 or start>=duration
                or overlap>.16 or (current and start<current[-1]['start']) or end<previous):
            raise ValueError('Invalid Parakeet timing')
        gap = round(start-previous,3)
        if current and gap>=0 and (gap>=.48 or (gap>=.24 and text[0].isupper())
                        or end-current[0]['start']>5 or
                        current[-1]['text'].endswith(('.','?','!','…'))):
            groups.append(current)
            current = []
        current.append(dict(text=text,start=start,end=min(end,duration)))
        previous=end
    if current:
        groups.append(current)
    rows = []
    for group in groups:
        start,end = group[0]['start'],group[-1]['end']
        section = samples[round(start*16000):round(end*16000)]
        if not len(section):
            raise ValueError('Missing audio for cue')
        db = 20*math.log10(max(1,float(np.sqrt(np.mean(section**2))))/32768)
        largest=max([round((prev['end']-word['start'])*1000) for prev,word in zip(group,group[1:])]+[0])
        rows.append(dict(start=start,end=end,max_overlap_ms=largest,text=' '.join(w['text'] for w in group),
                         words=group,dbfs=round(db,1)))
    # An energy difference is a salience hint, never a speaker label.
    if len(rows)>=3:
        peak = max(r['dbfs'] for r in rows)
        if peak-median(r['dbfs'] for r in rows)>=8:
            for r in rows:
                r['prominent'] = round(peak-r['dbfs'],1)<6
    return rows
