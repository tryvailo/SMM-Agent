"""Local preview of a campaign's paired advertising scripts."""
from trends.report import STYLE, e
from .report import complaint_html, label


def render(model):
    brief = model['brief']
    stories = model['items']
    parts = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="referrer" content="no-referrer"><title>Advertising scripts</title><style>''',STYLE,'''
body{overflow-wrap:anywhere}header p{color:#dafa81}article{margin:16px 0}
nav{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}nav a{background:white;padding:9px 13px;border-radius:9px}
article:target{border-color:#176b50}h2{margin:6px 0 15px}
section>div{padding:16px;background:#edf4e6;border-radius:12px}
section>div+div{background:#f2f4ef}section p{font-size:20px;font-weight:600;margin:8px 0 14px}
.row{display:grid;grid-template-columns:112px 1fr 1.3fr;gap:16px;padding:14px 0;border-bottom:1px solid #dbe6dd}
.row span{font-weight:600}em{background:#dafa81;padding:2px 6px;border-radius:6px;font-style:normal}
.row small{display:block}summary{color:#176b50}a{line-height:1.7}
@media(max-width:700px){body{padding:15px 4%}header,article{padding:16px}.row{grid-template-columns:1fr;gap:6px}}
</style>''',f'''<header><small>ADVERTISING SCRIPTS · LOCAL DRAFT</small>
<h1>{e(model['name'])} / {e(model['campaign'])}</h1>
{len(set(s['slot'] for s in stories))} ideas · {len(stories)} channel scripts · {len(stories)*2} takes
<p>{e(brief['primary_kpi'])}</p></header>
<p>Test the opening line and its captions. Keep the first shot, timing, proof and CTA fixed within each pair.
Timings are estimates. No production or publication approval.</p><nav>''']
    for item in stories:
        parts.append(f'''<a href="#{item['slug']}">{item['slot']:02} · {e(item['channel'])}</a>''')
    parts.append('</nav>')
    for item in stories:
        blocks = item['variants'][0]['blocks']
        parts.append(f'''<article id="{item['slug']}"><small>{item['slot']:02} / {e(item['channel'])}
        · {label(item['format'])} · {blocks[-1]['end']:g} s · Idea score {item['score']:.2f}/10</small>
        <h2>{e(item['name'])}</h2>
        <p><b>Viewer job</b> · {e(item['jtbd']['job'])}</p>
        <p><b>Reason to switch</b> · {e(item['jtbd']['advantage'])}</p>
        <p><b>Outcome</b> · {e(item['jtbd']['outcome'])}</p><section>''')
        for take in item['variants']:
            slug = take['id']
            parts.append(f'''<div><b>Opening {slug[-1]}</b><p>{e(take['blocks'][0]['spoken'])}</p>
            <a href="{slug}.txt">Narrator text</a> &nbsp; <a href="{slug}.srt">Subtitles</a></div>''')
        parts.append('</section><p>'+e(item['why'])+'</p><h3>Shot list</h3>')
        for i,b in enumerate(blocks):
            line = e(b['spoken']) if i else 'Opening A or B'
            mark = {'CLIP':'<em>Original clip</em>','NAT':'Scene audio','VO':'Narrator'}[b['track']]
            parts.append(f'''<div class="row"><b>{b['start']:g}–{b['end']:g} s<small>{mark}</small></b>
            <span>{line}</span><div>{e(b['action'])}''')
            if b['overlay']:
                parts.append('<small>On screen · '+e(b['overlay'])+'</small>')
            parts.append('</div></div>')
        parts.append('<details><summary>Evidence and checks before filming</summary>')
        for title,key in [('Method','method'),('Proof','support'),('Edit','improvement')]:
            parts.append(f"<p><b>{title}</b> · {e(item[key])}</p>")
        parts.append(complaint_html(item))
        if item['comparison']:
            for key,value in item['comparison'].items():
                parts.append(f'<p>{label(key)} · {e(value)}</p>')
        parts.append('<p>Local files · '+e(', '.join(item['assets']) or 'To be prepared')+'</p>')
        parts.append('<p>Research · '+e(item['evidence']['reason'])+'</p>')
        for i,ref in enumerate(item['examples'],1):
            parts.append(f'''<a rel="noreferrer" href="{e(ref['url'])}">Example {i}</a> &nbsp; ''')
        parts.append('</details></article>')
    parts.append('<h3>Campaign checks</h3>')
    for text in [brief['product_restrictions'],brief['constraints'],model['measurement']]:
        if text:
            parts.append('<p>'+e(text)+'</p>')
    return ''.join(parts)+'</html>'
