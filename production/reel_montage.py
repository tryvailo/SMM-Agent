"""Declarative camera and proof layouts for the private editorial companion."""
from functools import lru_cache
from math import ceil

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageOps

from .reel_plan import FPS, asset, number, require, words


@lru_cache(maxsize=2)
def background(color, light):
    y, x = np.ogrid[:1920, :1080]
    glow = np.clip(1-((x-420)/1050)**2-((y-605)/1000)**2, 0, 1)
    a = np.array(ImageColor.getrgb(color))
    b = np.array(ImageColor.getrgb(light))
    require(a.size == b.size == 3, 'Expected RGB palette')
    return Image.fromarray((a+glow[:, :, None]*(b-a)).astype('uint8'))


def camera(values):
    zoom, x, y = values
    return number(zoom, 1, 6), number(x, 0, 1), number(y, 0, 1)


def prepare(layer, base, area, duration, minimum):
    require(set(layer) <= {'source', 'image', 'crop', 'box', 'from', 'to', 'span', 'fit', 'fade'},
            'Unsupported layer field')
    top, height = area
    x, y, w, h = layer.get('box', [0, 0, 1080, height])
    require(all(type(v) is int for v in (x, y, w, h)) and 0 <= x < x+w <= 1080
            and 0 <= y < y+h <= height, 'Layer outside media area')
    start, end = [round(number(t, 0, 1)*duration) for t in layer.get('span', [0, 1])]
    require(end-start >= ceil(minimum*FPS), 'Camera hold too short')
    begin = camera(layer.get('from', [1, .5, .5]))
    finish = camera(layer.get('to', begin))
    fade = layer.get('fade', 0)
    require(type(fade) is int and 0 <= fade <= h, 'Invalid fade')
    with Image.open(asset(base, layer['image'])) as src:
        require(src.format in ('JPEG', 'PNG') and src.width*src.height <= 60_000_000,
                'Prepare a smaller PNG or JPEG')
        img = ImageOps.exif_transpose(src).convert('RGB')
    if 'crop' in layer:
        l, t, r, b = layer['crop']
        require(all(type(v) is int for v in (l, t, r, b))
                and 0 <= l < r <= img.width and 0 <= t < b <= img.height, 'Invalid crop')
        img = img.crop((l, t, r, b))
    fit = layer.get('fit', 'contain')
    require(fit in ('contain', 'cover'), 'Unknown image fit')
    if fit == 'contain':
        ratio = min(w/img.width, h/img.height)
        nw, nh = max(1, round(img.width*ratio)), max(1, round(img.height*ratio))
        x, y, w, h = x+(w-nw)//2, y+(h-nh)//2, nw, nh
    mask = None
    if fade:
        require(fade <= h, 'Fade taller than image')
        mask = Image.new('L', (w, h), 255)
        ramp = (255*np.linspace(1, 0, fade)**1.55).astype('uint8')
        mask.paste(Image.fromarray(np.repeat(ramp[:, None], w, axis=1)), (0, h-fade))
    img.thumbnail((2*w, 2*h), Image.Resampling.LANCZOS)

    def paint(frame, tick):
        if not start <= tick < end:
            return
        u = (tick-start)/max(1, end-start-1)
        u = .38*u+.62*u*u*(3-2*u)
        z, cx, cy = [a+(b-a)*u for a, b in zip(begin, finish)]
        scale = min(img.width/w, img.height/h)/z
        matrix = (scale, 0, cx*(img.width-scale*w), 0, scale, cy*(img.height-scale*h))
        view = img.transform((w, h), Image.Transform.AFFINE, matrix, Image.Resampling.BILINEAR)
        frame.paste(view, (x, top+y), mask)
    return start, end, paint


def layout(data, profile, base, shot):
    from .reel_cut import block, plate
    if 'scene' not in shot:
        end = plate(data, profile, base, shot)
        return lambda tick: end.copy(), {0}
    cfg = profile['montage']
    ink, accent = profile['ink'], profile['accent']
    muted = cfg.get('muted', ink)
    panel = background(profile['background'], cfg.get('light', profile['background'])).copy()
    draw = ImageDraw.Draw(panel)
    quiz = data['format'] != 'story'
    reveal = shot['reveal']
    scene = data['scenes'][shot['scene']]
    key = 'proofLayers' if reveal else 'layers'
    media = scene.get('proofImage' if reveal else 'image')
    require(not (media and key in scene), 'Supply one image or explicit layers')
    layers = scene.get(key, [{'image': media}] if media else [])
    require(isinstance(layers, list) and len(layers) <= 8, 'Expected up to eight layers')
    title = scene.get('proofTitle', scene['title']) if reveal else scene['title']
    detail = scene['reveal'] if reveal else scene['detail']
    name = words(cfg.get('labels', {}).get(data['format'], profile['name']))
    if quiz:
        block(draw, (432, 99), name, 41, muted, 740, 1)
        block(draw, (922, 99), f"{shot['scene']+1:02} / 03", 41, muted, 180, 1)
        draw.line((72, 155, 1008, 155), muted, 2)
        block(draw, (536, 249), words(title), 71, ink, 971, 1, serif=True)
        area = (333, 725 if reveal else 575)
        if reveal:
            letter = scene['answer']
            answer = scene['choices']['ABC'.index(letter)]
            draw.rounded_rectangle((100, 1333, 946, 1535), 16, outline=accent, width=5)
            block(draw, (194, 1430), letter, 62, accent, 90, 1)
            block(draw, (579, 1430), answer, profile['choiceSize'], accent, 650, 1)
        else:
            for j, choice in enumerate(scene['choices']):
                y = 1171+139*j
                draw.line((100, y-70, 938, y-70), muted, 2)
                block(draw, (175, y), 'ABC'[j], 49, muted, 100, 1)
                block(draw, (570, y), choice, profile['choiceSize'], ink, 650, 1)
        if layers:
            block(draw, (535, 1190 if reveal else 1005), detail, 52, ink, 956, 3 if reveal else 2)
        else:
            block(draw, (530, 773), detail, 64, ink, 865, 6, serif=True)
    else:
        area = (0, 1110)
        block(draw, (535, 1160), name, 39, muted, 955, 1)
        proofs = sum(bool(s.get('proof')) for s in data['scenes'][:shot['scene']+1])
        color = accent if scene.get('proof') and proofs <= 3 else ink
        block(draw, (535, 1328), title, 85, color, 960, 2, serif=True)
        block(draw, (526, 1496), detail, 48, ink, 936, 2)
    duration = shot['end']-shot['start']
    points = {0, duration-1}
    painters = []
    intervals = []
    proof = reveal or (not quiz and scene.get('proof'))
    minimum = max(profile['minShot'], profile['proofHold']) if proof else profile['minShot']
    for layer in layers:
        if 'timer' in shot:
            require(layer.get('span', [0, 1]) == [0, 1], 'Keep clues visible throughout the question')
        start, end, paint = prepare(layer, base, area, duration, minimum)
        points.update([start, end-1, (start+end)//2])
        intervals.append((start, end))
        painters.append(paint)
    if intervals:
        covered = 0
        for a, b in sorted(intervals):
            require(a <= covered, 'Empty interval in camera plan')
            covered = max(covered, b)
        require(covered == duration, 'Missing last camera frame')

    def render(tick):
        frame = panel.copy()
        for paint in painters:
            if 'timer' in shot:
                # Finish all clue motion before the viewer's quiet interval.
                elapsed = shot['timer']-shot['start']
                paint(frame, min(duration-1, round(tick*(duration-1)/max(1, elapsed-1))))
            else:
                paint(frame, tick)
        if 'timer' in shot:
            remaining = min(1, (duration-tick)/(shot['end']-shot['timer']))
            pen = ImageDraw.Draw(frame)
            pen.line((100, 1552, 938, 1552), muted, 4)
            pen.line((100, 1552, 100+round(838*remaining), 1552), ink, 9)
        return frame
    return render, points


def montage_frames(data, profile, base, timeline, panels=None):
    from .reel_cut import caption
    for index, shot in enumerate(timeline):
        render, points = layout(data, profile, base, shot)
        start = shot['start']
        if panels:
            points.update(c['start']-start for c in shot['cues'])
            if 'timer' in shot:
                points.add(shot['timer']-start)
        for tick in sorted(points) if panels else range(shot['end']-start):
            frame = render(tick)
            cue = next((c for c in shot['cues'] if c['start'] <= start+tick < c['end']), None)
            if cue and 'scene' in shot:
                frame = caption(frame, data, profile, cue)
            if panels:
                for width in (360, 390):
                    frame.resize((width, round(width*16/9)), Image.Resampling.LANCZOS).save(
                        panels/f'{index:02}-{tick:04}-{width}.jpg', quality=94)
            else:
                yield frame, 1
