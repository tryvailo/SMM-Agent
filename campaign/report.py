"""Static owner preview. No scripts or network resources."""
from trends.report import STYLE, e

CHANNEL = {'tiktok': 'TikTok', 'reels': 'Instagram Reels'}


def label(s):
    names = {'reels.py':'Interactive', 'cta_revision':'CTA revision', 'campaign_brief':'Campaign brief and KPI',
             'two_openings':'Two openings', 'phone_preview':'Phone check with sound and muted',
             'owner_production_request':'Owner requests production', 'hypothesis':'Audience hypothesis',
             'private_campaign':'Private campaign folder', 'local_calendar':'Local calendar via the archive runner',
             'private_companion':'Private companion bundle', 'brief_only':'Plan only',
             'next_decision':'Repeat, revise, stop or wait',
             'ugc':'UGC', 'problem_solution':'Problem → solution', 'before_after':'Before / after'}
    if s in names:
        return names[s]
    return e(s.replace('_', ' ').capitalize())


def complaint_html(item):
    record = item.get('complaint')
    if not record:
        return ''
    return (f"<p><b>Reported problem</b> · {e(record['problem'])}</p>"
            f"<p>Source · {e(record['source'])} · {e(record['date'])}</p>"
            f"<p>Scope · {e(record['scope'])}</p>"
            f"<p>Possible consequence · {e(record['consequence'])}</p>"
            "<small>Illustrates a need. Verify current behavior separately.</small>")


def render(b, route, ads=None):
    pending = sum(any(t['missing'] for t in s['targets']) for s in route['slots'])
    platforms = ' + '.join(CHANNEL[x] for x in b['platforms'])
    out = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Campaign brief</title><style>''', STYLE, '''
article{margin:12px 0}section article{margin:0}header p{color:#dafa81}
.hold{color:#824405;background:#ffefcb;padding:5px 9px;border-radius:6px}
body{overflow-wrap:anywhere}.steps{list-style:none;display:flex;flex-wrap:wrap;
gap:8px;padding:0;margin:12px 0 0;counter-reset:step}
.steps li{padding:6px 11px;border-radius:9px;background:#f2f5f2;font-size:14px}
ol.steps li{background:#e5f4e6;counter-increment:step}
ol.steps li:before{content:counter(step,decimal-leading-zero) " ";color:#00674c;font-weight:650}
nav a{display:grid;grid-template-columns:2em 1fr 10em;gap:8px;align-items:center;text-decoration:none;
padding:13px 14px;border-bottom:1px solid #dae5db;color:inherit}
nav a:hover,nav a:focus{background:#e5f4e6}nav{margin:18px 0;background:white;border-radius:12px}
nav strong{text-align:right;font-size:14px;color:#00674c}article:target{border-color:#00674c}
@media(max-width:640px){nav a{grid-template-columns:2em 1fr}nav strong{grid-column:2;text-align:left}}
</style>''',f"""<header><small>METHOD {route['methodology_version']} · {route['as_of']} · OFFLINE</small>
<h1>{e(b['product'])} / {label(b['content_type'])}</h1>
{platforms} · {e(b['market'])} · {e(b['language'])}
<p>Awaiting owner review. Production is on hold.</p>
Review destination · {label(route['review_scope'])}</header>
<h2>{label(b['goal'])} · {e(b['primary_kpi'])}</h2>
<section><article><strong>{b['videos']}</strong>video assignments</article>
<article><strong>{pending}</strong>with additional evidence requests</article>
<article><strong>{label(route['engine'])}</strong>proposed workflow</article></section>
"""]
    decisions = {}
    if ads:
        out.append('<p><a href="advertising.html">Advertising intelligence · evidence and idea scores →</a></p>')
        decisions = {(i['slot'],i['channel']):i['decision'] for i in ads['ideas']}
    out.append('<nav aria-label="Assignments">')
    for slot in route['slots']:
        if any(t['missing'] for t in slot['targets']):
            reason = 'Needs evidence' if all(t['missing'] for t in slot['targets']) else 'Check channels'
            badge = f'<strong class="hold">{reason}</strong>'
        elif ads:
            states = dict.fromkeys(decisions[slot['slot'],t['channel']] for t in slot['targets'])
            badge = '<strong>' + ' / '.join(label(k) for k in states) + '</strong>'
        else:
            badge = '<strong>For review</strong>'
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
    out.append('</details><h2>How this campaign runs</h2>')
    for key, title in [('stages', 'Required for every assignment'),
                       ('optional_stages', 'Optional tools · use only for a specific decision'),
                       ('after_publication', 'Only after a confirmed publication')]:
        if route[key]:
            tag = 'ul' if key == 'optional_stages' else 'ol'
            steps = ''.join('<li>'+label(x)+'</li>' for x in route[key])
            out.append(f'<article><b>{title}</b><{tag} class="steps">{steps}</{tag}></article>')
    out.append('<p>Check any format requirements below before selecting an idea. Publication is a separate owner decision.</p>')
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
        out.append(complaint_html(s))
        if 'comparison_max_age_days' in s:
            out.append(f"<p>Maximum age of test and official check · {s['comparison_max_age_days']} days</p>")
        if s['stages']:
            out.append('<p><b>Required for this format</b> · '+' · '.join(label(x) for x in s['stages'])+'</p>')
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
