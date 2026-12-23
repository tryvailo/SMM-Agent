"""Compile product-specific editorial decisions with measured evidence into an offline kit."""
from pathlib import Path
from statistics import median
import csv
import io
import json
import re
import sys
from html import escape
import textwrap
from urllib.parse import urlparse
from zipfile import ZipFile, ZIP_DEFLATED


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def stamp(t):
    seconds,ms=divmod(round(t*1000),1000)
    return f'00:{seconds//60:02}:{seconds%60:02},{ms:03}'


def label(n):
    return f'{n:,}'.replace(',',' ')


def archive_preview(item):
    parts=['<!doctype html><html lang="en"><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<title>Editorial brief</title><style>body{font:17px/1.5 system-ui;margin:5% auto;padding:18px;'
           'max-width:760px;background:#f1f6ef;color:#153a31;overflow-wrap:anywhere}'
           'article{padding:22px;margin:12px 0;background:white}blockquote{margin:10px;color:#49665b}</style>',
           '<small>EDITORIAL BRIEF · '+escape(item['channel'])+'</small>',
           '<h1>'+escape(item['name'])+'</h1>',
           '<p>Verify the statements, date, source and rights against the originals before approval.</p>']
    parts.append('<h2>Story check</h2><p>Read each script aloud without the caption. '
                 'Who is involved and what is at stake? Which detail changes your understanding? '
                 'Does the ending answer the opening question?</p>')
    for variant in item['variants']:
        script=' '.join(b['spoken'] for b in variant['blocks'])
        parts.append('<article><b>Script '+escape(variant['id'][-1])+'</b><p>'+escape(script)+'</p></article>')
    parts.append('<h2>Evidence</h2>')
    blocks=item['variants'][0]['blocks']
    for i,f in enumerate(item['archive'],1):
        parts.append('<article><b>'+escape(f['heading'])+'</b><p>'+escape(blocks[i]['spoken'])+'</p>'
                     '<blockquote>'+escape(f['excerpt'])+'</blockquote><p>'+escape(f['source'])+'</p>'
                     '<small>'+escape(' · '.join(f[k] for k in ('photo','kind','credit','rights')))+'</small></article>')
    parts.append('<p>Closing line · '+escape(blocks[-1]['spoken'])+'</p></html>')
    return ''.join(parts)


def compile_take(scenes,hook,profile,*,balance=False):
    """Resolve one timed take. Only VO enters the narrator's script."""
    notes=[]
    start=0
    voice=[]
    subs=[]
    blocks=[]
    for end,action,overlay,line,track in scenes:
        if end<=start or track not in ['VO','CLIP','NAT']:
            raise ValueError('Bad cue')
        spoken=hook if line=='hook' else profile['cta'] if line=='cta' else line
        if track=='VO':
            voice.append(spoken)
        if spoken:
            wrapped=textwrap.wrap(spoken,32,break_long_words=False)
            if len(wrapped)>2 or len(spoken.split())/(end-start)>3.2:
                raise ValueError('Shorten cue '+spoken)
            if balance and len(wrapped)==2:
                pairs=[(spoken[:i],spoken[i+1:]) for i,c in enumerate(spoken)
                       if c==' ' and max(i,len(spoken)-i-1)<=32]
                if pairs:
                    wrapped=min(pairs,key=lambda p:(not p[0].endswith(('.','?','!')),
                                                   abs(len(p[0])-len(p[1]))))
            subs.append(str(len(subs)+1)+'\n'+stamp(start)+' --> '+stamp(end)+'\n'+'\n'.join(wrapped))
        blocks.append(dict(start=start,end=end,action=action,overlay=overlay,spoken=spoken,track=track))
        notes.append(f"**{start}–{end} с** · {action}\n\nТитр «{overlay or '—'}» · {track} {spoken}")
        start=end
    return blocks,'\n'.join(voice)+'\n','\n\n'.join(subs)+'\n',notes


def compile_kit(folder):
    out=folder/'production'
    profile=read(folder/'product.json')
    snapshot=read(out/'ranking.json')
    ranked=snapshot['ranking']
    visual=read(folder/'visuals.json') if (folder/'visuals.json').exists() else {}
    items=read(folder/'direction.json')
    if not items:raise ValueError('Provide at least one story')
    refs={}
    for channel in ranked:
        for i,row in enumerate(ranked[channel],1):
            key=row['id']
            if key not in visual:
                continue
            if not re.fullmatch(r'[-\w]+',key) or key in refs:
                raise ValueError('Invalid or ambiguous evidence id')
            if any(urlparse(row[k]).scheme!='https' for k in ['url','source']):
                raise ValueError('HTTPS required')
            data=out/'signals'/(key+'.json')
            stats=read(data) if data.exists() else None
            if stats:
                stats['wordMedian']=median(s['words'] for s in stats['ocr'])
                stats['mode']='Много текста' if stats['wordMedian']>=10 else 'Мало распознанного текста'
            refs[key]=dict(row,rank=i,channel=channel,notes=visual[key],stats=stats)
    specs=[
        'Вертикальный мастер 1080 × 1920, 30 fps, H.264 и AAC 48 кГц. Проверить обрезку на обеих площадках.',
        'Если выбран аватар, разместить его в левом верхнем углу, x 76, y 240, диаметр 200 px. Не закрывать курсор и текст. Ключевые детали держать в x 90–880, y 480–1390.',
        'Озвучка на языке профиля. Разговорный темп, пауза перед доказательством. VO читает аватар, CLIP звучит из тестовой записи, NAT оставляет звук сцены. Не дублировать голоса.',
        'Две строки субтитров максимум, контрастная подложка, акцент на одном слове. Сверить черновые SRT с голосом. Убрать дубли, если заголовок повторяет субтитр.',
        'Использовать разрешённые материалы продукта. Чужие видео, музыку и образы авторов в монтаж не переносить.',
        profile.get('restrictions') or 'Уточнить ограничения перед выпуском.']
    test=('В каждой паре меняются только первая реплика и её субтитр. Сохранить сцену, длительность, звук после вступления и CTA. '
          'Развести варианты по кодам кампании. По каждой площадке отдельно сравнить удержание на 3 с, досмотры и переходы. '
          'Цель — '+profile['goal']+'. Сравнить целевые действия с подтверждённым источником за 30 дней на 1 000 просмотров за 7 дней. '
          'Без атрибуции указать «нет данных». Для органических постов разница остаётся наблюдением, распределение аудитории не контролируется.')
    if all(item.get('mode')=='editorial' for item in items):
        specs=[specs[0], 'Use only cleared local images. Credit each source and label illustrations.',
               'Verify each spoken fact against the cited excerpt and original document.',
               'Check captions, pronunciation, dates and all license requirements before approval.']
        test='Compare completion, saves and shares per view for the same observation window.'
    files={}
    results=io.StringIO()
    writer=csv.writer(results)
    writer.writerow('variant_id platform post_id views_7d retained_3s_percent completion_percent clicks_7d attributed_events_30d notes'.split())
    for idx,item in enumerate(items,1):
        if not re.fullmatch('[a-z0-9-]+',item['slug']) or len(item['hooks'])!=2 or len(set(item['hooks']))!=2 or not all(h.strip() for h in item['hooks']) or not isinstance(item['refs'],list):
            raise ValueError('Expected a slug, list of references and two distinct hooks')
        if item['slug'] in {x['slug'] for x in items[:idx-1]}:
            raise ValueError('Duplicate slug')
        if [s[3] for s in item['scenes']].count('hook')!=1 or item['scenes'][0][3]!='hook':
            raise ValueError('Only the first scene may vary')
        sources=[]
        for k in item['refs']:
            v=refs[k]
            st=v['stats']
            mode=f"{st['frames']} кадров · {st['mode']}" if st else 'Фрагменты плеера'
            sources.append(f"- [{v['brand']} · {v['channel']} №{v['rank']} · {label(v['views'])}]({v['url']}) — {mode}. {v['notes'][-1]}")
        if item.get('mode')=='editorial':
            sources.extend(f"- {f['text']} — {f['source']} · {f['excerpt']} · {f['kind']} · {f['credit']} · {f['rights']}"
                           for f in item['archive'])
        if not sources:sources.append('Собственная гипотеза. Данных конкурентов нет.')
        lines=['# '+profile['name']+' / '+item['name'],item['channel']+' · '+item['keyword']+' · '+profile['market'],
               item['why'],item['props'],'## Основания','\n'.join(sources),'## Съёмка','\n'.join('- '+s for s in specs)]
        item['variants']=[]
        for code,hook in zip('AB',item['hooks']):
            slug=item['slug']+'-'+code
            lines+=['## '+slug]
            blocks,voice,subs,notes=compile_take(item['scenes'],hook,profile)
            lines.extend(notes)
            item['variants'].append(dict(id=slug,blocks=blocks))
            files[slug+'.srt']=subs
            files[slug+'.txt']=voice
            writer.writerow([slug,item['channel']]+['']*7)
        files[item['slug']+'.md']='\n\n'.join(lines+['## Замер',test])+'\n'
    model=dict(method=snapshot.get('method','Рейтинг по просмотрам'),name=profile['name'],market=profile['market'],language=profile['language'],specs=specs,
        audience=profile['audience'],test=test,refs=refs,items=items,counts={k:len(v) for k,v in ranked.items()})
    raw=json.dumps(model,ensure_ascii=False,indent=2)
    files['briefs.json']=raw
    files['results.csv']=results.getvalue()
    files['index.html']=Path(__file__).with_name('report.html').read_text().replace('@@DATA@@',raw.replace('<',r'\u003c').replace('>',r'\u003e'))
    if len(items)==1 and items[0].get('mode')=='editorial':
        files['index.html']=archive_preview(items[0])
    with ZipFile(out/'kit.zip','w',ZIP_DEFLATED) as z:
        for key,val in files.items():
            (out/key).write_text(val,encoding='utf-8')
            z.writestr(key,val.encode())
    print(len(refs),'videos reviewed,',len(items),'pairs,',len(files),'files')
    return model


if __name__=='__main__':
    compile_kit(Path(sys.argv[1]))
