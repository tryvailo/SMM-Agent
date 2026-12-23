"""Run all local steps, optionally refresh public counters. Never post or charge."""
import argparse
import csv
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from datetime import datetime,timezone
from ci.collect import read,write,iso
from . import orders,monitor,schedule,feedback


def safe(root,name):
    path=root/name
    if path.resolve()!=path:raise ValueError('Unexpected symbolic link')
    return path


def folder_at(product):
    folder=product/'metrics'
    if folder.is_symlink():
        if folder.resolve()!=schedule.runtime(product)/'input/metrics':raise ValueError('Unexpected metrics directory')
        folder=folder.resolve()
    folder.mkdir(exist_ok=True,mode=0o700)
    for name,columns in [('events',orders.FIELDS),('posts',orders.POST_FIELDS),
                         ('observations','brand,creator,url,measured,views,likes,comments,shares,saves'.split(','))]:
        path=safe(folder,name+'.csv')
        if not path.exists():
            with path.open('x') as f:csv.writer(f).writerow(columns)
    return folder


def collect_rows(db,path):
    with db,path.open(encoding='utf-8-sig',newline='') as f:
        rows=csv.DictReader(f,strict=True)
        if rows.fieldnames!='brand,creator,url,measured,views,likes,comments,shares,saves'.split(','):
            raise ValueError('Bad header')
        for row in rows:
            if None in row or None in row.values():raise ValueError('Bad observation')
            for key in ['views','likes','comments','shares','saves']:
                value=row[key]
                row[key]=int(value) if value else None
            monitor.ingest(db,row)


def cuts(product):
    proc=subprocess.run(['node',str(Path(__file__).with_name('cuts.mjs')),str(product)],
                        timeout=90,check=True,capture_output=True)
    return json.loads(proc.stdout)


@contextmanager
def ledger(product,*,sync=False):
    folder=folder_at(product)
    with safe(folder,'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if sync and not schedule.embedded(product) and (product/'metrics').is_symlink():
            schedule.sync(product)
        db=sqlite3.connect(safe(folder,'metrics.sqlite'))
        try:yield folder,db
        finally:db.close()


def register_review(product,cut):
    """Only an already verified campaign take may create a primary placement."""
    # Roll back a new placement if preparing its local report fails.
    with ledger(product) as (folder,db), db:
        return execute(argparse.Namespace(action='review',cut=cut),product,folder,db)


def execute(args,product,folder,db):
    from .page import render
    profile=read(safe(product,'product.json'))
    if not profile or not profile.get('name') or profile.get('demo'):raise ValueError('Expected real product')
    config=read(safe(product,'metrics.json'),{})
    orders.schema(db)
    monitor.schema(db)
    db.execute('CREATE TABLE IF NOT EXISTS identity(name TEXT,market TEXT)')
    identity=(profile['name'],profile.get('market',''))
    prev=db.execute('SELECT name,market FROM identity').fetchone()
    if prev and prev!=identity:raise ValueError('The product identity changed')
    if not prev:db.execute('INSERT INTO identity VALUES(?,?)',identity)
    db.commit()
    action=args.action
    if action=='schedule':timer=schedule.control(product,'start',args.at,args.public)
    elif action=='stop':timer=schedule.control(product,'stop')
    else:timer=schedule.control(product,'status')
    if action=='post':
        with db:orders.record(db,args.code,args.post_id,args.published_at,args.views)
    problems=[]
    known=None
    channels=config.get('channels',['tiktok','instagram'])
    if action=='review':
        # This handoff does not refresh imports. Keep any outstanding warnings.
        problems=list(read(safe(folder,'summary.json'),{}).get('issues',[]))
        orders.link(config,'preview')  # validate before issuing a code
        if not isinstance(channels,list):
            raise ValueError('Expected a list of placement channels')
    else:
        try:
            catalog={'cuts':[],'warnings':[]} if schedule.embedded(product) else cuts(product)
            if catalog['warnings']:problems.append('catalog')
            with db:
                selected=catalog['cuts']
                if action=='repeat':
                    selected=[x for x in selected if x['run']==args.run]
                    if not selected:raise ValueError('Invalid cut')
                orders.campaigns(db,selected,channels,getattr(args,'tag','main'))
        except (subprocess.SubprocessError,OSError):
            problems.append('catalog')
        known={x[0] for x in db.execute("SELECT DISTINCT key FROM readings")}
        for name in ('posts','events','observations'):
            try:
                path=safe(folder,name+'.csv')
                if name=='observations':collect_rows(db,path)
                else:orders.load(db,path,name=='posts')
            except (ValueError,TypeError,sqlite3.Error,OSError,csv.Error,OverflowError):
                problems.append(name)
    history=[json.loads(row[0]) for row in db.execute('SELECT result FROM scans ORDER BY seq DESC LIMIT 30')]
    latest=history[0] if history else {}
    if action=='review' and not latest:
        latest=dict(at=None,first=True,public=False,seen=0,new=[],fresh=[],checks=[],blocked=[])
    elif action in ('run','tick') or not latest:
        public=getattr(args,'public',False) and action in ('run','tick')
        # A manual scan today already fulfils the daily job. Still import orders on every tick.
        today=datetime.now().astimezone().date()
        already=any(h['public'] and datetime.fromisoformat(h['at']).astimezone().date()==today for h in history)
        if not (action=='tick' and public and already):
            latest=monitor.scan(db,product,public,known=known)
            history=[latest]+history[:29]
    videos=monitor.snapshot(db)
    if action=='review':
        codes=orders.campaigns(db,[args.cut],channels)
        if len(codes)!=1:raise ValueError('Campaign platform is disabled in metrics.json')
    sold=orders.reconcile(db,config)
    report=dict(name=identity[0],created=iso(),schedule=timer,scan=latest,history=history,
                videos=videos,issues=problems,**sold)
    try:
        if action=='review':
            report['feedback']=read(safe(folder,'feedback.json'),{})
        else:
            report['feedback']=feedback.update(db,product,folder,profile,report,config)
    except (OSError,ValueError,TypeError,KeyError,IndexError,sqlite3.Error):
        problems.append('feedback')
    tmp=safe(folder,'index.html.tmp')
    tmp.write_text(render(report,config))
    safe(folder,'summary.json.new')
    write(folder/'summary.json',report)
    if action!='review':
        write(folder/'monitor.json',[{k:v for k,v in row.items() if not k.startswith('delta_') and k not in ('previous','comparable','previous_placement')} for row in videos])
    tmp.replace(folder/'index.html')
    if action=='review':
        placement=next(x for x in sold['campaigns'] if x['code']==codes[0])
        return dict(status='registered',code=placement['code'],platform=placement['platform'],
                    link=placement['link'],metrics=str(folder/'index.html'),post=placement['post'])
    if action=='tick':write(folder/'heartbeat.json',dict(at=iso(),issues=problems))
    print(json.dumps(dict(path=str(folder/'index.html'),timer=timer,tracked=len(videos),
            refreshed=len(latest.get('fresh',[])),new=len(latest.get('new',[])),blocked=latest.get('blocked'),
            campaigns=len(sold['campaigns']),orders=sold['orders'],attributed=sold['attributed'],
            weeks={k:v['revision'] for k,v in report.get('feedback',{}).get('weeks',{}).items()},
            issues=problems),ensure_ascii=False))
    return 2 if problems else 0


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('product',type=Path)
    sub=parser.add_subparsers(dest='action',required=True)
    for name in ('run','tick','schedule'):
        subparser=sub.add_parser(name)
        subparser.add_argument('--public',action='store_true')
        if name=='schedule':subparser.add_argument('--at',default='09:00')
    for name in ('status','stop'):sub.add_parser(name)
    sub.add_parser('produce').add_argument('--rework',metavar='HELD_RUN')
    post=sub.add_parser('post')
    for key in ('code','post_id','published_at'):post.add_argument(key)
    post.add_argument('--views',default='')
    repeat=sub.add_parser('repeat')
    repeat.add_argument('run')
    repeat.add_argument('tag')
    args=parser.parse_args()
    product=args.product.resolve(strict=True)
    if not (product/'product.json').is_file():parser.error('Missing product')
    if args.action=='schedule':
        if sys.platform!='darwin':parser.error('Automatic scheduling requires macOS')
        schedule.config(product,args.at,args.public)
        schedule.install(product)
    try:
        with ledger(product,sync=True) as (folder,db):
            result=execute(args,product,folder,db)
    except BlockingIOError:
        parser.error('A check is already in progress')
    # Rendering and evaluation are slow. Never hold the metrics lock during them.
    if not result and args.action in ('tick','run','produce'):
        from .studio import process
        return process(product,folder,getattr(args,'rework',None))
    return result


if __name__=='__main__':sys.exit(main())

