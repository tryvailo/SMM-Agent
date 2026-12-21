"""One local watcher tick. This module has no sales, publication or production path."""
import fcntl
import json
import os
import sqlite3
import subprocess
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from ci.watch import match
from ci.collect import post_url
from .watch_feed import fetch, FeedError
from .watch_page import publish

HOUR=3600
WINDOWS=(6,24,48,72)
SCHEMA="""
CREATE TABLE IF NOT EXISTS identity(product TEXT,market TEXT);
CREATE TABLE IF NOT EXISTS samples(
  net TEXT, pid TEXT, handle TEXT, measured INTEGER, payload TEXT NOT NULL,
  PRIMARY KEY(net,pid,measured));
CREATE INDEX IF NOT EXISTS by_account ON samples(net,handle,measured);
CREATE TABLE IF NOT EXISTS checks(
  net TEXT, handle TEXT, checked INTEGER, outcome TEXT, count INTEGER, next INTEGER,
  PRIMARY KEY(net,handle));
CREATE TABLE IF NOT EXISTS blocked(net TEXT PRIMARY KEY,until INTEGER);
"""


def stamp(now):
    return datetime.fromtimestamp(now,timezone.utc).isoformat()


def epoch(date):
    if not date or len(date)==10:
        return None
    value=datetime.fromisoformat(date.replace('Z','+00:00'))
    if not value.tzinfo:
        raise ValueError('Timezone required')
    return int(value.timestamp())


def checkpoint(date,now):
    start=epoch(date)
    if start is not None:
        age=(now-start)//HOUR
        if age in WINDOWS:
            return age
    return None


def key(row):
    return row['platform']+':'+row['id']


def store(db,target,item,at,seed):
    net,handle=target['platform'],target['creator']
    platform,pid,url=post_url(item['url'])
    views=item.get('views')
    if (platform!=net or pid!=item['id'] or (net=='tiktok' and '/@'+handle+'/' not in url.lower())
            or type(views)!=int or views<0):
        return False
    previous=db.execute('SELECT payload FROM samples WHERE net=? AND pid=? ORDER BY measured DESC LIMIT 1',
                        (net,pid)).fetchone()
    old=json.loads(previous[0]) if previous else seed.get(net+':'+pid,{})
    if old and old['creator']!=handle:
        return False
    date=item.get('published') or old.get('published')
    if (date and date[:10]>stamp(at)[:10]) or (epoch(date) or 0)>at:
        return False
    brand=old.get('brand')
    if not brand and (target.get('official') is True or match(str(item.get('caption') or ''),target.get('terms',[]))):
        brand=target['brand']
    row=dict(platform=net,id=pid,url=url,creator=handle,views=views,measured=stamp(at),
             published=date,brand=brand,placement=old.get('placement','unknown'),
             provider='yt-dlp · профиль' if net=='tiktok' else 'Instagram public HTML')
    return bool(db.execute('INSERT OR IGNORE INTO samples VALUES(?,?,?,?,?)',
                           (net,pid,handle,at,json.dumps(row))).rowcount)


def latest(db):
    query="""SELECT payload FROM (SELECT payload,
      row_number() OVER (PARTITION BY net,pid ORDER BY measured DESC) rn FROM samples)
      WHERE rn=1"""
    return [json.loads(raw) for raw, in db.execute(query)]


def due_windows(db,now):
    due={}
    for row in latest(db):
        h=checkpoint(row['published'],now)
        if h and checkpoint(row['published'],epoch(row['measured']))!=h:
            due.setdefault((row['platform'],row['creator']),[]).append(row)
    return due


def scan(db,config,clock=time.time,pause=time.sleep,request=fetch):
    db.executescript(SCHEMA)
    identity=config['product'],config['market']
    existing=db.execute('SELECT * FROM identity').fetchone()
    if existing and existing!=identity:
        raise ValueError('Product mismatch')
    if not existing:
        db.execute('INSERT INTO identity VALUES(?,?)',identity)
        db.commit()
    now=int(clock())
    seed=config['known']
    due=due_windows(db,now)
    blocked=dict(db.execute('SELECT net,until FROM blocked'))
    checks={(n,h):(last,nxt) for n,h,last,nxt in db.execute('SELECT net,handle,checked,next FROM checks')}
    targets={(t['platform'],t['creator']):t for t in config['targets']}
    plan=sorted(targets,key=lambda k:(k not in due,checks.get(k,(0,0))[0],k))
    attempts,checks_run=0,[]
    for net,handle in plan:
        pair=net,handle
        target=targets[pair]
        last,nxt=checks.get(pair,(0,0))
        if blocked.get(net,0)>now or attempts>=20:
            continue
        if now<nxt and (pair not in due or now-last<1200):
            continue
        # One feed normally covers all due posts. Fall back only for posts that left it.
        count=0
        state='ok'
        try:
            attempts+=1
            posts=request(net,handle)
            at=int(clock())
            seen=set()
            for p in posts:
                with db:
                    if store(db,target,p,at,seed):
                        count+=1
                        seen.add(p['id'])
            if not count:
                state='no_public_counts'
            for missed in due.get(pair,[]):
                if missed['id'] in seen or attempts>=20:
                    continue
                pause(1.5)
                attempts+=1
                for p in request(net,handle,missed['url']):
                    if p['id']==missed['id'] and store(db,target,p,int(clock()),seed):
                        count+=1
        except FeedError as error:
            state=str(error)
        except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError,OverflowError):
            state='unavailable'
        at=int(clock())
        delay=3*HOUR if state=='ok' else 12*HOUR
        with db:
            if state=='restricted':
                blocked[net]=at+24*HOUR
                db.execute('INSERT OR REPLACE INTO blocked VALUES(?,?)',(net,blocked[net]))
            db.execute('INSERT OR REPLACE INTO checks VALUES(?,?,?,?,?,?)',
                       (net,handle,at,state,count,at+delay))
        checks_run.append([net,handle,state,count])
        pause(1.5)
    return dict(at=stamp(int(clock())),requests=attempts,
                measurements=sum(c[-1] for c in checks_run),checks=checks_run)


def tick(root):
    os.umask(0o077)
    for name in ('lock','watch.sqlite','config.json'):
        if (root/name).is_symlink():
            raise ValueError('Unexpected runtime link')
    with (root/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        config=json.loads((root/'config.json').read_text())
        with closing(sqlite3.connect(root/'watch.sqlite')) as db:
            status=scan(db,config)
            publish(root,db,config,status,latest(db),checkpoint)
    return status


if __name__=='__main__':
    tick(Path.cwd())
