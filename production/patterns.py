"""Visual Pattern Intelligence over the existing offline research snapshot."""
import argparse
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
from statistics import median

from campaign.__main__ import private_dir
from campaign.scripts import fingerprint, checksum
from trends.collect import read
from .pattern_page import render
from trends.__main__ import save

ZONES = ('top','middle','bottom')
STAGES = ('product','proof','cta')
STYLES = {'presenter': ('full','corner','absent','mixed'),
          'captions': ('static','phrase','word','absent'),
          'camera': ('fixed','push','pan','cut','mixed')}


def number(value, high):
    if type(value) not in (int,float) or not math.isfinite(value) or not 0 <= value <= high:
        raise ValueError('Invalid visual measurement')
    return value


def intervals(scan, delta, changes):
    """Disjoint early, middle and closing windows. Never invent samples in short clips."""
    end=scan['seconds']
    fps=scan['fps']
    grid=scan.get('activity_3x3')
    if grid is not None:
        if len(grid)!=len(delta)-1 or any(len(row)!=9 for row in grid):
            raise ValueError('Incomplete motion grid')
        for row in grid:
            for value in row:
                number(value,1)
    tail=max(3,end-3)
    windows={}
    for key,start,stop in [('first_second',0,1),('hook',1,3),('body',3,tail),('close',tail,end)]:
        stop=min(stop,end)
        if start>=stop:
            continue
        ids=[i for i in range(1,len(delta)) if start<=i/fps<stop]
        samples=[s for s in scan['ocr'] if start<=s['t']<stop]
        peak=max(ids,key=delta.__getitem__) if ids else None
        zone=None
        if grid and ids:
            totals=[sum(grid[i-1][j] for i in ids) for j in range(9)]
            if max(totals)>0:
                y,x=divmod(totals.index(max(totals)),3)
                zone=ZONES[y]+'-'+('left','center','right')[x]
        windows[key]=dict(start=start,end=round(stop,3),samples=len(ids),
            motion=round(median(delta[i] for i in ids),4) if ids else None,
            peak_at=peak/fps if peak and delta[peak] else None,active_zone=zone,
            changes=sum(start<=t<stop for t in changes),
            words=median(number(s['words'],10000) for s in samples) if samples else None)
    return windows


def partial_observation(item, channel, audit):
    # Sparse manual inspections never contribute timing, motion or matched cohorts.
    if not audit or audit.get('visual') is not True:
        return None
    if (audit.get('creator')!=item.get('creator') or audit.get('platform')!=channel
            or audit.get('brand')!=item.get('brand')
            or not isinstance(item.get('creator'),str) or not item['creator'].strip()):
        return None
    kind=audit.get('kind') or audit.get('format')
    if not isinstance(kind,str) or not kind.strip():
        return None
    times=sorted({number(t,86400) for t in audit.get('times',[])})
    return dict(id=item['id'],creator=item['creator'],format=kind,times=times,
                scope='sampled' if times else 'fragment',scene=audit.get('scene'),
                source=audit.get('url'),measured=audit.get('measured'))


def describe(scan, notes=None):
    duration = number(scan['seconds'],120)
    fps = number(scan['fps'],120)
    frames = scan['frames']
    if (duration < .25 or not fps or type(frames) is not int or frames < 1
            or abs(duration*fps-frames)>1.01 or len(scan['delta'])!=frames
            or not re.fullmatch('[a-f0-9]{64}',scan['sha256'])):
        raise ValueError('Incomplete frame scan')
    changes = [number(t,duration) for t in scan['change_seconds']]
    edges = [0,*changes,duration]
    if edges != sorted(set(edges)):
        raise ValueError('Invalid change times')
    delta = [number(v,1) for v in scan['delta']]
    samples = scan['ocr']
    zones = Counter()
    brands, opening = [], []
    for o in samples:
        t = number(o['t'],duration)
        if len(o['zones'])!=3 or not isinstance(o['brand_hits'],list):
            raise ValueError('Invalid OCR sample')
        for key,value in zip(ZONES,o['zones']):
            zones[key] += number(value,10000)
        if t < 3:
            opening.append(number(o['words'],10000))
        if o['brand_hits']:
            brands.append(t)
    reviewed = {}
    if notes is not None:
        if (not isinstance(notes,dict) or notes.get('sha256')!=scan['sha256']
                or set(notes)-{'sha256','source',*STYLES,*STAGES}
                or not isinstance(notes.get('source'),str) or not notes['source'].strip()):
            raise ValueError('Missing or stale shot note provenance')
        reviewed['source'] = notes['source']
        for field,allowed in STYLES.items():
            if field in notes:
                if notes[field] not in allowed:
                    raise ValueError('Unknown visual style')
                reviewed[field] = notes[field]
        for field in STAGES:
            if field in notes:
                reviewed[field] = number(notes[field],duration)
    faces=scan.get('face_zones',[])
    if not isinstance(faces,list) or any(not re.fullmatch(
            r'unknown|(small|large)-(top|middle|bottom)-(left|center|right)',zone) for zone in faces):
        raise ValueError('Invalid face zones')
    known=Counter(x for x in faces if x!='unknown')
    return dict(windows=intervals(scan,delta,changes),face_zones=faces,face_mode=known.most_common(1)[0][0] if known else None,
                sha256=scan['sha256'],seconds=duration,fps=fps,frames=frames,changes=changes,
                segments=[round(b-a,3) for a,b in zip(edges,edges[1:])],
                changes_per_10s=round(10*len(changes)/duration,3),
                motion=round(median(delta[1:] or delta),4),
                first_change=changes[0] if changes else None,
                first_brand_text=min(brands,default=None),ocr_samples=len(samples),
                opening_words=median(opening) if opening else None,
                text_zone=zones.most_common(1)[0][0] if sum(zones.values()) else None,
                zone_words=dict(zones),reviewed=reviewed)


def summarize(rows):
    # A creator with many clips gets one vote, even if the clips have high reach.
    groups=defaultdict(list)
    for row in rows:
        groups[row['creator'].casefold().lstrip('@')].append(row)
    def typical(metric):
        values=[]
        for group in groups.values():
            observed=[metric(r) for r in group if metric(r) is not None]
            if observed:
                values.append(median(observed))
        return round(median(values),3) if values else None
    def votes(metric):
        totals=Counter()
        for group in groups.values():
            signals=Counter(metric(x) for x in group if metric(x))
            if signals:
                totals[signals.most_common(1)[0][0]]+=1
        return dict(totals.most_common())
    return dict(clips=len(rows),authors=len(groups),scope='exploratory' if len(groups)<3 else 'descriptive',
                ids=[r['id'] for r in rows],median_segment=typical(lambda r:median(r['segments'])),
                changes_per_10s=typical(lambda r:r['changes_per_10s']),
                opening_changes=typical(lambda r:sum(t<3 for t in r['changes'])),
                motion=typical(lambda r:r['motion']),opening_words=typical(lambda r:r['opening_words']),
                zones=votes(lambda r:r['text_zone']),face_zones=votes(lambda r:r['face_mode']),
                reviewed_styles={key:votes(lambda r:r['reviewed'].get(key)) for key in STYLES},
                reviewed_seconds={key:typical(lambda r:r['reviewed'].get(key)) for key in STAGES})


def analyze(folder):
    base=folder/'production'
    for sub in (base,base/'signals',folder/'trends'):
        if sub.resolve()!=sub:
            raise ValueError('Unexpected research link')
    profile=read(folder/'product.json')
    ranking=read(base/'ranking.json',{'ranking':{}})['ranking']
    trend=read(folder/'trends'/'report.json',{})
    if trend and trend.get('product')!=profile['name']:
        raise ValueError('Trend report belongs to another product')
    indexed={(r['platform'],r['id']):r for r in trend.get('rows',[])}
    notes=read(base/'shot-notes.json',{})
    audit=read(folder/'hook-audit.json',{})
    rows,channels,skipped=[],{},[]
    for platform,channel in [('tiktok','tiktok'),('instagram','reels')]:
        clips=[]
        partial=[]
        reviewed=[]
        formats=defaultdict(set)
        seen=set()
        ids=set()
        for item in ranking.get(platform,[]):
            code=item['id']
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',code):
                raise ValueError('Invalid ranked clip ID')
            if code in ids:
                skipped.append(dict(channel=channel,id=code,reason='duplicate_id'))
                continue
            ids.add(code)
            scan=read(base/'signals'/(code+'.json'))
            author=item.get('creator')
            review=partial_observation(item,channel,audit.get('records',{}).get(code))
            if scan is None and review:
                partial.append(review)
            if scan is None or not isinstance(author,str) or not author.strip():
                skipped.append(dict(channel=channel,id=code,reason='missing_scan' if scan is None else 'missing_creator'))
                continue
            metrics=describe(scan,notes.get(code))
            if metrics['sha256'] in seen:
                skipped.append(dict(channel=channel,id=code,reason='duplicate_footage'))
                continue
            seen.add(metrics['sha256'])
            if review:
                reviewed.append(review)
            info=indexed.get((channel,code),{})
            score=(info.get('score') or {}).get('ratio') if (
                info.get('creator')==author and info.get('metric')=='views'
                and info.get('confidence')=='matched_72h') else None
            if type(score) not in (float,int) or not math.isfinite(score):
                score=None
            clips.append(dict(id=code,channel=channel,creator=author.strip(),brand=item.get('brand'),
                              views=item.get('views'),measured=item.get('measured'),relative_views=score,**metrics))
        rows.extend(clips)
        for clip in reviewed+partial:
            formats[clip['format']].add(clip['creator'].casefold().lstrip('@'))
        channels[channel]=dict(partial=partial,
                               visual_authors=len({r['creator'].casefold().lstrip('@') for r in clips+partial}),
                               frame_count=sum(r['frames'] for r in clips),
                               sampled_times=sum(len(r['times']) for r in partial),
                               format_authors={k:len(v) for k,v in sorted(formats.items(),key=lambda kv:-len(kv[1]))},
                               ranked=len(ranking.get(platform,[])),all=summarize(clips),
                               outliers=summarize([c for c in clips if (c['relative_views'] or 0)>=2]),
                               comparison=summarize([c for c in clips if c['relative_views'] is not None and c['relative_views']<2]))
    return dict(version=2,audit_date=audit.get('date'),product=profile['name'],channels=channels,clips=rows,skipped=skipped,
                caveat='Image changes include camera motion. OCR includes UI. Missing annotations are unknown. No conversion inference.')


def snapshot(folder):
    report=analyze(folder)
    report['id']=fingerprint(report)
    base=private_dir(folder/'production')
    dest=private_dir(private_dir(base/'patterns')/report['id'])
    save(dest/'patterns.json',report)
    save(dest/'patterns.html',render(report))
    return report,dest


def scan_media(folder, media, faces=False, fps=4):
    from production.frames import scan
    base=private_dir(folder/'production')
    ranking=read(base/'ranking.json')['ranking']
    target=private_dir(base/'signals')
    profile=read(folder/'product.json')
    names=[profile['name'],*profile.get('competitors',[]),*profile.get('ocrAliases',[])]
    language=profile.get('ocrLanguage') or ('rus+eng' if profile.get('language')=='ru' else 'eng')
    if not re.fullmatch('[a-zA-Z0-9_+]+',language):
        raise ValueError('Invalid OCR language')
    count=0
    with tempfile.TemporaryDirectory() as temp:
        tool=None
        if faces:
            tool=Path(temp)/'zones'
            subprocess.run(['swiftc',str(Path(__file__).with_name('face-zones.swift')),'-o',str(tool)],
                           check=True,timeout=120)
        for rows in ranking.values():
            for item in rows:
                code=item['id']
                if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',code):
                    raise ValueError('Invalid clip ID')
                path=media/(code+'.mp4')
                if path.is_symlink():
                    raise ValueError('Unexpected clip link')
                if not path.is_file():
                    continue
                dest=target/(code+'.json')
                prior=read(dest)
                original=checksum(path)
                if prior and prior.get('sha256')!=original:
                    raise ValueError('Clip changed under a ranked ID. Review the source before replacing its scan.')
                if not prior or (faces and not prior.get('face_zones')) or fps>prior['fps'] or 'activity_3x3' not in prior:
                    if prior and prior.get('face_zones') and not faces:
                        raise ValueError('Rescan with --faces to retain face observations')
                    measurement=scan(path,names=names,language=language,face_tool=tool,fps=max(fps,prior['fps'] if prior else 4))
                    if measurement['sha256']!=original:
                        raise ValueError('Clip changed during scan')
                    save(dest,measurement)
                count+=1
    if not count:
        raise ValueError('No ranked local clips found')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--media',type=Path)
    parser.add_argument('--faces',action='store_true')
    parser.add_argument('--fps',type=int,choices=(4,8))
    args=parser.parse_args()
    if args.fps and not args.media:
        parser.error('--fps requires --media')
    if args.faces and not args.media:
        parser.error('--faces requires --media')
    os.umask(0o077)
    try:
        folder=args.folder.resolve()
        if args.media:
            scan_media(folder,args.media.resolve(),args.faces,args.fps or 4)
        report,path=snapshot(folder)
        stats={k:dict(v['all'],ranked=v['ranked'],frames=v['frame_count'],partial=len(v['partial']),
                      sampled_times=v['sampled_times'],visual_authors=v['visual_authors'])
               for k,v in report['channels'].items()}
        print(json.dumps(dict(report=str(path/'patterns.json'),html=str(path/'patterns.html'),channels=stats),indent=2))
    except (ValueError,TypeError,OSError,KeyError,subprocess.SubprocessError) as exc:
        parser.exit(1,f'Visual analysis stopped: {exc}\n')


if __name__=='__main__':
    main()
