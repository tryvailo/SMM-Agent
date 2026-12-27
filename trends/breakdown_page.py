"""Review-only exports. Model text and media cues never become markup."""
from html import escape
from . import hook_lab, evidence_review, story_mechanics, opening
from .report import STYLE, e

NAMES = dict(question='Вопрос',contrast='Контраст',demo='Демонстрация',pause='Пауза',
             list='Список',sketch='Сценка')
LABELS = dict(conflict='Конфликт',hook='Версия AI о начале',structure='Интерпретация последовательности',claim='Дословно из речи или с экрана',
              pain='Проблема',proof='Возможная демонстрация',
              cta='Призыв',hypothesis='Гипотеза',test='Эксперимент')
TESTS = dict(question='Сравните вопрос с утверждением о той же проблеме.',
             contrast='Покажите результат до исходной проблемы в версии B.',
             demo='Сравните показ результата в первом кадре и после объяснения.',
             list='Сравните нумерованные шаги с единым показом того же действия.',
             pause='Сравните паузу в начале и немедленное действие.',
             sketch='Сравните короткий диалог и прямое обращение к зрителю.')


def metrics(data):
    source = data['source']
    if not source:
        return ['Публикация не привязана. Сравнение недоступно.']
    lines = [f"@{source['creator']} · {source['placement']} · {source['latest'] if source['latest'] is not None else '—'} просмотров · замер {source['measured'] or '—'}"]
    if source.get('editor_opening'):
        lines.append('Заметка редактора о начале публикации · '+source['editor_opening'])
    if source['score']:
        lines.append(f"{source['score']['ratio']:.2f}× медианы автора · {source['confidence']} · n={source['baseline_n']}")
    else:
        lines.append(f"Сравнение с медианой недоступно · {source['reason']}")
    g = source['growth']
    if g:
        lines.append(f"Скорость за два интервала · {g['before']:.1f} → {g['after']:.1f} просмотров/ч")
    peer = source['comparison']
    lines.append(f"На {peer['hour']}-м часу · {peer['target']} просмотров против {peer['value']} у ролика {peer['id']} того же автора."
                 if peer else 'Нет более слабой публикации с сопоставимым замером.')
    return lines


ROLES=dict(overlay='Титр',subtitle='Субтитры',background='Фон',interface='Интерфейс',uncertain='Неясно')
ACTIONS=dict(offer='Промокод или скидка',link='Ссылка в профиле',purchase='Покупка',
             follow='Подписка',install='Начать использование')
OBJECTS=dict(person='Человек',phone_candidate='Возможный телефон',display_candidate='Возможный дисплей',
             portrait='Вертикальная область',landscape='Горизонтальная область')


def signals(d):
    for item in d.get('actions',[]):
        yield ACTIONS[item['action']]+' · '+str(item['start'])+' с',item['refs']
    for brand in d.get('brands',[]):
        for key,note in [('exact','совпадение текста'),('aliases','вариант из словаря, нужна сверка')]:
            if brand[key]:
                yield brand['name']+' · '+note,brand[key]


def motion(d):
    tracking=d.get('tracking',{})
    if tracking.get('status')!='ok':
        yield 'Траектории недоступны.',[]
        return
    tracks=tracking['tracks']
    yield (f"Измерено кадров — {tracking['samples']} · траекторий — {len(tracks)}. "
           "Границы объектов приблизительны. Человек может быть виден на экране. "
           "Между планами личность не сопоставляется."),[]
    if 'flow' in tracking:
        flow=tracking['flow']
        yield (f"Оптический поток OpenCV · {flow['status']} · расчётных положений {flow['estimated']}. "
               "Расчёт по движению не подтверждает присутствие объекта."),[]
    for t in tracks:
        if not t['anchors']:
            continue
        embedded=any(c['code']=='embedded_preview' and c['track']==t['id'] for c in d.get('checks',[]))
        name='Возможное превью' if embedded else OBJECTS[t['role']]
        def location(point):
            x,y,w,h=point[1]
            return f"({(x+w/2)*100:.0f}%, {(y+h/2)*100:.0f}%)"
        yield (f"{t['id']} · {name} · {timing(t)} · "
               f"центр слева и сверху {location(t['path'][0])} → {location(t['path'][-1])} "
               f"· точек {len(t['path'])}, из них расчётных {len(t.get('estimated',[]))}"),t['anchors']


def label(r):
    if r['id'][0]=='H':
        return 'Начало · движение и руки'
    if r['id'][0]=='D':
        return 'Экран · '+(r.get('track') or 'общий план')
    if r.get('adaptive'):
        return 'Дополнительный кадр · '+('движение' if r['adaptive']=='motion_peak' else 'смена плана')
    if r['id'][0]=='V':
        return 'Общий план и центр · VLM' if r.get('wide_text') else 'Описание кадра · VLM'
    if r['id'][0]=='S' and 'dbfs' in r:
        return f"Речь · {r['dbfs']} dBFS" + (' · тише' if r.get('prominent') is False else '')
    if r['id'][0]=='S':
        return 'Речь / титры'
    if r['id'][0]=='O':
        return f"{ROLES.get(r.get('role'),'Экран')} · {r['zone']} · {r['confidence']:.0%}"
    return 'Изменение кадра'


def timing(r):
    start = f"{r['start']:.2f}"
    return (start if r['start']==r['end'] else start+f"–{r['end']:.2f}")+' с'


def status(d):
    s,o,a = d['speech'],d['screen'],d['ai']
    v=d.get("vision",{})
    return [f"Речь и субтитры · {s['source'] or '—'} · {s['status']} " + ' '.join(s['warnings']),
            f"Экран · {o['source'] or '—'} · {o['status']} · {len(o['samples'])} кадров с OCR " + ' '.join(o.get('warnings',[])),
            f"VLM · {v.get('model','—')} · {v.get('status','disabled')} · {len(v.get('scenes',[]))} кадров" +
            (f" · детали {v['detail_status']}" if 'detail_status' in v else ''),
            f"AI · {a['engine'] or '—'} · {a['status']} · итоговых ответов {a['reviewed']}"]


REASONS = dict(evidence_review.WARNINGS,conflict_source='нет реплики или надписи с конфликтом',duplicate='повтор',changed_quote='цитата отличается от источника',
               claim_source='неверный источник цитаты',missing_visual='нет ссылки на кадр',
               inferred_location='по двум кадрам нельзя подтвердить перемещение человека',
               uncited_dialogue='пересказ разговора без ссылки на речь',
               unconfirmed_sharing='вид окна звонка не подтверждает демонстрацию экрана',
               unconfirmed_absence='пропуск детали в описании не доказывает её отсутствие в кадре',
               disjoint_speech='разрозненные фрагменты не подтверждают единый конфликт',
               unknown_framing='последний кадр не подтверждает расширение плана',
               unverified_feature='одни кадры не устанавливают возможности продукта',
               uncertain_detail='вид устройства или графика не подтверждён обоими планами',
               uncertain_posture='описания позы различаются, её смена не установлена',
               inferred_activity='по кадру нельзя установить, что именно читает человек',
               fragment='обрывок фразы не устанавливает конфликт',
               missing_last='нет ссылки на последний кадр',missing_context='нет более раннего контекста',
               missing_transition='нет пары последних кадров',unsupported_ending='не подтверждён финал',
               unsupported_technique='для приёма нет признаков в указанных источниках',
               missing_words='приём требует фразы или титра',
               not_opening='источник вне первых трёх секунд',missing_first='нет первого кадра',
               unsupported_number='число отсутствует в источнике',
               unsupported_object='предмет не упомянут в описании указанных кадров',
               inferred_attention='по положению человека нельзя установить, куда он смотрит',
               unsupported_detail='деталь не подтверждена источником')


def views(row):
    if row.get('wide_text'):
        return 'Общий план — '+row['wide_text']+' · Центр того же кадра — '+row['text']
    return row.get('text','Изменение изображения')


def checks(d):
    focus=d.get('focus',{})
    if focus.get('status') in ('partial','unavailable'):
        yield 'Обработка дополнительных кадров неполная.',[]
    for row in focus.get('extra',[]):
        yield f"Дополнительный кадр · {timing(row)} · {row['text']}",[]
    for r in d['evidence']:
        if r['id'].startswith('D'):
            yield f"{label(r)} · {timing(r)} · {r['text']}",[r['id']]
    for x in d.get('checks',[]):
        note=evidence_review.WARNINGS[x['code']]
        if x.get('track'):
            note+=' · '+x['track']
        yield note,x['refs']


def review_notes(d):
    a=d['ai']
    if not d.get('vision',{}).get('scenes'):
        yield 'Без визуального анализа. Сюжет по кадрам и визуальный финал не проверены.'
    if 'included' in a:
        yield (f"В запросе {len(a['included'])} источников · вне выборки {a['omitted_count']} "
               f"· сокращено {len(a['shortened'])}. Полные данные есть в хронологии.")
    yield ('Описания кадров — наблюдения VLM. Цитаты сверены с распознанным текстом. '
           'Слова автора и предположения AI не подтверждают свойства продукта.')
    extra=d.get('opening_views',{})
    if extra.get('status') in ('ok','motion_only'):
        yield (f"Начало · проверено кадров {extra['samples']}. "
               + (f"Возможная рука в {extra['hand_samples']}. Это не устанавливает действие."
                  if extra['status']=='ok' else 'Доступна только оценка движения.'))
    elif extra.get('status')=='unavailable':
        yield 'Дополнительная проверка движения недоступна.'
    review=a.get('opening_review')
    if review:
        note={'ok':'принят','abstained':'нет версии','invalid_response':'неверный формат ответа',
              'unavailable':'модель недоступна','rejected':'отклонён'}.get(review['status'],'нет данных')
        if review.get('reason'):
            note+=' · '+REASONS[review['reason']]
        yield f"Отдельный разбор начала · {note} · источники {', '.join(review['included'])}"
    if 'ending_retry' in a:
        retry=a['ending_retry']
        yield f"Отдельная проверка двух последних кадров · {retry['status']} · принято выводов {len(retry['accepted'])}"
    for item in a.get('excluded',[]):
        yield 'Исключено · '+REASONS[item['reason']]+' · '+', '.join(item['refs'])


def experiment(d):
    if not d['device']:
        return 'Недостаточно данных для выбора приёма.'
    point = 'на третьей секунде' if d['duration']>=3 else 'в конце ролика'
    return TESTS[d['device']]+f' Сохраните остальной ролик одинаковым. Сравните долю зрителей {point}, если она доступна.'


def render(d):
    def refs(ids):
        return ' '.join(f'<a href="#{e(k)}">{e(k)}</a>' for k in ids) or '—'
    early=opening.window(d['evidence'],d['duration'])
    def introduction(kind):
        return ' '.join(f'<p>{e(r["text"])} {refs([r["id"]])}</p>' for r in early
                        if r['id'] in d['opening'][kind]) or '<p>Нет данных</p>'
    a = d['ai']
    technique=a.get('opening_review',{}).get('technique')
    hook=next((f for f in a['findings'] if f['kind']=='hook'),None)
    lead=''
    if hook:
        title=opening.TECHNIQUES.get(technique,'Версия о начале')
        lead=f"<aside><b>{e(title)}</b> · {e(hook['text'])} {refs(hook['refs'])}</aside>"
    detail_lines=list(hook_lab.lines(a.get('opening_review',{})))
    if detail_lines:
        lead+='<details open><summary>Источники, жесты и варианты для продукта</summary>'
        lead+=''.join(f'<p>{e(note)} {refs(ids) if ids else ""}</p>' for note,ids in detail_lines)
        lead+='</details>'
    html = ['''<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Разбор ролика</title><style>'''+STYLE+'''
td:last-child{white-space:normal;min-width:140px;overflow-wrap:anywhere}tr:target{background:#fcf1b0}
nav{margin:18px 0;display:flex;gap:14px;flex-wrap:wrap}article p:last-child{margin-bottom:0}
p{overflow-wrap:anywhere}header{overflow-wrap:anywhere}aside{background:#def0e1;padding:18px;border-radius:16px}
</style><body>''',
            f"""<header><small>SMM-AGENT &nbsp; / &nbsp; {e(d['product'])} &nbsp; / &nbsp; {d['duration']:.2f} с</small>
<h1>{'Фрагмент' if d['partial'] else 'Разбор ролика'}</h1>{e(d['post'] or 'Локальный файл')} · {e(d['language'])}</header>
<nav><a href="#timeline">Хронология</a><a href="transcript.srt">SRT</a><a href="transcript.txt">TXT</a>
<a href="screen-text.json">OCR</a><a href="analysis.md">Markdown</a><a href="analysis.json">JSON</a></nav>
<section>{''.join('<article>'+e(s)+'</article>' for s in status(d))}</section>
<h2>Первые {min(3,d['duration']):g} с {'фрагмента' if d['partial'] else ''}</h2>
{lead}
<section><article class="signal"><small>РЕЧЬ ИЛИ СУБТИТРЫ</small>{introduction('speech')}</article>
<article class="signal"><small>НА ЭКРАНЕ</small>{introduction('screen')}</article>
<article class="signal"><small>ПРИЁМ ДЛЯ СЦЕНАРИЯ · {'AI' if a['device'] else 'ПРАВИЛА'}</small>
<strong>{e(NAMES.get(d['device'],'Не определён'))}</strong>Изменения кадра · {refs(d['opening']['changes'])}</article></section>
<p>Показаны слова, закончившиеся в этом интервале. Без таймкодов слов пересекающие границу реплики видны только в хронологии. Возможный призыв к действию · {refs(d['cta'])}</p>
<p>Первое возможное упоминание бренда · {refs(d['mentions'][:1])}</p>
<h2>Контекст публикации</h2><article>"""]
    html.extend('<p>'+e(line)+'</p>' for line in metrics(d))
    if d['source']:
        urls = [('Публикация',d['source']['url'])]
        if d['source']['comparison']:
            urls.append(('Сравнение',d['source']['comparison']['url']))
        html.extend(f'<a rel="noreferrer" href="{e(url)}">{title}</a> &nbsp; ' for title,url in urls
                    if url and url.startswith('https://'))
    html.append('</article>')
    if d['opening'].get('visual'):
        html.append('<h2>Первые кадры по версии VLM</h2><article>'+introduction('visual')+'</article>')
    html.append('<h2>Призывы и бренды</h2>')
    html.extend(f'<p>{e(note)} · {refs(ids)}</p>' for note,ids in signals(d))
    if not d.get('actions') and not d.get('brands'):
        html.append('<p>Нет уверенных совпадений в речи и OCR.</p>')
    html.append('<h2>Люди и предметы</h2>')
    if d.get('tracking'):
        html.append('<a href="tracks.json">Координаты и время</a>')
    html.extend(f'<p>{e(note)} {refs(ids) if ids else ""}</p>' for note,ids in motion(d))
    if d.get('story'):
        html.append('<h2>Механика сюжета</h2><article>')
        html.extend(f'<p>{e(note)} {refs(ids) if ids else ""}</p>' for note,ids in story_mechanics.lines(d))
        html.append('</article>')
    html.append('<h2>Проверка источников</h2>')
    if d.get('focus'):
        html.append('<a href="focus.json">Дополнительные кадры и экраны</a>')
    html.extend(f'<p>{e(note)} {refs(ids) if ids else ""}</p>' for note,ids in checks(d))
    html.extend('<p>'+e(note)+'</p>' for note in review_notes(d))
    visual=[r for r in d['evidence'] if r['id'].startswith('V')]
    if visual:
        html.append('<h3>Наблюдения VLM по кадрам</h3>')
        for row in visual:
            html.append(f'<p>{refs([row["id"]])} · {timing(row)} · {e(views(row))}</p>')
    html.append('<h2>Единый разбор</h2>')
    if a.get('omitted_quieter'):
        html.append('<p>Более тихие фразы оставлены в расшифровке и исключены из запроса к модели по уровню звука. Это не определяет говорящего. '+refs(a['omitted_quieter'])+'</p>')
    if d.get('vision',{}).get('scenes'):
        html.append('<p><a href="scenes.json">Описания кадров VLM</a> · Сверьте действия и детали экранов с оригиналом.</p>')
    for item in a['findings']:
        html.append(f'<p><b>{LABELS[item["kind"]]}</b> · {e(item["text"])} {refs(item["refs"])}</p>')
    if not a['findings']:
        html.append('<p>Нет выводов модели с проверенными ссылками.</p>')
    if not any(item['kind']=='test' for item in a['findings']) and a['findings']:
        html.append(f'<aside><b>Идея по шаблону</b><p>{e(experiment(d))}</p></aside>')
    html.append(f"""
<p>Просмотры не доказывают причину роста, удержание или продажи. Сверьте имена, числа и демонстрацию продукта с видео.</p>
<h2 id="timeline">Хронология</h2><p>Интервал OCR показывает первый и последний кадры с надписью. Движение может выглядеть как монтажная склейка.</p>
<article><div><table><tr><th>ID</th><th>Время</th><th>Источник</th><th>Наблюдение</th></tr>""")
    for r in d['evidence']:
        html.append(f"""<tr id="{e(r['id'])}"><td>{e(r['id'])}</td><td>{timing(r)}</td>
<td>{e(label(r))}</td><td>{e(views(r))}</td></tr>""")
    html.append('</table></div></article></body></html>')
    return '\n'.join(html)


def markdown(d):
    # Indent untrusted text as code blocks so links and image embeds stay inert.
    def literal(s):
        return '\n'.join('    '+escape(line) for line in s.splitlines())
    lines = ['# Разбор фрагмента' if d['partial'] else '# Разбор ролика',
             literal(d['post'] or 'Локальный файл'),*status(d),*map(literal,metrics(d)),
             '## Проверка источников',*map(literal,review_notes(d)),
             '## Единый разбор',NAMES.get(d['device'],'Приём неизвестен')]
    technique=d['ai'].get('opening_review',{}).get('technique')
    if technique:
        lines.append('## Хук · '+opening.TECHNIQUES[technique])
        for r in opening.window(d['evidence'],d['duration']):
            lines.append(literal(r['id']+' · '+timing(r)+' · '+r['text']))
    for note,ids in hook_lab.lines(d['ai'].get('opening_review',{})):
        lines.append(literal(note+(' · '+', '.join(ids) if ids else '')))
    if d['ai']['findings'] and not any(item['kind']=='test' for item in d['ai']['findings']):
        lines.append(experiment(d))
    for item in d['ai']['findings']:
        lines.append(literal(LABELS[item['kind']]+' · '+item['text']+' · '+', '.join(item['refs'])))
    if d.get('story'):
        lines.append('## Механика сюжета и проверка экранов')
        for note,ids in [*story_mechanics.lines(d),*checks(d)]:
            lines.append(literal(note+' · '+', '.join(ids)))
    lines.append('## Призывы, бренды и траектории')
    for note,ids in [*signals(d),*motion(d)]:
        lines.append(literal(note+' · '+', '.join(ids)))
    lines.append('## Хронология')
    for r in d['evidence']:
        lines.append(literal(' · '.join([r['id'],timing(r),label(r),views(r)])))
    return '\n\n'.join(lines)+'\n'
