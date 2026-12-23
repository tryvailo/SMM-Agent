"""Static owner preview. No scripts or network resources."""
from trends.report import STYLE, e

CHANNEL = {'tiktok': 'TikTok', 'reels': 'Instagram Reels'}


def label(s):
    names = {'ugc':'UGC', 'problem_solution':'Problem → solution', 'before_after':'Before / after'}
    if s in names:
        return names[s]
    return e(s.replace('_', ' ').capitalize())


def render(b, route, ads=None):
    pending = sum(any(t['missing'] for t in s['targets']) for s in route['slots'])
    platforms = ' + '.join(CHANNEL[x] for x in b['platforms'])
    out = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Campaign brief</title><style>''', STYLE, '''
article{margin:12px 0}section article{margin:0}header p{color:#dafa81}
.hold{color:#824405;background:#ffefcb;padding:5px 9px;border-radius:6px}
body{overflow-wrap:anywhere}.stage{line-height:2}li{margin:6px 0}
nav a{display:grid;grid-template-columns:2em 1fr 10em;gap:8px;align-items:center;text-decoration:none;
padding:13px 14px;border-bottom:1px solid #dae5db;color:inherit}
nav a:hover,nav a:focus{background:#e5f4e6}nav{margin:18px 0;background:white;border-radius:12px}
nav strong{text-align:right;font-size:14px;color:#00674c}article:target{border-color:#00674c}
@media(max-width:640px){nav a{grid-template-columns:2em 1fr}nav strong{grid-column:2;text-align:left}}
</style>''',f"""<header><small>CAMPAIGN BRIEF · {route['as_of']} · OFFLINE</small>
<h1>{e(b['product'])} / {label(b['content_type'])}</h1>
{platforms} · {e(b['market'])} · {e(b['language'])}
<p>Awaiting owner review. Production is on hold.</p></header>
<h2>{label(b['goal'])} · {e(b['primary_kpi'])}</h2>
<section><article><strong>{b['videos']}</strong>video assignments</article>
<article><strong>{pending}</strong>with additional evidence requests</article>
<article><strong>{e(route['engine'])}</strong>proposed workflow</article></section>
"""]
    decisions = {}
    if ads:
        out.append('<p><a href="advertising.html">Advertising intelligence · evidence and idea scores →</a></p>')
        decisions = {(i['slot'],i['channel']):i['decision'] for i in ads['ideas']}
    out.append('<nav aria-label="Assignments">')
    for slot in route['slots']:
        badge = '<strong class="hold">Needs evidence</strong>' if any(t['missing'] for t in slot['targets']) else '<strong>For review</strong>'
        if ads:
            states = dict.fromkeys(decisions[slot['slot'],t['channel']] for t in slot['targets'])
            badge = '<strong>' + ' / '.join(label(k) for k in states) + '</strong>'
        out.append(f"""<a href="#slot-{slot['slot']}"><b>{slot['slot']:02}</b>
        <span>{e(slot.get('angle',slot['topic']))}</span>{badge}</a>""")
    out.append(f"""</nav><details><summary>Audience, format choices and constraints</summary>
<b>Audience</b><p>{e(b['audience'])}</p>
<b>Requested formats</b><p>{' · '.join(label(x) for x in b['formats'])}</p>""")
    if b['excluded_formats']:
        out.append('<b>Excluded by the brief</b><p>'+' · '.join(label(x) for x in b['excluded_formats'])+'</p>')
    out.append('<b>Measurement</b><p>'+e(route['measurement'])+'</p>')
    for key, title in [('cta','Viewer action'), ('product_restrictions','Product rules'),
                       ('constraints','Campaign rules')]:
        if b[key]:
            out.append(f"<b>{title}</b><p>{e(b[key])}</p>")
    out.append('</details><h2>How this campaign runs</h2><p class="stage">'+
               ' → '.join(label(x) for x in route['stages'])+'</p>')
    out.extend('<p>'+e(s)+'</p>' for s in route['checks'])
    if route['research']:
        out.append('<h2>Local research</h2><section>')
        for c, data in route['research'].items():
            out.append(f"""<article><b>{CHANNEL[c]}</b><p>{data['posts']} library posts ·
{data['recent_linked']} brand-linked posts published in the last seven days ·
{data['needs_review']} openings awaiting review</p></article>""")
        out.append('</section><p>Counts describe the product library. Check claims and original footage separately.</p>')
    out.append('<h2>Proposed assignments</h2><p>Numbers indicate review order. No calendar slots have been booked.</p>')
    for s in route['slots']:
        out.append(f"""<article id="slot-{s['slot']}"><b>{s['slot']:02} / {label(s['format'])}</b>
<h3>{e(s.get('angle',s['topic']))}</h3>
<p>{e(s['topic'])} {(' · '+e(s['competitor'])) if 'competitor' in s else ''}</p>
<p>{e(s['method'])}</p>""")
        if 'proof' in s:
            out.append('<p><b>Proposed proof shot</b> · '+e(s['proof'])+'</p>')
        groups = {}
        for t in s['targets']:
            decision = decisions.get((s['slot'], t['channel']))
            groups.setdefault((decision,tuple(t['missing'])), []).append(CHANNEL[t['channel']])
        for (decision, missing), names in groups.items():
            badge = '<span class="hold">Needs evidence</span>' if missing else '<b>Proposed for review</b>'
            if decision:
                badge = f'''<a href="advertising.html#idea-{s['slot']}">{label(decision)} · scorecard</a>'''
            out.append('<p>'+badge+' · '+e(' + '.join(names))+'</p>')
            out.extend('<p>'+e(reason)+'</p>' for reason in missing)
        out.append('</article>')
    return ''.join(out)+'</html>'
