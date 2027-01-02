"""One-off keyword discovery. Keep search leads separate from verified competitors."""
import argparse
from collections import Counter
import json
import os
import sys
from pathlib import Path
import re
import subprocess
import time
import fcntl
from functools import partial
from . import selection, performance
from .selection import normalize
from datetime import datetime, timezone, timedelta
from .keyword_pages import search, Results
from .__main__ import save, offline

from ci.collect import post_url
from ops.watch_feed import fetch, FeedError, HANDLE
from .collect import account, bounds, read, collect
from .hooks import query_terms
from .score import rank

PLATFORMS=('tiktok','reels')
# Missing Instagram counters must occupy a place in the creator's history.
profile_feed=partial(fetch,include_hidden=True)


def matches(text, terms):
    normalized=' '+normalize(text)+' '
    tags={normalize(t).replace(' ','') for t in re.findall(r'#([\w]+)',text)}
    found=[]
    for term in terms:
        key=normalize(term)
        if key and ((not term.startswith('#') and ' '+key+' ' in normalized) or key.replace(' ','') in tags):
            found.append(term)
    return found


def phrases(folder,queries):
    data=query_terms(folder)
    extra=[x.get('term') for x in read(folder/'discovery.json',{}).get('searches',[])]
    terms=list(dict.fromkeys(list(data)+extra+[t for ts in data.values() for t in ts]))
    if queries:
        terms=queries
    unique={}
    for term in terms:
        if isinstance(term,str) and len(term)<=90 and normalize(term):
            unique.setdefault((term.strip().startswith('#'),normalize(term)),term.strip())
    return list(unique.values())[:80]


def targets(folder,platform,terms,known):
    """Publisher domains are hints for account names only. Never visit the domains."""
    config=read(folder/'trend-sources.json',{})
    intel=read(folder/'intel.json',{})
    profile=read(folder/'product.json')
    if intel and any(intel.get(k)!=profile[k] for k in ('name','market')):
        raise ValueError('Wrong product snapshot')
    seen=set()
    def candidate(handle,selected=False):
        handle=handle.lower().lstrip('@')
        if (HANDLE.fullmatch(handle) and '..' not in handle and not handle.startswith('.')
                and handle not in seen and (selected or (platform,handle) not in known)):
            seen.add(handle)
            return handle
    for item in config.get('searchProfiles',[]):
        net,handle=account(item)
        if net==platform and candidate(handle,selected=True):
            yield handle,'selected profile'
    for item in intel.get('discovered',[]):
        domain=item.get('domain','').lower()
        if not re.fullmatch('[a-z0-9-]+[.][a-z]{2,12}',domain) or domain in profile.get('excludedDomains',[]):
            continue
        if not matches(' '.join([item.get('name',''),*item.get('sources',{})]),terms):
            continue
        handle=candidate(domain)
        if handle:
            yield handle,'publisher name hint'
    for brand in profile.get('competitors',[]):
        handle=candidate(normalize(brand).replace(' ',''))
        if handle:
            yield handle,'competitor name hint'


def lookup(net,handle,request=profile_feed):
    rows=[]
    for raw in request(net,handle):
        platform,code,url=post_url(raw['url'])
        if platform!=net or raw.get('id')!=code or (net=='tiktok' and '/@'+handle+'/' not in url.lower()):
            continue
        rows.append(dict(platform=net,creator=handle,url=url,id=code,caption=str(raw.get('caption') or '')[:1800],
                         likes=raw.get('likes'),comments=raw.get('comments'),shares=raw.get('shares'),
                         views=raw.get('views'),published=raw.get('published'),
                         measured=datetime.now(timezone.utc).isoformat(timespec='seconds'),provider='public profile'))
    return rows


def check_profiles(net,handles,limit,request=profile_feed,pause=time.sleep):
    rows,checks=[],[]
    for handle,origin in handles:
        if len(checks)>=limit:
            break
        if checks:
            pause(1.5)
        try:
            batch=lookup(net,handle,request)
            rows.extend(batch)
            status='ok' if batch else 'empty'
        except FeedError as err:
            status=str(err)
        except (OSError,TypeError,KeyError,ValueError,subprocess.SubprocessError):
            status='unavailable'
        checks.append(dict(platform=net,creator=handle,source=origin,state=status))
        if status=='restricted':
            break
    return rows,checks


def public_scan(folder,nets,terms,known,limit,blocked,find=search,request=profile_feed,pause=time.sleep,saved=(),ordered=None):
    rows,checks=[],[]
    for net in nets:
        if net in blocked:
            checks.append(dict(platform=net,state='paused',source='cooldown'))
            continue
        handles={}
        restricted=False
        for query in (ordered[net] if ordered else terms)[:3]:
            try:
                cards=find(net,query)
                state='ok' if cards else 'no_public_cards'
                for card in cards:
                    rows.append(dict(card,provider='public search',measured=datetime.now(timezone.utc).isoformat(timespec='seconds')))
                    if matches(card['caption'],terms) and (net,card['creator']) not in known:
                        handles[card['creator']]='keyword result'
            except FeedError as err:
                state=str(err)
            except (ValueError,OSError,subprocess.SubprocessError):
                state='unavailable'
            checks.append(dict(platform=net,query=query,source='search',state=state))
            if state=='restricted':
                restricted=True
                break
            pause(1.5)
        if restricted:
            continue
        for item in saved:
            if (item['platform']==net and (net,item['creator']) not in known
                    and matches(item['caption'],terms)):
                handles.setdefault(item['creator'],'saved result')
        for name,origin in targets(folder,net,terms,known):
            handles.setdefault(name,origin)
        feed,attempts=check_profiles(net,handles.items(),limit,request,pause)
        rows.extend(feed)
        checks.extend(attempts)
    return rows,checks


def sponsored(text):
    return bool(re.search(r'(?i)#(?:ad|sponsored)\b|paid partnership',text))


def validate(row,now):
    net,pid,url=post_url(row['url'])
    platform,handle=account(dict(row,platform=row.get('platform',net)))
    if (not HANDLE.fullmatch(handle) or handle.startswith('.') or '..' in handle or platform!=net or str(row.get('id',pid))!=pid
            or (net=='tiktok' and '/@'+handle+'/' not in url.lower())
            or (net=='reels' and '/reel/' not in url)):
        raise ValueError('Invalid discovery post identity')
    coauthor=row.get('coauthor')
    if coauthor is not None and (net!='reels' or not isinstance(coauthor,str)
                                 or not HANDLE.fullmatch(coauthor) or coauthor==handle):
        raise ValueError('Invalid Instagram coauthor')
    engagement={k:row.get(k) for k in ('likes','comments','shares')}
    if any(v is not None and (type(v) is not int or v<0 or not row.get('measured')) for v in engagement.values()):
        raise ValueError('Invalid engagement count or missing measurement date')
    margins={k+'_margin':row.get(k+'_margin',0) for k in ('views','likes')}
    if any(type(v) is not int or v<0 for v in margins.values()):
        raise ValueError('Invalid counter rounding margin')
    views=row.get('views')
    measured=row.get('measured')
    for date in [measured,row.get('published')]:
        if date is not None and (not isinstance(date,str) or not date):
            raise ValueError('Use ISO dates')
    if views is not None and (type(views)!=int or views<0 or not measured):
        raise ValueError('A view count requires a measurement date')
    start,_=bounds(row.get('published'))
    seen,_=bounds(measured)
    if (seen and seen>now) or (start and start>(seen or now)):
        raise ValueError('Invalid discovery timestamp')
    caption=str(row.get('caption') or '')[:1800]
    paid=row.get('placement')=='paid' or sponsored(caption)
    return dict(platform=net,creator=handle,id=pid,url=url,views=views,measured=measured,coauthor=coauthor,**engagement,**margins,
                published=row.get('published'),caption=caption,
                provider=row.get('provider','local search'),placement='paid' if paid else ('partner' if row.get('placement')=='partner' else 'unknown'))


def local_rows(folder,now):
    result=[]
    for net in PLATFORMS:
        path=folder/('search-'+net+'.html')
        if path.exists():
            if path.is_symlink() or path.stat().st_size>12000000:
                raise ValueError('Use a local results page of at most 12 MB')
            parser=Results(net)
            parser.feed(path.read_text(encoding='utf8'))
            for r in parser.extract():
                # The file timestamp is not a verified observation time.
                result.append(dict(r,views=None,provider='saved search'))
    for row in read(folder/'search-results.json',[]):
        result.append(dict(row,provider='local search'))
    return [validate(r,now) for r in result]


def classify(text,terms,related):
    hits=matches(text,terms)
    close=matches(text,related)
    if any(len(normalize(t).split())>=2 or t.startswith('#') for t in hits):
        return 'topic',hits
    return ('adjacent',hits+close) if hits or close else ('unmatched',[])


def summarize(folder,rows,terms,related,nets,now,library=None,*,blocked=None,days=30):
    texts={}
    original,_=collect(folder,library,now,text_index=texts)
    known={(p['platform'],p['id']) for p in original}
    accounts={(p['platform'],p['creator']) for p in original}
    scoped=[r for r in rows if r['platform'] in nets]
    # A keyword results page is a selected sample. Only complete profile feeds
    # or already scoped local history may supply the denominator.
    full=[r for r in scoped if r['provider']=='public profile']
    paid_ids={(r['platform'],r['id']) for r in scoped if r['placement']=='paid'}
    baseline,_=collect(folder,library,now,full)
    for post in baseline:
        key=post['platform'],post['id']
        if key in paid_ids or sponsored(texts.get(key,('',''))[1]):
            post['placement']='paid'
    ranked={(r['platform'],r['id']):r for r in rank(baseline)}
    index={}
    counts=Counter(code for _,code in ranked)
    audits=read(folder/'hook-audit.json',{}).get('records',{})
    for r in ranked.values():
        if r['platform'] not in nets or r['type']!='video':
            continue
        a=audits.get(r['platform']+':'+r['id'], audits.get(r['id']) if counts[r['id']]==1 else None)
        key=r['platform'],r['id']
        if key not in known:
            continue
        source,text=texts.get(key,('',''))
        if a and account(a)==(r['platform'],r['creator']):
            source='audit'
            parts=[text,*(str(a.get(f) or '') for f in ('caption','kind','scene'))]
            text=' '.join(dict.fromkeys(parts)).strip()
        if text:
            index[key]=dict(r,caption=text,provider='local '+source,views=r['latest'])
    for r in scoped:
        key=r['platform'],r['id']
        previous=index.get(key)
        reference=ranked.get(key)
        if any(x and x['creator']!=r['creator'] for x in (previous,reference)):
            raise ValueError('Conflicting discovery author')
        if previous:
            caption=previous['caption']
            if r['caption'] and r['caption'] not in caption:
                caption=(r['caption']+' '+caption)[:2000]
            if not r.get('published'):
                r=dict(r,published=previous.get('published'))
            if (r['views'] is None and previous.get('views') is not None) or (r.get('measured') and previous.get('measured') and
                    bounds(previous['measured'])[0]>bounds(r.get('measured'))[0]):
                r=previous
            if previous.get('placement')=='paid' or key in paid_ids:
                r=dict(r,placement='paid')
            r=dict(r,caption=caption)
        index[key]=r
    hits=[]
    for key,r in index.items():
        matched=ranked.get(key,{})
        paid=(r.get('placement')=='paid' or matched.get('placement')=='paid' or
              sponsored(r['caption']) or key in paid_ids)
        if paid and blocked is not None:
            blocked.add(key)
        category,found=classify(r['caption'],terms,related)
        if not found:
            continue
        start,_=bounds(r.get('published'))
        age=(now-start).total_seconds()/86400 if start else None
        period='7d' if age is not None and age<=7 else '30d' if age is not None and age<=30 else '90d' if age is not None and age<=days else 'older' if start else 'undated'
        score=matched.get('score') if not paid else None
        hits.append(dict(platform=r['platform'],creator=r['creator'],url=r['url'],id=r['id'],
                         published=r.get('published'),period=period,source=r['provider'],
                         excerpt=r['caption'][:180],terms=found,category=category,
                         views=matched.get('latest') if score else r.get('views'),measured=matched.get('measured') if score else r.get('measured'),
                         new=key not in known,new_author=(r['platform'],r['creator']) not in accounts,
                         brand=matched.get('brand'),score=score,baseline_ids=matched.get('baseline_ids',[]),
                         reason='paid' if paid else matched.get('reason','needs profile'),
                         confidence=matched.get('confidence') if score else None,
                         outlier=bool(score and score['ratio']>=1.5)))
    hits.sort(key=lambda h:(h['period'] in ('7d','30d','90d'),h['outlier'],h['category']=='topic',
                            (h['score'] or {}).get('ratio',0),h['published'] or ''),reverse=True)
    return hits,len(index)


def run(folder,queries=(),channel=None,public=False,limit=8,library=None,*,scope='default',
        review=None,decision=None,reason=None,cue=None,days=30):
    if type(days) is not int or days not in (30,90):
        raise ValueError('Choose a 30 or 90 day window')
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}',scope):
        raise ValueError('Use a short lowercase discovery scope')
    editing=any(v is not None for v in (review,decision,reason,cue))
    if editing and (not review or not decision or queries or channel or public or library or limit!=8 or days!=30):
        raise ValueError('Review the last search separately with --review and --decision')
    if (folder/'product.json').is_symlink():
        raise ValueError('Unexpected product link')
    with (folder/'product.json').open('rb') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        return generate(folder,queries,channel,public,limit,library,scope,review,decision,reason,cue,days)


def generate(folder,queries,channel,public,limit,library,scope,review,decision,reason,cue,days):
    profile=read(folder/'product.json')
    if not profile.get('name') or profile.get('demo'):
        raise ValueError('Choose a real product workspace')
    identity={k:profile[k] for k in ('name','market')}
    nets=[channel] if channel else list(PLATFORMS)
    root=folder/'trends'/'discovery'
    if root.resolve()!=root:
        raise ValueError('Unexpected discovery link')
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    output=root if scope=='default' else root/'reviews'/scope
    if output.resolve()!=output:
        raise ValueError('Unexpected review link')
    output.mkdir(parents=True,exist_ok=True,mode=0o700)
    memory=selection.load(output/'memory.json',identity,scope)
    if review:
        report=read(output/'report.json',{})
        if report.get('profile')!=identity or report.get('selection',{}).get('scope')!=scope:
            raise ValueError('Run discovery for this product and scope before reviewing')
        for row in report['hits']:
            if tuple(post_url(row['url']))!=(row['platform'],row['id'],row['url']):
                raise ValueError('Invalid discovery link')
        for row in report.get('performance',{}).get('shortlist',[]) + report.get('performance',{}).get('held',[]):
            net,code,url=post_url(row['url'])
            if row['url']!=url or row['key']!=net+':'+code:
                raise ValueError('Invalid performance link')
            for peer in row.get('baseline',[]):
                network,_,canonical=post_url(peer['url'])
                if network!=net or peer['url']!=canonical:
                    raise ValueError('Invalid baseline link')
        selection.decide(memory,report,review,decision,reason,cue,datetime.now(timezone.utc))
        return write_report(output,memory,report)
    terms=phrases(folder,queries)
    if not terms:
        raise ValueError('Supply a keyword or product topics')
    related=[] if queries else read(folder/'trend-sources.json',{}).get('relatedTerms',[])
    if not isinstance(related,list) or not all(isinstance(t,str) for t in related):
        raise ValueError('relatedTerms must be a list of phrases')
    history=selection.yield_by_term(memory)
    ordered=selection.order_queries(terms,nets,[] if queries else history)
    cache=read(root/'snapshot.json',dict(profile=identity,rows=[],checks=[],paused={}))
    if cache['profile']!=identity:
        raise ValueError('Product changed. Use a separate workspace')
    now=datetime.now(timezone.utc)
    inputs=local_rows(folder,now)
    previous=[validate(row,now) for row in cache['rows']]
    base,_=collect(folder,library,now)
    known={(r['platform'],r['creator']) for r in base}
    if public:
        paused={k:v for k,v in cache['paused'].items() if bounds(v)[0]>now}
        fetched,checks=public_scan(folder,nets,terms,known,limit,paused,saved=inputs,ordered=ordered,
                                   request=partial(profile_feed,depth=130 if days==90 else 40))
        now=datetime.now(timezone.utc)
        for check in checks:
            if check['state']=='restricted':
                paused[check['platform']]=(now+timedelta(hours=24)).isoformat()
        # Keep one observation per post and source. Repeated searches never build a timeline.
        unique={(r['platform'],r['id'],r['provider']):r for r in previous}
        for item in fetched:
            row=validate(item,now)
            key=row['platform'],row['id'],row['provider']
            prior=unique.get(key)
            if prior and prior['creator']!=row['creator']:
                raise ValueError('Conflicting discovery author')
            if prior and prior['placement']=='paid':
                row['placement']='paid'
            if prior and not row['caption']:
                row['caption']=prior['caption']
            unique[key]=row
        previous=list(unique.values())
        attempted={r['platform'] for r in checks if r['state']!='paused'}
        if attempted:
            checks=[r for r in cache['checks'] if r['platform'] not in attempted]+[
                r for r in checks if r['platform'] in attempted]
            cache=dict(profile=identity,rows=previous,checks=checks,paused=paused,at=now.isoformat())
        save(root/'snapshot.json',cache)
    # A scoped profile sample replaces cached feeds for the same accounts.
    # Never build the reference median from hand-picked search cards.
    sample=read(output/'profile-sample.json',dict(profile=identity,rows=[]))
    if sample['profile']!=identity:
        raise ValueError('Wrong product profile sample')
    supplied=[]
    for row in sample['rows']:
        if row.get('type','video')!='video' or row.get('provider')!='public profile':
            raise ValueError('Supply video profile feeds only')
        supplied.append(validate(row,now))
    peers={(r['platform'],r['creator']) for r in supplied}
    feeds=supplied+[r for r in previous if (r['platform'],r['creator']) not in peers]
    paid={(r['platform'],r['id']) for r in previous if r['placement']=='paid'}
    # A collaboration appears in both grids. Preserve the original author
    # in the keyword library and use grid membership only for profile medians.
    authors={(r['platform'],r['id']):r['creator'] for r in base}
    def indexed_author(r):
        author=authors.get((r['platform'],r['id']))
        return dict(r,creator=author) if author and author==r.get('coauthor') else r
    hits,n=summarize(folder,[indexed_author(r) for r in feeds]+inputs,terms,related,nets,now,library,
                     blocked=paid,days=days)
    eligible={(r['platform'],r['id']) for r in hits}
    if not queries:
        eligible.update((r['platform'],r['id']) for r in feeds if r['provider']=='public profile')
    verified=[dict(r,placement='paid') if (r['platform'],r['id']) in paid else r for r in feeds]
    evidence=performance.screen(verified,now,nets,eligible,read(folder/'trend-sources.json',{}).get('performance'),days=days)

    summary=dict(searchable=n,matches=len(hits),additional=sum(r['new'] for r in hits),
                 additional_authors=len({(r['platform'],r['creator']) for r in hits if r['new_author']}),
                 week=sum(r['period']=='7d' for r in hits),month=sum(r['period'] in ('7d','30d') for r in hits),
                 window_days=days,window_matches=sum(r['period'] in ('7d','30d','90d') for r in hits),
                 topic_outliers=sum(r['category']=='topic' and r['outlier'] and r['period'] in ('7d','30d','90d') for r in hits),
                 adjacent_outliers=sum(r['category']=='adjacent' and r['outlier'] and r['period'] in ('7d','30d','90d') for r in hits))
    existing={(b['platform'],b['id']) for b in base}
    coverage={}
    for net in nets:
        selected=[r for r in hits if r['platform']==net]
        leads=[r for r in feeds+inputs if r['platform']==net and (net,r['id']) not in existing]
        coverage[net]=dict(additional_posts=len({r['id'] for r in leads}),
                           additional_profiles=len({r['creator'] for r in leads if (net,r['creator']) not in known}),
                           matches=len(selected),additional_matches=sum(r['new'] for r in selected),
                           week=sum(r['period']=='7d' for r in selected),
                           window_matches=sum(r['period'] in ('7d','30d','90d') for r in selected),
                           month=sum(r['period'] in ('7d','30d') for r in selected))
    report=dict(profile=identity,coverage=coverage,paused=cache['paused'],as_of=now.date().isoformat(),last_public=cache.get('at'),
                terms=terms,related=related,channels=nets,checks=cache['checks'],summary=summary,hits=hits)
    report['performance']=evidence
    report['query_order']=ordered
    selection.remember(memory,report)
    return write_report(output,memory,report)


def write_report(output,memory,report):
    from .discovery_page import render
    result=selection.project(memory,report)
    report['selection']=result
    html=render(report)
    save(output/'memory.json',memory)
    save(output/'blind-review.json',selection.blind_packet(report))
    if 'performance' in report:
        save(output/'shortlist.json',dict(profile=report['profile'],scope=memory['scope'],**report['performance']))
    save(output/'report.json',report)
    save(output/'index.html',html)
    return dict(report=str(output/'index.html'),breakouts=len(report.get('performance',{}).get('shortlist',[])),
                shortlist=str(output/'shortlist.json') if 'performance' in report else None,
                blind_review=str(output/'blind-review.json'),
                memory=str(output/'memory.json'),scope=memory['scope'],decisions=len(result['decisions']),
                pending=len(result['queue']),**report['summary'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--query',action='append',default=[])
    parser.add_argument('--channel',choices=PLATFORMS)
    parser.add_argument('--library',type=Path)
    parser.add_argument('--public',action='store_true')
    parser.add_argument('--limit',type=int,choices=range(1,17),default=8)
    parser.add_argument('--days',type=int,choices=(30,90),default=30)
    parser.add_argument('--scope',default='default')
    parser.add_argument('--review')
    parser.add_argument('--decision',choices=('yes','no','reset'))
    parser.add_argument('--reason')
    parser.add_argument('--cue')
    args=parser.parse_args()
    if not args.public:
        sys.addaudithook(offline)
    os.umask(0o077)
    print(json.dumps(run(args.folder.resolve(),args.query,args.channel,args.public,args.limit,args.library,
                         days=args.days,scope=args.scope,review=args.review,decision=args.decision,reason=args.reason,cue=args.cue),indent=2))
