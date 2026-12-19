"""Local production record. Includes private drafts, never served by the calendar."""
import json
import re
from html import escape
from .schedule import save_file


def h(value):
    return escape(str(value))


def write(folder,report,log):
    statuses={'needs_recipe':'Нужен рецепт','rendering':'Идёт сборка','failed':'Нужна повторная проверка',
              'held':'Вне согласования','review':'Допущен к согласованию','audit_required':'Ожидает оценки'}
    cards=[]
    for week,plan in sorted(report['weeks'].items(),reverse=True):
        for row in plan['rows']:
            task=log['jobs'].get(week+'/'+row['variant'])
            if not task or task['date']!=row['date']:continue
            run=task.get('run','')
            state=task['status']
            video=details=buttons=''
            if state in ('review','held') and re.fullmatch('[a-z0-9-]+-A-[a-f0-9]{20}',run):
                prefix='produced/'+run
                base=folder/prefix
                try:
                    meta=json.loads((base/'timeline.json').read_bytes())
                    audit=json.loads((base/'audience.json').read_bytes())
                    if meta['production']['key']!=task['key'] or audit['hashes']['video.mp4']!=meta['sha256']:
                        continue
                    if not (base/'video.mp4').is_file():continue
                except (OSError,ValueError,KeyError,TypeError):continue
                video=f'<video controls playsinline preload="none" aria-label="{h(row["name"])}" poster="{prefix}/cover.jpg" src="{prefix}/video.mp4"></video>'
                lines=''.join(f'<li><time>{h(b["start"])} с</time> {h(b["spoken"])}</li>' for b in meta['scenes'])
                criteria=[('hook','Хук'),('retention','Удержание'),('proof','Демонстрация'),('click','Клик')]
                scores=''.join(f'<span>{label} <b>{h(audit["criteria"].get(k,{}).get("score","–"))}</b></span>' for k,label in criteria)
                details=f'<p class="scores">{scores}</p><details><summary>Сценарий · {meta["frames"]/meta["fps"]:g} с</summary><ol>{lines}</ol></details>'
                buttons=f'<footer><a href="{prefix}/video.mp4">Открыть MP4 ↗</a> <a href="{prefix}/subtitles.srt" download>Субтитры</a> <a href="{prefix}/audience.json">Оценка ↗</a></footer>'
            score=str(task['score'])+'/10' if 'score' in task else ''
            cards.append(f"""<article>{video}<div><small>{h(row['original'])} → {h(row['date'])}　·　{h(row['variant'])}</small>
<h2>{h(row['name'])}</h2><strong class="{h(state)}">{h(statuses.get(state,state))}　{h(score)}</strong>
<p>{h(row['reason'])}</p>{details}{buttons}</div></article>""")
    html="""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Видеопроизводство</title><style>
*{box-sizing:border-box}body{background:#f1f4ef;color:#15382d;font:16px/1.5 -apple-system,system-ui;margin:0 auto;padding:5vw 4vw;max-width:1100px}
header{padding:0 0 16px}h1,h2{line-height:1.06;letter-spacing:-.045em;margin:.35em 0}h1{font-size:clamp(34px,5vw,62px)}h2{font-size:clamp(25px,3vw,38px)}
article{display:flex;gap:30px;background:white;border:1px solid #dae0d9;padding:26px;margin:20px 0;border-radius:26px;align-items:center}
article>div{flex:1}video{width:242px;border-radius:18px;background:#161818;aspect-ratio:9/16}small,time{font:13px ui-monospace,monospace;color:#476459}
strong{display:inline-block;background:#fff1d3;padding:5px 14px;border-radius:18px;font-size:14px}.review{background:#d8f798}
summary,a{cursor:pointer;font-weight:600;color:#185840}p{max-width:75ch}footer,.scores{display:flex;flex-wrap:wrap;gap:10px 20px;border-top:1px solid #e2e9e4;padding-top:16px;margin-top:16px;font-size:14px}ol{list-style:none;padding:0}time{display:inline-block;width:56px}
@media(max-width:740px){article{flex-direction:column;padding:18px;align-items:stretch}video{width:min(100%,256px);margin:auto}}
</style><header>"""
    html+=f"""<small>SMM AGENT　 /　 {h(report['name'])}　 /　 {h(log['checked'][:10])}</small>
<h1>Производство роликов</h1><p>Приоритеты → сценарий → монтаж → оценка</p>
<p>Внутренний просмотр, включая доработки. Для согласования требуется 8/10 и отсутствие технических замечаний. Оценки модели не измеряют переходы и продажи. Текущий статус публикации хранится в календаре.</p></header>"""
    save_file(folder/'production.html',(html+''.join(cards)+'</html>').encode())
