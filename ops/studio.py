"""Compile and render moved weekly stories. Product facts and assets stay local."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from types import SimpleNamespace

from . import schedule


def read(path):
    if path.is_symlink():raise ValueError('Unexpected production link')
    return json.loads(path.read_bytes())


def store(path,obj):
    schedule.save_file(path,(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def script(item,variant,profile,recipe,kind):
    """Expand approved beats. Metrics and external text are never script input."""
    choices=recipe['scripts']
    beats=choices.get(kind,choices.get('default'))
    old=next(v['blocks'] for v in item['variants'] if v['id']==variant)
    if not beats or len(beats)!=len(recipe['scenes']) or beats[0]['spoken']!='@hook':
        raise ValueError('Invalid production template')
    lines={'@hook':old[0]['spoken'],'@cta':profile.get('cta')}
    lines.update({'@'+str(i):b['spoken'] for i,b in enumerate(old)})
    blocks=[]
    frames=0
    for beat,scene in zip(beats,recipe['scenes']):
        text=beat['spoken']
        if text.startswith('@'):text=lines[text]
        if not text or not text.strip() or (scene.get('recording') and scene.get('expected')!=text):
            raise ValueError('Missing or stale narration')
        duration=beat['seconds']*30
        if not 0<duration<=3600-frames or abs(round(duration)-duration)>1e-6:
            raise ValueError('Invalid production timing')
        end=frames+round(duration)
        blocks.append(dict(start=frames/30,end=end/30,spoken=text,track='VO',
                           action=beat['action'],overlay=beat['overlay']))
        frames=end
    return blocks


def assets(product,rules):
    # Include content digests so a media change invalidates work in progress.
    result={}
    for name in rules['assets']:
        path=product/name
        if not name.startswith('media/') or path.resolve()!=path or not path.is_file():
            raise ValueError('Unexpected production asset')
        h=hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        result[name]=h.hexdigest()
    return sha(json.dumps(result,sort_keys=True).encode())


def held_source(folder,run,week,variant,date):
    if not re.fullmatch(re.escape(variant)+r'-[a-f0-9]{20}',run):
        raise ValueError('Invalid rework target')
    files=folder/'produced'/run
    if files.resolve()!=files:raise ValueError('Invalid rework directory')
    audit=read(files/'audience.json')
    meta=read(files/'timeline.json')
    if (meta['week']!=week or meta['variant']!=variant or meta['production']['date']!=date
        or audit['passed'] is not False or not (audit['score']<8 or audit['blockers'])
        or audit['hashes']['timeline.json']!=sha((files/'timeline.json').read_bytes())
        or audit['hashes']['video.mp4']!=meta['sha256'] or meta['sha256']!=sha((files/'video.mp4').read_bytes())):
        raise ValueError('Only a verified held version can be reworked')
    return meta['recipe_sha256']


def current(product,folder,week,variant,now=None,rework=None):
    """Resolve again inside the publication lock. A new decision cancels stale work."""
    now=now or datetime.now(timezone.utc)
    rules=read(product/'autoproduction.json')
    report=read(folder/'feedback.json')
    if rules.get('enabled') is not True or report['paused']:raise ValueError('Production paused')
    if not re.fullmatch(r'\d{4}-\d\d-\d\d',week) or not re.fullmatch('[a-z0-9-]+-A',variant):
        raise ValueError('Invalid weekly key')
    slug=variant[:-2]
    if slug not in rules['stories']:raise ValueError('Unprepared story')
    plan=report['weeks'][week]
    raw=product/'production/weeks'/(week+'.json')
    brief=read(raw)
    profile=read(product/'product.json')
    if (plan['digest']!=sha(raw.read_bytes()) or week!=brief['week'] or
        brief.get('market',profile['market'])!=profile['market'] or
        brief['name']!=profile['name'] or report['name']!=profile['name'] or
        report['market']!=profile['market'] or brief['zone']!=plan['zone']):
        raise ValueError('Stale inputs')
    idx=next(i for i,r in enumerate(plan['rows']) if r['variant']==variant)
    row=plan['rows'][idx]
    source=next(i for i,x in enumerate(brief['items']) if x['slug']==slug)
    item,target=brief['items'][source],brief['items'][idx]
    first=min(datetime.fromisoformat(s['local']).replace(tzinfo=ZoneInfo(brief['zone'])) for s in target['slots'])
    if rework:
        last=read(folder/'production.json')['jobs'][week+'/'+variant]
        if last.get('rework',last.get('run'))!=rework:
            raise ValueError('Obsolete rework target')
        previous=held_source(folder,rework,week,variant,row['date'])
        if previous==sha((product/'recipes'/(slug+'.json')).read_bytes()):
            raise ValueError('Change the production recipe before rework')
    if (abs(source-idx)!=1 or (row['locked'] and not rework) or row['kind'] not in ('sales','experiment','shift')
        or row['slug']!=slug or row['original']!=item['date'] or row['date']!=target['date']
        or row['slots']!={s['platform']:s['local'] for s in target['slots']}
        or plan['rows'][source]['slug']!=target['slug'] or item.get('pinned') or target.get('pinned')
        or first<=now+timedelta(hours=24)):
        raise ValueError('Ineligible story')
    recipe=product/'recipes'/(slug+'.json')
    cfg=read(recipe)
    if cfg.get('week',week)!=week:raise ValueError('Recipe belongs to another brief')
    blocks=script(item,variant,profile,cfg,row['kind'])
    record=dict(week=week,variant=variant,revision=plan['revision'],date=row['date'],
        original=row['original'],kind=row['kind'],assets=assets(product,rules),brief=plan['digest'],blocks=blocks,
        notes=cfg.get('notes',''),recipe=sha(recipe.read_bytes()),profile=sha((product/'product.json').read_bytes()))
    if rework:record['rework']=rework
    record['key']=sha(json.dumps(record,sort_keys=True).encode())
    record['reason']=row['reason']
    return record


def publish(product,folder,job,draft,destination):
    with (folder/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if current(product,folder,job['week'],job['variant'],rework=job.get('rework'))['key']!=job['key']:
            raise ValueError('Decision changed during render')
        db=sqlite3.connect(folder/'metrics.sqlite')
        try:
            with db:
                if not job.get('rework'):
                    db.execute('INSERT INTO editorial_locks VALUES(?,?)',(job['week'],job['variant']))
                draft.rename(destination)
        finally:db.close()


def pending(folder,job):
    path=folder/'pending'/job['key']
    if path.resolve()!=path:raise ValueError('Unexpected draft link')
    return path


def finish(product,folder,job):
    from production.audience import evaluate,save
    draft=pending(folder,job)
    meta=read(draft/'timeline.json')
    if (read(draft/'script.json')['key']!=job['key'] or meta['production']['key']!=job['key']
        or meta['brief_sha256']!=job['brief'] or meta['recipe_sha256']!=job['recipe']
        or meta['week']!=job['week'] or meta['variant']!=job['variant']
        or any(f.is_symlink() for f in draft.iterdir())
        or [{k:b[k] for k in ('spoken','track','start','end','overlay','action')}
            for b in meta['scenes']]!=job['blocks']):
        raise ValueError('Invalid pending draft')
    audit=evaluate(draft,product)
    save(draft,audit)
    target=folder/'produced'/(job['variant']+'-'+job['key'][:20])
    publish(product,folder,job,draft,target)
    print('Audience',audit['score'],'/ 10', 'review' if audit['passed'] else 'held')


def process(product,folder,rework=None):
    config=product/'autoproduction.json'
    if not config.exists() or read(config).get('enabled') is not True:return 0
    background=schedule.embedded(product)
    if background:
        brand=read(config)['brand']
        if not re.fullmatch('[a-z0-9-]+',brand):raise ValueError('Invalid production directory')
        product=product.parent/'products'/brand
    journal=folder/'production.json'
    if (folder/'production.lock').is_symlink():raise ValueError('Invalid lock')
    with (folder/'production.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            if rework:raise ValueError('Production already running')
            return 0
        report=read(folder/'feedback.json')
        output=folder/'produced'
        if output.resolve()!=output:raise ValueError('Unexpected output link')
        output.mkdir(exist_ok=True)
        log=read(journal) if journal.exists() else {'jobs':{}}
        log.update(paused=report['paused'],checked=report['at'])
        store(journal,log)
        if report['paused']:return 0
        errors=0
        matched=False
        for week,plan in report['weeks'].items():
            for row in plan['rows']:
                variant=row['variant']
                if rework:
                    last=log['jobs'].get(week+'/'+variant,{})
                    if not ((last.get('status')=='held' and last.get('run')==rework) or
                            (last.get('status') in ('failed','rendering') and last.get('rework')==rework)):
                        continue
                    matched=True
                elif row['locked'] or row['original']==row['date']:continue
                entry={'date':row['date'],'revision':plan['revision']}
                if rework:entry['rework']=rework
                else:log['jobs'][week+'/'+variant]=entry
                try:
                    if row['slug'] not in read(product/'autoproduction.json')['stories']:
                        entry.update(status='needs_recipe')
                        continue
                    job=current(product,folder,week,variant,rework=rework)
                    log['jobs'][week+'/'+variant]=entry
                    run=variant+'-'+job['key'][:20]
                    entry.update(status='rendering',run=run,key=job['key'])
                    store(journal,log)
                    if pending(folder,job).exists():
                        finish(product,folder,job)
                    elif not (output/run).exists():
                        from production.engine.__main__ import build
                        args=SimpleNamespace(product=product,variant=variant,week=week,recipe=None,
                                             output=output,supersedes=rework)
                        build(args,job)
                    audit=output/run/'audience.json'
                    if audit.exists():
                        result=read(audit)
                        entry.pop('rework',None)
                        entry.update(status='review' if result['passed'] else 'held',score=result['score'])
                    else:
                        entry.update(status='audit_required')
                        errors+=1
                except Exception as error:
                    errors+=1
                    entry.update(status='failed',error=type(error).__name__)
                    if not background:
                        import traceback
                        traceback.print_exc()
                finally:
                    store(journal,log)
        try:
            from .production_page import write
            write(folder,report,log)
        except (OSError,KeyError,ValueError,TypeError):
            print('Local production preview unavailable')
        if rework and not matched:raise ValueError('Select a current held production run')
        print(json.dumps({'production':log},ensure_ascii=False))
        return 2 if errors else 0
