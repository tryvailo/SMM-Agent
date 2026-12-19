import { readFileSync, writeFileSync, existsSync, realpathSync } from 'node:fs';
import { join } from 'node:path';
import { createHash } from 'node:crypto';

const read = (dir, file, fallback) => {
  const path = join(dir, file);
  return existsSync(path) ? JSON.parse(readFileSync(path, 'utf8')) : fallback;
};
const html = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch],
  );
const number = (x) => (x == null ? '—' : Number(x).toLocaleString('ru-RU'));
const link = (url, title) =>
  /^https:\/\/[a-z0-9]/i.test(url)
    ? `<a target="_blank" rel="noopener noreferrer" href="${html(url)}">${html(title)} ↗</a>`
    : html(title);
const tags = (arr) => arr.map((x) => `<span class="tag">${html(x)}</span>`).join(' ');
const panel = (title, items) => `<section><h2>${html(title)}</h2>${items}</section>`;
const anchor = (id) => 'post-' + encodeURIComponent(id);
const table = (head, rows) =>
  `<div class="scroll"><table><thead><tr>${head.map((h) => `<th>${html(h)}</th>`).join('')}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((v) => `<td>${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

// Research is optional and never changes a review or a saved publication.
export function loadResearch(dir, week, pipeline) {
  if (pipeline !== undefined) {
    if (week !== undefined || typeof pipeline !== 'string' || !/^[a-f0-9]{24}$/.test(pipeline)) throw Error('Invalid run');
    dir = join(realpathSync(dir), 'jobs', pipeline);
    if (realpathSync(dir) !== dir) throw Error('Invalid job directory');
  }
  if (week !== undefined && !/^\d{4}-\d{2}-\d{2}$/.test(week)) throw Error('Invalid week');
  const file = week
    ? join(dir, 'production', 'weeks', week + '.json')
    : join(dir, 'production', 'briefs.json');
  if (!existsSync(file)) return null;
  const raw = readFileSync(file);
  const brief = JSON.parse(raw);
  let decision;
  if(week){
    try{
      const f=read(dir,'metrics/feedback.json',null);
      if(f && f.name===brief.name && (!brief.market||f.market===brief.market))decision=f.weeks?.[week];
    }catch{} // A malformed optional layer cannot hide a verified cut.
  }
  const archivedVariants = new Map();
  // Preserve a render's binding only if its ENTIRE source story is identical in a verified snapshot.
  for (const digest of (week ? brief.previousDigests || [] : [])){
    if(!/^[0-9a-f]{64}$/.test(digest))continue;
    const saved=join(dir,'production','weeks','versions',digest+'.json');
    if(!existsSync(saved))continue;
    const bytes=readFileSync(saved);
    if(createHash('sha256').update(bytes).digest('hex')!==digest)continue;
    const prev=JSON.parse(bytes);
    if(prev.week!==brief.week||prev.name!==brief.name)continue;
    const same=brief.items.filter(x=>prev.items.some(y=>JSON.stringify(x)===JSON.stringify(y)));
    archivedVariants.set(digest,new Set(same.flatMap(x=>x.variants.map(v=>v.id))));
  }
  const hooks = read(dir, 'hook-research.json', {});
  const audit=read(dir,'hook-audit.json',{}).records||{};
  if (week) {
    hooks.series = Object.fromEntries(
      brief.items.map((item) => [
        item.slug,
        { keywords: [item.keyword, item.secondary].filter(Boolean), intent: item.goal },
      ]),
    );
  }
  const search = read(dir, 'keyword-research.json', {});
  const videos = (read(dir, 'intel.json', {}).videos ?? []).map((v) => {
    const row = audit[v.id];
    if (!row?.refresh || !v.measured || row.refresh < v.measured.slice(0, 10)) return v;
    return { ...v, views: row.views, likes: row.likes, comments: row.comments, shares: row.shares,
      provider: row.provider, measured: row.refresh, source: row.source };
  });
  const visuals = read(dir, 'visuals.json', {});
  const product = read(dir, 'product.json', {});
  const metric = new Map();
  for (const [keyword, volume] of Object.entries(search.prior?.terms ?? {}))
    metric.set(keyword, { volume, date: search.prior.date });
  const rankings = [];
  for (const domain of search.domains ?? [])
    for (const item of domain.rows) {
      rankings.push({ ...item, brand: domain.brand });
      metric.set(item.keyword, { volume: item.volume, date: search.date });
    }
  for (const item of search.metrics ?? [])
    metric.set(item.keyword, { volume: item.volume, date: search.date });
  return {
    brief,archivedVariants,audit,decision,
    hooks,
    search,
    videos,
    visuals,
    product,
    metric,
    rankings,
    digest: createHash('sha256').update(raw).digest('hex'),
  };
}
export function forClip(data, meta) {
  if (!data || !meta.brief_sha256 || (data.digest !== meta.brief_sha256 && !data.archivedVariants?.get(meta.brief_sha256)?.has(meta.variant))) return null;
  const item = data.brief.items.find((x) => x.variants.some((v) => v.id === meta.variant));
  if (!item) return null;
  const index = item.variants.findIndex((v) => v.id === meta.variant);
  if (item.variants[index].blocks[0].spoken !== meta.scenes[0].spoken) return null;
  if (item.mode==='editorial') {
    if (!Array.isArray(item.archive) || item.archive.length<2 || meta.mode!=='editorial') return null;
    const blocks=item.variants[index].blocks;
    if (meta.scenes.length!==blocks.length || blocks.some((b,i)=>b.spoken!==meta.scenes[i].spoken)) return null;
    return {mode:'editorial',title:item.name,keyword:item.keyword,count:item.archive.length,
      brands:['Архив'],caption:[item.name,...new Set(item.archive.map(f=>f.credit))].join('\n')};
  }
  const info = data.hooks.series?.[item.slug];
  const matches = data.videos.filter((v) => item.refs?.includes(v.id));
  return {
    title: item.name,
    keyword: item.keyword,
    market: data.search.se,
    volume: data.metric.get(item.keyword)?.volume,
    caption: info?.caption,
    take: info?.takes?.[index],
    count: matches.length,
    brands: [...new Set(matches.map((v) => v.brand))],
  };
}

export function report(data, selected) {
  const { brief, hooks, search, videos, visuals, product, metric, rankings } = data;
  const audit=data.audit||{};
  const items = [...brief.items].sort(
    (a, b) =>
      Number(b.variants.some((v) => v.id === selected)) -
      Number(a.variants.some((v) => v.id === selected)),
  );
  const lead = items[0];
  if(lead?.mode==='editorial'){
    const body=lead.archive.map((f,i)=>`<article><h2>${i+1}. ${html(f.heading)}</h2>
      <p>${html(lead.variants.find(v=>v.id===selected)?.blocks[i+1].spoken || f.text)}</p>
      <blockquote>${html(f.excerpt)}</blockquote><p>${html(f.source)}</p>
      <small>${html(f.kind)} · ${html(f.photo)} · ${html(f.credit)} · ${html(f.rights)}</small></article>`).join('');
    return `<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
      <title>${html(lead.name)}</title><style>body{max-width:760px;margin:4% auto;padding:16px;font:17px/1.6 system-ui;color:#163c32;background:#f2f6f1}article{padding:20px;margin:14px 0;background:white;overflow-wrap:anywhere}blockquote{border-left:3px solid #95b294;padding-left:16px;margin:0}</style>
      <p>Редакционный ролик · ${html(lead.channel)} · ${html(lead.keyword)}</p><h1>${html(lead.name)}</h1>
      <p>Проверьте факты, подписи и права на изображения по оригиналам до согласования.</p>${body}</html>`;
  }
  const brands = [...new Set([...(product.competitors || []), ...videos.map((x) => x.brand)])];
  const rows = videos
    .filter((x) => visuals[x.id] || hooks.social?.[x.id] || audit[x.id])
    .sort((a, b) => b.views - a.views);
  const socialName = (x) => (x.platform === 'tiktok' ? 'TikTok' : 'Reels');
  const count = (list, p) => list.filter((v) => v.platform === p).length;
  const us = search.se === 'g_us' ? 'Google US' : search.se || 'Источник поиска не указан';
  function pitch(x) {
    const draft = hooks.series?.[x.slug] || {};
    const cards = x.variants
      .map(
        (v, i) =>
          `<div class="take ${v.id === selected ? 'selected' : ''}"><small>${html(v.id)}${v.id === selected ? ' · ОТКРЫТ В КАЛЕНДАРЕ' : ''}</small><h3>${html(v.blocks[0].spoken)}</h3>${html(draft.takes?.[i])}</div>`,
      )
      .join('');
    const sources = (x.refs || []).map((id) => rows.find((v) => v.id === id)).filter(Boolean);
    const list = sources
      .map(
        (v) =>
          `<li><a href="#${anchor(v.id)}">${html(v.brand)} · ${socialName(v)} · ${number(v.views)} ↘</a> ${html(audit[v.id]?.lesson || visuals[v.id]?.[4] || v.analysis?.test)}</li>`,
      )
      .join('');
    return `<section class="pitch"><small>${html(x.channel)} · ${html(x.keyword)}</small><h2>${html(x.name)}</h2><div class="pair">${cards}</div><p>${html(draft.intent)}</p>
   <h3>Откуда взялась идея</h3><p>${html(draft.conclusion || x.why)}</p><ul>${list}</ul>
   <div class="terms">${tags((draft.keywords || [x.keyword]).map((k) => k + ' · ' + number(metric.get(k)?.volume)))}</div><small>${html(us)} · запросов в месяц по данным поиска</small>
   ${draft.caption ? `<h3>Одна подпись для A и B</h3><p class="copy">${html(draft.caption)}</p>` : ''}
   ${draft.alternative ? `<p>Следующая гипотеза для открытия ролика — <b>${html(draft.alternative)}</b></p>` : ''}</section>`;
  }
  function example(v) {
    const review=audit[v.id];
    const a = v.analysis ?? {},
      frames = visuals[v.id],
      e = hooks.social?.[v.id];
    const rate =
      v.views > 0 && v.likes != null
        ? ((100 * v.likes) / v.views).toFixed(2).replace('.', ',') + '% лайков к просмотрам'
        : 'Лайки неизвестны';
    const links = [
      link(v.url, 'Оригинал'),
      v.source !== v.url ? link(v.source, 'Метрики') : null,
      e?.source ? link(e.source, 'Текст и теги') : null,
    ].filter(Boolean);
    return `<article id="${anchor(v.id)}"><div class="row"><b>${html(v.brand)} · ${socialName(v)}</b><small>@${html(v.creator)}</small></div>
    <h3>${html(review?.kind || frames?.[0] || a.title)}</h3>
    <p class="score">${number(v.views)} просмотров · ${rate}</p>
    <small>${html(review?.label || (v.placement==='paid'?'Реклама':'Тип трафика неизвестен'))} · ${html(review?.level || a.level)}</small>
    ${frames ? `<p><b>Визуальный хук</b> · ${html(frames[1])}</p><p>${html(frames[2])} ${html(frames[3])}</p>` : `<p>${html(review?.scene || a.summary)}</p>`}
    ${e ? `<p class="quote"><small>${e.spoken ? 'Начало речи по транскрипту' : 'Фрагмент подписи под видео'}</small><br>“${html(e.spoken || e.caption)}”</p><div>${tags(e.tags)}</div>` : review?.caption ? '<p class="quote"><small>Фрагмент подписи</small><br>'+html(review.caption)+'</p>'+tags(review.tags||[]) : '<small>Дословное вступление не подтверждено.</small>'}
    <p><b>Для ${html(product.name)}</b> · ${html(review?.lesson || frames?.[4] || a.test)}</p>
    <small>${html(v.provider)} · замер ${html(v.measured?.slice(0, 10))}</small><footer>${links.join(' · ')}</footer></article>`;
  }
  const company = brands.map((name) => {
    const list = videos.filter((v) => v.brand === name);
    const best = rows.find((v) => v.brand === name);
    const terms = rankings.filter((x) => x.brand === name && hooks.focus?.[name]?.includes(x.keyword));
    return [
      `<b>${html(name)}</b><small>${html(hooks.roles?.[name])}</small>`,
      number(count(list, 'tiktok')),
      number(count(list, 'reels')),
      best
        ? `<a href="#${anchor(best.id)}">${html(visuals[best.id]?.[0] || best.analysis?.title)} ↘</a>`
        : 'Нет разбора видео',
      terms
        .map((t) => `${link(t.url, t.keyword)} · №${number(t.position)} · ${number(t.volume)}`)
        .join('<br>') || 'Нет замера',
    ];
  });
  const keywords = [...metric]
    .sort(([, a], [, b]) => (b.volume ?? -1) - (a.volume ?? -1))
    .map(([k, m]) => [
      html(k),
      number(m.volume),
      html(m.date),
      rankings
        .filter((t) => t.keyword === k)
        .map((t) => link(t.url, t.brand + ' №' + t.position))
        .join(' · ') || '—',
      items
        .filter((i) => (hooks.series?.[i.slug]?.keywords || [i.keyword]).includes(k))
        .map((i) => html(i.name))
        .join(' / ') || '—',
    ]);
  const css = readFileSync(new URL('./research.css', import.meta.url), 'utf8');
  return `<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${html(product.name)} · Конкуренты и хуки</title><style>${css}</style></head>
 <body><header><div class="row"><b>SMM Agent　 /　 ${html(product.name)}</b><span>${html(hooks.date)} · ${html(product.market)}</span></div>
 <h1>Конкуренты, хуки<br>и ключевые слова</h1>
 <div class="stats">${[
   [brands.length, 'брендов в фокусе'],
   [count(videos, 'tiktok'), 'TikTok'],
   [count(videos, 'reels'), 'Reels'],
   [rows.filter((v) => visuals[v.id] || audit[v.id]?.visual).length, 'роликов с кадрами'],
   [[...metric.values()].filter((m) => m.volume != null).length, 'запросов с частотой'],
 ]
   .map(([n, label]) => `<div><strong>${number(n)}</strong>${html(label)}</div>`)
   .join('')}</div></header>
 <nav><div><a href="#idea">Ролик</a><a href="#brands">Конкуренты</a><a href="#hooks">Хуки</a><a href="#terms">Ключевые слова</a><a href="#tests">Тесты</a></div></nav>
 <main><div id="idea">${lead ? pitch(lead) : ''}</div>
 <div id="brands">${panel('Конкуренты и альтернативы', `<p>В двух средних колонках — число роликов в выборке. Справа — позиции домена и месячная частотность запроса по данным поиска, ${html(us)}. Отсутствие ролика означает пробел в нашей выборке.</p>${table(['Бренд', 'TikTok', 'Reels', 'Пример хука', 'Запрос · позиция · частота'], company)}`)}</div>
 <div id="hooks"><h2>Как начинаются ролики</h2><p>Сначала идут примеры с большим числом просмотров в выборке. Уровень проверки указан отдельно. Для части TikTok видны только начальные кадры, у отдельных публикаций — только подпись. Описания сцен передают смысл. Цитаты из подписи и реплики отмечены отдельно. Даты замеров, возраст и способы продвижения различаются. По охвату нельзя определить конверсию в оплату.</p>
 <div class="grid">${rows.map(example).join('')}</div></div>
 <div id="terms">${panel(
   'Ключевые слова · ' + us,
   `<p>${html(search.provider)} · ${html(search.date)}. Включены замеры доменов по выбранным фразам и отдельный список запросов. Указаны даты каждой частотности. Прочерк означает отсутствие данных. Строки с позициями отражают выборку выдачи. Это не статистика поисков в TikTok или Instagram.</p>
 ${table(['Фраза', 'В месяц', 'Дата', 'Домен и позиция', 'Тема ролика'], keywords)}`,
 )}</div>
 <div id="tests"><h2>Что проверяем</h2><p>${html(brief.test)}</p>
 ${items
   .slice(1)
   .map((x) => `<details><summary>${html(x.name)} · ${html(x.keyword)}</summary>${pitch(x)}</details>`)
   .join('')}</div>
 <p class="end">Для сравнения органики нужны замеры через одинаковые 72 часа. Публичные счётчики не подтверждают конверсию. <a href="#idea">Наверх ↑</a></p></main></body></html>`;
}
if (import.meta.main) {
  const dir = process.argv[2];
  const data = loadResearch(dir);
  if (!data) throw Error('Сначала подготовьте production/briefs.json');
  writeFileSync(join(dir, 'strategy.html'), report(data));
}
