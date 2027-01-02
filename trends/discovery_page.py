"""Private offline report. Links are opened only at the reader's request."""
from collections import defaultdict
from .report import STYLE, e, number, ratio
from .keyword_pages import search_url

NAMES={'tiktok':'TikTok','reels':'Instagram Reels'}


def render(report):
    s=report['summary']
    days=int(s.get('window_days',30))
    out=['''<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <meta name="referrer" content="no-referrer"><title>Keyword discovery</title>''',
         '<style>'+STYLE+'.review{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,305px),1fr));gap:14px;max-height:65vh;overflow:auto}.review article{display:flex;flex-direction:column}.review details{margin-top:auto;padding:10px}.review code{font-size:13px}td.copy{white-space:normal;min-width:230px;overflow-wrap:anywhere}</style>',
         f"""<header><small>SMM AGENT · {e(report['as_of'])} UTC · {e(report['profile']['market'])}</small>
         <h1>{e(report['profile']['name'])} · Keyword discovery</h1>
         {s['matches']} matches across {s['searchable']} indexed videos.
         {s['additional']} matches from {s['additional_authors']} new accounts outside the research library.</header>
         {performance_panel(report.get('performance'))}
         <h2>Keyword matches · research only</h2><section>"""]
    for count,label in [('week','matches in 7 days'),('window_matches' if 'window_matches' in s else 'month',f'matches in {days} days'),
                        ('topic_outliers',f'topic outliers in {days} days'),('adjacent_outliers',f'adjacent outliers in {days} days')]:
        out.append(f"<article><strong>{s[count]}</strong>{label}</article>")
    out.append("""</section><p>Windows use publication dates. A preliminary signal reached 1.5× the median of 12 earlier
    videos by the same account. This alone does not qualify a video for adaptation. A screen compares totals observed at different ages.
    Only matched_72h compares the same age. A single account cannot establish a trend.
    Captions and local notes suggest topics. Check the footage and sponsorship before adopting a hook.</p>""")
    out.append('<details><summary>Optional editorial preferences · all keyword matches</summary>'
               +selection_panel(report)+'</details>')
    for key,label in [('topic','Direct topics'),('adjacent','Adjacent ideas')]:
        group=[r for r in report['hits'] if r['period'] in ('7d','30d','90d') and r['category']==key]
        out.append(f'<h2>{label} · {days} days</h2>')
        if not group:
            out.append('<p>No recent matches in the available material.</p>')
        else:
            out.append(table(group))
    out.append('<h2>Coverage</h2><section>')
    for net,c in report['coverage'].items():
        statuses=[x['state'] for x in report['checks'] if x['platform']==net]
        pause=report['paused'].get(net)
        out.append(f"""<article><b>{NAMES[net]}</b><strong>{c['additional_matches']} of {c['additional_posts']}</strong>
        additional videos matched across all dates. Checked material from {c['additional_profiles']} additional accounts.
        <p>{c['week']} matches in 7 days · {c.get('window_matches',c['month'])} in {days} days including the library.</p>
        Last check · {e(', '.join(dict.fromkeys(statuses)) or 'local only')}
        <br><small>{e('Retry after '+pause if pause else '')}</small></article>""")
    out.append('</section><details><summary>Public requests · '+e(report['last_public'] or 'none')+'</summary>')
    for row in report['checks']:
        if row['platform'] in report['channels']:
            out.append(f"<p>{NAMES[row['platform']]} · {e(row['source'])} · {e(row.get('creator') or row.get('query'))} · {e(row['state'])}</p>")
    out.append('</details><h2>Accounts to review</h2><p>These accounts have matching text. Verify identity before adding a competitor.</p>')
    accounts=defaultdict(list)
    for r in report['hits']:
        if r['new_author']:
            accounts[r['platform'],r['creator']].append(r)
    out.append('<section>')
    for (net,name),rows in accounts.items():
        terms=list(dict.fromkeys(t for r in rows for t in r['terms']))
        out.append(f"""<article><b>{NAMES[net]} · @{e(name)}</b><p>{len(rows)} matches · {e(', '.join(terms))}</p>
            <a href="{e(rows[0]['url'])}">Inspect example</a></article>""")
    out.append('</section>' if accounts else '</section>No additional accounts matched.')
    older=[r for r in report['hits'] if r['period'] in ('older','undated')]
    out.append(f'<details><summary>Archive and undated leads · {len(older)}</summary>'+table(older)+'</details>')
    out.append('<details><summary>Explore keywords on the platforms</summary>')
    for term in report['terms']+report['related']:
        links=' · '.join(f'<a href="{e(search_url(net,term))}">{NAMES[net]}</a>' for net in report['channels'])
        out.append(f'<p>{e(term)} · {links}</p>')
    return ''.join(out)+'</details></html>'


def table(rows):
    out=['''<div><table><thead><tr><th>Video</th><th>Matched text</th><th>Views / median</th>
        <th>Lift</th><th>Evidence</th></tr></thead><tbody>''']
    for r in rows:
        score=r['score']
        out.append(f"""<tr><td><a href="{e(r['url'])}">@{e(r['creator'])}</a> · {NAMES[r['platform']]}
            <br>{e((r['published'] or 'undated')[:10])} · {e(r['period'])}
            <br><small>{'New · ' if r['new'] else ''}{e(r['source'])}</small></td>
            <td class="copy"><b>{e(', '.join(r['terms']))}</b><br>{e(r['excerpt'])}</td>
            <td>{number(score['value'] if score else r['views'])} / {number(score['median'] if score else None)}
            <br><small>Seen {e((r['measured'] or '—')[:10])}</small></td><td><b>{ratio(score)}</b></td>
            <td>{e(r['confidence'] or r['reason'])}<br><small>{len(r['baseline_ids'])} prior videos</small></td></tr>""")
    return ''.join(out)+'</tbody></table></div>'


def selection_panel(report):
    from .selection import key
    data=report['selection']
    votes=data['decisions']
    entries={key(row):row for row in report['hits']}
    labels={'similar_yes':'Similar to a yes','similar_no':'Similar to a no',
            'mixed':'Conflicting cues','unseen':'No matching cue'}
    out=[f"""<h2>Editorial review · {e(data['scope'])}</h2>
    <p>{len(data['queue'])} pending in this search · {len(votes)} active answers in this scope.
    Excerpts are leads. Check the source before deciding. This separate list uses wording from earlier answers on
    the same channel. Views, keyword yield and the original search order are withheld.
    A yes saves an idea for consideration only.</p>"""]
    if data['scope'].startswith('pilot-'):
        out.append('<p><b>Pilot workspace · isolated from default decisions.</b></p>')
    out.append('<div class="review">')
    for item in data['queue']:
        uid=item['key']
        row=entries[uid]
        out.append(f"""<article><small>{NAMES[row['platform']]} · {e(row['period'])}
            {' · Paid' if row['reason']=='paid' else ''}</small>
            <p>{e(row['excerpt'])}</p><a href="{e(row['url'])}">Check original ↗</a>
            <p><code>{e(uid)}</code></p>
            <details><summary>Why here?</summary><b>{labels[item['fit']]}</b>""")
        for match in item['evidence']:
            vote=votes[match['source']]
            out.append(f"<p>{e(match['decision'])} · {e(', '.join(match['cues']))}<br>"
                       f"{e(vote['reason'])}<br><small>{e(match['source'])}</small></p>")
        out.append('</details></article>')
    out.append('</div><p>Preferences can guide tone and topic. They cannot qualify a breakout.</p>')
    if votes:
        out.append('<details><summary>Active answers across searches</summary>')
        for uid,v in votes.items():
            out.append(f"<p><b>{e(v['decision'])} · {e(uid)}</b><br>{e(v['excerpt'])}<br>"
                       f"{e(v['reason'])} · Cue: {e(v['cue'] or 'shared wording only')}</p>")
        out.append('</details>')
    out.append("""<h2>Which searches found useful references?</h2>
    <p>Distinct matches across searches in this scope. Each phrase has its own denominator.
    Yes rate uses answered examples only. Priority changes only with three or more answers across at least two creators.
    These are editorial choices, not conversions.</p>""")
    for net,terms in data['next_queries'].items():
        out.append(f"<p><b>{NAMES[net]} · suggested order</b> {e(' → '.join(terms[:3]))}</p>")
    out.append("""<div><table><thead><tr><th>Channel</th><th>Phrase</th><th>Matched</th>
        <th>Yes</th><th>No</th><th>Pending</th><th>Creators reviewed</th><th>Yes rate</th><th>Priority</th></tr></thead><tbody>""")
    for row in data['queries']:
        if row['platform'] not in report['channels']:
            continue
        rate='—' if row['rate'] is None else f"{row['rate']:.0%}"
        status=('Collect more' if row['yes']+row['no']<3 or row['reviewed_creators']<2 else 'Higher' if row['priority']>0.5
                else 'Lower' if row['priority']<0.5 else 'Neutral')
        out.append(f"<tr><td>{NAMES[row['platform']]}</td><td>{e(row['term'])}</td>"
                   f"<td>{row['matched']}</td><td>{row['yes']}</td><td>{row['no']}</td>"
                   f"<td>{row['pending']}</td><td>{row['reviewed_creators']}</td><td>{rate}</td><td>{status}</td></tr>")
    return ''.join(out)+'</tbody></table></div>'


def performance_panel(data):
    if not data:
        return '<p>Legacy snapshot. Refresh discovery before recommending a reference.</p>'
    rules=data['policy']
    rows=data['shortlist']
    parts=[f"""<h2>Measured breakouts · {len(rows)}</h2>
    <p>{data['profiles']} profiles · {data['indexed']} videos in profile feeds.
    Compare the last {int(data.get('days',30))} days with each creator’s 12 preceding videos on the same platform.
    Require {number(rules['min_views'])} views at {rules['view_lift']}× median and
    {number(rules['min_likes'])} likes at {rules['like_lift']}× median or better.</p>
    <p>Public totals have different exposure times. Paid distribution may be unknown.
    Clicks, installs and sales are unknown. Check the scene and viewer task before adapting.</p>"""]
    for net,n in data['recent'].items():
        passed=[r for r in rows if r['platform']==net]
        parts.append(f"<b>{NAMES[net]}</b> · {len(passed)} of {n} recent candidates<br>")
    if not rows:
        parts.append('<p>No qualifying references. Keep the shortlist empty.</p>')
    parts.append('<section>')
    for r in rows:
        v=r['comparisons']['views']
        l=r['comparisons']['likes']
        parts.append(f"""<article class="signal"><small>{NAMES[r['platform']]} · {e(r['published'][:10])}</small>
        <h3><a href="{e(r['url'])}">@{e(r['creator'])} ↗</a></h3>
        <p>{e(r['excerpt'])}</p><strong>{ratio(v)} views</strong>
        {number(v['value'])} vs {number(v['median'])} median<br>
        <b>{ratio(l)} likes</b> · {number(l['value'])} vs {number(l['median'])} median<br>
        {number(r['comments'])} comments · {number(r['shares'])} shares
        <p><small>Observed {e(r['measured'][:10])} · placement {e(r['placement'])}</small></p>""")
        for metric, comparison in r['comparisons'].items():
            if comparison.get('approximate'):
                parts.append(f"<p>Rounded {e(metric)} · conservative lift {comparison['lower_ratio']:.2f}×</p>")
        if r.get('baseline'):
            parts.append('<details><summary>Check the preceding 12 posts</summary>')
            for b in r['baseline']:
                parts.append(f"""<p><a href="{e(b['url'])}">{e(b['published'][:10])}</a>"""
                             f" · {number(b['views'])} views · {number(b['likes'])} likes</p>")
            parts.append('</details>')
        parts.append('</article>')
    parts.append('</section><details><summary>Held for insufficient evidence or performance</summary>')
    for r in data['held']:
        parts.append(f"<p>{NAMES[r['platform']]} · <a href=\"{e(r['url'])}\">@{e(r['creator'])}</a>"
                     f" · {number(r['views'])} views · {number(r['likes'])} likes · {e(r['status'])}</p>")
    return ''.join(parts)+'</details>'
