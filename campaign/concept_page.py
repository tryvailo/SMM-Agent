"""Local, synchronized concept review. All text from the judge is untrusted."""
from html import escape

TITLES={'control':'Original cut','paper':'Paper','spotlight':'Spotlight'}


def render(result):
    cards=[]
    for row in result['rows']:
        key=row['concept']
        title=TITLES[key]
        status='Selected for owner review' if key==result['winner'] else 'Tied' if row['eligible'] and not result['winner'] else 'Passed' if row['eligible'] else 'Held'
        notes=' · '.join([row['feedback'],*row['blockers']])
        details=''
        if 'measurements' in result:
            check=result['measurements'][key]
            opening=check['windows']['first_second']
            change=round(100*(opening['motion'] or 0),2)
            details=f'''<small>First second · {change}% median pixel change<br>
              {check['frames']} sampled frames at {check['fps']} fps</small>'''
        cards.append(f"""<article><h2>{title}</h2><b>{status}</b>
          <video controls playsinline preload="metadata" poster="{key}/cover.jpg" src="{key}/video.mp4"></video>
          <div class="score">Overall <strong>{row['score']:.1f}</strong> &nbsp; Click <strong>{row['click']}</strong></div>
          {details}
          <p>{escape(notes)}</p><footer><a href="{key}/video.mp4">MP4</a>
          <a href="{key}/audience.json">Audit</a><a href="{key}/subtitles.srt">Subtitles</a></footer></article>""")
    return """<!doctype html><html lang="en"><meta charset=utf-8><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Visual concept test</title><style>
    *{box-sizing:border-box}body{margin:auto;padding:25px 3%;max-width:1300px;background:#f2f5ef;color:#153b30;font:16px/1.5 system-ui}
    h1,h2{line-height:1.1;letter-spacing:-.03em;margin:14px 0}h1{font-size:clamp(32px,5vw,54px)}
    main{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
    article{padding:18px;background:white;border:1px solid #dae7de;border-radius:22px;display:flex;flex-direction:column}
    b{font-size:13px;text-transform:uppercase;letter-spacing:.06em}
    video{width:100%;max-height:60vh;aspect-ratio:9/16;margin:15px auto;background:#101c23;border-radius:12px}
    p{font-size:15px;color:#43594c}footer{margin-top:auto;display:flex;gap:16px}
    a{color:#156448}button{background:#164b3a;color:white;padding:10px 14px;border:0;border-radius:22px;cursor:pointer}
    nav{margin:18px 0;display:flex;flex-wrap:wrap;gap:8px}strong{font-size:22px}
    @media(max-width:760px){main{grid-template-columns:1fr}video{width:min(310px,100%)}}
    </style><body><b>SMM AGENT &nbsp; / &nbsp; PRIVATE TEST</b><h1>One script, three cuts</h1>
    <p>Same audio, script, subtitles and duration. Local viewer simulation only. A cut needs both scores ≥8 and no blockers.
    Click motivation ranks first, then overall quality. An exact tie stays open. Nothing is published.</p>
    <nav><button data-at="0">Start</button><button data-at="3">3 seconds</button>
    <button data-at="-4">Last 4 seconds</button><button id="play">Play together, muted</button>
    <button id="stop">Pause</button></nav><main>""" + ''.join(cards) + """</main>
    <p>Pixel movement describes the edit and does not affect ranking.</p><p><a href="comparison.json">Comparison data</a> · Turn on sound on one player to listen.</p>
    <script>
    const players=Array.from(document.querySelectorAll('video'));
    function seek(t){for(const v of players){v.pause();v.currentTime=Math.max(0,Math.min(t<0?v.duration+t:t,v.duration))}}
    for(const button of document.querySelectorAll('[data-at]'))button.onclick=()=>seek(Number(button.dataset.at));
    document.querySelector('#play').onclick=()=>{
      const start=players[0].ended?0:players[0].currentTime;
      for(const v of players){v.muted=true;v.currentTime=start;v.play()}
    };
    document.querySelector('#stop').onclick=()=>players.forEach(v=>v.pause());
    </script></body></html>"""
