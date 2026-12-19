"""Rank independent platform samples and export a static, local report."""
import csv
import json
import re
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse
from .collect import read,write,post_url,iso
from .vendor.viral_scout.models import Item,parse_date
from .vendor.viral_scout.db import Store

def domains(url):
    return (urlparse(url).hostname or '').lower().removeprefix('www.')

def candidates(profile,cache,serp):
    out={}
    site=profile.get('site') or ''
    excluded={x.lower().removeprefix('www.') for x in profile.get('excludedDomains',[])}
    own=domains(site if '://' in site else '//'+site)
    for group,data in cache.items():
        if group.split('|')[0]!=profile['market']:continue
        for x in data['items']:
            if profile['name'].casefold() in x['name'].casefold():continue
            k=domains(x.get('domain',''))
            if (own and k==own) or k in excluded:continue
            if not k or k in ('sites.google.com','notion.site','github.com','apps.apple.com','www.apple.com','apple.com'):
                k='app-'+str(x['id'])
            row=out.setdefault(k,dict(name=x['name'],url=x['url'],sources={},entities=[]))
            row['sources'][x['term']]=min(x['position'],row['sources'].get(x['term'],1000))
            if x['entity'] not in row['entities']:row['entities'].append(x['entity'])
    if serp.get('se')=='g_'+profile['market'].lower():
        for r in serp['results']:
            k=domains(r['url'])
            if k in excluded:continue
            if not k or k==own or profile['name'].casefold() in k:continue
            if k not in out and re.search(r'/(blog|news|alternatives|post|articles)/',r['url']):continue
            row=out.setdefault(k,dict(name=k,url=r['url'],sources={},entities=[]))
            row['sources']['Google · '+r['query']]=min(r['position'],row['sources'].get('Google · '+r['query'],1000))
    for domain,r in out.items():
        r['domain']=domain
        r['hits']=len(r['sources'])
        r['best']=min(r['sources'].values())
    return sorted(out.values(),key=lambda r:(-r['hits'],r['best'],r['name']))

def number(v):
    if v is None or v=='':return None
    if not re.fullmatch(r'[0-9]{1,16}',str(v)):raise ValueError('Expected a nonnegative integer count')
    return int(v)

def parse_export(path,brand,creator,measured):
    # OpenOutlier src/metrics.js, COLUMNS and TIKTOK_COLUMNS. No private fields or raw captions stored.
    if not brand or not creator or not measured:raise ValueError('Specify --brand, --creator and --measured')
    if datetime.fromisoformat(measured.replace('Z','+00:00')).tzinfo is None:raise ValueError('Use an ISO timestamp with time zone')
    measured=datetime.fromisoformat(measured.replace('Z','+00:00')).astimezone(timezone.utc).isoformat()
    posts=[]
    with path.open(encoding='utf-8-sig',newline='') as fp:
        reader=csv.DictReader(fp)
        if not {'url','views'}.issubset(reader.fieldnames or []):raise ValueError('Expected OpenOutlier CSV')
        for r in reader:
            if r.get('type','').lower() in ('photo','image','carousel','sidecar','album'):continue
            platform,pid,url=post_url(r['url'])
            if platform=='reels' and '/p/' in url and (r.get('type') or '').lower() not in ('reel','clips','video'):continue
            owner=(r.get('account') or creator).lstrip("'@")
            if owner.casefold()!=creator.lstrip('@').casefold():raise ValueError('Account mismatch')
            if platform=='tiktok' and url.split('/')[3].lstrip('@').casefold()!=owner.casefold():raise ValueError('TikTok creator mismatch')
            posts.append(dict(brand=brand,creator=owner,platform=platform,id=pid,url=url,source=url,
                provider='OpenOutlier CSV',measured=measured,published=(r.get('posted_at') or '')[:10],
                **{k:number(r.get(k)) for k in ('views','likes','comments','shares','saves')}))
    return posts

def build(directory,profile):
    catalog=read(directory/'catalog.json',{})
    serp=read(directory/'serpstat.json',{})
    discovered=candidates(profile,catalog,serp)
    refs=read(directory/'links.json',[])
    sources=read(directory/'live.json',{})
    imported=read(directory/'imports.json',{})
    feeds=read(directory/'profiles.json',{})
    notes=read(directory/'notes.json',{})
    items={}
    def add(r):
        net,pid,url=post_url(r['url'])
        key=net+':'+pid
        if not r.get('brand'):return
        if key in items and items[key]['brand']!=r['brand']:raise ValueError('Conflicting brands for '+key)
        if key in items and items[key].get('measured','')>r.get('measured',''):return
        items[key]=dict(r,id=pid,platform=net,url=url)
    for rows in feeds.values():
        for r in rows:
            if r.get('brand'):add(r)
    for r in refs:
        net,pid,url=post_url(r['url'])
        base=sources.get(net+':'+pid,{})
        if base and base.get('measured','')>r.get('measured',''):
            add({**base,'brand':r['brand'],'creator':r['creator'],'placement':r.get('placement','unknown')})
        else:add(r)
    for r in imported.values():add(r)
    # The monitor never rewrites the production brief or the approved timeline.
    for r in read(directory/'metrics'/'monitor.json',[]):
        net,pid,_=post_url(r['url'])
        old=items.get(net+':'+pid)
        if not old or (r['measured']>str(old.get('measured') or '') and r.get('views') is not None):
            add(r)
    db=Store(directory/'history.sqlite')
    now=db.now
    try:
        for key,r in items.items():
            for name in ('views','comments','likes','shares','saves'):r[name]=number(r.get(name))
            note=notes.get(key,{})
            r['analysis']=note
            r['kind']=note.get('kind','Не размечено')
            r['placement']=r.get('placement','unknown')
            r['likeRate']=round(r['likes']*100/r['views'],3) if r['views'] and r['likes'] is not None else None
            # A cached report run must not create a new observation or a fictitious growth rate.
            if not r.get('measured'):continue
            db.now=r['measured']
            item=Item(platform='instagram' if r['platform']=='reels' else 'tiktok',id=r['id'],url=r['url'],
                       channel=r['creator'],title=r['brand'],views=r['views'],likes=r['likes'],comments=r['comments'],
                       published=parse_date((r.get('published') or '').replace('-','')),found_by=[r['provider']])
            prev=db.previous(item.key)
            if prev and prev[1] is not None and item.views is not None:
                r['change']=item.views-prev[1]
            db.save(item,tracked=True)
        db.now=now
        db.log_run(profile['name'],{'count':len(items)})
    finally:db.db.close()
    videos=sorted(items.values(),key=lambda r:-(r['views'] if r['views'] is not None else -1))
    unverified={r['id']:r for a in feeds.values() for r in a if 'tiktok:'+r['id'] not in items}
    report=dict(accounts=read(directory/'accounts.json',{}),name=profile['name'],market=profile['market'],generated=now,videos=videos,
        discovered=discovered,profileCount=len(feeds),screened=sum(map(len,feeds.values())),
        review=sorted(unverified.values(),key=lambda r:-(r['views'] or 0)),serpCount=len(serp.get('results',[])),
        editorial=read(directory/'editorial.json',{}),status=read(directory/'last-check.json',{}),
        discovery=read(directory/'discovery-status.json',{}),watch=read(directory/'watch-status.json',{}))
    write(directory/'intel.json',report)
    template=Path(__file__).with_name('report.html').read_text()
    data=json.dumps(report,ensure_ascii=False).replace('<',r'\u003c').replace('>',r'\u003e')
    (directory/'report.html').write_text(template.replace('@@INTEL@@',data))
    # A separate research file, never substitute lifetime counters into 72-hour observations.
    fields=['platform','brand','creator','id','views','likes','comments','shares','saves','duration','published','measured','provider','placement','kind','url','source']
    with (directory/'research.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(fields)
        for v in videos:
            w.writerow(["'"+str(v[k]) if str(v.get(k,'')).lstrip().startswith(('+','-','=','@')) else v.get(k) for k in fields])
    return report
