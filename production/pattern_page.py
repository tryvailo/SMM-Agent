"""Private, self-contained visual evidence report."""
from html import escape


def label(value):
    return '—' if value is None else escape(str(value))


def row(clip):
    ticks = ''.join(f'<i style="left:{100*t/clip["seconds"]:.3f}%"></i>' for t in clip['changes'])
    ratio = clip['relative_views']
    return f"""<tr><th>{label(clip['creator'])}<small>{label(clip['id'])}</small></th>
    <td><div class="track">{ticks}</div>{clip['seconds']:g}s · {len(clip['changes'])} changes</td>
    <td>{label(clip['opening_words'])} · {label(clip['text_zone'])}</td>
    <td>{label(clip['face_mode'])}</td>
    <td>{' / '.join(label(clip['reviewed'].get(k)) for k in ('product','proof','cta'))}</td>
    <td>{'—' if ratio is None else f'{ratio:.2f}×'}</td></tr>"""


def render(report):
    sections = []
    for channel, group in report['channels'].items():
        sample = group['all']
        rows = ''.join(row(r) for r in report['clips'] if r['channel']==channel)
        heading = 'TikTok' if channel=='tiktok' else 'Instagram Reels'
        sections.append(f"""<section><h2>{heading}</h2>
        <b>{sample['clips']} of {group['ranked']} ranked clips · {sample['authors']} creators · {sample['scope']}</b>
        <p>Typical segment (s) &nbsp; {label(sample['median_segment'])} &nbsp; · &nbsp;
        Changes per 10s &nbsp; {label(sample['changes_per_10s'])} &nbsp; · &nbsp;
        Creators at ≥2× &nbsp; {group['outliers']['authors']} &nbsp; · &nbsp;
        Below 2× &nbsp; {group['comparison']['authors']}</p>
        <div class="scroll"><table><thead><tr><th>Creator</th><th>Image changes</th>
        <th>Opening words · text zone</th><th>Face zone</th><th>Product / proof / CTA (s)</th>
        <th>72h views vs usual</th></tr></thead><tbody>{rows}</tbody></table></div></section>""")
    return """<!doctype html><html lang=en><meta charset=utf-8>
    <meta name=viewport content="width=device-width, initial-scale=1">
    <title>Visual Pattern Intelligence</title><style>
    body{margin:5% auto;padding:0 4%;max-width:1180px;background:#f4f7ef;color:#114333;font:16px/1.55 system-ui}
    section{background:white;padding:2%;border-radius:16px;margin:20px 0}h1,h2{line-height:1.2}
    .scroll{overflow:auto}table{border-collapse:collapse;text-align:left;width:100%;font-size:14px}
    td,th{border-top:1px solid #dae8df;padding:12px}small{display:block;font-weight:400}
    .track{position:relative;background:#e2edda;height:14px;min-width:150px}
    i{position:absolute;background:#0d674e;height:100%;width:2px}a{color:#075745}
    </style><body><b>SMM AGENT &nbsp; / &nbsp; VISUAL PATTERN INTELLIGENCE</b>""" + f"""
    <h1>{label(report['product'])}</h1><p>Ticks mark image changes on each clip's own timeline.
    Opening words count visible OCR tokens in the first three seconds. Stage times require reviewed notes.
    A dash means unknown. Creator medians have equal weight.</p>
    {''.join(sections)}<p>{label(report['caveat'])}</p>
    <a href="patterns.json">Download measurements and skipped IDs</a></body></html>"""
