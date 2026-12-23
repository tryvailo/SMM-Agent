"""Owner-approved scene renderers. Python never loads from a product folder.

A product inside the agent checkout keeps its machine-local renderer in
.local/renderers/<slug>. A separate project reviews its renderer source, then the
owner installs that exact version. The copy is bound to one workspace path.
"""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = 'trust.json'
VERSION = 1
MAX_FILES = 32
MAX_BYTES = 256_000
IGNORED = ('__pycache__', '.DS_Store')
SLUG = '[a-z0-9][a-z0-9-]{0,62}'


def project(product):
    """Return the project that owns a separate workspace, or None for a studio product."""
    product = product.resolve()
    if (product.parent.name == 'products' and product.parents[1].name == '.smm-agent'
            and re.fullmatch(SLUG, product.name)):
        return product.parents[2]
    return None


def folder(product, root=None):
    key = hashlib.sha256(os.fsencode(product.resolve())).hexdigest()[:20]
    return (root or ROOT)/'.local/extensions'/key


@contextmanager
def locked(root=None):
    """Keep a background copy from reading a half-replaced approval."""
    home = (root or ROOT)/'.local/extensions'
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if home.resolve() != home or (home/'lock').is_symlink():
        raise ValueError('Unexpected extension link')
    with (home/'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def scan(directory):
    """Read flat Python source without importing it."""
    if directory.resolve() != directory or not directory.is_dir():
        raise ValueError('Use a renderer directory without links')
    files = {}
    for path in sorted(directory.iterdir()):
        if path.name in IGNORED:
            continue
        if (path.is_symlink() or not path.is_file() or not re.fullmatch(r'[A-Za-z_]\w*\.py', path.name, re.ASCII)
                or path.stat().st_size > MAX_BYTES):
            raise ValueError('A renderer may contain only small Python files. Unexpected: '+path.name)
        files[path.name] = path.read_bytes()
    if '__init__.py' not in files or len(files) > MAX_FILES:
        raise ValueError(f'A renderer needs __init__.py and at most {MAX_FILES} files')
    return files


def hashes(files):
    return {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()}


def digest(files):
    return hashlib.sha256(json.dumps(hashes(files), sort_keys=True).encode()).hexdigest()


def source_files(product, source):
    base = project(product)
    if base is None:
        raise ValueError('Renderer approval applies only to a separate product workspace')
    source = Path(os.path.abspath(source))
    # The default macOS file system ignores case, so compare the private folder name that way.
    if (not source.is_relative_to(base)
            or '.smm-agent' in [part.casefold() for part in source.relative_to(base).parts]):
        raise ValueError('Keep the renderer source inside the project, outside .smm-agent')
    return source.relative_to(base), scan(source)


def approved(product, root=None):
    """Return the verified copy as (directory, file names), or None when nothing is installed."""
    base = project(product)
    target = folder(product, root)
    if base is None or not (target.exists() or target.is_symlink()):
        return None
    changed = 'Installed renderer changed. Review it and install it again'
    if target.resolve() != target or not target.is_dir():
        raise ValueError(changed)
    manifest = target/MANIFEST
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError(changed)
    trust = json.loads(manifest.read_bytes())
    if trust.get('version') != VERSION or trust.get('product') != str(product.resolve()):
        raise ValueError('This renderer was approved for another product workspace')
    if {p.name for p in target.iterdir()} != {MANIFEST, *trust['files']}:
        raise ValueError(changed)
    if any((target/name).is_symlink() or not (target/name).is_file() for name in trust['files']):
        raise ValueError(changed)
    if hashes({name: (target/name).read_bytes() for name in trust['files']}) != trust['files']:
        raise ValueError(changed)
    source = base/trust['source']
    if not source.exists() or hashes(scan(source)) != trust['files']:
        raise ValueError('Renderer source changed after approval. Review it and install it again')
    return target, sorted(trust['files'])


def review(product, source=None):
    """Describe the installed state and, optionally, the exact source to approve."""
    result = dict(product=str(product.resolve()), state='not_installed')
    try:
        current = approved(product)
        if current:
            result.update(state='approved', installed=current[1])
    except (ValueError, KeyError, TypeError) as exc:
        result.update(state='blocked', reason=str(exc))
    if source is not None:
        name, files = source_files(product, source)
        result.update(source=str(name), files=hashes(files), digest=digest(files))
    return result


def install(product, source, expected):
    """Copy the reviewed bytes. Installation never executes them."""
    name, files = source_files(product, source)
    if not expected or expected != digest(files):
        raise ValueError('The digest does not match this source. Run renderer status --source and review it')
    target = folder(product)
    trust = dict(version=VERSION, product=str(product.resolve()), source=str(name), files=hashes(files))
    with locked():
        if target.is_symlink():
            raise ValueError('Unexpected extension link')
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            draft, old = Path(tmp)/'new', Path(tmp)/'old'
            draft.mkdir(mode=0o700)
            for file, raw in files.items():
                (draft/file).write_bytes(raw)
            (draft/MANIFEST).write_text(json.dumps(trust, indent=2)+'\n')
            replacing = target.exists()
            if replacing:
                target.rename(old)
            try:
                draft.rename(target)
            except OSError:
                if replacing:
                    old.rename(target)
                raise
    return review(product, source)


def remove(product):
    """Revoke the installed copy. The project source stays in place."""
    if project(product) is None:
        raise ValueError('Renderer approval applies only to a separate product workspace')
    target = folder(product)
    with locked():
        if target.is_symlink():
            raise ValueError('Unexpected extension link')
        if target.exists():
            shutil.rmtree(target)
    return review(product)


def studio(product):
    """Keep the original location for products stored in the agent checkout."""
    if product.parent != ROOT/'products' or not re.fullmatch('[a-z0-9-]+', product.name):
        raise ValueError('Custom scene unavailable. Use footage, card or cta, or approve a project renderer.')
    base = ROOT/'.local/renderers'/product.name
    if not (base/'__init__.py').is_file() or (base/'__init__.py').resolve() != base/'__init__.py':
        raise ValueError('No trusted renderer for this product')
    return base


def forget(key):
    for name in [n for n in sys.modules if n == key or n.startswith(key+'.')]:
        sys.modules.pop(name, None)


def execute(key, base, modules=None):
    """Import a package once. Name modules to load them before any later file change."""
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(key, base/'__init__.py')
    plugin = importlib.util.module_from_spec(spec)
    sys.modules[key] = plugin
    try:
        spec.loader.exec_module(plugin)
        # A sibling module must not replace a function of the same name, such as render.
        own = dict(vars(plugin))
        for name in modules or ():
            importlib.import_module(key+'.'+name)
        vars(plugin).update(own)
        if modules is not None and not (callable(getattr(plugin, 'render', None)) and hasattr(plugin, 'CLOSE')):
            raise ValueError('A renderer must define render and CLOSE')
    except BaseException:
        forget(key)
        raise
    return plugin


def load(product):
    product = product.resolve()
    if project(product) is None:
        base = studio(product)
        return execute('_local_renderer_'+hashlib.sha256(str(base).encode()).hexdigest(), base)
    found = approved(product)
    if found is None:
        raise ValueError('No approved renderer for this workspace. Review it with renderer status --source')
    base, names = found
    version = hashlib.sha256((base/MANIFEST).read_bytes()).hexdigest()
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        return execute('_workspace_renderer_'+version, base, [n[:-3] for n in names if n != '__init__.py'])
    finally:
        sys.dont_write_bytecode = previous


def main(argv=None):
    parser = argparse.ArgumentParser(description='Approve a project renderer for one workspace', allow_abbrev=False)
    parser.add_argument('product', type=Path)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('status').add_argument('--source', type=Path)
    add = sub.add_parser('install')
    add.add_argument('--source', type=Path, required=True)
    add.add_argument('--digest', required=True)
    sub.add_parser('remove')
    args = parser.parse_args(argv)
    try:
        product = args.product.resolve(strict=True)
        if args.action == 'install':
            result = install(product, args.source, args.digest)
        elif args.action == 'remove':
            result = remove(product)
            from ops import schedule
            if schedule.runtime(product).is_dir():
                schedule.sync_extension(ROOT, product, schedule.runtime(product))
        else:
            result = review(product, args.source)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f'Renderer stopped: {exc}\n')
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
