"""Static, self-contained report. All inputs are untrusted text."""
from html import escape
from collections import Counter


def e(value):
    return escape(str(value if value is not None else ''))


def number(v):
    return f'{v:,}' if v is not None else '—'


def ratio(score):
    return f"{score['ratio']:.2f}×" if score else '—'


STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:36px 5% 80px;max-width:1280px;background:#f5f7f2;color:#143b31;font:16px/1.48 system-ui}
header{background:#103e32;padding:28px 32px;color:white;border-radius:20px}h1{font-size:clamp(28px,4vw,47px);line-height:1.1;letter-spacing:-.04em;margin:12px 0}
header small{color:#bfe8cd;letter-spacing:.12em}h2{margin:36px 0 12px;letter-spacing:-.025em}h3{margin:10px 0 0}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,275px),1fr));gap:12px}
article,details{background:white;border:1px solid #dae5db;padding:18px;border-radius:16px;overflow-wrap:anywhere}
.signal{border-top:4px solid #218264;font-variant-numeric:tabular-nums}.signal ol{padding-left:1.35em;line-height:1.85}
article strong{font-size:30px;display:block;color:#00674c;letter-spacing:-.025em}
small,td small{color:#4f685e}summary{cursor:pointer;font-weight:650}details{margin-top:10px}a{color:#006047;text-underline-offset:3px}
table{width:100%;text-align:left;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
th,td{white-space:nowrap;padding:12px 9px;border-bottom:1px solid #e2eae2}th{color:#466357}
div{overflow:auto}b{color:#006448}meter{width:100%;height:18px;accent-color:#006448}p{max-width:85ch}
"""


def decision(report,index,hooks):
    by_id = {(r['platform'],r['id']):r for r in report['rows']}
    out = ['<h2>What is worth testing now?</h2>',
           '<p>Search scope · '+ e(' · '.join(index['search']) or 'No product topics supplied') +'</p>']
    for group in report['review']:
        out.append(f"""<article><b>Past {group['days']} days</b> · {group['found']} videos ·
                    {group['context']} without brand links · {len(group['repeated'])} repeated signals""")
        for signal in group['repeated']:
            out.append(f"""<p>{e(signal['topic'])} · {e(signal['platform'])} · {e(signal['format'])}
                       · {e(signal['confidence'])} · {e(', '.join(signal['supporters']))}</p>""")
        if group['candidates']:
            out.append('<div><table><tr><th>Source</th><th>Published</th><th>Topic evidence</th><th>Views / median</th><th>Lift</th><th>Reason</th></tr>')
            for c in group['candidates'][:10]:
                key=c['platform'],c['id']
                r,h=by_id[key],hooks[key]
                terms=[t for topic in c['topics'] for t in h['matches'].get(topic,[topic])]
                s=r['score'] or {}
                out.append(f"""<tr><td><a rel="noreferrer" href="{e(r['url'])}">@{e(r['creator'])}</a>
                       <br><small>{e(h['format'])}</small></td><td>{e(r['published'][:10])}</td>
                       <td>{e(' · '.join(terms) or '—')}</td><td>{number(s.get('value',r['latest']))} / {number(s.get('median'))}</td>
                       <td>{ratio(s)}</td><td>{e(c['reason'])}</td></tr>""")
            out.append('</table></div>')
        out.append('</article>')
    out.append('<p>Only reviewed, topic-linked openings count. Two creators must each reach a median of 1.5× within the same window, platform, format, placement and measurement method. The 30-day window includes the last seven days. A snapshot cannot show acceleration.</p>')
    if not any(g['repeated'] for g in report['review']):
        out.append('<p><b>No replicated signal in these windows.</b> Use older examples as hypotheses only. Check the evidence log for gaps.</p>')
    return ''.join(out)


def clip_link(row):
    key = row.get('analysis')
    return f' · <a href="analysis/{e(key)}/index.html">Clip analysis</a>' if key else ''


def growth_radar(data):
    cards = data['cards']
    muted = [c for c in cards if c['decision'] in ('hide','snooze')]
    out = [f"""<h2 id="radar">Growth radar · {len(cards)-len(muted)} to review</h2>
        <p><b>{data['new']} new</b> · {data['checked']} comparable videos · {data['insufficient']} lacking reliable readings
        · {e(data['as_of'][:16].replace('T',' '))} UTC</p>
        <p>Last 7 days · three precise readings from one source · intervals of 1–24 hours.
        The latest speed must be at least 1.5× the previous positive speed with 5+ new views.
        Promotion marked unknown remains separate from organic.</p>"""]
    if not cards:
        out.append('<article>No videos meet the acceleration rule yet. Check the evidence log for missing data.</article>')
    for hidden in (False,True):
        if hidden:
            if not muted:
                continue
            out.append(f'<details><summary>Hidden or deferred · {len(muted)}</summary>')
        out.append('<section>')
        for c in cards:
            if (c['decision'] in ('hide','snooze')) != hidden:
                continue
            g = c['growth']
            gain = g['counts'][-1]-g['counts'][-2]
            label = {'save':'Saved for analysis','hide':'Hidden','snooze':'Deferred'}.get(c['decision'],'')
            if c['until']:
                label += ' until '+c['until'][:16].replace('T',' ')+' UTC'
            out.append(f"""<article class="signal"><small>{'NEW · ' if c['new'] else ''}{e(c['platform'])} ·
                {c['age_hours']:,} h at last reading · {e(c['placement'])}</small>
                <h3><a href="{e(c['url'])}" rel="noreferrer">@{e(c['creator'])}</a></h3>
                <strong>{g['ratio']:.2f}× faster</strong>
                {g['before']:,.1f} → {g['after']:,.1f} views/h · +{gain:,} views<br>
                <small>{e(g['provider'])} · {e(c['key'])}</small>""")
            if c['score']:
                out.append(f"<p>Creator median {number(c['score']['median'])} · {ratio(c['score'])} lift · {e(c['confidence'])}</p>")
            out.append('<ol>')
            for t,n in zip(g['times'],g['counts']):
                out.append(f"<li>{e(t[5:16].replace('T',' '))} UTC · <b>{n:,}</b></li>")
            out.append(f"</ol><b>{e(label)}</b>{clip_link(c)}</article>")
        out.append('</section>')
        if hidden:
            out.append('</details>')
    if data['formats']:
        out.append('<h3>Formats to check</h3><p>Lead means one supporting creator. Rising requires at least two. Structural matches still need visual review.</p>')
        for group in data['formats']:
            out.append(f"""<p><b>{e(group['status'].title())} · {e(group['format'])}</b> · {e(group['platform'])}
                · {e(group['placement'])} · {e(group['evidence'])} · {len(group['supporters'])}/{group['measurable_authors']}
                creators · {e(', '.join(group['supporters']))}</p>""")
    if data['saved']:
        out.append('<details><summary>Saved for analysis · '+str(len(data['saved']))+'</summary><ul>')
        for video in data['saved']:
            out.append(f'''<li><a rel="noreferrer" href="{e(video['url'])}">@{e(video['creator'])}</a>
                       · {e(video['key'])}{clip_link(video)}</li>''')
        out.append('</ul></details>')
    if cards or data['saved']:
        example = (cards or data['saved'])[0]['key']
        out.append(f"""<details><summary>Review a video locally</summary>
            <p>Append <code>--review {e(example)} --decision save</code> to your original trends command.
            Use the ID on the card. Choose save for analysis, snooze for 24 hours, hide or reset.
            No post is published.</p></details>""")
    if data['history']:
        out.append('<details><summary>Recent threshold crossings · UTC</summary><ol>')
        for event in data['history']:
            out.append(f"<li>{e(event['at'][:16].replace('T',' '))} · {e(event['key'])} · {event['ratio']:.2f}×</li>")
        out.append('</ol></details>')
    return ''.join(out)


def render(report, index):
    s = report['stats']
    links = [r for r in report['rows'] if r['brand']]
    hooks = {(h['platform'], h['id']):h for h in index['hooks']}
    out = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Trend Intelligence</title><style>''' + STYLE + '</style><body>',
           '<header><small>SMM AGENT &nbsp; / &nbsp; OFFLINE RESEARCH &nbsp; / &nbsp; ' + e(report['as_of']) + '</small><h1>' + e(report['product']) +
           ' · Trend Intelligence</h1>Which openings beat the creator’s usual performance?</header>',
           growth_radar(report['radar']),
           decision(report,index,hooks),
           '<h2>01 &nbsp; Local collection</h2><section>']
    for count, label in [(s['linked'], 'Competitor posts'), (s['context'], 'Other posts for comparison'),
                         (s['samples'], 'Distinct measurements')]:
        out.append(f'<article><strong>{count}</strong>{label}</article>')
    out.append(f"""</section><p>{s['recent']} competitor posts from the last seven days · {s['accounts']} accounts in scope · {s['library_new_posts']} new posts from the local library ·
               {s.get('duplicate_samples',0)} repeated measurements removed · {s.get('invalid',0)} invalid rows ·
               {s.get('conflicts',0)} conflicts. Source links open external sites only on click.</p>
               <p>{e(s.get('library_scope','No OpenOutlier library selected'))} ·
               {s.get('library_unverified',0)} legacy snapshot rows excluded from measurement history.
               Only captured observation times count.</p>
               <h2>02 &nbsp; Creator benchmarks</h2><section>
               <article><strong>{s['matched']}</strong>Matched at 72 hours · organic</article>
               <article><strong>{s['screened']}</strong>Preliminary · cumulative totals</article>
               <article><strong>{s['outliers']}</strong>At least 1.5× the median</article></section>
               <p>Each post is compared with the previous 12 from the same account, platform, placement and post type.
               A preliminary result can include unknown promotion and unequal exposure time. It cannot establish sales impact.</p>""")
    if s['excluded']:
        out.append('<p>Excluded · ' + ' · '.join(f"{n} {e(k.replace('_',' '))}" for k,n in s['excluded'].items()) + '</p>')
    out.append('<details><summary>Coverage by platform and creator</summary><div><table>'
               '<tr><th>Account</th><th>Competitor posts</th><th>Scored</th><th>At 72h</th><th>Short history</th><th>Paid</th></tr>')
    coverage = Counter((r['platform'],r['creator']) for r in links)
    for (platform,creator), count in coverage.most_common():
        rs = [r for r in links if (r['platform'],r['creator'])==(platform,creator)]
        out.append(f'''<tr><td>{e(platform)} · @{e(creator)}</td><td>{count}</td>
            <td>{sum(bool(r['score']) for r in rs)}</td>
            <td>{sum(r['confidence']=='matched_72h' for r in rs)}</td>
            <td>{sum(r['reason']=='short_history' for r in rs)}</td>
            <td>{sum(r['reason']=='paid' for r in rs)}</td></tr>''')
    out.append('</table></div></details><h3>Reference library · all dates, including older examples</h3>')
    if not s['outliers']:
        out.append('<p>No eligible references above the threshold yet.</p>')
    out.append('<section>')
    for r in [r for r in links if r['score'] and r['score']['ratio'] >= 1.5][:6]:
        h = hooks[r['platform'], r['id']]
        score = r['score']
        out.append(f"""<article><small>{e(r['platform'])} · {e(r['published'])} · {e(r['confidence'])}</small>
        <strong>{ratio(score)}</strong>
        <meter min="0" max="{max(2,score['ratio'])}" value="{score['ratio']}" aria-label="Creator lift"></meter>
        <a href="{e(r['url'])}" rel="noreferrer">@{e(r['creator'])}</a> · {e(r['brand'])}
        <br>{number(score['value'])} {r['metric']} / {number(score['median'])} median
        <h3>{e(h['hook'] or 'Review needed')}</h3><p>{e(h['opening'])}</p>
        <small>{e(h['level'] or h['evidence'])}</small></article>""")
    out.append(f"""</section><h2>03 &nbsp; Hook library</h2><p>{s['evidence'].get('visual',0)} with visual evidence · {s['frame_scans']} local opening scans ·
        {s['evidence'].get('caption',0)} caption only · {s['evidence'].get('unreviewed',0)} pending.
        <b>{s['confirmed_patterns']} confirmed patterns.</b> Confirmation requires at least two creators with
        a median lift of 1.5× or higher at 72 hours. Different posts by one creator count as one vote.</p>""")
    for g in index['patterns']:
        if g['topic']:
            continue
        status = 'Confirmed' if g['confirmed'] else ('Repeated signal' if g['repeated'] else 'Exploratory')
        out.append(f"""<details><summary>{e(g['hook'])} · {e(g['platform'])} · {g['median']:.2f}× ·
                   {len(g['supporting'])}/{len(g['creators'])} creators ≥1.5× · {status}</summary>
                   <p>{e(g['format'])} · {e(g['placement'])} · {e(g['confidence'])}</p>""")
        for code in g['refs']:
            h = hooks[g['platform'],code]
            out.append(f"""<p><a rel="noreferrer" href="{e(h['url'])}">@{e(h['creator'])}</a> ·
                {ratio(h['score'])} · {e(h['level'])}<br>{e(h['opening'])}<br><small>{e(h['lesson'])}</small></p>""")
        out.append('</details>')
    out.append('<h2>Evidence log</h2><p>Latest counts include later growth. Lift uses the indicated comparison window. Speed is the change per hour between observations from the same source.</p>')
    for linked, label in [(True, 'Competitor posts'), (False, 'Context only · no verified brand link')]:
        out.append(f'<details><summary>{label}</summary><div><table><tr><th>Source</th><th>Published</th><th>Opening</th><th>Latest</th><th>Speed/h</th><th>Prior</th><th>Median</th><th>Lift</th><th>Evidence</th></tr>')
        for r in report['rows']:
            if bool(r['brand']) != linked:
                continue
            h = hooks.get((r['platform'], r['id']), {})
            out.append(f"""<tr><td><a rel="noreferrer" href="{e(r['url'])}">@{e(r['creator'])}</a><br><small>{e(r['platform'])} · {e(r['brand'])}</small></td>
            <td>{e(r['published'])}</td><td>{e(h.get('hook'))}<br><small>{e(h.get('evidence'))}</small></td>
            <td>{number(r['latest'])} {r['metric']}</td><td>{number((r['velocity'] or {}).get('per_hour'))}</td>
            <td>{r['baseline_n']}</td><td>{number((r['score'] or {}).get('median'))}</td>
            <td><b>{ratio(r['score'])}</b></td><td>{e(r['reason'] or r['confidence'])}</td></tr>""")
        out.append('</table></div></details>')
    return ''.join(out) + '</body></html>'
