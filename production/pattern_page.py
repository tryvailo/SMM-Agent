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


def detail(group,clips):
    cells=[]
    for clip in clips:
        parts=[]
        for key in ('first_second','hook','body','close'):
            w=clip['windows'].get(key)
            if not w or not w['samples']:
                parts.append('<td>—</td>')
                continue
            pct=round(w['motion']*100,2)
            color=min(.65,pct/15)
            parts.append(f"""<td style="background:rgba(141,223,145,{color})">
            {pct}% · {label(w['words'])} words
            <small>Peak (s) {label(w['peak_at'])} · {label(w['active_zone'])}</small></td>""")
        cells.append(f"<tr><th>{label(clip['creator'])}<small>{label(clip['id'])}</small></th>{''.join(parts)}</tr>")
    tags=' '.join(f'<span>{label(k)} · {n}</span>' for k,n in group['format_authors'].items())
    samples=[]
    for item in group['partial']:
        times=', '.join(f'{t:g}' for t in item['times']) or 'Fragment only'
        samples.append(f"""<tr><th>{label(item['creator'])}<small>{label(item['id'])}</small></th>
            <td>{label(item['format'])}</td><td>{times}</td><td>{label(item['scene'])}</td></tr>""")
    return f"""<h3>Full scans · {group['frame_count']} sampled frames</h3>
    <div class="scroll"><table><thead><tr><th>Creator</th><th>0–1s</th><th>1–3s</th>
    <th>Middle</th><th>Final 3s</th></tr></thead><tbody>{''.join(cells)}</tbody></table></div>
    <p>Shading shows median pixel change as a percentage of full range. Words are median OCR counts.
    Peak times mark the largest change. Zones show the most active tile if a spatial scan exists.
    The first three seconds take priority on short clips.</p>
    <h3>Reviewed formats · {group['visual_authors']} creators across full and partial records</h3>
    <p>{tags or 'No labeled examples'}</p>
    <p>Counts are unique creators per format. A creator can appear in several formats.</p>
    <details><summary>{len(samples)} partial reviews · {group['sampled_times']} sampled timestamps</summary>
    <p>Archived human observations only. Excluded from motion statistics and comparison cohorts.</p>
    <div class="scroll"><table><thead><tr><th>Creator</th><th>Format</th><th>Sample times (s)</th>
    <th>Scene note</th></tr></thead><tbody>{''.join(samples)}</tbody></table></div></details>"""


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
        <th>72h views vs usual</th></tr></thead><tbody>{rows}</tbody></table></div>
        {detail(group,[r for r in report['clips'] if r['channel']==channel])}</section>""")
    return """<!doctype html><html lang=en><meta charset=utf-8>
    <meta name=viewport content="width=device-width, initial-scale=1">
    <title>Visual Pattern Intelligence</title><style>
    body{margin:5% auto;padding:0 4%;max-width:1180px;background:#f4f7ef;color:#114333;font:16px/1.55 system-ui}
    span,summary{background:#eaf5d7;padding:6px 10px;border-radius:9px}summary{cursor:pointer}
    span{display:inline-block;margin:2px}section{background:white;padding:2%;border-radius:16px;margin:20px 0}h1,h2{line-height:1.2}
    .scroll{overflow:auto}table{border-collapse:collapse;text-align:left;width:100%;font-size:14px}
    td,th{border-top:1px solid #dae8df;padding:12px}small{display:block;font-weight:400}
    .track{position:relative;background:#e2edda;height:14px;min-width:150px}
    i{position:absolute;background:#0d674e;height:100%;width:2px}a{color:#075745}
    </style><body><b>SMM AGENT &nbsp; / &nbsp; VISUAL PATTERN INTELLIGENCE</b>""" + f"""
    <h1>{label(report['product'])}</h1><b>Review archive · {label(report.get('audit_date'))}</b><p>Ticks mark image changes on each clip's own timeline.
    Opening words count visible OCR tokens in the first three seconds. Stage times require reviewed notes.
    A dash means unknown. Creator medians have equal weight.</p>
    {''.join(sections)}<p>{label(report['caveat'])}</p>
    <a href="patterns.json">Download measurements and skipped IDs</a></body></html>"""
