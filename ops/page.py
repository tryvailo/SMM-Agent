"""Standalone HTML, no scripts or external assets."""
from html import escape
from datetime import datetime
from pathlib import Path


def h(x):
    return escape(str(x),quote=True)


def number(x):
    return '—' if x is None else f'{x:,}'.replace(',',' ')


def stamp(iso):
    if not iso:return '—'
    if len(iso)==10:return h(iso)
    return datetime.fromisoformat(iso).astimezone().strftime('%d.%m.%Y %H:%M')


def money(amounts,config):
    cells=[]
    for currency,amount in amounts.items():
        digits=config.get('decimals',{}).get(currency,2)
        if not isinstance(digits,int) or digits not in range(5):digits=2
        scale=10**digits
        frac=(',%0*d'%(digits,amount%scale)) if digits else ''
        cells.append(f'{number(amount//scale)}{frac} {h(currency)}')
    return ' · '.join(cells) or '—'


def render(data,config=None,demo=False):
    config=config or {}
    report=data['scan']
    schedule=data['schedule']
    tag=('Ежедневно в '+h(schedule['clock'])+' · '+('Публичные страницы' if schedule['public'] else 'Локальные файлы')
         if schedule.get('active') else 'По запросу')
    updates=set(report['fresh'])
    found=set(report['new'])
    observed=data['orders']>0
    rows=[]
    def sort(v):
        key=v['platform']+':'+v['id']
        return (key not in found,key not in updates,-v.get('delta_views',-10**15),-(v.get('views') or 0))
    for v in sorted(data['videos'],key=sort):
        key=v['platform']+':'+v['id']
        live=key in updates
        kind='Новая в базе' if key in found else ('Обновлено' if live else 'Сохранено')
        delta=v.get('delta_views')
        diff='—' if delta is None else ('+' if delta>0 else '')+number(delta)
        rows.append(f"""<tr><td><a href="{h(v['url'])}" target="_blank" rel="noreferrer">{h(v['brand'])} ↗</a>
        <small>@{h(v['creator'])} · {h(v['id'])}</small></td><td>{'TikTok' if v['platform']=='tiktok' else 'Reels'}</td>
        <td>{number(v['views'])}</td><td class="{'up' if delta and delta>0 else ''}">{diff}</td>
        <td>{number(v.get('likes'))}</td><td>{number(v.get('comments'))}</td>
        <td>{stamp(v['measured'])}<small>Предыдущий · {stamp(v.get('previous'))}</small></td>
        <td><span class="tag {'ok' if live else ''}">{kind}</span></td></tr>""")
    issues=[]
    labels={'feedback':'данные недельного плана','catalog':'каталог видео','events':'файл событий','posts':'файл публикаций','observations':'файл замеров'}
    issues.extend('Проверьте '+labels[key]+'. Обновление этого источника неполное.' for key in data['issues'])
    for channel in report['blocked']:
        issues.append(('Instagram' if channel=='reels' else 'TikTok')+' ограничил доступ. Опрос остановлен до следующей проверки. Сохранены прежние значения.')
    missing=[h(target) for _,target,state in report['checks'] if state=='unavailable']
    if missing:issues.append('Недоступны при проверке · '+', '.join(missing))
    notices=''.join('<p class="note">'+item+'</p>' for item in issues)
    labels={'unknown':'Чужой или неизвестный код','missing':'Нет кода','unpublished':'Нет подтверждённой публикации',
        'before':'Оплата раньше публикации','late':'Истекли 30 дней','unlinked_steps':'Другие события без привязки'}
    reasons=['%s · %s'%(labels[k],number(v)) for k,v in data['unassigned'].items()]
    if data['pending_refunds']:reasons.append('Возвраты без оплаты · '+number(data['pending_refunds']))
    cards=[]
    for x in data['campaigns']:
        label=('Пост '+h(x['post'])+' · '+stamp(x['at'])) if x['post'] else 'Публикация не подтверждена'
        url='' if demo else x['link']
        link=f'<input aria-label="Ссылка с кодом" value="{h(url)}" readonly>' if url else ''
        detail=' · '.join([str(x[k]) if k in data['kinds'] and x['post'] else '—' for k in ('click','download','install')])
        ad=x.get('campaign')
        origin=(f"<small>Кампания {h(ad['name'])} · Сюжет {h(ad['slot'])} · Вариант {h(ad['take'])}</small>"
                f"<small>{h(ad['kpi'])} · {h(ad['keyword'])}</small>") if ad else ''
        cards.append(f"""<article id="placement-{h(x['code'])}"><div class="row"><strong>{h(x['platform']).upper()} · {h(x['variant'])}</strong>
        <code>{h(x['code'])}</code></div>{origin}<h3>{h(x['title'])}</h3>
        <p>{h(x['hook'])}</p><small>{label}</small>{link}
        <div class="result"><div>Продажи<b>{x['sales'] if observed and x['post'] else '—'}</b></div>
        <div>После возвратов<b>{money(x['net'],config)}</b></div>
        <div>На 1 000 просмотров<b>{x['per1000'] if x['per1000'] is not None and observed else '—'}</b></div></div>
        <small>Клики · скачивания · установки　{detail}</small>
        <small>Версия {h(x['run'])} · {h(x['tag'])}</small></article>""")
    logs=''.join(f"<tr><td>{stamp(r['at'])}</td><td>{'Публичные страницы' if r['public'] else 'Файлы'}</td><td>{r['seen']}</td><td>{len(r['fresh'])}</td><td>{len(r['new'])}</td><td>{h(', '.join(r['blocked'])) or '—'}</td></tr>" for r in data['history'])
    name=h(data['name'])
    count=len(rows)
    flagged='ТЕСТ · ВЫМЫШЛЕННЫЕ ЗАКАЗЫ' if demo else 'SMM AGENT　 /　 '+name
    net=money(data['net'],config)
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="referrer" content="no-referrer"><title>{flagged} · Аналитика</title>
    <style>{Path(__file__).with_name('style.css').read_text()}</style></head><body>
    <header><nav><b>{flagged}</b><div><a href="#plan">План</a>　<a href="#posts">Конкуренты</a>　<a href="#sales">Продажи</a>　<a href="#history">История</a></div></nav></header>
    <main>{'<p class="note">Тестовый пример. Все оплаты, публикации и конверсии смоделированы.</p>' if demo else ''}
    <div class="row sub"><span>{tag}</span><span>Отчёт · {stamp(data['created'])} · местное время</span></div>
    <h1>{name} <span>/</span> Аналитика</h1>
    <section class="kpi"><div><small>Публикаций в базе</small><b>{count}</b></div>
    <div><small>Обновлено напрямую</small><b>{len(updates)} <i>/ {count}</i></b></div>
    <div><small>Новых в базе</small><b>{len(found) if not report['first'] or updates else '—'}</b></div>
    <div><small>Продаж по роликам</small><b>{data['attributed'] if observed else '—'}</b></div></section>
    {notices}
    {editorial(data.get('feedback'))}
    <section id="posts"><h2>Динамика конкурентов</h2>
    <p>Последняя проверка · {stamp(report['at'])}. Прирост считаем между двумя замерами одного ролика. Интервалы могут различаться. Новая запись в базе могла быть опубликована раньше.</p>
    <div class="scroll tall"><table><thead><tr><th>Автор и ролик</th><th>Канал</th><th>Просмотры</th><th>Прирост</th><th>Лайки</th><th>Комментарии</th><th>Дата замера</th><th>Статус</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></section>
    <section id="sales"><h2>Продажи по роликам</h2>
    <p>{('Оплачено заказов · '+str(data['orders'])+'　/　Сумма по роликам после возвратов · '+net) if observed else 'Нет данных об оплатах. Для сверки нужны выгрузка заказов и дата фактической публикации.'}</p>
    <p>Каждая ссылка относится к одной версии и площадке. Оплаты учитываются в первые 30 дней с момента публикации. На 1 000 просмотров считаем по числу просмотров за 7 дней. Данные до завершения периода предварительные.</p>
    {'<p class="note">'+'　/　'.join(reasons)+'</p>' if reasons else ''}
    <div class="grid">{''.join(cards) or 'Нет роликов с действующей оценкой от 8/10.'}</div></section>
    <section id="history"><h2>История проверок</h2><div class="scroll"><table><thead><tr><th>Запуск</th><th>Источники</th><th>Всего</th><th>Обновлено</th><th>Новых</th><th>Ограничения</th></tr></thead><tbody>{logs}</tbody></table></div></section>
    <footer>Локальный отчёт · Пропущенные замеры не заменяются нулями · <a href="#">Наверх ↑</a></footer></main></body></html>"""

def editorial(f):
    if not f:return ''
    plans=[]
    for week,plan in sorted(f['weeks'].items(),reverse=True):
        rows=plan['rows']
        tiles=[]
        for row in rows:
            moved=row['date']!=row['original']
            tag=row['locked'] or ('Перенос' if moved else 'В плане')
            old=('<s>'+h(row['original'][8:])+'</s> → ') if moved else ''
            tiles.append(f"""<div class="tile {'move' if moved else ''}"><b>{old}{h(row['date'][8:])}.{h(row['date'][5:7])}</b>
            <strong>{h(row['name'])}</strong><small>{h(tag)}</small></div>""")
        changes=[]
        for row in rows:
            if not row['reason']:continue
            label='По продажам' if row['kind']=='sales' else 'Тест по динамике' if row['kind']=='experiment' else 'Перенос'
            source=row.get('basis',{}).get('growth')
            see=''
            if row['kind']=='experiment' and source and source['url'].startswith('https://'):
                see='<p><a rel="noreferrer" target="_blank" href="'+h(source['url'])+'">Ролик конкурента ↗</a></p>'
            changes.append(f"""<div class="decision"><small>{label} · {h(row['original'])} → {h(row['date'])}</small>
            <h3>{h(row['name'])}</h3><p>{h(row['reason'])}</p><b>{h(row['hook'])}</b>{see}</div>""")
        explanation=''.join(changes) or ('<p>'+h(plan['note'])+'</p>' if plan.get('note') else '') or '<p>Порядок сохранён. Для перестановки нужны подходящий сигнал и две соседние свободные даты с совпадающим временем.</p>'
        plans.append(f"""<div class="row"><strong>{h(week)}　/　{h(plan['zone'])}</strong>
        <small>Версия {plan['revision']} · {stamp(plan['changed'])}</small></div><div class="tiles">{''.join(tiles)}</div><div class="grid">{explanation}</div>""")
    if not plans:return '<section id="plan"><h2>Пересмотр плана</h2><p>Нет недельных ТЗ. Добавьте план и обновите данные продукта.</p></section>'
    reason='Пересмотр приостановлен. Сохранён последний порядок.' if f['paused'] else (
        'Заказов в выгрузке пока нет. Изменения по просмотрам считаем экспериментами.' if not f['orders'] else
        'Достаточно данных для оценки продаж по группам и площадкам · '+str(f['qualified'])+'.')
    history=''.join(f"<li>№ {r['revision']} · {stamp(r['at'])}　{h(r['week'])}　"+
        (' · '.join(h(x['name'])+' → '+h(x['date']) for x in r['changes']) or 'Исходный порядок')+'</li>' for r in f['history'])
    return f"""<section id="plan"><h2>Пересмотр плана</h2><p>{reason}</p>
    {''.join(plans)}<details><summary>История решений</summary><ul>{history}</ul></details></section>"""

