"""One user LaunchAgent per product path. No shell, remote scheduler or secrets."""
from contextlib import contextmanager
import fcntl
import json
import tempfile
import hashlib
import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path


def home():
    return Path.home()/'Library/Application Support/SMM-Agent'


def embedded(folder):
    root=Path(__file__).resolve().parents[1]
    return root.parent==home() and folder==root/'input'


def runtime(folder):
    if embedded(folder):return folder.parent
    return home()/hashlib.sha256(os.fsencode(folder.resolve())).hexdigest()[:20]


def save_file(target,content):
    if target.resolve()!=target:raise ValueError('Unexpected runtime link')
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as tmp:
        tmp.write(content)
    Path(tmp.name).replace(target)


def sync(product):
    # The task runs without access to the user's Documents. Transfer only public
    # monitoring inputs by default. Production requires a separate explicit manifest.
    root=runtime(product)
    if embedded(product) or not root.is_dir():return
    if root.resolve()!=root:raise ValueError('Invalid runtime')
    dst=root/'input'
    profile=json.loads((product/'product.json').read_text())
    public={k:profile[k] for k in ('name','market') if k in profile}
    save_file(dst/'product.json',json.dumps(public).encode())
    for name,default in [('discovery',{}),('accounts',{}),('links',[]),('metrics',{})]:
        source=product/(name+'.json')
        if source.is_symlink():raise ValueError('Unexpected config link')
        data=json.loads(source.read_text()) if source.exists() else default
        save_file(dst/source.name,json.dumps(data).encode())
    code=Path(__file__).resolve().parents[1]
    for package,files in [('ci',['__init__.py','watch.py','collect.py']),
                          ('ops',['__init__.py','__main__.py','studio.py','production_page.py','schedule.py','monitor.py','orders.py','feedback.py','page.py','style.css'])]:
        for name in files:save_file(root/package/name,(code/package/name).read_bytes())


    sync_studio(code,product,root)


def sync_studio(code,product,root):
    marker=root/'input/autoproduction.json'
    source=product/'autoproduction.json'
    if not source.exists() and not marker.exists():return
    save_file(marker,b'{"enabled":false}')
    if not source.exists():return
    if source.is_symlink():raise ValueError('Unexpected production link')
    rules=json.loads(source.read_bytes())
    if rules.get('enabled') is not True:return
    brand=product.name
    if not re.fullmatch('[a-z0-9-]+',brand):
        raise ValueError('Production requires an isolated product directory')
    dst=root/'products'/brand
    def copy(base,target,path):
        src=base/path
        to=target/path
        if (src.resolve()!=src or not src.is_relative_to(base) or to.resolve()!=to or
            not to.is_relative_to(target) or not src.is_file()):
            raise ValueError('Invalid production file')
        to.parent.mkdir(parents=True,exist_ok=True)
        if not to.is_file() or to.read_bytes()!=src.read_bytes():save_file(to,src.read_bytes())
    # Only engine code and machine-owned extensions, never executable files from a product.
    for path in ['production/audience.py','production/engine/speak.mjs',
                 'campaign/__init__.py','campaign/brief.py','campaign/jtbd.py']:
        copy(code,root,path)
    for file in (code/'production/engine').glob('*.py'):copy(code,root,file.relative_to(code))
    # A checkout using the same slug must not inherit a studio extension.
    trusted=[code/'.local/runtime.json']
    if product.parent==code/'products':
        plugin=code/'.local/renderers'/brand
        trusted.extend([*plugin.glob('*.py'),plugin/'runtime.json'])
    for file in trusted:
        if file.exists():copy(code,root,file.relative_to(code))
    sync_extension(code,product,root)
    for path in ('product.json','autoproduction.json'):copy(product,dst,path)
    for file in (product/'production/weeks').glob('????-??-??.json'):
        copy(product,dst,file.relative_to(product))
    for slug in rules['stories']:
        if not re.fullmatch('[a-z0-9-]+',slug):raise ValueError('Invalid production slug')
        copy(product,dst,'recipes/'+slug+'.json')
    for path in rules['assets']:
        if not path.startswith('media/') or Path(path).suffix.lower() not in {
            '.png','.jpg','.jpeg','.webp','.mp4','.mov','.wav','.m4a','.json'}:
            raise ValueError('Unsupported production asset')
        copy(product,dst,path)
    if rules.get('localVoice') is True:
        voice=code/'.local/voice'
        dest=root/'.local/voice'
        if voice.resolve()!=voice or dest.resolve()!=dest:raise ValueError('Unexpected voice link')
        if not dest.is_dir():
            dest.parent.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                clone=Path(tmp)/'voice'
                subprocess.run(['/bin/cp','-cR',str(voice),str(clone)],check=True)
                clone.rename(dest)
    save_file(marker,json.dumps(dict(enabled=True,brand=brand)).encode())


def sync_extension(code,product,root):
    """Give the worker the renderer approved for this workspace.

    A blocked approval withdraws the copy. Metrics, schedules and generic stories continue.
    """
    from production.engine import extensions
    if extensions.project(product) is None:return
    target=root/'.local/renderers'/product.name
    if target.resolve()!=target:raise ValueError('Unexpected renderer link')
    with worker_idle(root) as idle:
        if not idle:
            print('Renderer copy unchanged during a background render. It updates at the next metrics command.',file=sys.stderr)
            return
        with extensions.locked(code):
            try:
                base,names=extensions.approved(product,code) or (None,[])
                files={name:(base/name).read_bytes() for name in names}
            except (ValueError,KeyError,TypeError) as exc:
                print('Background renderer withdrawn: '+str(exc),file=sys.stderr)
                files={}
        if target.is_dir():
            for file in target.glob('*.py'):
                if file.name not in files:file.unlink()
            if not any(target.iterdir()):target.rmdir()
        for name,raw in files.items():
            target.mkdir(mode=0o700,parents=True,exist_ok=True)
            if not (target/name).is_file() or (target/name).read_bytes()!=raw:save_file(target/name,raw)


@contextmanager
def worker_idle(root):
    """Yield False while the worker holds its production lock."""
    folder=root/'input/metrics'
    if not folder.is_dir():
        yield True
        return
    path=folder/'production.lock'
    if path.is_symlink():raise ValueError('Invalid lock')
    with path.open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def install(product):
    root=runtime(product)
    if root.resolve()!=root:raise ValueError('Invalid runtime')
    if embedded(product):raise ValueError('Run from the source installation')
    folder=product/'metrics'
    if folder.is_symlink():
        if folder.resolve()!=root/'input/metrics':raise ValueError('Unexpected metrics path')
        sync(product)
        return
    if root.exists():raise ValueError('Existing runtime. Restore the original metrics link.')
    root.mkdir(mode=0o700,parents=True)
    try:
        for name in ('ops','ci','input'):(root/name).mkdir(mode=0o700)
        sync(product)
        if folder.exists():
            if (not folder.is_dir() or any(p.is_symlink() or
                (not p.is_file() and p.name not in ('produced','pending')) for p in folder.iterdir())
                or any(p.is_symlink() for d in ('produced','pending') for p in (folder/d).rglob('*'))):
                raise ValueError('Schedule requires a dedicated metrics directory')
            folder.rename(root/'input/metrics')
        else:(root/'input/metrics').mkdir(mode=0o700)
        folder.symlink_to(root/'input/metrics',target_is_directory=True)
    except Exception:
        if (root/'input/metrics').exists() and not folder.exists():
            (root/'input/metrics').rename(folder)
        if not (root/'input/metrics').exists():shutil.rmtree(root)
        raise


def config(folder,clock,public):
    if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',clock):raise ValueError('Expected HH:MM')
    root=runtime(folder)
    key=root.name
    label='local.smm-agent.daily.'+key
    hour,minute=map(int,clock.split(':'))
    args=[sys.executable,'-B','-m','ops',str(root/'input'),'tick']
    if public:args.append('--public')
    bins=[str(Path(p).parent) for p in (shutil.which('node'),shutil.which('yt-dlp')) if p]
    path=':'.join(dict.fromkeys(bins+['/usr/bin','/bin','/usr/sbin','/sbin']))
    return dict(Label=label,ProgramArguments=args,WorkingDirectory=str(root),
                StartCalendarInterval=dict(Hour=hour,Minute=minute),ProcessType='Background',
                EnvironmentVariables={'PATH':path,'PYTHONUTF8':'1'},Umask=0o077)


def control(folder,action,clock='09:00',public=False):
    spec=config(folder,clock,public)
    label=spec['Label']
    file=Path.home()/'Library/LaunchAgents'/(label+'.plist')
    if sys.platform!='darwin':
        if action=='status':return {}
        raise ValueError('Use the run command with a local scheduler')
    domain='gui/'+str(os.getuid())
    unit=domain+'/'+label
    def ctl(*args):
        return subprocess.run(['/bin/launchctl',*args],text=True,capture_output=True,timeout=20)
    def loaded():
        return ctl('print',unit).returncode==0
    if file.is_symlink():raise ValueError('Invalid timer path')
    old=plistlib.loads(file.read_bytes()) if file.exists() else None
    if old and (old.get('Label')!=label or old.get('ProgramArguments',[])[:6]!=spec['ProgramArguments'][:6]):
        raise ValueError('Unexpected launch agent')
    if action=='status':
        if not old:return {}
        job=old['StartCalendarInterval']
        return dict(label=label,active=loaded(),clock='%02d:%02d'%(job['Hour'],job['Minute']),
                    public='--public' in old['ProgramArguments'])
    if action=='stop':
        if old:
            if loaded():ctl('bootout',unit).check_returncode()
            file.unlink()
        return {}
    if old and old!=spec:raise ValueError('Stop the current schedule before replacing it')
    if not old:
        if loaded():raise ValueError('Existing service')
        file.parent.mkdir(exist_ok=True,parents=True)
        with file.open('xb') as out:plistlib.dump(spec,out)
    if not loaded():
        res=ctl('bootstrap',domain,str(file))
        if res.returncode:
            if not old:file.unlink()
            raise RuntimeError('Cannot install the schedule')
    return control(folder,'status')



def watch_home(product):
    """Separate from the daily metrics job, including its executable code."""
    return home()/('watch-'+runtime(product).name)
