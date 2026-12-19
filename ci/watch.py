"""Inspect a bounded public TikTok feed. Only explicitly matching posts enter the brand list."""
import json, re, subprocess, time
from .collect import read,write,iso

def match(text,terms):
    return any(re.search(r'(?<!\w)'+re.escape(t.strip())+r'(?!\w)', text, re.I)
               for t in terms if t.strip())

def feed(handle,limit=20):
    if not re.fullmatch('[A-Za-z0-9_.]{2,32}',handle):raise ValueError('Invalid account')
    fmt='{"id":%(id)j,"title":%(description)j,"views":%(view_count)j,"likes":%(like_count)j,"comments":%(comment_count)j,"published":%(upload_date)j,"duration":%(duration)j}'
    res=subprocess.run(['yt-dlp','--ignore-config','--no-cache-dir','--no-warnings','--skip-download',
        '--flat-playlist','--playlist-end',str(min(30,max(1,limit))),'--retries','0','--socket-timeout','8',
        '--extractor-retries','0','--print',fmt,'--','https://www.tiktok.com/@'+handle],
        capture_output=True,text=True,timeout=38,check=True)
    for line in res.stdout.splitlines():
        row=json.loads(line)
        if not re.fullmatch('[0-9]{12,24}',str(row.get('id'))):continue
        url='https://www.tiktok.com/@'+handle+'/video/'+row['id']
        date=row.get('published') or ''
        if re.fullmatch('[0-9]{8}',date):date=date[:4]+'-'+date[4:6]+'-'+date[6:]
        yield dict(row,creator=handle,url=url,source=url,provider='yt-dlp · профиль',
                   measured=iso(),published=date,platform='tiktok')

def collect(directory,conf):
    previous=read(directory/"profiles.json",{})
    state={}
    failed=[]
    discovered=[dict(creator=url.split('@')[-1],brand=row['brand'],official=True)
                for row in read(directory/'accounts.json',{}).values()
                for url in row['links'] if 'tiktok.com/@' in url]
    for w in (discovered+conf.get('watch',[]))[:16]:
        handle=w['creator']
        try:
            raw=list(feed(handle,conf.get('depth',20)))
            if not raw:raise ValueError('Empty profile')
            results=[]
            for r in raw:
                text=r.pop('title') or ''
                r['brand']=w['brand'] if w.get('official') or match(text,w.get('terms',[])) else None
                r['official']=bool(w.get('official'))
                r['cue']=text.split('#')[0].strip()[:75]
                results.append(r)
            state[handle]=results
        except (ValueError,subprocess.SubprocessError,OSError):
            failed.append(handle)
            if handle in previous:state[handle]=previous[handle]
        time.sleep(1.5)
    write(directory/'profiles.json',state)
    write(directory/'watch-status.json',{'checked':iso(),'errors':failed})

def find_accounts(directory,conf):
    """Only sites explicitly approved in the local config. Don't follow redirects from page links."""
    from html import unescape
    accounts={}
    for row in conf.get('sites',[])[:12]:
        host=row['host']
        if not re.fullmatch(r'(?:[a-z0-9-]+\.)+[a-z]{2,20}',host) or host.endswith(('.local','.internal','.localhost')):
            raise ValueError('Bad origin')
        source='https://'+host+'/'
        try:
            page=subprocess.run(['curl','-q','-fsS','--max-time','14','--max-filesize','5000000','--proto','=https',source],
                                capture_output=True,timeout=16,check=True).stdout.decode(errors='ignore')
        except (OSError,subprocess.SubprocessError):
            accounts[host]=dict(source=source,brand=row['brand'],links=[],failed=True)
            continue
        links=set(re.findall(r'https://(?:www\.)?(?:instagram\.com/[A-Za-z0-9_.]+|tiktok\.com/@[A-Za-z0-9_.]+)',unescape(page)))
        accounts[host]=dict(source=source,brand=row['brand'],links=sorted(x for x in links if x.split('/')[-1] not in ('p','reel','reels','stories','explore','share')))
    write(directory/'accounts.json',accounts)
    return accounts
