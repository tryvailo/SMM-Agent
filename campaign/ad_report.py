"""Self-contained local scorecards. Only validated social permalinks are clickable."""
from collections import defaultdict

from trends.report import STYLE, e, number, ratio
from .report import CHANNEL, complaint_html, label


def reference(ref, title):
    score = ref['score']
    out = [f"""<div class="ref"><small>{e(title)} · {e(ref['placement'])}</small>
    <h4><a rel="noreferrer" href="{e(ref['url'])}">{e(ref['brand'])} · @{e(ref['creator'])}</a>
    <span>{ratio(score)}</span></h4>
    <small>Published {e((ref['published'] or 'unknown')[:10])} · {number(ref['views'])} views ·
    measured {e((ref['measured'] or 'unknown')[:10])}</small>"""]
    if score:
        out.append(f"""<p>{number(score['value'])} vs {number(score['median'])} median of 12 ·
                   {e(ref['confidence'])}</p>""")
    else:
        out.append('<p>Lift unavailable · '+e(ref['reason'])+'</p>')
    out.append('<small>'+e(ref['level'] or ref['evidence'])+'</small>')
    if ref['opening']:
        out.append('<p>'+e(ref['opening'])+'</p>')
    if ref.get('hook'):
        out.append('<p><b>Hook</b> · '+e(ref['hook'])+'</p>')
    if ref.get('lesson') and 'adaptation' not in ref['observations']:
        out.append('<p><b>Editorial note</b> · '+e(ref['lesson'])+'</p>')
    if ref.get('first_3s'):
        scan = ref['first_3s']
        out.append(f"<small>First 3 s · {len(scan['changes'])} visual changes · median OCR words {number(scan['words'])}</small>")
    if ref['treatments']:
        out.append('<p><b>Ad formats</b> · '+' / '.join(label(k) for k in ref['treatments'])+'</p>')
    for field, text in ref['observations'].items():
        out.append(f'<p><b>{label(field)}</b> · {e(text)}</p>')
    if ref.get('locator'):
        out.append('<small>'+e(ref['locator'])+'</small>')
    return ''.join(out)+'</div>'


def tag(item):
    value = '—' if item['score'] is None else f"{item['score']:.2f}"
    return f"""<span class="tag {item['decision']}">{value} · {label(item['decision'])}</span>"""


def render_ads(brief, plan, ads):
    by_slot = defaultdict(list)
    for item in ads['ideas']:
        by_slot[item['slot']].append(item)
    out = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Advertising Intelligence</title><style>''', STYLE, '''
body{overflow-wrap:anywhere}header p{color:#dafa81}h4{margin:6px 0}h4 span{color:#00674c}
.top{margin:16px 0;display:flex;gap:18px;flex-wrap:wrap}
.entry{display:grid;grid-template-columns:1fr auto;gap:12px;padding:14px 0;border-bottom:1px solid #ccdbd3}
.entry a{font-weight:600}.tag{display:inline-block;padding:3px 9px;background:#e6ece7;color:#273931;
border-radius:5px;font-size:14px;font-variant-numeric:tabular-nums;font-weight:650}
.shortlist{background:#dafa81;color:#143b31}.verify{background:#ffefcb;color:#653c09}
.rework{background:#f8e2db;color:#723824}.ref{padding:12px;background:#f4f7f3;border-radius:7px}
.ref p{margin:7px 0;font-size:14px}.scores{display:flex;flex-wrap:wrap;gap:8px}.scores small{display:block}
article{margin:10px 0}article:target{border:2px solid #326858}section{margin:10px 0}
td:last-child{white-space:normal;min-width:200px}small{font-size:14px}p{margin:12px 0}
@media(max-width:780px){.entry{grid-template-columns:1fr}body{padding:15px 4%}header{padding:20px}article{padding:13px}
table,tbody{display:block}tr{display:grid;grid-template-columns:2fr 1fr 1fr}td:last-child,th:last-child{grid-column:1/-1;min-width:0}
th:last-child{display:none}td,th{padding:6px 3px}td:not(:last-child){border:0;font-weight:600}}
</style>''',f"""<header><small>ADVERTISING INTELLIGENCE · {ads['as_of']} UTC · LOCAL DATA</small>
<h1>{e(brief['product'])} / Idea review</h1>{e(brief['primary_kpi'])}
<p>Shortlist at {ads['threshold']}/10 with no evidence blockers. Owner approval is still required.</p></header>
<nav class="top"><a href="index.html">Campaign brief</a><a href="#library">Competitor evidence</a>
<a href="#reviews">Scorecards</a></nav>
<h2>{len(ads['shortlist'])} of {len(ads['ideas'])} channel proposals shortlisted</h2>
<p>Scores represent editorial judgment and available evidence. They do not predict sales.
View comparisons use the same creator’s prior 12 posts. Only matched_72h compares equal exposure. The same idea may qualify on both channels.</p>"""]
    if ads['shortlist']:
        top = ads['shortlist'][0]
        slot = plan['slots'][top['slot']-1]
        tied = ' + '.join(CHANNEL[i['channel']] for i in by_slot[top['slot']]
                          if i['decision']=='shortlist' and i['score']==top['score'])
        out.append(f'''<article><b>First to review · {tied} · {top['score']:.2f}/10</b>
                    <h3><a href="#idea-{top['slot']}">{e(slot['angle'])}</a></h3>
                    <p>{e(by_slot[top['slot']][0]['improvement'])}</p></article>''')
    if ads['stale_slots']:
        out.append('<p>Reassess changed slots · '+e(ads['stale_slots'])+'</p>')
    for slot in plan['slots']:
        n = slot['slot']
        out.append(f"""<div class="entry"><a href="#idea-{n}">{n:02} · {e(slot.get('angle',slot['topic']))}</a>
                   <div class="scores">""")
        for item in by_slot[n]:
            out.append(f"""<div><small>{CHANNEL[item['channel']]}</small>{tag(item)}</div>""")
        out.append('</div></div>')
    out.append('<details><summary>Criteria and topic terms</summary><p>'+
               ' · '.join(f'{label(k)} {v}%' for k,v in ads['weights'].items())+'</p>')
    for topic, terms in ads['keywords'].items():
        out.append('<p><b>'+e(topic)+'</b> · '+e(', '.join(terms))+'</p>')
    out.append('</details><h2 id="library">Competitor evidence</h2><p>Brand-linked videos only. Paid examples cannot support a reach claim. Unknown distribution stays separate. Missing observations remain unknown.</p>')
    for c, lib in ads['channels'].items():
        v = lib['coverage']
        out.append(f"""<article><h3>{CHANNEL[c]} · {v['videos']} videos from {v['creators']} creators</h3>
        <p>{v['visual']} visual reviews · {v['paid']} paid · {v['comparable']} with a baseline ·
        {v['outliers']} at 1.5× or higher · {v['matched_72h']} matched at 72 h</p>
        <p>Published in 7 days · {v['week']} &nbsp; / &nbsp; 30 days · {v['month']}</p>
        <small>{e(' · '.join(f'{k} ({n})' for k,n in v['brands'].items()))}</small>""")
        out.append(f'''<p>Formats with at least two supporting creators ·
                    {sum(len(g['supporters'])>=2 for g in lib['week'])} in 7 days /
                    {sum(len(g['supporters'])>=2 for g in lib['month'])} in 30 days</p>''')
        if not lib['patterns']:
            out.append('<p>No qualifying pattern in the available measurements.</p>')
        for g in lib['patterns']:
            out.append(f"""<h3>{e(g['format'])} · all dates</h3><p>{len(g['supporters'])} supporting creators
            out of {len(g['creator_medians'])} measured · {e(g['placement'])} · {e(g['confidence'])}</p>
            <section>""")
            out.append(reference(lib['posts'][g['example']], 'Above baseline'))
            if g['counterexample']:
                out.append(reference(lib['posts'][g['counterexample']], 'Counterexample'))
            out.append('</section>')
        out.append('<details><summary>All reviewed sources and gaps</summary><section>')
        for r in lib['posts'].values():
            out.append(reference(r, r['format'] or 'Unclassified'))
        out.append('</section></details></article>')
    out.append('<h2 id="reviews">Scorecards</h2>')
    for slot in plan['slots']:
        n = slot['slot']
        out.append(f"""<article id="idea-{n}"><b>{n:02} / {label(slot['format'])}</b>
        <h3>{e(slot.get('angle',slot['topic']))}</h3><p>{e(slot['method'])}</p>""")
        out.append(complaint_html(slot))
        first = by_slot[n][0]
        if first['ratings']:
            gate = first['jtbd']
            out.append(f"<h4>Jobs to Be Done · {e(gate['status'])}</h4>")
            for key, value in gate['answers'].items():
                if key == 'interchangeable':
                    value = {True:'Yes', False:'No', None:'Undecided'}[value]
                out.append(f'<p><b>{label(key)}</b> · {e(value or "Missing")}</p>')
            out.append('<p><b>Product evidence</b> · '+e(first['support'])+'</p><p><b>Next edit</b> · '+
                       e(first['improvement'])+'</p><div><table><tr><th>Criterion</th><th>Weight</th><th>Rating</th><th>Basis</th></tr>')
            for key, weight in ads['weights'].items():
                if key != 'research':
                    r = first['ratings'][key]
                    out.append(f"<tr><td>{label(key)}</td><td>{weight}%</td><td>{r['points']}/10</td><td>{e(r['reason'])}</td></tr>")
            out.append('</table></div>')
            if first['comparison']:
                for k,v in first['comparison'].items():
                    out.append(f'<p><b>{label(k)}</b> · {e(v)}</p>')
        else:
            out.append('<p>Complete the private scorecard before shortlisting.</p>')
        for item in by_slot[n]:
            c = item['channel']
            ev = item['evidence']
            out.append(f"""<h3>{CHANNEL[c]} {tag(item)}</h3>
            <p>Research · {ev['points']}/10 (10%) · {e(ev['reason'])} {ev['topic_examples']} topic examples, {ev['aligned']} matching treatments.</p>""")
            for group in slot['targets']:
                if group['channel'] == c:
                    for signal in group['references']:
                        out.append('<p>Rising · '+e(signal['format'])+' · '+e(' / '.join(signal['sources']))+'</p>')
            for blocker in item['blockers']:
                out.append('<p class="verify">'+e(blocker)+'</p>')
            if ev['examples']:
                out.append('<details><summary>Inspect the examples</summary><section>')
                for key in ev['examples']:
                    r = ads['channels'][c]['posts'][key]
                    out.append(reference(r, 'Matched treatment' if slot['format'] in r['treatments'] else 'Context only'))
                other = (ev['pattern'] or {}).get('counterexample')
                if other:
                    out.append(reference(ads['channels'][c]['posts'][other], 'Counterexample'))
                out.append('</section></details>')
        out.append('</article>')
    return ''.join(out)+'</html>'
