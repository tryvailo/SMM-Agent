"""Local review pages. Only validated source URLs are clickable."""
from html import escape as e


def page(product, report, drafts=None, browser=False):
    sections = []
    for item in report['posts']:
        key = item['id']
        rows = ''.join(
            f'<tr><td>{e(k["keyword"])}</td><td>{k["recent"]}</td><td>{k["previous"]}</td>'
            f'<td>{e(k["signal"].replace("_", " "))}</td><td><a rel="noreferrer" href="{e(k["search"])}">Search ↗</a></td></tr>'
            for k in item['ranking'])
        links = ''.join(
            f'<li>{s["published"]} · <a rel="noreferrer" href="{e(s["url"])}">{e(s["author"])}</a>'
            f' · {e(", ".join(s["terms"]))}<br>{e(s["excerpt"])}</li>' for s in item['sources'])
        leads = ', '.join(f'{e(k["phrase"])} ({k["authors"]})' for k in item['suggestions'])
        label = 'Candidate phrase' if browser else 'Selected phrase'
        choice = label + ' · ' + e(item['keyword']) if item['keyword'] else 'More research needed'
        summary = f'''<div class="note"><strong>{choice}</strong><br>{e(item["reason"])}<br>
        Recent {item["recent_from"]} – {item["through"]} · Prior week starts {item["previous_from"]} UTC</div>
        <div class="scroll"><table><thead><tr><th>Phrase</th><th>Recent</th><th>Prior</th><th>Signal</th><th>Native search</th></tr></thead>
        <tbody>{rows}</tbody></table></div>
        <p>Other repeated phrases to investigate · {leads or "None yet"}</p>
        <details><summary>{len(item["sources"])} matching sources</summary><ul>{links}</ul></details>'''
        content = ''
        if drafts:
            draft = drafts[key]
            content = f'''<div class="grid"><div><a href="{key}.png"><img src="{key}.png" alt="{e(draft["alt"])}"></a>
            <p>Alt · {e(draft["alt"])}</p><p>{e(draft["credit"])}</p></div>
            <div><pre>{e(draft["text"])}</pre><p>Product evidence · {e(draft["proof"])}</p>
            <a href="{key}.txt" download>Text ↓</a> · <a href="{key}.png" download>PNG ↓</a> ·
            <a href="{key}.alt.txt" download>Alt text ↓</a></div></div>'''
        channel = 'LinkedIn' if item['channel'] == 'linkedin' else 'X'
        sections.append(f'''<article><strong>{channel} · {e(item["author"])} · {e(key)}</strong>
        <h2>{e(item["topic"])}</h2>{content}{summary}</article>''')
    title = 'Private drafts' if drafts else 'Keyword research'
    overview = ''
    if browser:
        title = 'Browser search'
        checks = ''.join(f'<li>{e(q["id"])} · {e(q["status"])} · {q["matched"]} matching cards</li>'
                         for q in report['searches'])
        overview = f'''<article><strong>{report["hits"]} unique matches this run · {e(report["status"])}</strong>
        <ul>{checks}</ul>
        <p>Unverified leads only. Check each original, market, language and organic placement.
        Rankings include earlier finds within 14 days. Latest results can undersample the prior week.
        A missing baseline cannot demonstrate growth. Access failures leave coverage incomplete.</p>
        <a href="latest.json">Inspect dates, capture times and exclusions</a></article>'''
    limits = product.get('restrictions')
    restrictions = f'<p>Review instructions · {e(str(limits))}</p>' if limits else ''
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' file:; base-uri 'none'">
    <title>{e(product["name"])} · {title}</title>
    <style>
    body{{font:16px/1.55 system-ui;background:#eff4ef;color:#132e26;margin:5vw auto;padding:0 4vw;max-width:1020px}}
    h1,h2{{letter-spacing:-.035em;line-height:1.1}}h1{{font-size:clamp(32px,5vw,60px)}}h2{{font-size:29px}}
    article{{background:white;padding:clamp(15px,3vw,36px);margin:30px 0;border-radius:18px}}
    .grid{{display:grid;grid-template-columns:1fr 1fr;gap:26px}}.grid>*{{min-width:0}}img{{width:100%;border-radius:12px}}
    pre{{font:18px/1.5 system-ui;white-space:pre-wrap;margin:0}}body{{overflow-wrap:anywhere}}
    a,strong,summary{{color:#146044;font-weight:650}}summary{{cursor:pointer}}li{{margin:14px 0}}
    .scroll{{overflow:auto;margin:20px 0}}table{{width:100%;text-align:left;border-collapse:collapse;min-width:480px}}
    td,th{{padding:10px 6px;border-bottom:1px solid #dfebe3}}p,.note{{font-size:14px;color:#466358}}
    .note{{border-left:4px solid #94cc69;padding-left:16px;margin-top:28px}}
    @media(max-width:700px){{.grid{{grid-template-columns:1fr}}}}
    </style><main><strong>{e(product["name"])} · Target {e(product["market"])} · {report["date"]} UTC</strong>
    <h1>{title}</h1><p>For {e(product["audience"])} · {e(product["goal"])}</p>{restrictions}
    <p>Counts show distinct authors in the saved sample. Today is partial. Search volume, reach and conversions are unknown.
    Verify claims, rights, wording and links before use. Nothing has been published.</p>
    {overview}{''.join(sections)}</main></html>'''
