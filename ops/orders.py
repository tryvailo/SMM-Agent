"""Reconcile first-party exports locally. A link, a viewer or a draft is never a sale."""
import csv
import hashlib
import json
import re
import secrets
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlencode, parse_qsl, urlunsplit
from .monitor import moment

FIELDS='event_id,event,at,code,order_id,amount_minor,currency'.split(',')
POST_FIELDS='code,post_id,published_at,views_7d'.split(',')


def schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS campaigns(
      code TEXT PRIMARY KEY, platform TEXT, cut TEXT, tag TEXT, digest TEXT,
      post TEXT, at TEXT, views INTEGER, UNIQUE(platform,post), UNIQUE(platform,digest,tag));
    CREATE TABLE IF NOT EXISTS events(
      id TEXT PRIMARY KEY, kind TEXT, at TEXT, code TEXT, purchase TEXT,
      amount INTEGER, currency TEXT);
    CREATE UNIQUE INDEX IF NOT EXISTS paid_once ON events(purchase) WHERE kind='paid';
    """)


def campaigns(db,cuts,channels,tag='main'):
    if not re.fullmatch(r'[\w-]{1,36}',tag,re.ASCII):raise ValueError('Invalid tag')
    codes = []
    for item in cuts:
        ad = item.get('campaign')
        key = tag
        allowed = channels
        if ad:
            # Separate campaign placements even if two packages use identical MP4 bytes.
            platform = {'reels':'instagram','tiktok':'tiktok'}[ad['channel']]
            if platform not in channels:
                continue
            allowed = [platform]
            key = 'campaign:'+item['run']+':'+tag
        for channel in allowed:
            if not re.fullmatch(r'[a-z0-9_-]{1,40}',channel):raise ValueError('Invalid channel')
            if not re.fullmatch('[0-9a-f]{64}',item['digest']):raise ValueError('Invalid digest')
            old = db.execute('SELECT code,cut FROM campaigns WHERE platform=? AND digest=? AND tag=?',
                             (channel,item['digest'],key)).fetchone()
            if old:
                if ad and json.loads(old[1]) != item:
                    raise ValueError('Campaign receipt changed. Select a new cut.')
                codes.append(old[0])
                continue
            code='S'+secrets.token_hex(5).upper()
            db.execute('INSERT INTO campaigns(code,platform,cut,tag,digest) VALUES(?,?,?,?,?)',
                       (code,channel,json.dumps(item),key,item['digest']))
            codes.append(code)
    return codes


def link(config,code):
    url=config.get('destination')
    if not url:return ''
    parts=urlsplit(url)
    param=config.get('parameter','campaign')
    if (parts.scheme!='https' or not parts.hostname or parts.username or parts.password or
        not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',param)):raise ValueError('Invalid destination')
    pairs=[(k,v) for k,v in parse_qsl(parts.query,keep_blank_values=True) if k!=param]
    return urlunsplit(parts._replace(query=urlencode(pairs+[(param,code)])))


def valid_time(value):
    at=moment(value)
    if at>datetime.now(timezone.utc).isoformat():raise ValueError('Future event')
    return at


def record(db,code,post_id,published_at,views_7d=''):
    at=valid_time(published_at)
    if not re.fullmatch(r'[\w.-]{1,128}',post_id,re.ASCII):raise ValueError('Invalid post ID')
    row=db.execute('SELECT post,at FROM campaigns WHERE code=?',(code,)).fetchone()
    if not row or (row[0] and tuple(row)!=(post_id,at)):raise ValueError('Unknown or reused code')
    views=None
    if views_7d!='':
        if not re.fullmatch(r'\d{1,15}',str(views_7d),re.ASCII):raise ValueError('Invalid view count')
        if datetime.fromisoformat(at)+timedelta(days=7)>datetime.now(timezone.utc):
            raise ValueError('Incomplete observation')
        views=int(views_7d)
    db.execute('UPDATE campaigns SET post=?,at=?,views=coalesce(?,views) WHERE code=?',(post_id,at,views,code))


def digest(value):
    if not re.fullmatch(r'[\w.:-]{1,240}',value,re.ASCII):raise ValueError('Invalid reference')
    return hashlib.sha256(value.encode()).hexdigest()


def event(db,event_id,event,at,code='',order_id='',amount_minor='',currency=''):
    when=valid_time(at)
    if event not in ('click','download','install','paid','refund'):raise ValueError('Invalid event')
    if code and not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',code):raise ValueError('Invalid campaign')
    purchase=None
    amount=0
    if event in ('paid','refund'):
        purchase=digest(order_id)
        if not re.fullmatch('[1-9][0-9]{0,13}',str(amount_minor)) or not re.fullmatch('[A-Z]{3}',currency):
            raise ValueError('Invalid money')
        amount=int(amount_minor)
    elif order_id or amount_minor or currency:raise ValueError('Money on a non-order event')
    data=(digest(event_id),event,when,code,purchase,amount,currency)
    old=db.execute('SELECT * FROM events WHERE id=?',(data[0],)).fetchone()
    if old:
        if tuple(old)!=data:raise ValueError('Changed event')
        return
    db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?)',data)


def validate_orders(db):
    bad=db.execute("""SELECT 1 FROM events r JOIN events p ON r.purchase=p.purchase AND p.kind='paid'
        WHERE r.kind='refund' GROUP BY p.purchase HAVING sum(r.amount)>p.amount OR min(r.at)<p.at OR
        max(r.currency!=p.currency OR (r.code!='' AND r.code!=p.code))=1 LIMIT 1""").fetchone()
    if bad:raise ValueError('Inconsistent refund')


def load(db,path,posts=False):
    # File-level transaction. A conflicting row never leaves a partially imported batch.
    with db,path.open(encoding='utf-8-sig',newline='') as f:
        rows=csv.DictReader(f,strict=True)
        if rows.fieldnames!=(POST_FIELDS if posts else FIELDS):raise ValueError('Bad header')
        for row in rows:
            if None in row or None in row.values():raise ValueError('Missing CSV fields')
            (record if posts else event)(db,**row)
        validate_orders(db)


def reconcile(db,config):
    registry={}
    reasons=Counter()
    money=Counter()
    gross=Counter()
    for code,channel,raw,tag,_,post,at,views in db.execute('SELECT * FROM campaigns ORDER BY rowid'):
        registry[code]=dict(json.loads(raw),platform=channel,code=code,tag=tag.rsplit(':',1)[-1],post=post,at=at,
                            views7=views,link=link(config,code),paid=0,refunded=0,net=Counter(),
                            click=0,download=0,install=0)
    refunds=dict(db.execute("SELECT purchase,sum(amount) FROM events WHERE kind='refund' GROUP BY purchase"))
    for kind,at,code,purchase,amount,currency in db.execute("SELECT kind,at,code,purchase,amount,currency FROM events WHERE kind!='refund'"):
        target=registry.get(code)
        if kind=='paid':
            returned=refunds.pop(purchase,0)
            gross[currency]+=amount-returned
        if not target:why='unknown' if code else 'missing'
        elif not target['post']:why='unpublished'
        elif at<target['at']:why='before'
        elif datetime.fromisoformat(at)>=datetime.fromisoformat(target['at'])+timedelta(days=30):why='late'
        else:
            target[kind]+=1
            if kind=='paid':
                target['refunded']+=int(returned==amount)
                target['net'][currency]+=amount-returned
                money[currency]+=amount-returned
            continue
        reasons[why if kind=='paid' else 'unlinked_steps']+=1
    for x in registry.values():
        x['sales']=x['paid']-x['refunded']
        x['per1000']=round(1000*x['sales']/x['views7'],3) if x['views7'] else None
    return dict(campaigns=list(registry.values()),unassigned=reasons,pending_refunds=len(refunds),
                events=db.execute('SELECT count(*) FROM events').fetchone()[0],
                kinds=[r[0] for r in db.execute("SELECT DISTINCT kind FROM events")],
                orders=db.execute("SELECT count(*) FROM events WHERE kind='paid'").fetchone()[0],
                attributed=sum(x['sales'] for x in registry.values()),net=money,total_net=gross)

