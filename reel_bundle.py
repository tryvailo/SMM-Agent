"""Build a local review ZIP from selected, completed companion cuts only."""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
from zipfile import ZipFile

from production.reel_plan import require, words

FILES = ('video.mp4', 'cover.jpg', 'subtitles.srt', 'script.txt', 'post.txt', 'Credits.md')


def fingerprint(folder):
    result = {}
    require(not folder.is_symlink(), 'Linked final folder')
    for name in FILES:
        path = folder/name
        require(path.is_file() and not path.is_symlink(), f'Missing or linked {name}')
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1048576), b''):
                digest.update(chunk)
        result[name] = digest.hexdigest()
    return result


def bundle(cuts, target):
    cards, seen, entries = [], set(), []
    for i, cut in enumerate(cuts, 1):
        report = json.loads((cut/'report.json').read_text())
        require(report['technical'] == 'decoded' and report['files'] == fingerprint(cut/'final'),
                'Missing or changed cut')
        if i == 1:
            project = report['project']
            labels = report['catalog']
        require(report['project'] == project and report['catalog'] == labels, 'Mixed projects')
        key = report['format'], report['title'].strip().casefold()
        require(key not in seen and report['files']['video.mp4'] not in seen, 'Duplicate episode')
        seen.update([key, report['files']['video.mp4']])
        links = []
        for name in FILES:
            path = f'{i:02}/{name}'
            entries.append((cut/'final'/name, path))
            links.append(f'<a href="{path}">{name}</a>')
        heading = escape(words(report['title']))
        description = escape(words(labels['formats'][report['format']]))
        cards.append(f'<article><h2>{i:02} · {heading}</h2><p>{description}</p>'
                     f'<video controls preload="none" poster="{i:02}/cover.jpg" '
                     f'src="{i:02}/video.mp4"></video><p>{" · ".join(links)}</p></article>')
    page = (f'<!doctype html><html lang="{escape(words(labels["lang"]))}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(project)}</title><style>body{{background:#fffaf0;color:#222;'
            'font:18px/1.55 system-ui;max-width:56rem;margin:auto;padding:1.5rem}'
            'video{width:min(100%,22rem)}article{border-top:1px solid;padding:1rem 0}'
            'a{display:inline-block;color:#573146}</style>'
            f'<body><h1>{escape(project)}</h1><p>{escape(words(labels["notice"]))}</p>'
            + ''.join(cards) + '</body></html>')
    with ZipFile(target, 'x') as archive:
        archive.writestr('START.html', page)
        for source, path in entries:
            archive.write(source, path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path)
    parser.add_argument('cuts', nargs='+', type=Path)
    args = parser.parse_args()
    bundle(args.cuts, args.target)
