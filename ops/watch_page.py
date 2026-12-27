"""Static local view. Source links are the only external navigation."""
import json
import tempfile
import subprocess
import sys

from trends.alerts import crossing, growth
from datetime import datetime, timezone
from html import escape
from pathlib import Path


def save(root,name,content):
    with tempfile.NamedTemporaryFile(dir=root,mode='w',encoding='utf8',delete=False) as tmp:
        tmp.write(content)
    Path(tmp.name).replace(root/name)


def epoch(t):
    return int(datetime.fromisoformat(t.replace('Z','+00:00')).timestamp())


def notify(count):
    # Only a local count crosses into Notification Center.
    if sys.platform != 'darwin':
        return 'unsupported'
    message = f'display notification "{int(count)} new growth signals" with title "SMM Agent"'
    try:
        subprocess.run(['/usr/bin/osascript','-e',message],check=True,timeout=5,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except (OSError,subprocess.SubprocessError):
        return 'failed'
    return 'requested'


def update_radar(db,rows):
    active = [r for r in rows if r.get('growth')]
    new = 0
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS growth_state(
            net TEXT, pid TEXT, state TEXT NOT NULL, PRIMARY KEY(net,pid))""")
        for r in active:
            identity = r['platform'],r['id']
            stored = db.execute('SELECT state FROM growth_state WHERE net=? AND pid=?',identity).fetchone()
            state = json.loads(stored[0]) if stored else {}
            r['new_alert'] = crossing(state,r['growth'])
            new += int(r['new_alert'])
            payload = json.dumps(state)
            if not stored or stored[0] != payload:
                db.execute('INSERT OR REPLACE INTO growth_state VALUES(?,?,?)',(*identity,payload))
    return new


def publish(root,db,config,status,rows,checkpoint):
    allowed={(x['platform'],x['creator']) for x in config['targets']}
    now=epoch(status['at'])
    rows=[r for r in rows if (r['platform'],r['creator']) in allowed]
    for row in rows:
        net,code=row['platform'],row['id']
        seed=config['known'].get(net+':'+code)
        row['outside_archive']=not seed
        date=row['published']
        row['recent']=bool(date and len(date)>10 and 0<=now-epoch(date)<=7*86400)
        row['windows']={}
        samples={}
        old=None
        if (seed and seed.get('provider')==row['provider'] and seed.get('creator')==row['creator']
                and seed.get('measured') and len(seed['measured'])>10 and type(seed.get('views'))==int
                and epoch(row['measured'])-epoch(seed['measured'])>=3600):
            old=seed
        end=epoch(row['measured'])
        for t,raw in db.execute('SELECT measured,payload FROM samples WHERE net=? AND pid=? ORDER BY measured',(net,code)):
            row.setdefault('first_seen_at',datetime.fromtimestamp(t,timezone.utc).isoformat())
            sample=json.loads(raw)
            if row['recent'] and sample['creator']==row['creator']:
                samples[datetime.fromtimestamp(t,timezone.utc)]=(sample['views'],sample['provider'])
            h=checkpoint(date,t)
            if h:
                row['windows'].setdefault(h,sample['views'])
            if end-t>=3600 and (not old or epoch(old['measured'])<t):
                old=sample
        if row['recent'] and row['brand'] and row['placement']!='paid':
            start=datetime.fromtimestamp(epoch(date),timezone.utc)
            row['growth']=growth(dict(start=start,end=start,samples=samples,imprecise=set()),
                                 datetime.fromtimestamp(now,timezone.utc))
        if old and end-epoch(old['measured'])>=3600:
            diff=row['views']-old['views']
            row.update(since=old['measured'],delta=diff)
            if diff>=0:
                row['hourly']=round(diff*3600/(end-epoch(old['measured'])),2)
    rows.sort(key=lambda r:(r['recent'],r['published'] or '',r['views']),reverse=True)
    checks={(n,h):(last,state,count,nxt) for n,h,last,state,count,nxt in db.execute('SELECT * FROM checks')}
    blocked={n:t for n,t in db.execute('SELECT * FROM blocked') if t>now}
    status['coverage']=[dict(platform=n,creator=h,state=checks.get((n,h),(0,'pending'))[1],
                             last_check=checks.get((n,h),(None,))[0]) for n,h in sorted(allowed)]
    status.update(tracked=len(rows),linked=sum(bool(r['brand']) for r in rows),
                  recent=sum(r['recent'] for r in rows),recent_linked=sum(bool(r['recent'] and r['brand']) for r in rows),
                  with_delta=sum('delta' in r for r in rows),new_to_archive=sum(r['outside_archive'] for r in rows),
                  paused=sorted(blocked),profiles=len(allowed),
                  readable=sum(checks.get(pair,(0,None))[1]=='ok' for pair in allowed))
    status['new_alerts']=update_radar(db,rows)
    rising=sorted((r for r in rows if (r.get('growth') or {}).get('accelerating')),
                  key=lambda r:r['growth']['after'],reverse=True)
    status['accelerating']=len(rising)
    status['notification']='idle' if config.get('notify') else 'off'
    if config.get('notify') and status['new_alerts']:
        status['notification']=notify(status['new_alerts'])
    e=escape
    title=e(config['product'])
    html=[f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Continuous Trend Watcher · {title}</title>
<style>
body{{margin:auto;max-width:1180px;padding:4vw;background:#f3f6f1;color:#173c33;font:16px/1.5 system-ui}}
header{{background:#103e32;color:white;padding:26px;border-radius:18px}}h1{{font-size:clamp(25px,4vw,40px);letter-spacing:-.04em;margin:4px 0}}
section{{display:flex;flex-wrap:wrap;gap:12px;margin:15px 0}}article,div{{padding:16px;background:white;border-radius:14px}}
article{{flex:1 1 140px}}b{{display:block;color:#006946;font-size:29px}}div{{overflow:auto}}table{{white-space:nowrap;border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}}
td,th{{padding:10px;text-align:left;border-bottom:1px solid #dde8e1}}a{{color:#165c48}}small{{color:#597167}}summary{{cursor:pointer;font-weight:600;margin:18px 0}}
</style><body><header>SMM AGENT &nbsp; / &nbsp; {title}<h1>Continuous Trend Watcher</h1>
Last check · {e(status['at'][:16].replace('T',' '))} UTC</header><section>"""]
    for value,label in [(f"{status['readable']}/{len(allowed)}",'Profiles with counts'),(len(rows),'Posts tracked'),
                        (status['recent_linked'],'Brand posts in 7 days'),(status['with_delta'],'Measured changes')]:
        html.append(f'<article><b>{value}</b>{label}</article>')
    html.append('</section><p>Direct public counts only. Times are UTC. Growth compares two readings at least one hour apart. Missing checkpoints remain blank. Promotion is unknown unless reviewed.</p>')
    html.append(f"<h2>Growth radar · {status['new_alerts']} new · {len(rising)} accelerating</h2>")
    html.append('<p>Three direct readings from one source. Speed increased at least 1.5× with 5+ new views. Only linked posts are shown.</p>')
    for r in rising:
        g=r['growth']
        readings=' · '.join(f"{e(t[5:16].replace('T',' '))} UTC / {n:,}" for t,n in zip(g['times'],g['counts']))
        html.append(f'''<article><a rel="noreferrer" href="{e(r['url'])}">@{e(r['creator'])}</a>
            · {e(r['platform'])} · {e(r['placement'])}
            <b>{g['ratio']:.2f}× faster</b>{g['before']:,.1f} → {g['after']:,.1f} views/h
            <br><small>{readings}</small></article>''')
    html.append(f"<h2>Published in the past 7 days · {status['recent']}</h2>")
    if not status['recent']:
        html.append('<p>No recent posts with a precise publication time yet.</p>')
    else:
        html.append('<div><table><tr><th>Source</th><th>Published UTC</th><th>Brand match</th><th>Views</th><th>Change</th></tr>')
        for r in rows:
            if r['recent']:
                delta=f"{r['delta']:+,}" if 'delta' in r else 'Awaiting second reading'
                html.append(f'''<tr><td><a rel="noreferrer" href="{e(r['url'])}">@{e(r['creator'])}</a></td>
                <td>{e(r['published'][:16].replace('T',' '))}</td><td>{e(r['brand'] or 'Context only')}</td>
                <td>{r['views']:,}</td><td>{delta}</td></tr>''')
        html.append('</table></div>')
    html.append('<h2>Profile coverage</h2><div><table><tr><th>Source</th><th>Account</th><th>Status</th><th>Readings</th><th>Last check</th><th>Next routine check</th></tr>')
    for n,h in sorted(allowed):
        last,state,count,nxt=checks.get((n,h),(0,'pending',0,0))
        if n in blocked:
            state='paused · '+state
            nxt=blocked[n]
        def fmt(t):
            return datetime.fromtimestamp(t,timezone.utc).strftime('%d %b %H:%M') if t else '—'
        html.append(f'<tr><td>{e(n)}</td><td>@{e(h)}</td><td>{e(state)}</td><td>{count}</td><td>{fmt(last)}</td><td>{fmt(nxt)}</td></tr>')
    html.append('</table></div>')
    for linked,label in [(True,'Competitor posts'),(False,'Other posts · context only')]:
        html.append(f'<h2>{label}</h2><div><table><tr><th>Post</th><th>Published</th><th>Views</th><th>Change</th><th>Per hour</th><th>Measured</th><th>6h</th><th>24h</th><th>48h</th><th>72h</th></tr>')
        for r in rows:
            if bool(r['brand'])!=linked:
                continue
            delta=f"{r['delta']:+,}" if 'delta' in r else '—'
            html.append(f"""<tr><td><a rel="noreferrer" href="{e(r['url'])}">@{e(r['creator'])}</a>
            <br><small>{e(r['brand'] or r['platform'])}</small></td>
            <td>{e((r['published'] or '—')[:10])} {'· 7d' if r['recent'] else ''}</td>
            <td>{r['views']:,}</td><td>{delta}<br><small>{e(r.get('since','')[:16])}</small></td>
            <td>{r.get('hourly','—')}</td><td>{e(r['measured'][:16])}</td>""")
            html.extend(f"<td>{r['windows'].get(h,'—')}</td>" for h in (6,24,48,72))
            html.append('</tr>')
        html.append('</table></div>')
    save(root,'index.html',''.join(html)+'</body></html>')
    save(root,'watch.json',json.dumps(dict(status=status,rows=rows),ensure_ascii=False,indent=2))
    save(root,'heartbeat.json',json.dumps(status,indent=2))
