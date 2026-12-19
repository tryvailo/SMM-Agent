import { readFileSync } from 'node:fs';

export function weeklyPlan(data, brand, week, toUTC) {
  const b = data.brief;
  if (b.week !== week || b.items.length !== 7) throw Error('Expected one brief per day');
  // Only use an exact permutation of the original stories. No caption, time,
  // link or script can be injected through a generated recommendation.
  const f=data.decision;
  const bySlug=new Map(b.items.map(x=>[x.slug,x]));
  const valid=!!(f && f.week===week && f.digest===data.digest && data.digest && bySlug.size===7 &&
    Array.isArray(f.rows) && f.rows.length===7 && new Set(f.rows.map(r=>r?.slug)).size===7 &&
    f.rows.every((r,n)=>{
      const x=bySlug.get(r?.slug),target=b.items[n];
      return x && r.date===target.date && x.date===r.original && typeof r.reason==='string' &&
        Math.abs(b.items.indexOf(x)-n)<=1 && (x.date===target.date||(!x.pinned&&!target.pinned&&
        target.slots.every(t=>x.slots.some(s=>s.platform===t.platform&&s.local.slice(10)===t.local.slice(10)))));
    }));
  const days = b.items.map((base, n) => {
    const change=valid?f.rows[n]:null;
    const story=change?bySlug.get(change.slug):base;
    const x=story===base?base:{...story,date:base.date,code:base.code,
      slots:base.slots.map(s=>({...story.slots.find(t=>s.platform===t.platform),local:s.local}))};
    const date = new Date(week + 'T12:00Z');
    date.setUTCDate(date.getUTCDate() + n);
    if (x.date !== date.toISOString().slice(0, 10) || !x.variants[0]?.blocks?.length)
      throw Error('Invalid date or script');
    if (
      x.slots.length !== 2 ||
      !['tiktok', 'instagram'].every((k) => x.slots.some((s) => s.platform === k))
    )
      throw Error('Missing channel');
    const slots = x.slots.map((s) => {
      if (!s.local.startsWith(x.date + 'T') || !s.text.trim()) throw Error('Bad plan');
      return { ...s, dueAt: toUTC(s.local, b.zone), zone: b.zone };
    });
    const sources = x.refs.map((id) => {
      const v = data.videos.find((v) => v.id === id);
      if (!v || !/^https:\/\/(www\.)?(tiktok|instagram)\.com\//.test(v.url))
        throw Error('Missing source');
      return {
        brand: v.brand,
        url: v.url,
        platform: v.platform,
        views: v.views,
        title: data.audit?.[id]?.kind || data.visuals[id]?.[0] || v.analysis?.title,
        level: data.audit?.[id]?.level || v.analysis?.level, label:data.audit?.[id]?.label,
        paid: v.placement === 'paid',
      };
    });
    const terms = [x.keyword, x.secondary].filter(Boolean).map((keyword) => ({ keyword, ...data.metric.get(keyword) }));
    return {
      revision:b.changes?.[x.slug],date: x.date,
      feedback:change?.reason || '', original:story.date, slug:x.slug,
      name: x.name,
      goal: x.goal,
      why: x.why,
      props: x.props,
      terms,
      slots,
      code: x.code,
      variant: x.variants[0].id,
      blocks: x.variants[0].blocks,
      hooks: x.hooks,
      sources,
    };
  });
  return { brand, feedback:valid ? f.revision : null, product: b.name, zone: b.zone, week, days, test: b.test, summary: b.summary, market: data.search.se };
}

const h = (s) =>
  String(s ?? '').replace(
    /[<>&"']/g,
    (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&#39;' })[c],
  );
const num = (n) => (n == null ? '—' : Number(n).toLocaleString('ru-RU'));
const dateName = (d) =>
  new Date(d + 'T12:00Z').toLocaleDateString('ru-RU', {
    timeZone: 'UTC',
    weekday: 'short',
    day: 'numeric',
    month: 'long',
  });
const channel = (s) => (s.platform === 'tiktok' ? 'TikTok' : 'Instagram Reels');
export function weekPage(plan, items, media = (clip,type)=>'/media/'+clip.id+'/'+type) {
  const css = readFileSync(new URL('./research.css', import.meta.url), 'utf8');
  const notes = plan.days
    .map((d) => {
      const clip = items.find(
        (v) => v.brand === plan.brand && v.week === plan.week && v.variant === d.variant && v.basis,
      );
      const links = d.sources
        .map(
          (s) =>
            `<li><a href="${h(s.url)}" target="_blank" rel="noopener noreferrer">${h(s.brand)} · ${channel(s)} ↗</a>　${num(s.views)} просмотров · ${h(s.title)} ${h(s.label || (s.paid ? ' · реклама' : ''))} · ${h(s.level)}</li>`,
        )
        .join('');
      const scenes = d.blocks
        .map(
          (b) =>
            `<tr><td>${h(b.start)}–${h(b.end)} с</td><td>${b.track==='CLIP' ? '<small>Звук демозаписи</small><br>' : ''}${h(b.spoken)}</td><td>${h(b.action)}</td></tr>`,
        )
        .join('');
      const captions = d.slots
        .map(
          (s) =>
            `<div class="take"><b>${channel(s)} · ${h(s.local.slice(-5))}</b><p>${h(s.text)}</p></div>`,
        )
        .join('');
      return `<section id="d${h(d.date)}"><div class="row"><small>${dateName(d.date)} · ${h(d.code)}</small><span class="tag">${clip ? 'Видео собрано · '+h(clip.audit.score)+'/10' : 'ТЗ к съёмке'}</span></div>
   ${clip ? '<video aria-label="'+h(d.name)+'" controls playsinline preload="none" poster="'+h(media(clip,'cover'))+'" src="'+h(media(clip,'video'))+'"></video>' : ''}
   <h2>${h(d.name)}</h2><div class="pair"><div class="take selected"><small>Хук A · основной</small><h3>${h(d.hooks[0])}</h3></div><div class="take"><small>Хук B · следующий тест</small><h3>${h(d.hooks[1])}</h3></div></div>
   ${d.terms.map((t) => `<span class="tag">${h(t.keyword)} · ${num(t.volume)} / мес.</span>`).join(' ')}
   ${d.feedback ? '<p class="quote"><b>Автопересмотр · исходная дата '+h(d.original)+'</b><br>'+h(d.feedback)+'</p>' : ''}
   ${d.production ? '<p class="quote"><b>Сценарий готового ролика</b> · по версии плана №'+h(d.production)+'</p>' : ''}
   ${d.revision ? '<p class="quote"><b>После пересмотра</b> · '+h(d.revision)+'</p>' : ''}<p><small>Исходное ТЗ · замеры на момент составления</small><br>${h(d.why)}</p><ul>${links}</ul>
   <div class="scroll"><table><thead><tr><th>Время</th><th>Звук</th><th>Кадр</th></tr></thead><tbody>${scenes}</tbody></table></div><p>${h(d.props)}</p>
   <div class="pair">${captions}</div><p>${h(d.goal)}</p><a href="http://127.0.0.1:47841/?week=${h(plan.week)}&amp;day=${h(d.date)}&amp;brand=${encodeURIComponent(plan.brand)}" target="_blank" rel="noopener">Открыть день в календаре ↗</a></section>`;
    })
    .join('');
  return `<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${h(plan.product)} · План на неделю</title><style>${css}
 section{display:flow-root}section video{float:right;width:min(30%,242px);aspect-ratio:9/16;margin:22px 0 18px 28px;border-radius:16px;background:#14191b}.scroll{clear:both}
 @media(max-width:720px){section video{float:none;display:block;width:min(100%,255px);margin:20px auto}}
 header h1{font-size:clamp(32px,5vw,54px);padding:25px 0}header p{margin:auto;width:min(1120px,92%)}nav>div{justify-content:space-between}td:first-child{white-space:nowrap}.take p{margin:6px 0}section:target{border-color:#6a9883}.scroll table{min-width:0}@media(max-width:640px){table,thead,tbody,tr,td{display:block}thead{display:none}td{border:0;padding:4px 0}tr{border-bottom:1px solid var(--line);padding:10px 0}td:nth-child(3){white-space:normal}td:nth-child(2){white-space:normal;font-weight:bold}}</style></head>
 <body><header><div class="row"><b>SMM Agent　 /　 ${h(plan.product)}</b><span>TikTok　+　Instagram Reels</span></div>
 <h1>${dateName(plan.days[0].date)} — ${dateName(plan.days.at(-1).date)} · ${h(plan.week.slice(0, 4))}</h1><p>7 сюжетов · 14 предложенных выходов · Время по ${h(plan.zone)}. План не отправлен в Buffer.</p></header>
 <nav><div>${plan.days.map((d) => `<a href="#d${h(d.date)}">${dateName(d.date).split(' ').slice(0, 2).join(' ')}</a>`).join('')}</div></nav>
 <main>${plan.summary ? '<div class="quote">'+h(plan.summary)+'</div>' : ''}<p>${h(plan.test)}</p><p><small>${plan.market === 'g_us' ? 'Google US' : h(plan.market || 'Нет данных поиска')} · ${h([...new Set(plan.days.flatMap((d) => d.terms.map((t) => t.date)))].sort().join(' / '))}. Частота запросов в Google и просмотры роликов измеряют разное. Продажи конкурентов неизвестны. Время и подписи соответствуют этой версии плана. Актуальные решения по видео смотрите в календаре.</small></p>${notes}</main></body></html>`;
}
