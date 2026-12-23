"""Turn creator-balanced observations into camera directions, never product copy."""
from production.patterns import snapshot
from trends.__main__ import save
from .__main__ import private_dir
from .scripts import fingerprint


def direct(report, entry, *, timed=False):
    item,variant,cfg=entry
    channel=item['slug'].split('-')[-1]
    group=report['channels'][channel]
    # Only let outliers drive direction when a comparison group actually exists.
    pool='outliers' if min(group[k]['authors'] for k in ('outliers','comparison'))>=3 else 'all'
    sample=group[pool]
    usable=sample['authors']>=3
    active=usable and sample['changes_per_10s']>=1
    still=usable and sample['opening_changes']==0
    central=usable and sample['zones'].get('middle',0)>sample['authors']/2
    phrases=usable and sample['reviewed_styles']['captions'].get('static',0)>=sample['authors']/2
    corner=usable and sum(n for k,n in sample['face_zones'].items() if k.startswith('small-'))>sample['authors']/2
    shots=[]
    for i,(b,s) in enumerate(zip(variant['blocks'],cfg['scenes'])):
        mode=s['layout']
        if mode=='cta':
            role='invitation'
        elif mode=='evidence':
            role='replay' if b['track']=='CLIP' else 'proof'
        elif s.get('corrected'):
            role='outcome'
        else:
            role='hook' if i==0 else 'setup'
        camera='hold'
        if role in ('proof','replay'):
            camera='focus'
        elif role=='hook' and not still:
            camera='push'
        elif role=='outcome':
            camera='reveal'
        framing='off'
        if cfg.get('presenter'):
            framing='lead' if role=='hook' and not (central or corner) else 'corner'
        shots.append(dict(role=role,start=b['start'],end=b['end'],headline=s['headline'],
                          camera=camera,zoom=1.0 if camera=='hold' else (1.08 if active else 1.035),
                          presenter=framing,caption='phrase' if phrases else 'emphasis',
                          entry_frames=5 if active else 9,layout=mode,
                          evidence=s.get('capture') or s.get('image'),
                          destination=bool(mode=='cta' or s.get('show_destination'))))
    return dict(version=1,variant=variant['id'],channel=channel,patterns=report['id'],pool=pool,
                authors=sample['authors'],references=sample['ids'],timing='voice' if timed else 'estimate',
                policy='observed' if usable else 'defaults',
                reasons=[
                    'Only a channel with at least three independent authors can influence the layout.',
                    'Stable opening' if still else 'Default opening push',
                    'Quick entrances' if active else 'Gentle entrances',
                    'Static phrase captions' if phrases else 'Progressive emphasis',
                    'Keep presenter in corner' if central or corner else 'Lead presenter when available',
                    'Retain script order, authentic proof and audio timing.'],
                shots=shots)


def preview(folder, home, package, batch):
    report,_=snapshot(folder)
    draft=dict(package=package,product=report['product'],boards=[direct(report,e) for e in batch])
    dest=private_dir(private_dir(home/'storyboards')/fingerprint(draft))/'storyboard.json'
    save(dest,draft)
    return dict(storyboard=str(dest),patterns=report['id'],published=False)
