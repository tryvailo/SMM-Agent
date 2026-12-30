"""Render a static card using local typography and optional cleared artwork."""
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .copy import check_voice
from .research import field

SIZES = {'x': (1600, 900), 'linkedin': (1200, 1500)}


def font(size, bold=False):
    variants = (['Arial Bold.ttf', 'DejaVuSans-Bold.ttf', 'arialbd.ttf'] if bold
                else ['Arial.ttf', 'DejaVuSans.ttf', 'arial.ttf'])
    for name in variants:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise ValueError('Install Arial or DejaVu Sans for PNG output')


def fit(draw, text, box, maximum, minimum=30, bold=False):
    x, y, w, h = box
    for size in range(maximum, minimum-1, -2):
        face = font(size, bold)
        lines = ['']
        for word in text.split():
            next_line = (lines[-1] + ' ' + word).strip()
            if lines[-1] and draw.textlength(next_line, font=face) > w:
                lines.append(word)
            else:
                lines[-1] = next_line
        body = '\n'.join(lines)
        gap = size // 9
        l, t, r, b = draw.multiline_textbbox((0, 0), body, font=face, spacing=gap)
        if r-l <= w and b-t <= h:
            draw.multiline_text((x-l, y-t), body, fill='white', font=face, spacing=gap)
            return
    raise ValueError('Shorten card headline, product name or keyword to fit the image')


def artwork(root, media, size, accent):
    if media is None:
        # Original graphic, no model, download or stock library.
        art = Image.new('RGB', size, accent)
        pen = ImageDraw.Draw(art)
        w, h = size
        for i in range(16, 0, -1):
            r = int(i * max(w, h) * .058)
            x, y = int(w * .28 + i * .021 * w), int(h * .60 - i * .015 * h)
            pen.ellipse((x-r, y-r, x+r, y+r), fill=accent if i % 2 else '#122e29')
        return art, '', ''
    if not isinstance(media, dict) or media.get('cleared') is not True:
        raise ValueError('Image rights must be cleared')
    relative = Path(field(media['file'], 'image.file'))
    path = root / relative
    if (relative.is_absolute() or '..' in relative.parts or path.resolve() != path or
            not path.is_file() or path.stat().st_size > 32*1024*1024):
        raise ValueError('Use a regular local image inside the product workspace')
    with Image.open(path, formats=['PNG', 'JPEG', 'WEBP']) as src:
        if src.width * src.height > 25000000 or getattr(src, 'is_animated', False):
            raise ValueError('Use a still image up to 25 megapixels')
        art = ImageOps.fit(ImageOps.exif_transpose(src).convert('RGB'), size, Image.Resampling.LANCZOS)
    return art, field(media['alt'], 'image.alt'), field(media['credit'], 'image.credit', 150)


def render(root, path, name, slot, keyword, headline, accent):
    if not isinstance(accent, str) or not re.fullmatch(r'#[A-Fa-f0-9]{6}', accent):
        raise ValueError('Use a six-digit hex accent')
    horizontal = slot['channel'] == 'x'
    size = SIZES[slot['channel']]
    canvas = Image.new('RGB', size, '#102723')
    draw = ImageDraw.Draw(canvas)
    panel = (680, 900) if horizontal else (1200, 690)
    image, alt, credit = artwork(root, slot.get('image'), panel, accent)
    canvas.paste(image, (size[0]-panel[0], size[1]-panel[1]))
    width, bottom = (760, 820) if horizontal else (1040, 735)
    draw.ellipse((80, 80, 116, 116), fill=accent)
    fit(draw, name, (140, 80, width-60, 65), 46, bold=True)
    draw.line((80, 179, width+80, 179), fill='#53706b', width=2)
    fit(draw, headline, (76, 237, width, bottom-380), 112, 44, bold=True)
    fit(draw, keyword, (80, bottom-85, width, 85), 40, 24)
    description = ' '.join([name + '.', headline, keyword + '.', alt]).strip()
    check_voice(slot['author'], description + ' ' + credit)
    canvas.save(path, 'PNG')
    return dict(alt=description, credit=credit, width=size[0], height=size[1])
