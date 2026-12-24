"""Phone-sized proofing and local review export. No approval or publication."""
import json
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .engine import audio, narration
from .reel_montage import layout, montage_frames
from .reel_voice import connected
from .reel_plan import FPS, asset, require, schedule, words

SIZE = (1080, 1920)
ROOT = Path(__file__).resolve().parents[1]


def lines(draw, text, font, width, count):
    rows = []
    for word in text.split():
        if rows and draw.textlength(rows[-1] + ' ' + word, font) <= width:
            rows[-1] += ' ' + word
        else:
            rows.append(word)
    require(len(rows) <= count and all(draw.textlength(t, font) <= width for t in rows),
            f'Rewrite for phone width: {text}')
    return rows


def block(draw, xy, text, size, color, width=860, count=2, step=None, serif=False):
    font = ImageFont.truetype('Georgia.ttf' if serif else 'Arial Bold.ttf', size)
    rows = lines(draw, text, font, width, count)
    for i, row in enumerate(rows):
        y = xy[1] + (i - (len(rows)-1)/2) * (step or size + 10)
        box = draw.textbbox((xy[0], y), row, font, anchor='mm')
        require(0 <= box[0] and box[2] <= SIZE[0] and 0 <= box[1] and box[3] <= SIZE[1],
                'Text outside frame')
        draw.text((xy[0], y), row, font=font, anchor='mm', fill=color)


def plate(data, profile, base, shot):
    bg, accent, ink = profile['background'], profile['accent'], profile['ink']
    image = Image.new('RGB', SIZE, bg)
    draw = ImageDraw.Draw(image)
    if 'scene' not in shot:
        if profile.get('endImage'):
            with Image.open(asset(base, profile['endImage'])) as end:
                require(end.size == SIZE, 'Wrong end card size')
                return end.convert('RGB')
        draw.rectangle((0, 0, *SIZE), profile['endColor'])
        block(draw, (540, 960), profile['endText'], 76, ink, serif=True)
        return image
    i = shot['scene']
    scene = data['scenes'][i]
    quiz = data['format'] != 'story'
    reveal = shot['reveal']
    marker = f"{i+1:02}  /  {len(data['scenes']):02}"
    block(draw, (510, 160), profile['name'] + '     ' + marker, 40, ink, count=1)
    draw.line((100, 224, 920, 224), ink, 2)
    block(draw, (510, 355), scene['title'], 70, ink, serif=True)
    detail = scene['reveal'] if reveal else scene['detail']
    media = scene.get('proofImage' if reveal else 'image')
    bottom = 990 if quiz else 1520
    if media:
        with Image.open(asset(base, media)) as source:
            part = ImageOps.contain(ImageOps.exif_transpose(source).convert('RGB'),
                                    (850, bottom-665))
            image.paste(part, (510-part.width//2, (bottom+285-part.height)//2))
        block(draw, (510, bottom-94), detail, 52, ink)
    else:
        draw.rounded_rectangle((85, 510, 935, bottom-20), 16, ink)
        block(draw, (510, (bottom+490)//2), detail, 61, bg, width=765, count=5, serif=True)
    if quiz:
        for n, option in enumerate(scene['choices']):
            letter = 'ABC'[n]
            y = 1090 + n*163
            win = reveal and scene['answer'] == letter
            color = accent if win else ink
            draw.rounded_rectangle((84, y-66, 936, y+66), 22, outline=color, width=7 if win else 2)
            block(draw, (162, y), letter, 52, color, 90, 1)
            block(draw, (558, y), option, profile['choiceSize'], color, 675, 1)
    return image


def caption(image, data, profile, cue):
    frame = image.copy()
    s = profile['subtitles']
    size, step = s['story' if data['format'] == 'story' else 'quiz']
    require(0 < size <= step and 0 < s['width'] <= 930 and
            0 <= s['x']-s['width']/2 and s['x']+s['width']/2 <= SIZE[0]
            and 1570 <= s['y']-step and s['y']+step < SIZE[1], 'Caption unsafe')
    block(ImageDraw.Draw(frame), (s['x'], s['y']), cue['text'], size, s['color'],
          width=s['width'], step=step)
    return frame


def frames(data, profile, base, timeline):
    if 'montage' in profile:
        yield from montage_frames(data, profile, base, timeline)
        return
    for shot in timeline:
        image = plate(data, profile, base, shot)
        cursor = shot['start']
        for cue in shot['cues']:
            if cursor < cue['start']:
                yield image, cue['start'] - cursor
            yield caption(image, data, profile, cue), cue['end'] - cue['start']
            cursor = cue['end']
        if 'timer' in shot:
            duration = shot['end'] - cursor
            for t in range(0, duration, 5):
                frame = image.copy()
                draw = ImageDraw.Draw(frame)
                draw.line((90, 1550, 930, 1550), '#555555', 8)
                draw.line((90, 1550, 930-840*t/duration, 1550), profile['ink'], 8)
                yield frame, min(5, duration-t)
        elif cursor < shot['end']:
            yield image, shot['end'] - cursor


def preview(data, profile, base, timeline, out):
    if 'montage' in profile:
        list(montage_frames(data, profile, base, timeline, out))
        return
    for shot in timeline:
        image = plate(data, profile, base, shot)
        for cue in shot['cues'] or [None]:
            frame = caption(image, data, profile, cue) if cue else image
            for width in (360, 390):
                frame.resize((width, round(width*16/9)), Image.Resampling.LANCZOS).save(
                    out / f"{cue['index'] if cue else 'end'}-{width}.png")


def record(data, profile, timeline, out, args, *, ending=None):
    if 'montage' in profile:
        return connected(profile, timeline, out, args, ROOT, ending=ending)
    require(args.voice_provider, 'Choose --voice-provider local or openai explicitly')
    require(profile['language'] == 'en', 'Current speech adapters support English only')
    args.voice = words(args.voice if args.voice is not None else profile['voices'][args.voice_provider])
    selected = narration.selection(args)
    require(selected, 'Missing voice')
    paid = args.voice_provider == 'openai'
    if paid:
        require(narration.available(Path.cwd()), 'Missing OpenAI key. Configure it or explicitly choose local.')
    tasks = [dict(text=cue['text'], output=str(out / f"{cue['index']}.wav"),
                  voice=args.voice, speed=1.0) for shot in timeline for cue in shot['cues']]
    if paid:
        narration.remote(tasks, Path.cwd(), selected)
    else:
        audio.synthesize(tasks, ROOT/'.local'/'voice')
    tracks = [audio.decode(task['output']) for task in tasks]
    require(all(len(t) and np.max(np.abs(t)) > .001 for t in tracks), 'Empty voice track')
    timeline = schedule(data, profile, [math.ceil(len(t)/audio.STEP) for t in tracks])
    mix = np.zeros(timeline[-1]['end']*audio.STEP, dtype=np.float32)
    titles = []
    for shot in timeline:
        for cue in shot['cues']:
            signal = tracks[cue['index']]
            start = cue['start']*audio.STEP
            mix[start:start+len(signal)] = signal
            titles.append(f"{cue['index']+1}\n{audio.stamp(cue['start']/FPS)} --> "
                          f"{audio.stamp(cue['end']/FPS)}\n{cue['text']}\n")
    audio.wav(out/'voice.wav', mix)
    return timeline, selected, '\n'.join(titles)


def export(data, profile, base, timeline, out):
    movie = out/'video.mp4'
    command = ['ffmpeg', '-v', 'error', '-nostdin', '-f', 'rawvideo', '-s', '1080x1920',
               '-r', str(FPS), '-pix_fmt', 'rgb24', '-i', '-', '-i', str(out.parent/'voice.wav'),
               '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17', '-pix_fmt', 'yuv420p',
               '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', str(movie)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
        for frame, count in frames(data, profile, base, timeline):
            pixels = frame.tobytes()
            for _ in range(count):
                process.stdin.write(pixels)
        process.stdin.close()
        require(process.wait() == 0, 'Encoding failed')
    streams = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                                  '-of', 'json', str(movie)]))['streams']
    video, sound = streams
    require((video['codec_name'], video['width'], video['height'], video['r_frame_rate'],
             int(video['nb_frames']), sound['codec_name']) ==
            ('h264', *SIZE, '30/1', timeline[-1]['end'], 'aac') and
            abs(float(sound['duration'])-timeline[-1]['end']/FPS) < .1, 'Track mismatch')
    if 'montage' not in profile:  # Montage performs its own full decode and frame checks.
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(movie),
                        '-f', 'null', '-'], check=True)
    cover = (layout(data, profile, base, timeline[0])[0](0) if 'montage' in profile
             else plate(data, profile, base, timeline[0]))
    cover.save(out/'cover.jpg', quality=95)
