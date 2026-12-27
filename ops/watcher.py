"""Install a narrowly scoped public reader without changing daily metrics or production."""
import argparse
import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

from . import schedule
from .monitor import sources
from .watch_feed import HANDLE
from .watch_worker import tick, key
from trends.collect import read, account


def settings(product):
    profile=read(product/'product.json')
    if not profile.get('name') or profile.get('demo'):
        raise ValueError('Select a real product')
    for name in ('accounts.json','discovery.json'):
        if (product/name).is_symlink():
            raise ValueError('Unexpected source link')
    tasks={(n,h.lower()):r for (n,h),r in sources(product).items()}
    for row in read(product/'trend-sources.json',{}).get('accounts',[]):
        if row.get('brand'):
            tasks[account(row)]=row
    targets=[]
    for (net,handle),row in tasks.items():
        terms=row.get('terms',[])
        official=row.get('official') is True
        if not HANDLE.fullmatch(handle) or handle in ('.','..') or not row.get('brand'):
            raise ValueError('Invalid watch target')
        if not isinstance(terms,list) or not all(isinstance(t,str) and t.strip() for t in terms):
            raise ValueError('Invalid mention rules')
        if not official and not terms:
            raise ValueError('Provide creator mention terms or mark a verified brand account official')
        targets.append(dict(platform=net,creator=handle,brand=row['brand'],official=official,terms=terms))
    if not targets:
        raise ValueError('Choose public profiles in discovery.json or trend-sources.json')
    intel=read(product/'intel.json',{})
    if intel and any(intel.get(k)!=profile.get(k) for k in ('name','market')):
        raise ValueError('Rebuild research for this product')
    metrics=product/'metrics'
    if metrics.is_symlink() and metrics.resolve()!=schedule.runtime(product)/'input/metrics':
        raise ValueError('Unexpected metrics link')
    known={}
    rows=[p for group in read(product/'profiles.json',{}).values() for p in group]
    for row in rows+intel.get('videos',[])+read(metrics/'monitor.json',[]):
        net,handle=account(row)
        if (net,handle) not in tasks or not row.get('id'):
            continue
        item={k:row.get(k) for k in ('measured','views','brand','placement','published','provider')}
        item.update(platform=net,creator=handle,id=str(row['id']))
        known[key(item)]=item
    return dict(product=profile['name'],market=profile.get('market',''),targets=targets,known=known)


def sync(product,root,notify=False):
    config=dict(settings(product),notify=notify)
    if root.resolve()!=root:
        raise ValueError('Unexpected runtime link')
    previous=read(root/'config.json',{})
    if previous and any(previous.get(k)!=config[k] for k in ('product','market')):
        raise ValueError('Use a new workspace for a different product')
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    if any(t['platform']=='tiktok' for t in config['targets']) and not shutil.which('yt-dlp'):
        raise ValueError('Install yt-dlp locally to watch TikTok')
    code=Path(__file__).resolve().parents[1]
    for pkg,names in [('ci',['__init__','watch','collect']),
                      ('trends',['__init__','alerts']),
                      ('ops',['__init__','watch_worker','watch_page','watch_feed'])]:
        (root/pkg).mkdir(exist_ok=True,mode=0o700)
        for name in names:
            file=Path(pkg)/(name+'.py')
            schedule.save_file(root/file,(code/file).read_bytes())
    schedule.save_file(root/'config.json',json.dumps(config).encode())


def timer(root,action):
    if sys.platform!='darwin':
        if action=='status':return dict(active=False)
        raise ValueError('Schedule watcher run --public with your local scheduler')
    label='local.smm-agent.'+root.name
    path=Path.home()/'Library/LaunchAgents'/(label+'.plist')
    domain='gui/'+str(os.getuid())
    args=[sys.executable,'-B','-E','-S','-m','ops.watch_worker']
    bins=[str(Path(shutil.which('yt-dlp') or '/usr/bin/yt-dlp').parent),'/usr/bin','/bin']
    spec=dict(Label=label,ProgramArguments=args,WorkingDirectory=str(root),RunAtLoad=True,
              StartInterval=1800,ProcessType='Background',Umask=0o077,
              EnvironmentVariables={'PATH':':'.join(bins)})
    def ctl(*items):
        return subprocess.run(['/bin/launchctl',*items],capture_output=True,timeout=20)
    if path.is_symlink():
        raise ValueError('Unexpected schedule link')
    if path.exists():
        old=plistlib.loads(path.read_bytes())
        if old.get('Label')!=label or old.get('WorkingDirectory')!=str(root) or old.get('ProgramArguments',[])[1:]!=args[1:]:
            raise ValueError('Unexpected schedule')
    active=ctl('print',domain+'/'+label).returncode==0
    if action=='stop':
        if active and path.exists():
            ctl('bootout',domain+'/'+label).check_returncode()
        if path.exists():
            path.unlink()
        return timer(root,'status')
    if action=='schedule':
        if path.exists() and old!=spec:
            raise ValueError('Stop the old timer before changing its executable')
        if not path.exists():
            if active:
                raise ValueError('Unexpected active schedule')
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as out:
                plistlib.dump(spec,out)
        if not active:
            ctl('bootstrap',domain,str(path)).check_returncode()
        return timer(root,'status')
    return dict(active=active,interval_minutes=30,label=label)


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('product',type=Path)
    parser.add_argument('action',choices=['run','schedule','status','stop'])
    parser.add_argument('--public',action='store_true')
    parser.add_argument('--notify',action='store_true')
    args=parser.parse_args()
    if args.notify and not args.public:
        parser.error('Only public watcher runs can request notifications')
    if args.public != (args.action in ('run','schedule')):
        parser.error('Only run and schedule require --public')
    product=args.product.resolve()
    root=schedule.watch_home(product)
    if root.resolve()!=root:
        raise ValueError('Unexpected runtime link')
    if args.public:
        sync(product,root,args.notify)
    if args.action=='run':
        tick(root)
    result=timer(root,args.action)
    result.update(read(root/'heartbeat.json',{}))
    if (root/'index.html').exists():
        result['report']=str(root/'index.html')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
