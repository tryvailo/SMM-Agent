"""A self-contained script review page with links back to the measured evidence."""
from html import escape as e

from .report import STYLE


def page(analysis,plans,compiled,writer):
    rising=sum(g['status']=='rising' for g in analysis['formats'])
    html=['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Trend-to-Content · Script review</title><style>'''+STYLE+'''
main{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:16px 0}
aside{background:#e6f2e5;padding:18px;border-radius:14px;margin:12px 0}
aside p{margin-bottom:0}article p{margin:8px 0}td{white-space:normal;vertical-align:top}
td:first-child{min-width:86px}td:nth-child(2){width:37%}
@media(max-width:650px){main{grid-template-columns:1fr}td{padding:8px 4px}}
</style><body>''',
          f"""<header><small>SCRIPT REVIEW &nbsp; / &nbsp; {e(analysis['as_of'])} &nbsp; / &nbsp; {e(analysis['channel'])}</small>
          <h1>{e(compiled['name'])} · 3 concepts</h1>{e(compiled['audience'])}</header>
          <p><a href="production/kit.zip">Download scripts and subtitles</a> &nbsp; · &nbsp;
          <a href="analysis.json">Inspect evidence</a> &nbsp; · &nbsp; {e(writer or 'Product copy')}</p>
          <section><article><strong>{rising}</strong>Rising formats</article>
          <article><strong>{analysis['recent_linked']}</strong>Recent brand posts</article>
          <article><strong>{len(analysis['needs_review'])}</strong>Openings awaiting review</article></section>"""]
    if analysis.get('from_analysis'):
        html.append('<p>Concept 01 uses the opening device from <a href="../../analysis/'+
                    e(analysis['from_analysis'])+'/index.html">your selected clip</a>.</p>')
    if not rising:
        html.append('<aside>No replicated acceleration in this sample. These are test ideas. Historical lift cannot establish current growth or sales.</aside>')
    html.append('<p>Draft only · Check factual claims, timing and footage before production.</p><p>'+e(compiled['specs'][-1])+'</p>')
    for i,(plan,item) in enumerate(zip(plans,compiled['items']),1):
        ref=plan['ref']
        html.append(f"""<h2>0{i} &nbsp; {e(item['name'])}</h2><article>
          <small>{e(plan['status'].upper())} · {e(item['writer'])} · {item['scenes'][-1][0]}s</small>""")
        if ref:
            html.append(f"""<p><a href="{e(ref['url'])}" rel="noreferrer">@{e(ref['creator'])}</a> ·
            {e(ref['format'])} · {e(str(ref['published'] or '')[:10])} · {e(ref['placement'])}</p>""")
            group=next(g for g in analysis['formats'] if ref in g['references'])
            if group['supporters']:
                html.append('<p>Accelerating creators · '+e(', '.join('@'+s for s in group['supporters']))+'</p>')
            if ref['score']:
                html.append(f"<p><b>{ref['score']['ratio']:.2f}×</b> creator median · {e(ref['confidence'])}</p>")
            if ref['growth']:
                g=ref['growth']
                html.append(f"<p>{g['before']:.1f} → {g['after']:.1f} views/hour</p>")
            html.append(f"<p>{e(ref['opening'])}</p><small>{e(ref['level'] or 'Visual review')}</small>")
        html.append('<p>'+e(item['why'])+'</p></article><main>')
        for code,hook in zip('AB',item['hooks']):
            html.append(f'<article><small>OPENING {code}</small><h3>{e(hook)}</h3></article>')
        html.append('</main><article><table><tr><th>Time</th><th>Voiceover A</th><th>Shot</th></tr>')
        for b in item['variants'][0]['blocks']:
            html.append(f"""<tr><td>{b['start']}–{b['end']}s</td><td>{e(b['spoken'])}</td><td>{e(b['action'])}</td></tr>""")
        html.append('</table></article>')
    html.append('<details><summary>How growth is measured</summary><p>Three real observations from one source, intervals of one to 24 hours. A format needs acceleration of at least 1.5× and at least five new views in the latest interval from two independent creators. A majority of each creator’s comparable posts must meet both thresholds. Visual reviews and structural scans are grouped separately. Paid placements are excluded.</p></details>')
    if analysis['needs_review']:
        html.append('<details><summary>Review queue</summary>')
        for r in analysis['needs_review']:
            html.append(f"""<p><a href="{e(r['url'])}" rel="noreferrer">{e(r['id'])}</a> · {e(r['evidence'])}</p>""")
        html.append('</details>')
    return ''.join(html)+'</body></html>'
