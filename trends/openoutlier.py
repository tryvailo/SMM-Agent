"""Read a scoped OpenOutlier library without running its bridge or modifying it."""
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import contextmanager, ExitStack
from datetime import datetime
from pathlib import Path

from .storage import database, instant, read, save


def closed_stamp(path):
    # Never copy the main file of an active WAL database on its own.
    if any(os.path.lexists(str(path)+suffix) for suffix in ('-wal', '-shm', '-journal')):
        return None
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


@contextmanager
def library_db(path):
    with ExitStack() as stack:
        try:
            db = stack.enter_context(database(path))
            db.execute('SELECT count(*) FROM sqlite_master').fetchone()
        except sqlite3.OperationalError as err:
            # Some SQLite builds cannot create -shm for a clean, closed WAL in
            # read-only mode. Reopen only a stable private copy in that case.
            stamp = closed_stamp(path)
            if not stamp or 'unable to open database file' not in str(err):
                raise
            target = Path(stack.enter_context(tempfile.TemporaryDirectory()))/'copy.db'
            shutil.copyfile(path, target)
            if closed_stamp(path) != stamp:
                raise ValueError('Library changed during copy. Retry with a SQLite backup.') from err
            db = sqlite3.connect(target)
            stack.callback(db.close)
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA query_only=ON')
            if db.execute('PRAGMA quick_check').fetchone() != ('ok',):
                raise ValueError('Invalid library copy')
        for table, required in [('posts', {'account_id','code','data','taken_at'}),
                                ('snapshots', {'account_id','code','seen_at','views','comments'})]:
            if not required.issubset(r[1] for r in db.execute(f'PRAGMA table_info({table})')):
                raise ValueError('Expected an OpenOutlier posts and snapshots database')
        yield db


def rows(db, allowed, stats):
    for net, handle in sorted(allowed):
        owner = ('tt/' if net == 'tiktok' else '') + handle
        query = 'SELECT code,data,taken_at FROM posts WHERE account_id=? ORDER BY code'
        for code, data, taken in db.execute(query, (owner,)):
            try:
                raw = json.loads(data)
                if (not isinstance(raw, dict) or raw.get('owner', owner) != owner
                        or raw.get('platform',net) not in (net, 'instagram' if net=='reels' else net)
                        or str(raw.get('code', code)) != str(code)):
                    raise ValueError()
                if raw.get('type') not in ('video', 'reel', 'carousel', 'sidecar'):
                    continue
                published = taken or raw.get('takenAt')
                if published and instant(published).time() == datetime.min.time():
                    # Earlier imports encoded day precision as midnight.
                    published = instant(published).date().isoformat()
            except (TypeError, ValueError, OSError, OverflowError, RecursionError):
                stats['invalid'] += 1
                continue
            flags = [key for key in ('paidPartnership','promoted') if raw.get(key) in (True, 1, 'true')]
            if flags:
                stats['library_flagged'] += 1
            yield dict(id=str(code), platform=net, creator=handle, url=raw.get('url'),
                       published=published, type=raw['type'], provider='OpenOutlier',
                       caption=raw.get('caption'), promotion_flags=flags,
                       placement='paid' if flags else 'unknown', measured=raw.get('seenAt'),
                       views=raw.get('views'), comments=raw.get('comments'))
        # Store.applySync timestamps changes at delivery. Even the first
        # snapshot can lack a real seenAt. Never mix these clocks.
        stats['library_unverified'] += db.execute(
            'SELECT count(*) FROM snapshots WHERE account_id=?', (owner,)).fetchone()[0]


def import_library(folder, path, profile, allowed, stats, add, remember):
    """Retain only dated counters observed on explicit trends runs.

    The event key is (library, platform, post, creator, type, observed UTC).
    A changed library or a new product must never inherit an old series.
    """
    with library_db(path) as db:
        sync = None
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone():
            sync = db.execute("SELECT value FROM meta WHERE key='syncId'").fetchone()
        scope = [profile['name'], profile.get('market'), str(path.resolve()), sync]
        fingerprint = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
        dest = folder/'trends'
        if dest.is_symlink():
            raise ValueError('Unexpected trends link')
        cache = dest/('observations-'+fingerprint+'.json')
        previous = read(cache, {})
        stats['library_scope'] = fingerprint[:12]
        current = {}
        for row in rows(db, allowed, stats):
            key = '/'.join(row[k] for k in ('platform','id','creator','type'))
            series = previous.get(key, {})
            row['promotion_flags'] = sorted(set(row['promotion_flags']) | set(series.get('flags',[])))
            if row['promotion_flags']:
                row['placement'] = 'paid'
            event = add(row, 'library')
            # No cache replay for malformed or out-of-scope records.
            if event is None:
                continue
            field = 'comments' if row['type'] in ('carousel','sidecar') else 'views'
            samples = dict(series.get('samples', {}))
            if event:
                when, value = event
                samples.setdefault(when.isoformat(), value)
            for stamp, count in sorted(samples.items()):
                if not event or stamp != event[0].isoformat() or count != event[1]:
                    add(dict(row, measured=stamp, **{field:count}), 'library')
            current[key] = dict(samples=samples, flags=row['promotion_flags'])
        if remember and current != previous:
            dest.mkdir(mode=0o700, exist_ok=True)
            save(cache, current)
