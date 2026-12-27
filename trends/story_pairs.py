"""Compare ordered motifs in local reports. Raw view gaps are descriptive only."""
import argparse
from html import escape as e
from itertools import combinations
import json
import os
from pathlib import Path
import re
import sys

from campaign.__main__ import private_dir
from .content import local_only
from .radar import report_id
from .storage import read,save

MOTIFS={
 'desk':('Рабочее место',r'\b(?:desk|laptop|computer|workstation|monitor)\b'),
 'call':('Видеозвонок',r'\b(?:video (?:conference|call|meeting)|zoom meeting|video feeds|webcam)'),
 'phone':('Смартфон',r'\b(?:smartphone|iphone|mobile phone|phone)\b'),
 'rest':('Диван или кровать',r'\b(?:sofa|couch|bed)\b'),
 'audio':('Запись или волна',r'\b(?:waveform|recording interface|audio recorder|voice recorder)'),
 'wearable':('Носимое устройство',r'\b(?:oval.shaped|capsule.shaped|pendant|necklace|wearable|clipped)'),
 'package':('Упаковка',r'\b(?:packaging|package|box|unbox\w*)\b'),
 'app':('Экран приложения',r'\b(?:settings|app interface|menu|meeting summary|summary screen|app store)'),
 'write':('Записи от руки',r'\b(?:notebook|handwriting|writing on|pen and paper)\b'),
 'food':('Приготовление',r'\b(?:cooking|mixing bowl|frying pan|chopping)\b'),
 'result':('Готовое блюдо',r'\b(?:plated|serving dish|plate of)\b'),
}


def signature(data):
    result={}
    for row in data['evidence']:
        if row['id'][0]!='V':
            continue
        text=row.get('wide_text','')+' '+row['text']
        for tag,(_,pattern) in MOTIFS.items():
            if re.search(pattern,text,re.I):
                result.setdefault(tag,dict(ref=row['id'],time=row['start']))
    return result


def shared(a,b):
    # At least three events, including a distinctive action/setting. Equal
    # timestamps can co-occur, but cannot by themselves establish a sequence.
    common=sorted(set(a)&set(b),key=lambda k:(a[k]['time'],b[k]['time'],k))
    paths=[]
    for i,k in enumerate(common):
        prefix=max((paths[j] for j,x in enumerate(common[:i]) if b[x]['time']<=b[k]['time']),
                   key=len,default=[])
        paths.append(prefix+[k])
    match=max(paths,key=len,default=[])
    if (len(match)<3 or not set(match)-{'desk','phone','app'} or
            any(len({s[k]['time'] for k in match})<2 for s in [a,b])):
        return []
    return match


def compare(a,b):
    if a['post'].split(':')[0]!=b['post'].split(':')[0] or a['digest']==b['digest']:
        return None
    events=shared(a['events'],b['events'])
    if not events:
        return None
    coverage=len(events)/len(set(a['events'])|set(b['events']))
    if coverage<.5:
        return None
    fair=(a['creator']==b['creator'] and a['placement']==b['placement']=='organic'
          and a['views72'] is not None and b['views72'] is not None)
    measure='views72' if fair else 'latest'
    if any(r[measure] is None for r in (a,b)):
        return None
    high,low=sorted([a,b],key=lambda r:r[measure],reverse=True)
    return dict(events=events,coverage=round(coverage,3),measure=measure,
                higher=high['post'],lower=low['post'],tie=high[measure]==low[measure],
                ratio=round(high[measure]/low[measure],2) if low[measure]>0 else None)


def render(data):
    pages=['''<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Похожие сюжеты</title><style>body{max-width:920px;margin:auto;padding:32px;background:#eff3f4;color:#19344a;font:16px/1.55 system-ui}article{background:white;padding:20px;border-radius:14px;margin:18px 0}a{color:#006750}h2{font-size:19px}small{display:block;color:#495965}p{overflow-wrap:anywhere}</style>
<h1>Похожие сюжеты</h1>''',
           f"<p>Разборов с кадрами — {len(data['clips'])}. Найдено пар — {len(data['pairs'])}.</p>",
           '<p>Сопоставлены первые появления мотивов в описаниях кадров. Сверьте сходство по ссылкам. У разных авторов и замеров разного возраста разница просмотров не показывает качество сценария или причину роста.</p>']
    for pair in data['pairs']:
        label='Один автор, органика, 72 часа' if pair['measure']=='views72' else 'Архивные счётчики · условия несопоставимы'
        ratio='Равные значения' if pair['tie'] else (f"{pair['ratio']}×" if pair['ratio'] else 'Без отношения')
        pages.append(f'<article><small>{label} · {ratio}</small><h2>'+' → '.join(MOTIFS[t][0] for t in pair['events'])+'</h2>')
        for post in (pair['higher'],pair['lower']):
            row=data['clips'][post]
            target='../analysis/'+row['report']+'/index.html'
            refs=' · '.join(f'<a href="{target}#{row["events"][k]["ref"]}">{row["events"][k]["time"]} с</a>' for k in pair['events'])
            pages.append(f'<p><a href="{target}">@{e(row["creator"])}</a> · {row[pair["measure"]]:,} просмотров · {row["duration"]:.1f} с<br>{refs}<small>Публикация {e(row["published"] or "—")} · Замер {e(row["measured"] or "—")}</small></p>')
        pages.append('</article>')
    pages.append('</html>')
    return '\n'.join(pages)


def run(folder,posts):
    profile=read(folder/'product.json')
    root=private_dir(folder/'trends')
    reports=root/'analysis'
    if reports.is_symlink():
        raise ValueError('Unexpected report link')
    keys=posts or sorted(p.stem.replace('-',':',1) for p in reports.glob('*.json'))
    clips={}
    for k in dict.fromkeys(keys):
        key=report_id(root,k,profile)
        if not key:
            if posts:
                raise ValueError('Expected a local report for each requested post')
            continue
        a=read(reports/key/'analysis.json')
        src=a.get('source')
        if a.get('partial') or not src or not a.get('vision',{}).get('scenes'):
            continue
        score=src.get('score') or {}
        clips[k]=dict(post=k,report=key,creator=src['creator'],placement=src['placement'],
                      latest=src['latest'],published=src['published'],measured=src['measured'],
                      views72=score.get('value') if src['confidence']=='matched_72h' else None,
                      duration=a['duration'],digest=a['media_sha256'],events=signature(a))
    pairs=[p for a,b in combinations(clips.values(),2) if (p:=compare(a,b))]
    pairs.sort(key=lambda p:(p['measure']=='views72',p['coverage'],len(p['events'])),reverse=True)
    dest=private_dir(root/'story-pairs')
    result=dict(clips=clips,pairs=pairs)
    save(dest/'pairs.json',result)
    save(dest/'index.html',render(result))
    return dict(report=str(dest/'index.html'),clips=len(clips),pairs=len(pairs))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--post',action='append')
    args=parser.parse_args()
    os.umask(0o077)
    sys.addaudithook(local_only)
    try:
        print(json.dumps(run(args.folder.resolve(),args.post)))
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
