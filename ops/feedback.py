"""Daily editorial changes. The signed-off source brief and published jobs remain immutable."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import fcntl
import hashlib
import json
import re
import sqlite3
from zoneinfo import ZoneInfo

from ci.collect import read
from . import schedule


def capture(product, profile):
    """Keep just enough data to run offline when Documents is not available to launchd."""
    locked=defaultdict(set)
    for file in (product/'renders').glob('*/timeline.json'):
        timeline=read(file)
        if timeline.get('week'):
            locked[timeline['week']].add(timeline['variant'])
    weeks={}
    for file in sorted((product/'production/weeks').glob('????-??-??.json')):
        if file.is_symlink():raise ValueError('Unexpected week link')
        raw=file.read_bytes()
        w=json.loads(raw)
        start=date.fromisoformat(file.stem)
        if (w['name']!=profile['name'] or w['week']!=file.stem or len(w['items'])!=7
                or w.get('market',profile['market'])!=profile['market']):
            raise ValueError('Unexpected weekly brief')
        zone=ZoneInfo(w['zone'])
        days=[]
        for i,x in enumerate(w['items']):
            if x['date']!=(start+timedelta(days=i)).isoformat():raise ValueError('Unexpected date')
            variants=[v['id'] for v in x['variants']]
            if not variants or variants[0]!=x['slug']+'-A':raise ValueError('Unexpected variant')
            slots={s['platform']:s['local'] for s in x['slots']}
            if len(slots)!=2 or set(slots)!={'tiktok','instagram'}:raise ValueError('Unexpected slots')
            if any(not t.startswith(x['date']+'T') for t in slots.values()):raise ValueError('Unexpected time')
            first=min(datetime.strptime(t,'%Y-%m-%dT%H:%M').replace(tzinfo=zone) for t in slots.values())
            days.append(dict(slug=x['slug'],date=x['date'],name=x['name'],keyword=x['keyword'],
                             hooks=x['hooks'],refs=x['refs'],variants=variants,slots=slots,
                             pinned=bool(x.get('pinned') or locked[w['week']].intersection(variants)),
                             first=first.astimezone(timezone.utc).isoformat()))
        if len({d['slug'] for d in days})!=7:raise ValueError('Duplicate story')
        weeks[file.stem]=dict(week=file.stem,zone=w['zone'],days=days,digest=hashlib.sha256(raw).hexdigest())
    return weeks


def schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS editorial_input(week TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS editorial_log(
        revision INTEGER PRIMARY KEY, week TEXT, digest TEXT, at TEXT, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS editorial_locks(week TEXT, variant TEXT, PRIMARY KEY(week,variant));
    """)


def publish_cut(product,week,variant,source,destination):
    """Pin a new render under the same lock used by scheduled updates."""
    folder=product/'metrics'
    if not week or not (folder/'metrics.sqlite').is_file():
        source.rename(destination)
        return
    if folder.is_symlink() and folder.resolve()!=schedule.runtime(product)/'input/metrics':
        raise ValueError('Unexpected metrics directory')
    with (folder/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        db=sqlite3.connect(folder/'metrics.sqlite')
        try:
            schema(db)
            with db:
                db.execute('INSERT OR IGNORE INTO editorial_locks VALUES(?,?)',(week,variant))
                source.rename(destination)
        finally:db.close()


def channel(value):
    return 'instagram' if value=='reels' else value


def qualified(campaigns,groups,now):
    # Never average per-post rates or pool different platforms.
    batches=defaultdict(list)
    for c in campaigns:
        # A campaign slot number is not a weekly story identifier.
        if c.get('campaign'):continue
        if not (c.get('post') and c.get('at') and c.get('views7')):continue
        age=now-datetime.fromisoformat(c['at'])
        if not timedelta(days=30)<=age<=timedelta(days=180):continue
        slug=re.sub('-[AB]$','',c['variant'])
        batches[groups.get(slug,slug),channel(c['platform'])].append(c)
    results=defaultdict(dict)
    for (topic,platform),rows in batches.items():
        views=sum(r['views7'] for r in rows)
        sales=sum(r['sales'] for r in rows)
        if len({r['post'] for r in rows})<2 or views<1000 or sales<3:continue
        results[topic][platform]=dict(platform=platform,sales=sales,views=views,
                rate=round(1000*sales/views,4),posts=len(rows))
    return results


def trends(videos,now):
    by_id=defaultdict(list)
    for v in videos:by_id[v['id']].append(v)
    hits={}
    for pid,rows in by_id.items():
        if len(rows)!=1:continue
        v=rows[0]
        if v.get('placement')=='paid' or v.get('previous_placement')=='paid':continue
        if not v.get('comparable') or v.get('delta_views') is None:continue
        start,end=map(datetime.fromisoformat,(v['previous'],v['measured']))
        if not start.tzinfo or not end.tzinfo:continue
        hours=(end-start).total_seconds()/3600
        if not 6<=hours<=96 or not timedelta(0)<=now-end<=timedelta(hours=48):continue
        delta=v['delta_views']
        base=v['views']-delta
        if base<100 or delta<25 or delta/base<.05:continue
        hits[pid]=dict(id=pid,brand=v['brand'],platform=channel(v['platform']),url=v['url'],
                       start=v['previous'],end=v['measured'],hours=round(hours,1),before=base,
                       after=v['views'],delta=delta,pace=round(delta*24/hours,2))
    return hits


def evidence(day,groups,results,hits):
    own=results.get(groups.get(day['slug'],day['slug']),{})
    own={k:s for k,s in own.items() if k in day['slots']}
    refs=[hits[key] for key in day['refs'] if key in hits and hits[key]['platform'] in day['slots']]
    return dict(sales=own,growth=max(refs,key=lambda x:x['pace'],default=None))


def advantage(later,earlier):
    """Prefer proven sales. A tie or disagreement across comparable channels holds the slot."""
    wins=[]
    for net,row in later['sales'].items():
        other=earlier['sales'].get(net)
        if row['sales']>=3 and (not other or row['rate']>1.25*other['rate']):
            wins.append(row)
    for net,row in earlier['sales'].items():
        other=later['sales'].get(net)
        if row['sales']>=3 and (not other or other['rate']<=1.25*row['rate']):return None
    if wins:
        r=max(wins,key=lambda x:x['rate'])
        return (2,r['rate'],'sales',
                f"{r['platform']} · {r['sales']} продаж после возвратов, {r['views']} просмотров "
                f"по {r['posts']} публикациям. На тысячу просмотров — {r['rate']:.2f}.")
    if later['sales'] or earlier['sales']:return None
    hit=later['growth']
    if not hit or earlier['growth']:return None
    return (1,hit['pace'],'experiment',
            f"{hit['brand']} · {hit['platform']} · {hit['end'][:10]} · {hit['before']} → {hit['after']} "
            f"(+{hit['delta']} за {hit['hours']:.1f} ч). Тестируем тему раньше. Продажи конкурента неизвестны.")


def decide(week,previous,locks,config,results,hits,now,paused=False):
    days=week['days']
    lookup={d['slug']:d for d in days}
    current=[lookup[r['slug']] for r in previous['rows']] if previous else days
    pinned=set(config.get('pin',[]))
    groups=config.get('groups',{})
    signals={d['slug']:evidence(d,groups,results,hits) for d in days}
    def frozen(i):
        story=current[i]
        if story['pinned'] or story['slug'] in pinned or locks.intersection(story['variants']):return 'Закреплено'
        if datetime.fromisoformat(days[i]['first'])<=now+timedelta(hours=24):return 'Ближайшие сутки или прошедший день'
        return ''
    # A frozen swap locks both endpoints. Other pairs are always evaluated
    # against the immutable brief, never against yesterday's sorted result.
    fixed={i for i in range(len(days)) if frozen(i)}
    moved={i for i,d in enumerate(current) if d['slug']!=days[i]['slug']}
    retain=paused or bool(fixed & moved)
    if not retain:current=days
    def pattern(day):return {key:t[10:] for key,t in day['slots'].items()}
    pairs=[]
    if not retain:
        for i in range(6):
            if frozen(i) or frozen(i+1) or pattern(days[i])!=pattern(days[i+1]):continue
            left,right=current[i:i+2]
            win=advantage(signals[right['slug']],signals[left['slug']])
            if win:pairs.append((win,i))
    # If an external observation disappears, retain the experiment as a
    # historical choice. A refunded sales preference is explicitly recomputed.
    if not retain and not pairs and moved:
        tested=any(r['kind']=='experiment' for r in previous['rows'])
        if tested and not any(signals[days[i]['slug']]['sales'] for i in moved):
            current=[lookup[r['slug']] for r in previous['rows']]
            retain=True
    rows=[]
    for i,d in enumerate(current):
        last=previous['rows'][i] if retain and previous else {}
        rows.append(dict(slug=d['slug'],original=d['date'],date=days[i]['date'],name=d['name'],
                         keyword=d['keyword'],slots=days[i]['slots'],hook=d['hooks'][0],variant=d['variants'][0],
                         locked=frozen(i),reason=last.get('reason',''),kind=last.get('kind',''),
                         evidence=signals[d['slug']],basis=last.get('basis',{})))
    if pairs:
        win,i=max(pairs,key=lambda pair:pair[0][:2])
        left,right=rows[i:i+2]
        left['date'],right['date']=right['date'],left['date']
        left['slots'],right['slots']=right['slots'],left['slots']
        right.update(kind=win[2],reason=win[3],basis=right['evidence'])
        left.update(kind='shift',reason='Обмен датами с сюжетом «'+right['name']+'». Время выхода сохранено.')
        rows[i:i+2]=[right,left]
    note=''
    if moved and not retain and not pairs:
        note='Возврат к исходному порядку. Предыдущий приоритет больше не подтверждается.'
        for i in sorted(moved):
            stats=rows[i]['evidence']['sales']
            if stats:
                best=max(stats.values(),key=lambda t:t['rate'])
                note=f"Сохранён исходный приоритет «{rows[i]['name']}». "+(
                    f"{best['platform']} · {best['sales']} продаж после возвратов на {best['views']} просмотров.")
                break
    elif previous and not pairs:
        note=previous.get('note','')
    return dict(week=week['week'],zone=week['zone'],digest=week['digest'],rows=rows,note=note)


def update(db,product,folder,profile,report,config,now=None):
    now=now or datetime.now(timezone.utc)
    schema(db)
    if not schedule.embedded(product):
        weeks=capture(product,profile)
        with db:
            db.execute('DELETE FROM editorial_input')
            db.executemany('INSERT INTO editorial_input VALUES(?,?)',[(k,json.dumps(v)) for k,v in weeks.items()])
    else:
        weeks={k:json.loads(v) for k,v in db.execute('SELECT week,body FROM editorial_input')}
    options=config.get('feedback',{})
    if not isinstance(options,dict):raise ValueError('Invalid feedback options')
    groups=options.get('groups',{})
    if not isinstance(groups,dict) or not isinstance(options.get('topics',{}),dict):raise ValueError('Invalid feedback mapping')
    grouped=qualified(report['campaigns'],groups,now)
    hits=trends(report['videos'],now)
    paused=bool(report['issues'] or report['pending_refunds'] or options.get('enabled') is False)
    result=dict(name=profile['name'],market=profile['market'],at=now.isoformat(),paused=paused,
                orders=report['orders'],qualified=sum(len(a) for a in grouped.values()),weeks={})
    # Reuse the same evidence for future campaign drafts. Explicit mappings
    # allow a product without a weekly brief to link its own keywords to posts.
    recommendations={}
    topics={d['keyword']:d for w in sorted(weeks.values(),key=lambda w:w['week']) for d in w['days']}
    topics.update(options.get('topics',{}))
    if not paused:
        for keyword,topic in topics.items():
            for net in ('instagram','tiktok'):
                data=evidence(dict(slug=topic['slug'],refs=topic.get('refs',[]),slots=[net]),groups,grouped,hits)
                win=advantage(data,dict(sales={},growth=None))
                if win:recommendations.setdefault(net,{})[keyword]=dict(
                    tier=win[0],score=win[1],kind=win[2],why=win[3],measured=(data['growth'] or {}).get('end'))
    result['recommendations']=recommendations
    with db:
        for key,week in weeks.items():
            last=db.execute('SELECT revision,at,body FROM editorial_log WHERE week=? AND digest=? ORDER BY revision DESC LIMIT 1',
                            (key,week['digest'])).fetchone()
            prev=json.loads(last[2]) if last else None
            held={r[0] for r in db.execute('SELECT variant FROM editorial_locks WHERE week=?',(key,))}
            next_plan=decide(week,prev,held,options,grouped,hits,now,paused)
            sequence=lambda w:[r['slug'] for r in w['rows']]
            if not prev or sequence(prev)!=sequence(next_plan) or [r['kind'] for r in prev['rows']]!=[r['kind'] for r in next_plan['rows']]:
                revision=db.execute('INSERT INTO editorial_log(week,digest,at,body) VALUES(?,?,?,?)',
                                    (key,week['digest'],now.isoformat(),json.dumps(next_plan))).lastrowid
                changed=now.isoformat()
            else:revision,changed=last[:2]
            result['weeks'][key]=dict(next_plan,revision=revision,changed=changed)
    result['history']=[dict(revision=n,week=key,at=at,changes=[
        dict(name=r['name'],original=r['original'],date=r['date'],reason=r['reason'])
        for r in json.loads(body)['rows'] if r['reason']])
        for n,key,at,body in db.execute('SELECT revision,week,at,body FROM editorial_log ORDER BY revision DESC LIMIT 14')]
    schedule.save_file(folder/'feedback.json',(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode())
    return result

