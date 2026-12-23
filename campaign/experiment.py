"""One control, one isolated challenger per factor. No publishing or paid providers."""
import argparse
from copy import deepcopy
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import wave

from production import audience, motion, patterns
from trends.collect import read
from trends.__main__ import save
from trends.scripts import clean, fits
from . import concepts, cta, render, storyboard
from .__main__ import private_dir
from .scripts import checksum, fingerprint, speaking_time

METRICS={'hook':'hook','visual':'retention','cta':'click'}


def screen(hooks, endings, middle, visual):
    """Only apply timing and duplication checks. No synthetic conversion forecasts."""
    if (not all(isinstance(h,str) for h in hooks) or len(hooks) not in (2,3)
            or len(set(map(clean,hooks)))!=len(hooks) or not all(map(clean,hooks))):
        raise ValueError('Supply distinct hooks')
    if len(endings)!=2 or clean(endings[0])==clean(endings[1]):
        raise ValueError('Supply a different closing line')
    rows=[]
    for h,v,c in product(range(len(hooks)),range(2),range(2)):
        factors=[key for key,changed in zip(METRICS,(h,v,c)) if changed]
        duration=round(max(2,speaking_time(hooks[h]))+middle+max(2.7,speaking_time(endings[c])),2)
        reason='control' if not factors else 'multiple changes' if len(factors)>1 else 'test'
        if not fits(hooks[h]) or speaking_time(hooks[h])>3:
            reason='opening exceeds limit'
        elif duration>30:
            reason='over 30 seconds'
        rows.append(dict(hook=h,visual=visual if v else 'control',closing=c,seconds=duration,
                         factors=factors,decision=reason))
    # Favor the approved A/B pair. An optional third opening can replace an overlong hook.
    for factor in METRICS:
        candidates=[r for r in rows if r['factors']==[factor] and r['decision']=='test']
        if not candidates:
            raise ValueError('No suitable isolated '+factor+' test. Check copy length.')
        for row in candidates[1:]:
            row['decision']='reserve'
    return rows


def prepare(folder,campaign,source,options):
    home,cut,entry,timeline,audit=concepts.source_cut(folder,campaign,source)
    origin=read(cut/'inputs.json')
    package=origin['package']
    data=read(home/'scripts'/package/'briefs.json')
    item,_,_=entry
    if not isinstance(options,dict) or set(options)-{'source','extra_hook','closing','visual'}:
        raise ValueError('Unexpected experiment options')
    if options and options.get('source')!=source:
        raise ValueError('Bind the experiment options to this cut')
    visual=options.get('visual','spotlight')
    if visual not in concepts.ALTERNATIVES:
        raise ValueError('Select paper or spotlight')
    script=origin['script']
    blocks=script['blocks']
    if len(blocks)<3 or blocks[0]['track']!='VO' or blocks[-1]['track']!='VO':
        raise ValueError('Use a spoken opening and close with proof in between')
    hooks=[blocks[0]['spoken'],next(v['blocks'][0]['spoken'] for v in item['variants'] if v['id']!=script['id'])]
    if 'extra_hook' in options:
        hooks.append(options['extra_hook'])
    # The alternative is either a private approved action or the original fixed brief ending.
    base=next(i for i in data['items'] if i['slug']==item['slug'])
    original=next(v for v in base['variants'] if v['id']==script['id'])
    base_cfg=render.recipe(folder,base,original,read(home/'ad-production.json'))
    closing=options.get('closing')
    fields={'action','benefit','moment','spoken_destination'}
    if closing is None and 'cta_revision' not in origin:
        # Reuse the campaign's approved invitation without inventing an offer.
        config=read(home/'ad-cta.json',{})
        card=config.get('stories',{}).get(script['id'],{})
        if (config.get('package')!=package or config.get('product')!=data['name']
                or card.get('source')!=source or not fields.issubset(card)):
            raise ValueError('Supply an approved alternate closing via --input or a matching CTA card')
        closing={k:card[k] for k in fields}
    alternative=deepcopy(original)
    alt_cfg=deepcopy(base_cfg)
    if closing is not None:
        if not isinstance(closing,dict) or set(closing)!=fields:
            raise ValueError('Expected action, benefit, moment and spoken_destination')
        card=dict(closing,source=source)
        phrases=cta.proposals(card,base_cfg['destination'])['action'][:2]
        _,(_,alternative,alt_cfg)=cta.revise(data,(base,original,base_cfg),card,phrases)
    endings=[blocks[-1]['spoken'],alternative['blocks'][-1]['spoken']]
    scenes=timeline['scenes']
    grid=screen(hooks,endings,scenes[-1]['start']-scenes[0]['end'],visual)
    selected=next(r['hook'] for r in grid if r['factors']==['hook'] and r['decision']=='test')
    report,_=patterns.snapshot(folder)
    if origin.get('motion'):
        current=storyboard.direct(report,entry,timed=True)
        previous=read(cut/'storyboard.json')
        if current['shots']!=previous['shots']:
            raise ValueError('Visual direction changed. Refresh the control before testing.')
    plan=dict(source=source,package=package,kpi=data['brief']['primary_kpi'],hooks=hooks,
              selected_hook=selected,endings=endings,visual=visual,grid=grid,patterns=report['id'],
              model=audit['model'],voice=origin['voice'],options=options,version=1)
    root=private_dir(private_dir(home/'experiments')/fingerprint(plan))
    if (root/'plan.json').exists():
        if read(root/'plan.json')!=plan:
            raise ValueError('Experiment plan changed')
    else:
        save(root/'plan.json',plan)
    def challenger(factor):
        variant,cfg=deepcopy((script,origin['layout']))
        if factor=='hook':
            variant['blocks'][0]['spoken']=hooks[selected]
            cfg['scenes'][0]['split']=len(hooks[selected].split())//2
        elif factor=='cta':
            variant['blocks'][-1]=deepcopy(alternative['blocks'][-1])
            last=deepcopy(alt_cfg['scenes'][-1])
            if 'qualifier' in cfg['scenes'][-1]:
                last['qualifier']=cfg['scenes'][-1]['qualifier']
            cfg['scenes'][-1]=last
        else:
            raise ValueError('Unknown copy test')
        # plan() and prepare() must use exactly the same working variant.
        story=dict(base,variants=[variant])
        return dict(data,items=[story]),(story,variant,cfg)
    return home,root,cut,entry,timeline,audit,plan,report,challenger


def copy_cut(folder,home,root,plan,report,challenger,factor):
    data,entry=challenger(factor)
    control=read(home/'cuts'/plan['source']/'inputs.json')
    result=render.make_cut(folder,home,plan['package'],data,entry,plan['voice'],
        visual=report if control.get('motion') else None,experiment=root/factor)
    if result.get('error') or not (root/factor/'audience.json').is_file():
        raise ValueError('Incomplete local audit')
    return root/factor


def audit_cut(path,folder,control):
    """Reject stale cached assessments instead of treating a failed run as a loss."""
    if path.resolve()!=path or not path.is_dir():
        raise ValueError('Missing or linked experiment cut')
    audit=read(path/'audience.json')
    files=[path/file for file in ('video.mp4','timeline.json','subtitles.srt','voice.wav')]+[folder/'product.json']
    if (not audit or audit['model']!=control['model'] or audit['version']!=audience.VERSION
            or audit['mode']!='sales' or any(p.is_symlink() or not p.is_file() for p in files)
            or audit['hashes']!={p.name:checksum(p) for p in files}
            or audit['hashes']['product.json']!=control['hashes']['product.json']
            or read(path/'timeline.json')['sha256']!=audit['hashes']['video.mp4']
            or audience.score(audit['criteria'],audit['blockers'])!=(audit['score'],audit['passed'])):
        raise ValueError('Missing, changed or incomparable experiment audit')
    return audit


def check_copy(control,path,factor,challenger):
    """The designated line and its timing may change. Keep every other spoken scene fixed."""
    _,(_,variant,layout)=challenger(factor)
    origin=read(path/'inputs.json')
    source=read(control/'inputs.json')
    if origin['script']!=variant or origin['layout']!=layout or any(
            source[k]!=origin[k] for k in ('package','revision','campaign','variant','voice')):
        raise ValueError('Mismatched experiment inputs')
    if ('motion' in source)!=('motion' in origin):
        raise ValueError('Compositor changed in copy test')
    if 'motion' in source:
        board=read(path/'storyboard.json')
        if origin['motion']['board']!=fingerprint(board):
            raise ValueError('Changed storyboard')
        old=read(control/'storyboard.json')
        def directions(s):
            return [{k:v for k,v in shot.items() if k not in ('start','end','headline','destination')}
                    for shot in s['shots']]
        if directions(old)!=directions(board):
            raise ValueError('Visual treatment changed in copy test')
    before=read(control/'timeline.json')['scenes']
    after=read(path/'timeline.json')['scenes']
    index=0 if factor=='hook' else len(before)-1
    if len(before)!=len(after) or len(after)!=len(variant['blocks']):
        raise ValueError('Changed scene count')
    with wave.open(str(control/'voice.wav')) as ref, wave.open(str(path/'voice.wav')) as test:
        if ref.getparams()[:3]!=test.getparams()[:3]:
            raise ValueError('Changed audio format')
        rate=ref.getframerate()
        for i,(a,b) in enumerate(zip(before,after)):
            if i==index:
                continue
            ref.setpos(round(rate*a['start']))
            test.setpos(round(rate*b['start']))
            n=round(rate*(a['end']-a['start']))
            if ref.readframes(n)!=test.readframes(n):
                raise ValueError('Unrelated voice track changed')
    for i,(a,b) in enumerate(zip(before,after)):
        if i==index:
            if b['spoken']!=variant['blocks'][i]['spoken'] or b['spoken']==a['spoken']:
                raise ValueError('Missing test line')
        elif (a['spoken']!=b['spoken'] or a['track']!=b['track'] or a['action']!=b['action']
              or abs((a['end']-a['start'])-(b['end']-b['start']))>.0001):
            raise ValueError('Unrelated scene changed')


def visual_cut(folder,home,root,plan,entry,timeline,cut,control,report):
    name=plan['visual']
    expected=concepts.treatment(storyboard.direct(report,entry,timed=True),name)
    library=home/'concepts'
    if library.is_symlink():
        raise ValueError('Unexpected concepts link')
    options=[root/name]
    if not options[0].exists():
        for path in sorted(library.glob('*/comparison.json')):
            if path.resolve()!=path:
                continue
            summary=read(path)
            if summary.get('source')==plan['source'] and summary.get('patterns')==plan['patterns']:
                options.append(path.parent/name)
    for path in options:
        if path.is_symlink():
            raise ValueError('Unexpected visual link')
        if path.exists() and read(path/'storyboard.json')==expected:
            break
    else:
        motion.check_runtime()
        concepts.render_one(folder,root,cut,deepcopy(entry),timeline,expected,concepts.audio_hash(cut/'video.mp4'))
        path=root/name
    audit=audit_cut(path,folder,control)
    if (any(audit['hashes'][k]!=control['hashes'][k] for k in ('subtitles.srt','voice.wav'))
            or read(path/'timeline.json')['scenes']!=timeline['scenes']
            or concepts.audio_hash(path/'video.mp4')!=concepts.audio_hash(cut/'video.mp4')):
        raise ValueError('Visual test changed the audio or story')
    return path,audit


def compare(reports):
    if set(reports)!={'control',*METRICS}:
        raise ValueError('Incomplete experiment')
    decision=concepts.rank(reports)
    for row in decision['rows']:
        key=row.pop('concept')
        metric=METRICS.get(key,'click')
        criteria=reports[key]['criteria']
        value=criteria[metric]['score']
        row.update(factor=key,metric=metric,value=value,
                   delta=value-reports['control']['criteria'][metric]['score'],
                   explanation=criteria[metric]['note'])
    opening=[reports[k]['criteria']['hook']['score'] for k in ('control','cta')]
    decision['opening_check']=dict(control=opening[0],closing_test=opening[1],different=opening[0]!=opening[1])
    return decision


def run(folder,campaign,source,options,produce=False):
    home,root,cut,entry,timeline,control,plan,report,challenger=prepare(folder,campaign,source,options)
    if not produce:
        return dict(plan=str(root/'plan.json'),combinations=len(plan['grid']),
                    tests=[r for r in plan['grid'] if r['decision']=='test'],published=False)
    paths={'control':cut}
    reports={'control':control}
    paths['visual'],reports['visual']=visual_cut(folder,home,root,plan,entry,timeline,cut,control,report)
    for factor in ('cta','hook'):
        path=root/factor
        if not path.exists():
            if path.is_symlink():
                raise ValueError('Linked experiment output')
            if (cut/'storyboard.json').is_file():
                motion.check_runtime()
            copy_cut(folder,home,root,plan,report,challenger,factor)
        reports[factor]=audit_cut(path,folder,control)
        check_copy(cut,path,factor,challenger)
        paths[factor]=path
    decision=compare(reports)
    for row in decision['rows']:
        path=paths[row['factor']]
        actual=read(path/'timeline.json')
        row.update(path=os.path.relpath(path,root),seconds=actual['frames']/actual['fps'],
                   closing_at=actual['scenes'][-1]['start'],sha256=actual['sha256'])
    outcome=dict(decision,plan=fingerprint(plan),published=False,model=plan['model'],kpi=plan['kpi'])
    from .experiment_page import page
    save(root/'index.html',page(plan,outcome))
    save(root/'result.json',outcome)
    return dict(outcome,preview=str(root/'index.html'))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('campaign')
    p.add_argument('--source',required=True)
    p.add_argument('--input',type=Path)
    p.add_argument('--voice-provider',choices=['local'])
    args=p.parse_args()
    os.umask(0o077)
    try:
        options=read(args.input) if args.input else {}
        result=run(args.folder.resolve(),args.campaign,args.source,options,bool(args.voice_provider))
        print(json.dumps(result,indent=2,ensure_ascii=False))
        if args.voice_provider and not result['winner']:
            raise SystemExit(2)
    except (ValueError,OSError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError) as exc:
        p.exit(1,f'Creative experiment stopped: {exc}\n')


if __name__=='__main__':
    main()
