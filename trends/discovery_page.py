"""Private offline report. Links are opened only at the reader's request."""
from collections import defaultdict
from .report import STYLE, e, number, ratio
from .keyword_pages import search_url

NAMES={'tiktok':'TikTok','reels':'Instagram Reels'}


def render(report):
    s=report['summary']
    out=['''<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <meta name="referrer" content="no-referrer"><title>Keyword discovery</title>''',
         '<style>'+STYLE+'td.copy{white-space:normal;min-width:230px;overflow-wrap:anywhere}</style>',
         f"""<header><small>SMM AGENT · {e(report['as_of'])} UTC · {e(report['profile']['market'])}</small>
         <h1>{e(report['profile']['name'])} · Keyword discovery</h1>
         {s['matches']} matches across {s['searchable']} indexed videos.
         {s['additional']} matches from {s['additional_authors']} new accounts outside the research library.</header>
         <h2>What stood out?</h2><section>"""]
    for count,label in [('week','matches in 7 days'),('month','matches in 30 days'),
                        ('topic_outliers','topic outliers in 30 days'),('adjacent_outliers','adjacent outliers in 30 days')]:
        out.append(f"<article><strong>{s[count]}</strong>{label}</article>")
    out.append("""</section><p>Windows use publication dates. An outlier reached 1.5× the median of 12 earlier
    videos by the same account. A screen compares totals observed at different ages.
    Only matched_72h compares the same age. A single account cannot establish a trend.
    Captions and local notes suggest topics. Check the footage and sponsorship before adopting a hook.</p>""")
    for key,label in [('topic','Direct topics'),('adjacent','Adjacent ideas')]:
        group=[r for r in report['hits'] if r['period'] in ('7d','30d') and r['category']==key]
        out.append(f'<h2>{label} · 30 days</h2>')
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
        <p>{c['week']} matches in 7 days · {c['month']} in 30 days including the library.</p>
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
