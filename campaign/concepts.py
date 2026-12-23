"""Compare a verified local campaign cut with two new visual treatments."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys

from production import audience, motion, patterns, frames
from production.engine.audio import decode
from production.engine.__main__ import encode, verify
from trends.collect import read
from trends.__main__ import save
from . import cta, storyboard
from .__main__ import private_dir
from .render import select
from .scripts import checksum, fingerprint, media

ALTERNATIVES = ('paper', 'spotlight')


def source_cut(folder, campaign, source):
    if not re.fullmatch('[a-z0-9][a-z0-9-]{0,62}',campaign):
        raise ValueError('Invalid campaign')
    match = re.fullmatch(r'ad-(\d+)-(tiktok|reels)-([AB])-[a-f0-9]{20}',source)
    if not match:
        raise ValueError('Expected the directory name of a finished campaign cut')
    cut = folder/'campaigns'/campaign/'cuts'/source
    if cut.resolve()!=cut or not cut.is_dir():
        raise ValueError('Missing or linked source')
    origin = read(cut/'inputs.json')
    timeline = read(cut/'timeline.json')
    slot,channel,take = match.groups()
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
    audit = read(cut/'audience.json')
    paths = [cut/file for file in ('video.mp4','voice.wav','timeline.json','subtitles.srt')]+[folder/'product.json']
    if (any(p.is_symlink() or not p.is_file() for p in paths) or audit['version']!=audience.VERSION
            or audit['mode']!='sales' or audit['hashes']!={p.name:checksum(p) for p in paths}
            or timeline['sha256']!=audit['hashes']['video.mp4']
            or audience.score(audit['criteria'],audit['blockers'])!=(audit['score'],audit['passed'])):
        raise ValueError('Source audit or files have changed')
    if len(timeline['scenes'])!=len(entry[1]['blocks']):
        raise ValueError('Changed scene count')
    entry[1]['blocks']=timeline['scenes']
    entry[2]['name']=data['name']
    return home,cut,entry,timeline,audit


def treatment(board, concept):
    if concept not in ALTERNATIVES:
        raise ValueError('Unknown visual concept')
    result=deepcopy(board)
    result['concept']=concept
    light=concept=='paper'
    result['reasons']=['Controlled visual experiment. Keep speech, timing and evidence fixed.',
                       'Light, steady document view with phrase captions.' if light else
                       'Large opening presenter, animated cards and word emphasis.']
    for shot in result['shots']:
        shot.update(caption='phrase' if light else 'emphasis',entry_frames=9 if light else 6,
                    zoom=1 if light else 1.04,camera='hold' if light else 'push')
        if shot['presenter']!='off':
            shot['presenter']='lead' if not light and shot['role']=='hook' else 'corner'
    return result


def audio_hash(path):
    return subprocess.check_output(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
        '-i',str(path),'-map','0:a:0','-c:a','copy','-f','hash','-hash','sha256','-'],text=True).strip()


def render_one(folder, root, cut, entry, timeline, board, audio):
    _,_,cfg=entry
    blocks=timeline['scenes']
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        job=Path(tmp)
        assets=private_dir(job/'media')
        for key,digest in cfg['files'].items():
            src=media(folder,key)
            dest=assets/key
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,dest)
            if checksum(dest)!=digest:
                raise ValueError('Changed media')
        out=private_dir(job/'output')
        for file in ['subtitles.srt','voice.wav']:
            shutil.copyfile(cut/file,out/file)
        signal=decode(out/'voice.wav')
        encode(blocks,cfg,assets,signal,job,out,compositor=motion.movie(job,board),audio_source=cut/'video.mp4')
        video=out/'video.mp4'
        meta=verify(video,blocks[-1]['end'])
        if meta['frames']!=timeline['frames'] or audio_hash(video)!=audio:
            raise ValueError('Changed duration or audio stream')
        save(out/'storyboard.json',board)
        save(out/'timeline.json',dict(timeline,sha256=checksum(video),**meta))
        target=root/board['concept']
        out.rename(target)
    report=audience.evaluate(target,folder)
    audience.save(target,report)
    return report


def rank(reports):
    rows=[]
    for concept,r in reports.items():
        click=r['criteria']['click']['score']
        eligible=r['passed'] and not r['blockers'] and min(r['score'],click)>=cta.TARGET
        rows.append(dict(concept=concept,score=r['score'],click=click,blockers=r['blockers'],
                         eligible=eligible,feedback=r['criteria']['click']['note']))
    rows.sort(key=lambda x:(x['eligible'],not x['blockers'],x['click'],x['score']),reverse=True)
    top=rows[0]
    tied=[r['concept'] for r in rows if r['eligible'] and (r['click'],r['score'])==(top['click'],top['score'])]
    return dict(rows=rows, winner=tied[0] if len(tied)==1 else None,
                status='held' if not tied else 'tie' if len(tied)>1 else 'ready_for_review')


def run(folder,campaign,source):
    home,cut,entry,timeline,baseline=source_cut(folder,campaign,source)
    motion.check_runtime()
    report,_=patterns.snapshot(folder)
    board=storyboard.direct(report,entry,timed=True)
    parent=private_dir(home/'concepts')
    root=Path(tempfile.mkdtemp(prefix=entry[1]['id']+'-',dir=parent))
    print('Local comparison '+str(root),file=sys.stderr,flush=True)
    audio=audio_hash(cut/'video.mp4')
    reports={'control':baseline}
    control=private_dir(root/'control')
    for file in ('video.mp4','audience.json','timeline.json','voice.wav','subtitles.srt','cover.jpg','storyboard.json'):
        if (cut/file).is_symlink():
            raise ValueError('Linked control asset')
        if (cut/file).is_file():
            shutil.copyfile(cut/file,control/file)
    for name in ALTERNATIVES:
        reports[name]=render_one(folder,root,root/'control',entry,timeline,treatment(board,name),audio)
    return finish(root,reports,source,audio,board)


def pixel_check(path):
    # Use the same temporal grid on every final encode, independent of its design.
    duration,images=frames.sample(path,fps=8)
    scan=frames.measure(images,fps=8)
    scan.update(fps=8,seconds=duration,ocr=[])
    windows=patterns.intervals(scan,scan['delta'],scan['change_seconds'])
    return dict(frames=len(images),fps=8,windows=windows,changes=scan['change_seconds'])


def finish(root,reports,source,audio,board):
    if set(reports)!={'control',*ALTERNATIVES}:
        raise ValueError('Incomplete experiment')
    base=read(root/'control'/'timeline.json')
    checks={}
    for key,report in reports.items():
        if report['model']!=reports['control']['model']:
            raise ValueError('Different audience models')
        if (report['version']!=audience.VERSION or report['mode']!='sales'
                or audience.score(report['criteria'],report['blockers'])!=(report['score'],report['passed'])
                or set(report['hashes'])!={'video.mp4','timeline.json','voice.wav','subtitles.srt','product.json'}):
            raise ValueError('Inconsistent audit')
        for file,digest in report['hashes'].items():
            if file!='product.json' and checksum(root/key/file)!=digest:
                raise ValueError('Comparison input changed')
            if file in ('voice.wav','subtitles.srt','product.json') and digest!=reports['control']['hashes'][file]:
                raise ValueError('Inconsistent comparison')
        timeline=read(root/key/'timeline.json')
        video=root/key/'video.mp4'
        if (timeline['scenes']!=base['scenes'] or timeline['frames']!=base['frames']
                or timeline['sha256']!=report['hashes']['video.mp4'] or audio_hash(video)!=audio):
            raise ValueError('Comparison needs identical scenes, timing and audio')
        checks[key]=pixel_check(video)
    result=dict(rank(reports),source=source,audio=audio,patterns=board['patterns'],
                model=reports['control']['model'],measurements=checks,published=False)
    from .concept_page import render
    save(root/'index.html',render(result))
    save(root/'comparison.json',result)
    return dict(result,preview=str(root/'index.html'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('campaign')
    parser.add_argument('--source',required=True)
    args=parser.parse_args()
    os.umask(0o077)
    try:
        result=run(args.folder.resolve(),args.campaign,args.source)
        print(json.dumps(result,indent=2,ensure_ascii=False))
        if not result['winner']:
            raise SystemExit(2)
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
        parser.exit(1,f'Concept comparison stopped: {exc}\n')


if __name__=='__main__':
    main()
