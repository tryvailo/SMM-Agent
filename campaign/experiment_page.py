"""Private comparison of one advertising control with isolated changes."""
from html import escape


def page(plan,result):
    titles={'control':'Original','hook':'Opening','visual':plan['visual'].title(),'cta':'Closing action'}
    rows={r['factor']:r for r in result['rows']}
    check=result['opening_check']
    warning=''
    if check['different']:
        warning=f'''<aside>Same opening, different scores · {check['control']} vs {check['closing_test']}.
        The model changed its opening rating when only the close changed. Treat score differences as hypotheses.</aside>'''
    cards=[]
    for key in titles:
        r=rows[key]
        path=escape(r['path'],quote=True)
        delta=f"{r['delta']:+d}" if key!='control' else 'baseline'
        status='Selected' if key==result['winner'] else 'Passed' if r['eligible'] else 'Held'
        cards.append(f"""<article data-close="{r['closing_at']}">
          <header><b>{escape(titles[key])}</b><span>{status}</span></header>
          <video controls playsinline preload="metadata" src="{path}/video.mp4"></video>
          <div>Overall <strong>{r['score']:.1f}</strong> · Click <strong>{r['click']}</strong></div>
          <p>{r['metric'].title()} {r['value']} ({delta}) · {r['seconds']:.1f}s</p>
          <p>{escape(r['explanation'])}</p><p>{escape(' · '.join(r['blockers']))}</p>
          <footer><a href="{path}/video.mp4">Video</a> · <a href="{path}/audience.json">Audit</a>
          · <a href="{path}/subtitles.srt">Captions</a></footer></article>""")
    matrix=[]
    for r in plan['grid']:
        matrix.append(f"""<tr><td>{escape(plan['hooks'][r['hook']])}</td>
         <td>{escape(r['visual'])}</td><td>{'Original' if not r['closing'] else 'Alternate'}</td>
         <td>{r['seconds']:.1f}s</td><td>{escape(r['decision'])}</td></tr>""")
    selection={'tie':'Tie · owner decision needed','held':'No cut clears both thresholds',
               'ready_for_review':'Selected for owner review'}.get(result['status'])
    return """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Creative experiment</title><style>
    *{box-sizing:border-box}body{margin:auto;max-width:1520px;padding:32px 3%;font:16px/1.45 system-ui;color:#143a30;background:#f3f6ed}
    h1{font-size:clamp(28px,4vw,50px);letter-spacing:-.04em;line-height:1.1;margin:16px 0}
    main{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
    article,details{background:white;border:1px solid #dde6da;border-radius:18px;padding:15px}
    article{display:flex;flex-direction:column}header{display:flex;justify-content:space-between;align-items:center}
    header span{font-size:13px;background:#edf5d9;padding:4px 10px;border-radius:16px}
    video{width:100%;aspect-ratio:9/16;background:#0c1724;border-radius:11px;margin:12px auto}
    article p{font-size:14px;margin:6px 0;color:#476455}strong{font-size:21px}footer{margin-top:auto;font-size:14px}
    a{color:#136049}summary{cursor:pointer;font-weight:650}button{border:0;border-radius:18px;background:#124d3b;color:white;cursor:pointer;padding:10px 14px}
    aside{padding:14px;background:#fff1cf;border-radius:10px;color:#663e10}
    nav{display:flex;flex-wrap:wrap;gap:6px;margin:18px 0}details{margin:18px 0;overflow:auto}
    table{border-collapse:collapse;width:100%;text-align:left;font-size:14px}td,th{padding:8px;border-bottom:1px solid #dde6da}
    @media(max-width:980px){main{grid-template-columns:repeat(2,minmax(0,1fr))}}
    @media(max-width:545px){main{grid-template-columns:1fr}video{max-width:298px}}
    </style><body><b>SMM AGENT &nbsp; / &nbsp; PRIVATE CREATIVE EXPERIMENT</b>""" + f"""
    <h1>{selection}</h1><p>Campaign metric · {escape(plan['kpi'])}</p>
    <p>Local simulation only. The scores do not measure real viewer behavior.
    Overall and click motivation must each reach 8/10, with no blockers. Click ranks first.</p>
    {warning}<nav><button data-at="start">Compare openings</button><button data-at="end">Compare endings</button>
    <button data-at="pause">Pause all</button></nav>
    <main>{''.join(cards)}</main>
    <details><summary>{len(matrix)} combinations checked · 4 videos compared</summary>
    <p>Only the opening, presentation or closing changes at a time. Combined changes remain untested.
    Times below are estimates. Any reserve hook is kept for a separate test.</p>
    <p>Original · {escape(plan['endings'][0])}</p><p>Alternate · {escape(plan['endings'][1])}</p>
    <table><thead><tr><th>Opening</th><th>Visual</th><th>Closing</th><th>Estimate</th><th>Decision</th></tr></thead>
    <tbody>{''.join(matrix)}</tbody></table></details>""" + """
    <a href="result.json">Results</a> · <a href="plan.json">Plan</a>
    <script>
    for(const button of document.querySelectorAll('button'))button.onclick=()=>{
      for(const video of document.querySelectorAll('video')){
        video.pause();
        if(button.dataset.at==='pause')continue;
        video.currentTime=button.dataset.at==='end'?Number(video.closest('article').dataset.close):0;
        video.muted=true;video.play();
      }
    }
    </script></body></html>"""
