"""Local, source-bound editorial stories. No provider, site or product defaults."""
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import textwrap
import unicodedata

from PIL import Image

from .audience import digest, normalized
from .engine import narration
from .build import compile_kit, read


def words(s):
    return set(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC',s).casefold()))


def text(value, limit=160):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or not value.isprintable():
        raise ValueError('Missing or invalid editorial text or reference')
    return value.strip()


def line(value):
    value=text(value,60)
    if (value.casefold() in ('hook','cta') or not words(value)
            or len(textwrap.wrap(value,32,break_long_words=False))>2
            or any(len(w)>22 for w in value.split())):
        raise ValueError('Shorten a spoken line to two lines of 32 characters')
    return value


def records(product):
    sources=[product/name for name in ('archive.json','archive.sqlite') if (product/name).exists()]
    if len(sources)!=1 or sources[0].is_symlink() or not sources[0].is_file():
        raise ValueError('Use exactly one local archive.json or archive.sqlite')
    src=sources[0]
    if src.suffix=='.json':
        data=read(src)
        if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('entries'),list):
            raise ValueError('Expected a version 1 archive with entries')
        yield from data['entries']
    else:
        # Fixed query against an export, never SQL supplied in the archive.
        db=sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)
        try:
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='smm_archive'").fetchone():
                raise ValueError('Missing smm_archive export table')
            for (raw,) in db.execute('SELECT record_json FROM smm_archive'):
                yield json.loads(raw)
        except sqlite3.Error as exc:
            raise ValueError('Invalid archive.sqlite export') from exc
        finally:
            db.close()


def select(product,topic):
    query=words(text(topic,120))
    if not query:
        raise ValueError('Provide a searchable topic')
    candidates=[]
    for row in records(product):
        if not isinstance(row,dict) or row.get('approved') is not True:
            continue
        tags=row.get('tags',[])
        if not isinstance(tags,list):
            raise ValueError('Expected a list of topic tags')
        title=words(text(row.get('title')))
        labels=[words(text(t)) for t in tags]
        key=words(text(row.get('id')))
        if not query <= title.union(key,*labels):
            continue
        rank=(query==key,query==title,query in labels,len(query & title))
        candidates.append((rank,row))
    if not candidates:
        raise ValueError('No approved story matches all topic terms. Check the index or add tags.')
    best=max(r for r,_ in candidates)
    hits=[row for r,row in candidates if r==best]
    if len(hits)!=1:
        raise ValueError('Ambiguous topic. Use a unique archive ID or a more specific topic.')
    return hits[0]


def inputs(product,args):
    row=select(product,args.topic)
    if row.get('sample') and not args.plan_only:
        raise ValueError('Sample archives are for planning only')
    if row.get('product')!=read(product/'product.json')['name']:
        raise ValueError('Archive belongs to another product')
    facts=row.get('facts')
    if not isinstance(facts,list) or not 2<=len(facts)<=5:
        raise ValueError('Choose two to five sourced facts for one short story')
    title=text(row['title'],56)
    if not args.plan_only and ('hooks' not in row or 'closing' not in row):
        raise ValueError('Write two story openings and a closing before rendering. Preview with --plan-only.')
    hooks=row.get('hooks',[title, 'What is the story behind this picture?'])
    closing=row.get('closing',['Save this story for later.', 'Which detail surprised you most?'])
    if not isinstance(hooks,list) or not isinstance(closing,list) or not closing:
        raise ValueError('Expected openings and endings')
    hooks=[line(v) for v in hooks]
    if len(set(map(normalized,hooks)))!=len(hooks) or len(hooks)<2:
        raise ValueError('Supply at least two distinct openings')
    story=dict(id=text(row['id']),title=title,hooks=hooks,closing=[line(v) for v in closing],
               section=text(row.get('section','From the archive'),32),facts=[])
    files={'product.json':product/'product.json'}
    media=product/'media'
    if media.is_symlink() or files['product.json'].is_symlink():
        raise ValueError('Use local product files')
    for i,f in enumerate(facts):
        if not isinstance(f,dict) or f.get('cleared') is not True:
            raise ValueError('Confirm image rights before selecting a fact')
        rel=Path(text(f.get('photo'),420))
        if rel.is_absolute() or '..' in rel.parts:
            raise ValueError('Expected a relative photo path')
        photo=(media/rel).resolve()
        if not photo.is_relative_to(media) or not photo.is_file() or photo.stat().st_size>32000000:
            raise ValueError('Missing or invalid product photo')
        with Image.open(photo) as im:
            if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>40000000:
                raise ValueError('Expected a JPEG, PNG or WebP photo up to 40 MP')
            im.verify()
        kind=f.get('kind')
        if kind not in ('photo','document','illustration'):
            raise ValueError('Identify the visual as photo, document or illustration')
        name=f'plate-{i}.img'
        files['media/'+name]=photo
        alternatives=f.get('alternatives',[])
        if not isinstance(alternatives,list):
            raise ValueError('Expected approved alternatives')
        story['facts'].append(dict(text=line(f.get('text')),alternatives=[line(v) for v in alternatives],
            source=text(f.get('source'),500),excerpt=text(f.get('excerpt'),700),
            heading=text(f.get('heading'),34),image=name,photo=str(rel),kind=kind,
            credit=text(f.get('credit'),45),rights=text(f.get('rights'),200)))
    if len(set(normalized(f['text']) for f in story['facts']))!=len(facts):
        raise ValueError('Repeated archive fact')
    identity=dict(version=1,mode='editorial',topic=args.topic,channel=args.channel,take=args.take,
                  story=story,files={k:digest(v) for k,v in files.items()})
    narration.identify(identity,args)
    key=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()[:24]
    if getattr(args,'from_job',None) and args.from_job!=key:
        raise ValueError('Archive or topic changed. Start a new series.')
    return key,files,identity


def options(story):
    return dict(hook=story['hooks'],**{'fact'+str(i):[f['text'],*f['alternatives']]
                for i,f in enumerate(story['facts'],1)},closing=story['closing'])


def plan(job,args,script,write):
    entry=read(job/'inputs.json')['story']
    choices=options(entry)
    original={k:lines[0] for k,lines in choices.items()}
    take=int(args.take=='B')
    original['hook']=entry['hooks'][take]
    current=script or original
    if set(current)!=set(choices) or any(s not in choices[k] for k,s in current.items()):
        raise ValueError('Unapproved archive line')
    hooks=entry['hooks'][:2]
    if current['hook']==hooks[1-take]:
        hooks.reverse()
    else:
        hooks[take]=current['hook']
    facts=entry['facts']
    slug='story-'+job.name[:12]
    rows,shots=[],[]
    frames=0
    for i,(role,fact) in enumerate(zip(choices,[facts[0],*facts,facts[-1]])):
        spoken=current[role]
        length=max(len(s.split()) for s in (hooks if role=='hook' else [spoken]))
        frames+=math.ceil(30*max(2.1,length/2.55+.35))
        heading=entry['title'] if role=='hook' else fact['heading']
        if role=='closing':
            heading=entry['section']
        rows.append([frames/30,fact['source'],heading,'hook' if role=='hook' else spoken,'VO'])
        shots.append(dict(kind='archive',role=role,image=fact['image'],heading=heading,
                     section=entry['section'],credit=fact['credit'],medium=fact['kind'],delay=.10,
                     caption_y=1360,split=len(spoken.split())//2 if len(spoken)>22 else 0))
    direction=dict(mode='editorial',slug=slug,name=entry['title'],channel=args.channel,
                   keyword=args.topic,refs=[],why='Approved archive · '+entry['id'],props=entry['section'],
                   archive=facts,hooks=hooks,scenes=rows)
    recipe=dict(mode='editorial',keyword=args.topic,media=str(Path('jobs')/job.name/'media'),
                scenes=shots,voice='af_heart',speed=1.0,focus=[])
    narration.configure(recipe,narration.selection(args))
    write(job/'direction.json',[direction])
    write(job/'recipe.json',recipe)
    write(job/'evidence.json',dict(mode='editorial',topic=args.topic,story=entry))
    (job/'production').mkdir(exist_ok=True)
    write(job/'production/ranking.json',dict(method='Archive',ranking={}))
    compile_kit(job)
    return slug+'-'+args.take


def revise(best,history,report):
    # Only source-bound alternatives are eligible. Do not ask a model to invent facts.
    story=read(Path(best['job'])/'inputs.json')['story']
    pool=options(story)
    facts=[k for k in pool if k.startswith('fact')]
    if report['blockers'] and any(b not in ('Слишком быстрые субтитры','Проверьте читаемость встроенных субтитров')
                                  for b in report['blockers']):
        return {}
    for key in sorted(report['criteria'],key=lambda k:report['criteria'][k]['score']):
        if report['criteria'][key]['score']>=8 and not report['blockers']:
            continue
        targets={'hook':['hook'],'pain':['hook'],'retention':['hook',*facts],
                 'click':['closing'],'muted':list(pool),'pace':list(pool)}.get(key,facts)
        for field in targets:
            previous={normalized(h['script'][field]) for h in history}
            for value in pool[field]:
                if normalized(value) not in previous and (key not in ('pace','muted')
                        or len(value)<len(best['script'][field])):
                    return {field:value}
    return {}
