"""Run a one-off search before any text or artwork is produced."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from campaign.__main__ import digest, private_dir
from trends.__main__ import offline
from trends.hooks import query_terms
from trends.storage import read, save, UTC
from .copy import compose, LEADS
from .report import page
from .research import CHANNELS, collect, field, search


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}', value):
        raise ValueError('Use a short lowercase slug')
    return value


def template(root, product, authors):
    terms = query_terms(root)
    topic = next(iter(product.get('topics', [])), {})
    keyword = topic.get('keyword', '')
    # Offer a few multiword aliases for review. The CLI does not submit queries.
    phrases = [keyword] + [x for x in terms.get(keyword, [])[1:] if len(x.split()) >= 2][:3]
    posts = []
    for pair in authors:
        channel, _, author = pair.partition('=')
        posts.append(dict(id=channel + '-1', channel=channel, author=author, topic=keyword,
                          keywords=phrases, hook=topic.get('pain', ''), headline=topic.get('pain', ''),
                          action=topic.get('action', ''), result=topic.get('result', ''),
                          closing=product.get('cta', ''), verified=False, proof='', image=None))
    return dict(accent='#c3ef86', posts=posts)


def validate(request, language):
    posts = request['posts']
    if not isinstance(posts, list) or not 1 <= len(posts) <= 30:
        raise ValueError('Use 1–30 posts per batch')
    ids = set()
    for slot in posts:
        key = identifier(slot['id'])
        if key in ids:
            raise ValueError('Duplicate post ID')
        ids.add(key)
        if slot['channel'] not in CHANNELS or slot['author'] not in LEADS[language]:
            raise ValueError('Select x or linkedin and a voice from ' + ', '.join(LEADS[language]))
    return posts


def build(root, batch, product, request, report, edits):
    from .cards import render
    drafts = {}
    with tempfile.TemporaryDirectory(dir=batch) as temporary:
        stage = Path(temporary)
        for slot, info in zip(request['posts'], report['posts']):
            key, term = slot['id'], info['keyword']
            copy = compose(product, slot, term, edits[key])
            image = render(root, stage/(key+'.png'), product['name'], slot, term, copy['headline'], request['accent'])
            drafts[key] = dict(channel=slot['channel'], author=slot['author'], keyword=term,
                               image=key+'.png', **copy, **image)
            save(stage/(key+'.txt'), copy['text'] + '\n')
            save(stage/(key+'.alt.txt'), image['alt'] + '\n')
        save(stage/'index.html', page(product, report, drafts))
        save(stage/'posts.json', dict(status='private_review', research=report, drafts=drafts))
        save(stage/'request.json', request)
        # Only expose complete bundles. Earlier reviews remain dated snapshots.
        output = batch/('review-' + datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ'))
        stage.rename(output)
    return dict(status='private_review', preview=str(output/'index.html'), posts=str(output/'posts.json'))


def run(root, action, name, authors=(), today=None):
    today = today or datetime.now(UTC).date()
    if action not in ('init', 'research', 'build') or (action == 'init') != bool(authors):
        raise ValueError('Specify --author channel=voice only at init')
    product = read(root/'product.json')
    if product.get('demo') or product['language'] not in LEADS:
        raise ValueError('Use an English or Russian product profile')
    base = private_dir(root/'posts')
    batch = base/identifier(name)
    request_path, observations = batch/'request.json', base/'observations.json'
    if action == 'init':
        request = template(root, product, authors)
        validate(request, product['language'])
        batch.mkdir(mode=0o700)
        save(request_path, request)
        if not observations.exists() and not observations.is_symlink():
            save(observations, [])
        return dict(status='needs_brief', request=str(request_path), observations=str(observations))
    if not batch.is_dir() or batch.resolve() != batch:
        raise ValueError('Use posts init first and keep batches local')
    request = read(request_path)
    slots = validate(request, product['language'])
    rows = read(observations, [])
    pool, skipped = collect(rows, product, today)
    results = []
    for slot in slots:
        field(slot['topic'], 'topic', 160)
        results.append(search(slot, pool, today))
    report = dict(date=today.isoformat(), inputs=digest([name, product, request, rows]),
                  market=product['market'], language=product['language'], excluded=skipped, posts=results)
    held = [item['id'] for item in results if item['status'] != 'ready']
    path = batch/'research.json'
    edits = batch/('copy-' + digest(report)[:16] + '.json')
    if action == 'research':
        save(path, report)
        save(batch/'research.html', page(product, report))
        result = dict(status='needs_research' if held else 'researched', held=held,
                      research=str(path), preview=str(batch/'research.html'), observations=str(observations))
        if not held:
            if not edits.exists() and not edits.is_symlink():
                save(edits, {slot['id']: '' for slot in slots})
            result['copy_edits'] = str(edits)
        return result
    if read(path) != report or held:
        raise ValueError('Missing, stale or insufficient evidence. Run posts research for this batch.')
    copy_edits = read(edits)
    if not isinstance(copy_edits, dict) or set(copy_edits) != {slot['id'] for slot in slots} or not all(
            isinstance(text, str) for text in copy_edits.values()):
        raise ValueError('Supply one copy edit string per researched post, empty for automatic copy')
    return build(root, batch, product, request, report, copy_edits)


if __name__ == '__main__':
    sys.addaudithook(offline)
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('action', choices=['init', 'research', 'build'])
    parser.add_argument('batch')
    parser.add_argument('--author', action='append', default=[])
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.root, args.action, args.batch, args.author), indent=2, ensure_ascii=False))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError) as exc:
        sys.exit('Posts: ' + str(exc))
