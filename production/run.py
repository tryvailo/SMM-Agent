"""Refresh the shortlist and measured evidence. Keep editorial decisions separate."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from statistics import median

from build import compile_kit, read

HERE=Path(__file__).resolve().parent


def local_ranking(folder):
    profile=read(folder/'product.json')
    data=read(folder/'intel.json')
    if any(data[k]!=profile[k] for k in ('name','market')):
        raise ValueError('Rebuild research for this profile')
    ranking={'tiktok':[],'instagram':[]}
    trends={}
    report=folder/'trends'/'report.json'
    if report.is_file() and not report.is_symlink() and not report.parent.is_symlink():
        snapshot=read(report)
        if (snapshot.get('product')==profile['name'] and snapshot.get('market')==profile['market']
                and snapshot.get('intel_sha256')==hashlib.sha256((folder/'intel.json').read_bytes()).hexdigest()):
            trends={(r['platform'],r['id']):r for r in snapshot['rows'] if r['brand'] and r['score']}
    prioritized=False
    for v in data['videos']:
        if v.get('views') is None or not v.get('measured'): continue
        platform={'tiktok':'tiktok','reels':'instagram'}[v['platform']]
        ranking[platform].append({k:v.get(k) for k in (
            'id','brand','creator','views','url','source','measured','placement')})
        t=trends.get((v['platform'],v['id']))
        if t and t['creator']==v['creator'].lower().lstrip('@') and t['brand']==v['brand']:
            row=ranking[platform][-1]
            row['trend']={'confidence':t['confidence'],'ratio':t['score']['ratio'],'metric':t['metric']}
            if t['confidence']=='matched_72h' and t['score']['ratio']>=1.5 and v.get('placement')=='organic':
                row['matched_lift']=t['score']['ratio']
                prioritized=True
    for rows in ranking.values():
        rows.sort(key=lambda r:(-r.get('matched_lift',0),-r['views'],r['id']))
    out=folder/'production'
    out.mkdir(exist_ok=True)
    (out/'ranking.json').write_text(json.dumps(dict(method='Organic 72h lift · views' if prioritized else 'Local · views',ranking=ranking),indent=2))


def shortlist(folder,top=None):
    out=folder/'production'
    queue=[]
    audit=read(folder/'hook-audit.json').get('records',{}) if (folder/'hook-audit.json').exists() else {}
    reviewed=read(folder/'visuals.json') if (folder/'visuals.json').exists() else {}
    for platform,rows in read(out/'ranking.json')['ranking'].items():
        for rank,row in enumerate(rows[:top],1):
            key=row['id']
            signals=out/'signals'/(key+'.json')
            entry=dict(platform=platform,rank=rank,id=key,url=row['url'],views=row['views'],
                       reviewed=key in reviewed,scan=signals.exists())
            if 'trend' in row:entry['trend']=row['trend']
            if key in audit:
                entry.update(hook_level=audit[key]['level'],hook_visible=audit[key]['visual'])
            if entry['scan']:
                s=read(signals)
                dense=median(t['words'] for t in s['ocr'])>=10
                entry['candidate']='text_reaction' if dense and not s['change_seconds'] else (
                    'moving_camera_or_edit' if s['change_seconds'] else 'stable_composition')
                entry['inspect_seconds']=[0,*s['change_seconds'],round((s['frames']-1)/s['fps'],2)]
            queue.append(entry)
    (out/'shortlist.json').write_text(json.dumps(queue,indent=2,ensure_ascii=False))
    return queue


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('product',type=Path)
    p.add_argument('--media',type=Path)
    p.add_argument('--sheets',type=Path)
    p.add_argument('--top',type=int,default=None,help='Limit posts per platform (default: entire ranking)')
    p.add_argument('--shortlist-only',action='store_true',help='Keep existing briefs and campaign files intact')
    group=p.add_mutually_exclusive_group()
    group.add_argument('--local',action='store_true',help='Rank the local intel snapshot without MCP')
    group.add_argument('--cached',action='store_true',help='Keep existing MCP snapshot')
    args=p.parse_args()
    if args.top is not None and args.top<1:
        p.error('Positive shortlist size required')
    if args.local:
        local_ranking(args.product)
    elif not args.cached:
        subprocess.run(['node',str(HERE/'openoutlier.mjs'),str(args.product)],check=True)
    if args.media:
        cmd=[sys.executable,str(HERE/'frames.py'),str(args.product),str(args.media)]
        if args.sheets:
            cmd+=['--sheets',str(args.sheets)]
        subprocess.run(cmd,check=True)
    queue=shortlist(args.product,args.top)
    print('Selected:',len(queue),'without visible frames:',sum(not (q['reviewed'] or q.get('hook_visible')) for q in queue))
    if args.shortlist_only:sys.exit(0)
    if (args.product/'direction.json').exists():
        compile_kit(args.product)
    else:
        print('Shortlist ready. Codex review required for visuals.json and direction.json.')
