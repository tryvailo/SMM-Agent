"""Run in a dedicated interpreter with network and child processes disabled."""
import sys


def offline(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.exec', 'os.spawn', 'os.posix_spawn',
                         'os.system', 'urllib.', 'http.client.', 'ctypes.dlopen')):
        raise PermissionError('Offline trend analysis blocked ' + event)


if __name__ == '__main__':
    sys.addaudithook(offline)

import argparse
import fcntl
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

from .collect import collect, read
from .storage import save
from .hooks import build, review_window
from .score import rank
from . import radar
from .report import render


def run(folder, library=None, *, review=None, decision=None):
    profile = read(folder/'product.json')
    if profile.get('demo') or not profile.get('name'):
        raise ValueError('Choose a real product')
    dest = folder/'trends'
    if dest.is_symlink():
        raise ValueError('Unexpected output link')
    # Serialize read/modify/write without creating outputs for invalid workspaces.
    with (folder/'product.json').open('rb') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        return generate(folder, library, profile, dest, review, decision)


def generate(folder, library, profile, dest, review, decision):
    now = datetime.now(timezone.utc)
    intel = folder/'intel.json'
    fingerprint = hashlib.sha256(intel.read_bytes()).hexdigest() if intel.is_file() and not intel.is_symlink() else None
    posts, stats = collect(folder, library, now, remember=True)
    windows = {(p['platform'],p['id']):next((d for d in (7,30)
               if p['start'] and p['start'] >= now-timedelta(days=d)),None) for p in posts}
    rows = rank(posts)
    for row in rows:
        row['window_days'] = windows[row['platform'],row['id']]
        row['recent'] = row['window_days']==7
    index = build(folder, rows)
    linked = [r for r in rows if r['brand']]
    stats.update(recent=sum(r['recent'] for r in linked),
                 frame_scans=sum(bool(h['first_3s']) for h in index['hooks']),
                 linked=len(linked), context=len(rows)-len(linked),
                 screened=sum(r['confidence']=='screen' for r in linked),
                 matched=sum(r['confidence']=='matched_72h' for r in linked),
                 outliers=sum(bool(r['score'] and r['score']['ratio']>=1.5) for r in linked),
                 velocity=sum(bool(r['velocity']) for r in linked),
                 evidence=dict(Counter(h['evidence'] for h in index['hooks'])),
                 excluded=dict(Counter(r['reason'] for r in linked if r['reason'])),
                 confirmed_patterns=sum(g['confirmed'] and not g['topic'] for g in index['patterns']))
    report = dict(intel_sha256=fingerprint, as_of=now.date().isoformat(), product=profile['name'], market=profile.get('market'), offline=True,
                  stats=stats, rows=rows, review=[review_window(index,rows,d) for d in (7,30)])
    dest.mkdir(mode=0o700, exist_ok=True)
    report['radar'] = radar.update(dest, profile, posts, rows, index, stats, now, review, decision)
    html = render(report, index)
    save(dest/'hooks.json', index)
    save(dest/'report.json', report)
    save(dest/'index.html', html)
    return dict(stats=stats, new_alerts=report['radar']['new'], report=str(dest/'index.html'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('product', type=Path)
    parser.add_argument('--library', type=Path)
    parser.add_argument('--review')
    parser.add_argument('--decision', choices=radar.DECISIONS)
    args = parser.parse_args()
    if bool(args.review) != bool(args.decision):
        parser.error('Use --review and --decision together')
    print(json.dumps(run(args.product.resolve(), args.library, review=args.review, decision=args.decision), indent=2))
