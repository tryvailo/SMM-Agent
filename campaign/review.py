"""Register one explicitly selected ad for local review and attribution."""
import argparse
import json
import os
from pathlib import Path
import re
import sqlite3

from ops.__main__ import register_review
from trends.collect import read
from . import cta
from .render import select
from .scripts import checksum, fingerprint


def audited_cut(folder, campaign, source):
    if not re.fullmatch('[a-z0-9][a-z0-9-]{0,62}',campaign):
        raise ValueError('Invalid campaign')
    match = re.fullmatch(r'ad-([0-9]{2,3})-(tiktok|reels)-([AB])-[a-f0-9]{20}',source)
    if not match:
        raise ValueError('Expected the directory name of a finished campaign cut')
    cut = folder/'campaigns'/campaign/'cuts'/source
    if cut.resolve()!=cut or not cut.is_dir():
        raise ValueError('Missing or linked source')
    audit = read(cut/'audience.json')
    if not cta.verified(cut,folder,audit):
        raise ValueError('Source audit or files have changed')
    return cut,match.groups(),audit


def source_cut(folder, campaign, source, *, require_pass=False):
    cut,parts,audit = audited_cut(folder,campaign,source)
    if require_pass and not cta.eligible(audit):
        raise ValueError(f"Held outside review. Overall {audit['score']}/10, click {audit['criteria']['click']['score']}/10, "
                         f"{len(audit['blockers'])} blockers. Both scores must reach {cta.TARGET}/10 with no blockers.")
    origin = read(cut/'inputs.json')
    timeline = read(cut/'timeline.json')
    slot,channel,take = parts
    package = origin['package']
    home,data,batch = select(folder,campaign,package,[int(slot)],channel,take)
    entry = batch[0]
    name = entry[1]['id']
    if 'cta_revision' in origin:
        config = read(home/'ad-cta.json')
        card = config['stories'][name]
        revision = origin['cta_revision']
        if (config['product']!=data['name'] or config['package']!=package
                or revision['source']!=card['source']):
            raise ValueError('Changed CTA inputs')
        options = cta.proposals(card,entry[2]['destination'])
        _,entry = cta.revise(data,entry,card,options[revision['strategy']])
    if (origin['layout']!=entry[2] or origin['script']!=entry[1] or origin['campaign']!=campaign
            or origin['revision']!=data['revision'] or origin['variant']!=name
            or timeline['package']!=package or timeline['variant']!=name
            or timeline['brief_sha256']!=checksum(home/'scripts'/package/'briefs.json')
            or source!=name+'-'+fingerprint([origin,timeline['sha256']])):
        raise ValueError('Stale source recipe or script')
    if 'motion' in origin and origin['motion']['board']!=fingerprint(read(cut/'storyboard.json')):
        raise ValueError('Stale storyboard')
    if ([s.get('spoken') for s in timeline['scenes']] != [b.get('spoken') for b in entry[1]['blocks']]):
        raise ValueError('Changed scene count or speech')
    entry[1]['blocks']=timeline['scenes']
    entry[2]['name']=data['name']
    return home,cut,entry,timeline,audit


def submit(folder, campaign, source):
    home,cut,entry,timeline,audit = source_cut(folder,campaign,source,require_pass=True)
    item,variant,_ = entry
    package = timeline['package']
    data = read(home/'scripts'/package/'briefs.json')
    if (not audit.get('model') or not timeline['fps'] or not timeline['frames']
            or any(key in timeline for key in ('week','pipeline','supersedes'))
            or timeline.get('mode','sales')!='sales'):
        raise ValueError('Incomplete campaign export')
    # Pin the immutable script package and provenance alongside the audited media.
    pins = {}
    for name in ('inputs.json','cover.jpg','audience.json','video.mp4','voice.wav','subtitles.srt','timeline.json'):
        path = cut/name
        limit = 512000 if name=='audience.json' else 100000000
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
            raise ValueError('Missing or unsupported campaign asset: '+name)
        if name not in audit['hashes']:
            pins[name] = checksum(path)
    if 'motion' in read(cut/'inputs.json'):
        pins['storyboard.json'] = checksum(cut/'storyboard.json')
    if read(cut/'audience.json') != audit or read(cut/'timeline.json') != timeline:
        raise ValueError('Cut changed during review')
    info = dict(name=campaign,source=source,package=package,revision=data['revision'],slot=item['slot'],
                channel=item['slug'].rsplit('-',1)[1],take=variant['id'][-1],keyword=item['keyword'],format=item['format'],
                goal=data['brief']['goal'],kpi=data['brief']['primary_kpi'],click=audit['criteria']['click']['score'],
                brief=timeline['brief_sha256'],pins=pins)
    row = dict(run='campaign-'+fingerprint([campaign,source]),title=item['name'],variant=variant['id'],
               hook=timeline['scenes'][0]['spoken'],digest=timeline['sha256'],score=audit['score'],campaign=info)
    result = register_review(folder,row)
    return dict(result,run=row['run'],campaign=campaign,source=source,package=package,variant=row['variant'],
                score=row['score'],click=info['click'],calendarQuery=f"?brand={folder.name}&run={row['run']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('folder',type=Path)
    parser.add_argument('campaign')
    parser.add_argument('--source',required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        result = submit(args.folder.resolve(strict=True),args.campaign,args.source)
    except (ValueError,KeyError,TypeError,IndexError,OSError,sqlite3.Error) as exc:
        parser.exit(2,'Review stopped: '+str(exc)+'\n')
    print(json.dumps(result,indent=2,ensure_ascii=False))


if __name__=='__main__':
    main()
