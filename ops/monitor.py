"""Only first-party snapshots and direct public platform metadata. No cookies."""
import json
import re
import subprocess
import time
from datetime import datetime, timezone
from ci import collect, watch
from ci.collect import read, post_url, iso


def moment(value):
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Timezone required')
    return dt.astimezone(timezone.utc).isoformat()


def schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS readings(
        key TEXT, measured TEXT, payload TEXT NOT NULL, PRIMARY KEY(key,measured));
    CREATE TABLE IF NOT EXISTS scans(
        seq INTEGER PRIMARY KEY, at TEXT, result TEXT NOT NULL);
    """)


def ingest(db, row):
    net,pid,url=post_url(row['url'])
    if str(row.get('id',pid))!=pid or not row.get('brand') or not row.get('creator'):
        raise ValueError('Invalid measurement')
    key=net+':'+pid
    at=row['measured']
    if len(at)==10:datetime.strptime(at,'%Y-%m-%d')
    else:at=moment(at)
    if at>datetime.now(timezone.utc).isoformat():raise ValueError('Future measurement')
    r={k:row.get(k) for k in ('brand','creator','published','source','duration','provider','placement')}
    r.update(platform=net,id=pid,url=url,measured=at)
    r['placement']=r.get('placement') or 'unknown'
    r['source']=r['source'] or url
    r['provider']=r['provider'] or 'local'
    for field in ('views','likes','comments','shares','saves'):
        n=row.get(field)
        if n is not None and (type(n)!=int or n<0):raise ValueError('Invalid counter')
        r[field]=n
    prev=db.execute('SELECT payload FROM readings WHERE key=? ORDER BY measured DESC LIMIT 1',(key,)).fetchone()
    if prev and json.loads(prev[0])['brand']!=r['brand']:raise ValueError('Conflicting brands')
    return db.execute('INSERT OR IGNORE INTO readings VALUES(?,?,?)',(key,at,json.dumps(r))).rowcount


def snapshot(db):
    rows=db.execute("""SELECT payload,lag(payload) OVER (PARTITION BY key ORDER BY measured),
            row_number() OVER (PARTITION BY key ORDER BY measured DESC) AS rn FROM readings""")
    result=[]
    for raw,prev,n in rows:
        if n!=1:continue
        item=json.loads(raw)
        if prev:
            base=json.loads(prev)
            item['previous']=base['measured']
            item['previous_placement']=base.get('placement')
            item['comparable']=all(item.get(k)==base.get(k) for k in ('provider','creator','brand','url'))
            for k in ['views','likes','comments','shares','saves']:
                if item[k] is not None and base[k] is not None:
                    item['delta_'+k]=item[k]-base[k]
        result.append(item)
    return sorted(result,key=lambda v:(v['platform'],-(v['views'] or 0)))


def sources(folder):
    tasks={}
    for site in read(folder/'accounts.json',{}).values():
        for url in site['links']:
            m=re.fullmatch(r'https://(?:www\.)?(tiktok\.com/@|instagram\.com/)([\w.]{2,32})/?',url,re.ASCII)
            if m:
                net='tiktok' if '@' in m[1] else 'reels'
                tasks[net,m[2]]=dict(brand=site['brand'],official=True)
    for item in read(folder/'discovery.json',{}).get('watch',[]):
        net=item.get('platform','tiktok')
        if net not in ('tiktok','reels') or not re.fullmatch(r'[a-zA-Z0-9_.]{2,32}',item['creator']):
            raise ValueError('Invalid watch target')
        tasks[net,item['creator']]=item
    return tasks


def reels(handle,depth):
    result=subprocess.run(['yt-dlp','--ignore-config','--no-cache-dir','--no-warnings',
        '--skip-download','--flat-playlist','--playlist-end',str(depth),'--retries','0',
        '--socket-timeout','8','--extractor-retries','0','--dump-json','--',
        'https://www.instagram.com/'+handle+'/reels/'],text=True,capture_output=True,timeout=32)
    if result.returncode:
        raise ValueError('restricted' if re.search(r'login|rate.limit|sign.in|429',result.stderr,re.I) else 'unavailable')
    for line in result.stdout.splitlines():
        row=json.loads(line)
        url=row.get('webpage_url') or row.get('url') or ''
        if '/reel/' not in url:continue
        platform,pid,url=post_url(url)
        if platform!='reels':continue
        yield dict(id=pid,url=url,platform=platform,creator=handle,source=url,provider='yt-dlp',
                   title=row.get('description'),views=row.get('view_count'),likes=row.get('like_count'),
                   comments=row.get('comment_count'),measured=iso())


def rotate(rows,seq,limit):
    if not rows:return []
    start=(seq*limit)%len(rows)
    return (rows[start:]+rows[:start])[:limit]


def scan(db,folder,public=False,pause=time.sleep,known=None):
    schema(db)
    base=read(folder/'intel.json',{})
    profile=read(folder/'product.json')
    if base and (base.get('name'),base.get('market'))!=(profile['name'],profile['market']):
        raise ValueError('Wrong product snapshot')
    initialized=bool(db.execute('SELECT 1 FROM scans LIMIT 1').fetchone())
    before=known if known is not None else {r[0] for r in db.execute('SELECT DISTINCT key FROM readings')}
    imported=0
    for row in [*base.get('videos',[]),*read(folder/'imports.json',{}).values(),*read(folder/'links.json',[])]:
        if row.get('measured'):imported+=ingest(db,row)
    if not initialized:before={r[0] for r in db.execute('SELECT DISTINCT key FROM readings')}
    db.commit()
    seq=sum(json.loads(row[0])['public'] for row in db.execute('SELECT result FROM scans'))
    tasks=sources(folder)
    blocked=set()
    checked=[]
    fresh=set()
    errors=(ValueError,KeyError,TypeError,subprocess.SubprocessError,OSError)
    def probe(net,label,callback):
        if net in blocked:
            checked.append([net,label,'skipped'])
            return
        try:
            rows=list(callback())
            if not rows:raise ValueError('unavailable')
            count=0
            for row in rows:
                if not row.get('brand'):continue
                if ingest(db,row):fresh.add(net+':'+row['id'])
                count+=1
            checked.append([net,label,'ok' if count else 'no_match'])
        except errors as e:
            restricted=str(e) in ('restricted','login_or_rate_limit')
            if isinstance(e,subprocess.CalledProcessError):
                restricted=bool(re.search('login|rate.limit|429',str(e.stderr),re.I))
            if restricted:blocked.add(net)
            checked.append([net,label,'restricted' if restricted else 'unavailable'])
        pause(1.3)
    def profiles(net,handle,target):
        feed=watch.feed if net=='tiktok' else reels
        for row in feed(handle,20):
            if target.get('official') or watch.match(row.get('title') or '',target.get('terms',[])):
                yield dict(row,brand=target['brand'])
            else:
                yield row
    def refresh(row):
        raw=collect.refresh(row['url'])
        return [dict(raw,brand=row['brand'],creator=row['creator'],placement=row.get('placement','unknown'))]
    if public:
        # Prioritise known permalinks before attempting profile discovery on restricted platforms.
        links=read(folder/'links.json',[])
        for net in ('reels','tiktok'):
            for row in rotate([x for x in links if post_url(x['url'])[0]==net],seq,4):
                probe(net,post_url(row['url'])[1],lambda:refresh(row))
        for (net,handle),target in rotate(list(tasks.items()),seq,16):
            probe(net,'@'+handle,lambda:profiles(net,handle,target))
    data=snapshot(db)
    found=sorted({r['platform']+':'+r['id'] for r in data}-before)
    report=dict(at=iso(),public=public,imported=imported,profiles=len(tasks),first=not initialized,
                seen=len(data),new=found,fresh=sorted(fresh),checks=checked,blocked=sorted(blocked))
    db.execute('INSERT INTO scans(at,result) VALUES(?,?)',(report['at'],json.dumps(report)))
    db.commit()
    return report

