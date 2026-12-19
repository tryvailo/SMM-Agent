"""Public metadata only. No accounts, browser profiles, paid calls or media downloads."""
import json
import re
import subprocess
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from pathlib import Path

def iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def read(path,default=None):
    return json.loads(path.read_text()) if path.exists() else default

def write(path,obj):
    tmp=path.with_suffix(path.suffix+'.new')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(path)

def post_url(url):
    for name,exp in [('tiktok',r'https://(?:www\.)?tiktok\.com/@([\w.-]+)/video/([0-9]{12,24})/?'),
                     ('reels',r'https://(?:www\.)?instagram\.com/(reel|p)/([A-Za-z0-9_-]{5,30})/?')]:
        m=re.fullmatch(exp,url.split('?')[0],re.ASCII)
        if m:
            return name,m[2],m[0]
    raise ValueError('Expected a public TikTok video or Instagram post permalink')

def refresh(url):
    platform,pid,url=post_url(url)
    keys={'id':'id','views':'view_count','likes':'like_count','comments':'comment_count',
          'shares':'repost_count','duration':'duration','published':'upload_date','creator':'uploader_id'}
    fmt='{'+','.join('"%s":%%(%s)j'%(k,v) for k,v in keys.items())+'}'
    proc=subprocess.run(['yt-dlp','--ignore-config','--no-cache-dir','--no-playlist','--skip-download',
        '--socket-timeout','9','--retries','0','--extractor-retries','0','--no-warnings',
        '--print',fmt,'--',url],capture_output=True,text=True,timeout=28)
    if proc.returncode:
        raise ValueError('login_or_rate_limit' if re.search(r'login|rate.limit',proc.stderr,re.I) else 'unavailable')
    item=json.loads(proc.stdout)
    if str(item.get('id'))!=pid:raise ValueError('unexpected_id')
    if type(item.get('views')) is not int:raise ValueError('no_public_views')
    if item.get('published') and re.fullmatch(r'\d{8}',item['published']):
        item['published']=datetime.strptime(item['published'],'%Y%m%d').date().isoformat()
    return dict(item,platform=platform,url=url,measured=iso(),provider='yt-dlp',source=url)

def fetch_posts(directory,refs,limit):
    path=directory/'live.json'
    live=read(path,{})
    errors=[]
    blocked=set()
    for r in refs[:limit]:
        platform,pid,url=post_url(r['url'])
        if platform in blocked:continue
        try:
            post=refresh(url)
            live[platform+':'+pid]=post
            write(path,live)
        except (ValueError,subprocess.SubprocessError,OSError) as exc:
            code=str(exc) if str(exc) in ('login_or_rate_limit','unavailable','no_public_views','unexpected_id') else 'source_error'
            errors.append({'url':url,'reason':code})
            if code=='login_or_rate_limit':blocked.add(platform)
        time.sleep(1.2)
    write(directory/'last-check.json',dict(checked=iso(),errors=errors,blocked=sorted(blocked)))

def search_store(term,market,entity):
    if not re.fullmatch('[a-zA-Z]{2}',market) or entity not in ('software','macSoftware'):
        raise ValueError('Unsupported market or entity')
    endpoint='https://itunes.apple.com/search?'+urlencode(dict(term=term,entity=entity,country=market.lower(),limit=50))
    res=subprocess.run(['curl','-q','-fsS','--max-time','20',endpoint],capture_output=True,timeout=25,check=True)
    return [dict(id=item['trackId'],name=item['trackName'],url=item['trackViewUrl'],entity=entity,
                 term=term,position=i,genre=item.get('primaryGenreName'),reviews=item.get('userRatingCount'),
                 domain=item.get('sellerUrl','')) for i,item in enumerate(json.loads(res.stdout)['results'],1)]

def discover(directory,profile,conf):
    market=profile['market']
    cache=read(directory/'catalog.json',{})
    errors=[]
    for entry in conf.get('searches',[])[:8]:
        term,entity=entry['term'],entry['entity']
        try:
            results=search_store(term,market,entity)
            cache[market+'|'+entity+'|'+term]=dict(checked=iso(),items=results)
        except (ValueError,OSError,KeyError,subprocess.SubprocessError):
            errors.append(term)
        time.sleep(2)
    write(directory/'catalog.json',cache)
    write(directory/'discovery-status.json',{'checked':iso(),'errors':errors})
