import argparse
from pathlib import Path
from .collect import read,write,discover,fetch_posts
from .report import build,parse_export
from .watch import collect,find_accounts

def main():
    ap=argparse.ArgumentParser(description='SMM Agent · Competitor Intelligence')
    ap.add_argument('directory',type=Path,help='Directory with product.json')
    ap.add_argument('--discover',action='store_true',help='Search the public Apple catalog')
    ap.add_argument('--watch',action='store_true',help='Inspect configured TikTok creator profiles')
    ap.add_argument('--refresh',action='store_true',help='Refresh public counters on configured links')
    ap.add_argument('--limit',type=int,default=25)
    ap.add_argument('--openoutlier',type=Path)
    for f in ['brand','creator','measured']:ap.add_argument('--'+f)
    opt=ap.parse_args()
    d=opt.directory
    profile=read(d/'product.json')
    if not profile:ap.error('Missing product.json')
    cfg=read(d/'discovery.json',{})
    if opt.openoutlier:
        rows=parse_export(opt.openoutlier,opt.brand,opt.creator,opt.measured)
        cache=read(d/'imports.json',{})
        for r in rows:
            key=r['platform']+':'+r['id']
            if key in cache and cache[key]['brand']!=r['brand']:ap.error('Existing post belongs to another brand')
            if cache.get(key,{}).get('measured','')<=r['measured']:cache[key]=r
        write(d/'imports.json',cache)
    if opt.discover:
        discover(d,profile,cfg)
        find_accounts(d,cfg)
    if opt.watch:collect(d,cfg)
    if opt.refresh:fetch_posts(d,read(d/'links.json',[]),min(100,max(1,opt.limit)))
    summary=build(d,profile)
    print(d/'report.html',len(summary['discovered']),'candidates,',len(summary['videos']),'posts,',len(summary['review']),'pending')
    for key in ('status','discovery','watch'):
        if summary[key].get('errors'):print(key,len(summary[key]['errors']),'unavailable, see status file')
if __name__=='__main__':main()
