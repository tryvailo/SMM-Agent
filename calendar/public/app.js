const $ = (id) => document.getElementById(id);
const labels = {
  brief: 'ТЗ к съёмке',
  proposed: 'Время по ТЗ',
  review: 'На проверке',
  revision: 'На доработке',
  approved: 'Согласован',
  local: 'Локальный план',
  unknown: 'Нужна сверка',
  sent: 'Отправлено Buffer',
  scheduled: 'В очереди Buffer',
  sending: 'Отправляется',
  draft: 'Черновик Buffer',
  needs_approval: 'На проверке Buffer',
  creating: 'Создаётся',
  uploading: 'Загрузка',
  error: 'Ошибка Buffer',
};
const networks = { tiktok: 'TikTok', instagram: 'Instagram Reels' };
const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const el = (tag, cls = '', txt = '') =>
  Object.assign(document.createElement(tag), { className: cls, textContent: txt });
const badge = (status) => el('span', 'badge ' + status, labels[status] || status);
function button(txt, fn, cls = '') {
  const b = el('button', cls, txt);
  b.type = 'button';
  b.onclick = fn;
  return b;
}
function options(id, values, value) {
  $(id).replaceChildren(
    ...values.map(([v, name, disabled]) => Object.assign(new Option(name, v), { disabled: !!disabled })),
  );
  $(id).value = value;
}
const fmt = (d, opts) => new Date(d).toLocaleString('ru-RU', opts);
const short = { day: 'numeric', month: 'long' },
  clock = { hour: '2-digit', minute: '2-digit' };
const stamp = (d) => fmt(d, { ...short, year: 'numeric', ...clock });
const ymd = (d) => new Date(d).toLocaleDateString('sv-SE');
function shift(d, n) {
  const a = new Date(d);
  a.setDate(a.getDate() + n);
  return a;
}
const variant = (v) => v.campaign ? v.campaign.name+' · '+v.variant : v.variant;
let dayMode = false;
let state,
  clip,
  platform = 'tiktok',
  tab = 'review',
  day = new Date(),
  all = false,
  dirty = false,
  pending = false,
  timer,
  ticket;
function notify(msg) {
  const dialog = document.querySelector('dialog[open]');
  (dialog || document.body).append($('toast'));
  $('toast').textContent = msg;
  $('toast').hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($('toast').hidden = true), 5400);
}
function discard() {
  return (
    !pending &&
    (!(dirty || $('comment').value.trim()) || window.confirm('Закрыть без сохранения изменений?'))
  );
}
async function request(body) {
  const res = await fetch(
    body ? '/api/action' : '/api/state',
    body
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-SMM-Token': state.csrf },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await res.json();
  if (!res.ok) throw Error(data.error);
  return data;
}
async function action(name, extra = {}, msg = '') {
  if (pending) return;
  pending = true;
  document.body.classList.add('busy');
  const body = { action: name, id: clip?.id, version: clip?.version, platform, ...extra };
  try {
    const data = await request(name ? body : null);
    if (name === 'login') {
      dirty = false;
      $('comment').value = '';
      location.assign(data.redirect);
      return;
    }
    if (name === 'prepare') {
      confirmation(data);
      return;
    }
    const fresh = !state;
    state = data;
    if (fresh) {
      const query = new URL(location.href).searchParams;
      const w = state.weeks.find(
        (w) => w.week === query.get('week') && (!query.get('brand') || query.get('brand') === w.brand),
      );
      const requested = state.items.find(v => v.brand === query.get('brand') && v.run === query.get('run'));
      if (requested) {
        clip = requested;
        dayMode = false;
        all = true;
      } else if (w) {
        dayMode = true;
        const d = w.days.find((d) => d.date === query.get('day')) || w.days[0];
        day = new Date(d.slots[0].dueAt);
        clip = state.items.find(
          (v) => v.brand === w.brand && v.week === w.week && v.variant === d.variant && v.basis,
        );
      }
    }
    if (name === 'save') {
      dayMode = false;
      day = new Date(state.items.find((x) => x.id === clip.id).slots[platform].dueAt);
      all = false;
    }
    if (['approve', 'revise', 'review'].includes(name)) $('filter').value = '';
    const draftComment = $('comment').value;
    render();
    if (name === 'save' || name === 'remove' || name === 'sync') $('comment').value = draftComment;
    if ($('settings').open) settings();
    if (name === 'send' || name === 'sync')
      msg = labels[clip.slots[platform].status] + ' · ' + networks[platform];
    if (msg) notify(msg);
  } catch (e) {
    if (name === 'send') {
      try {
        state = await request();
        render();
      } catch {}
    }
    if (!state || name === 'send') {
      $('warn').hidden = false;
      $('warn').textContent =
        name === 'send' ? 'Проверьте статус в Buffer перед повтором. ' + e.message : e.message;
    }
    notify(e.message);
  } finally {
    pending = false;
    document.body.classList.remove('busy');
  }
}
function products() {
  return state.items.filter((v) => v.brand === $('product').value);
}
function editorial() {
  return state.weeks
    .filter((w) => w.brand === $('product').value)
    .flatMap((w) =>
      w.days.map((d) => {
        const v = products().find((v) => v.week === w.week && v.variant === d.variant && v.basis);
        return {
          w,
          d,
          v,
          at: new Date(d.slots[0].dueAt),
          url: '/week?brand=' + encodeURIComponent(w.brand) + '&date=' + w.week,
        };
      }),
    );
}
function preview(d) {
  const panel = $('briefPreview');
  panel.replaceChildren(
    el('span', 'eyebrow', 'ПЛАН СЪЁМКИ  /  ' + d.blocks.at(-1).end + ' с'),
    el('h2', '', d.name),
    ...(d.feedback ? [el('p','take','Автопересмотр · '+d.original+' → '+d.date+' · '+d.feedback)] : []),
    ...(d.production ? [el('p', 'take', 'Сценарий готового ролика · по версии плана №'+d.production)] : []),
    ...(d.revision ? [el('p', 'take', d.revision)] : []),
    el('p', '', d.why),
  );
  for (const [i, hook] of d.hooks.entries()) {
    panel.append(el('p', 'take', (i ? 'B · ' : 'A · ') + hook));
  }
  for (const block of d.blocks) {
    const line = el('div', 'scene');
    line.append(
      el('small', '', block.start + '–' + block.end + ' с'),
      el('b', '', block.spoken),
      el('p', '', block.action),
    );
    panel.append(line);
  }
  panel.append(el('p', 'hint', d.props));
  for (const slot of d.slots) {
    panel.append(
      el('h3', '', networks[slot.platform] + ' · ' + slot.local.slice(-5) + ' ' + slot.zone),
      el('p', '', slot.text),
    );
  }
}
function showStory(row) {
  $('story').hidden = !row;
  if (!row) return;
  const { w, d, v, url } = row;
  $('storyMeta').textContent = [fmt(row.at, short), v ? labels[v.status] : d.feedback ? 'Автопересмотр' : 'ТЗ к съёмке', d.code].join(
    '   /   ',
  );
  $('storyTitle').textContent = d.name;
  $('storyHook').textContent = d.hooks[0];
  $('storySource').textContent =
    [...new Set(d.sources.map((s) => s.brand))].join(' + ') +
    '  ·  ' +
    d.terms
      .map((t) => t.keyword + ' (' + (t.volume?.toLocaleString('ru-RU') ?? '—') + ')')
      .join('  ·  ') +
    (w.market ? '  ·  ' + (w.market === 'g_us' ? 'Google US' : w.market) : '  ·  Нет данных поиска');
  $('storyLink').href = url + '#d' + d.date;
  $('weekLink').href = url;
}
function calendar() {
  const plans = editorial();
  const planned = plans.flatMap((row) =>
    row.d.slots
      .filter((s) => !row.v?.slots[s.platform])
      .map((s) => ({
        ...row,
        s: { ...s, status: row.v ? 'proposed' : 'brief' },
        at: new Date(s.dueAt),
      })),
  );
  const next = plans.find((r) => ymd(r.at) >= ymd(Date.now())) || plans.at(-1);
  $('weekJump').hidden = !next;
  $('weekJump').onclick = () => {
    if (next) chooseDay(next.at);
  };
  showStory(plans.find((row) => ymd(row.at) === ymd(day)));

  const events = products()
    .flatMap((v) =>
      Object.values(v.slots).map((s) => ({ v, s, at: new Date(s.actualDueAt || s.dueAt) })),
    )
    .concat(planned)
    .sort((a, b) => a.at - b.at);
  const monday = shift(day, -((day.getDay() + 6) % 7)),
    sun = shift(monday, 6);
  $('weektitle').textContent =
    (monday.getMonth() === sun.getMonth() ? monday.getDate() : fmt(monday, short)) +
    ' – ' +
    fmt(sun, short) +
    ' ' +
    sun.getFullYear();
  $('week').replaceChildren();
  const byDate = (d) => events.filter((e) => ymd(e.at) === ymd(d));
  for (let n = 0; n < 7; n++) {
    const d = shift(monday, n),
      rows = byDate(d),
      today = ymd(d) === ymd(Date.now());
    const b = button(
      '',
      () => chooseDay(d),
      'day' + (today ? ' today' : '') + (ymd(d) === ymd(day) ? ' chosen' : ''),
    );
    const date = el('span'),
      line = el('small');
    date.append(el('b', '', d.getDate()), el('em', '', fmt(d, { weekday: 'short' })));
    line.append(
      el('i', '', rows.length || '—'),
      el(
        'span',
        'desktop',
        rows.length
          ? Array.from(new Set(rows.map((e) => (e.s.platform === 'tiktok' ? 'TikTok' : 'Reels')))).join(
              ' · ',
            )
          : today
            ? 'Сегодня'
            : 'Свободно',
      ),
    );
    b.append(date);
    const subject = plans.find((row) => ymd(row.at) === ymd(d));
    if (subject) {
      b.append(el('strong', 'subject desktop', subject.d.name));
      b.title = subject.d.hooks[0];
    }
    b.append(line);
    b.setAttribute('aria-pressed', ymd(d) === ymd(day));
    $('week').append(b);
  }
  $('zoneLine').textContent = 'Время календаря · ' + zone;
  $('dayname').textContent = all ? 'Все публикации' : fmt(day, short);
  $('allDates').textContent = all ? 'За день' : 'Все даты';
  $('slots').replaceChildren();
  for (const { v, s, at, d, url } of all ? events : byDate(day)) {
    if (!v) {
      const link = el('a', 'event briefLink');
      link.href = url + '#d' + d.date;
      link.target = '_blank';
      link.rel = 'noopener';
      link.append(
        el('strong', '', (all ? stamp(at) : fmt(at, clock)) + ' · ' + networks[s.platform]),
        el('span', '', d.name + ' ↗'),
        badge('brief'),
      );
      $('slots').append(link);
      continue;
    }
    const b = button(
      '',
      () => {
        if (!discard()) return;
        dayMode = false;
        day = at;
        $('filter').value = '';
        platform = s.platform;
        tab = 'plan';
        render(v.id);
        $('plan').scrollIntoView({ block: 'nearest' });
      },
      'event',
    );
    b.append(
      el('strong', '', (all ? stamp(at) : fmt(at, clock)) + ' · ' + networks[s.platform]),
      el('span', '', variant(v) + ' · ' + (s.account || 'Без аккаунта')),
      badge(s.status),
    );
    $('slots').append(b);
  }
  if (!$('slots').children.length) $('slots').append(el('p', 'hint', 'Публикаций пока нет.'));
  if (clip && !(dayMode && plans.some((row) => ymd(row.at) === ymd(day) && !row.v)))
    $('slots').append(
      button(
        '+ Запланировать ролик',
        () => {
          switchTab('plan');
          $('plan').scrollIntoView({ block: 'start' });
        },
        'text',
      ),
    );
}
function chooseDay(d) {
  const row = editorial().find((r) => ymd(r.at) === ymd(d));
  if ((row || dayMode) && !discard()) return;
  day = d;
  all = false;
  if (row || dayMode) {
    dayMode = !!row;
    tab = 'review';
    $('filter').value = '';
    render(row?.v?.id);
  } else calendar();
  if (clip && !clip.slots[platform] && !dirty) $('date').value = ymd(day);
}
const criteriaLabels = {
  hook:'Первые секунды', pain:'Понятность проблемы', retention:'Причина досмотреть',
  clarity:'Что делает продукт', proof:'Доказательство', trust:'Доверие',
  benefit:'Польза для зрителя', click:'Причина перейти', muted:'Читаемость без звука', pace:'Темп субтитров',
};
function showAudit(panel,audit,title){
  const score = audit.score==null ? 'без оценки' : audit.score.toFixed(1).replace('.',',')+'/10';
  panel.replaceChildren(el('summary','',title+' · '+score));
  panel.append(el('small','','Порог 8/10 · Оценка модели по речи и тексту кадров. Реальные клики неизвестны.'));
  if(audit.legacy) panel.append(el('small','','Первая проверка. Адрес сайта мог не распознаться.'));
  if(audit.address) panel.append(el('small','','На финальном кадре распознан адрес '+audit.address+'. Модель может неверно оценить его заметность.'));
  for (const issue of audit.blockers) panel.append(el('p','',issue));
  const labels=audit.mode==='editorial'
    ? {...criteriaLabels,pain:'Вопрос истории',clarity:'Понятность сюжета',proof:'Связь с источником',click:'Повод сохранить или обсудить'}
    : criteriaLabels;
  for(const [key,label] of Object.entries(labels)){
    const row=audit.criteria?.[key];
    if (row) panel.append(el('p','',label+' · '+row.score+'/10'),el('small','',audit.translation?.[key] || row.note));
  }
  if(audit.model) panel.append(el('small','',audit.model));
}
function render(id = clip?.id) {
  const brands = new Map([...state.items, ...state.weeks, ...(state.held || [])].map((i) => [i.brand, i.product]));
  for(const [brand,name] of Object.entries(state.reports||{}))brands.set(brand,name);
  const requested = new URL(location.href).searchParams.get('brand');
  options(
    'product',
    [...brands],
    brands.has($('product').value)
      ? $('product').value
      : brands.has(requested)
        ? requested
        : brands.keys().next().value,
  );
  $('metricsLink').hidden=!Object.hasOwn(state.reports||{},$('product').value);
  $('metricsLink').href='/metrics?brand='+encodeURIComponent($('product').value);
  $('connect').classList.toggle('linked', state.buffer.connected);
  $('bufferLabel').textContent = state.buffer.connected ? 'Buffer подключён' : 'Подключить Buffer';
  $('warn').textContent = [
    ...state.warnings,
    state.busy ? 'Задание обрабатывается. Обновите список через минуту.' : '',
  ]
    .filter(Boolean)
    .join('\n');
  $('warn').hidden = !$('warn').textContent;
  const topic = dayMode && editorial().find((r) => ymd(r.at) === ymd(day));
  const showBrief = !!topic && !topic.v;
  $('briefPreview').hidden = !showBrief;
  if (showBrief) preview(topic.d);
  const items = products().filter((v) => !$('filter').value || v.status === $('filter').value);
  clip = showBrief ? null : items.find((v) => v.id === id) || items[0];
  dirty = false;
  $('comment').value = '';
  $('count').textContent = items.length;
  const held=(state.held || []).filter(v=>v.brand===$('product').value);
  $('held').hidden=!held.length;
  $('held').replaceChildren(el('summary','','Вне согласования · '+held.length));
  for(const v of held){
    const details=el('details');
    showAudit(details,v.audit,v.title+(v.stale?' · прежнее ТЗ':v.superseded?' · предыдущий монтаж':''));
    details.append(el('small','',v.run));
    $('held').append(details);
  }
  $('clips').replaceChildren();
  for (const v of items) {
    const b = button(
      '',
      () => {
        if (discard()) {
          dayMode = false;
          tab = 'review';
          render(v.id);
        }
      },
      'clip' + (clip === v ? ' chosen' : ''),
    );
    const img = new Image();
    img.alt = '';
    img.src = '/media/' + v.id + '/cover';
    const details = el('span', 'details');
    details.append(
      el('small', '', variant(v) + ' · ' + v.duration + ' с'),
      el('strong', '', v.hook),
      badge(v.status),
    );
    b.append(img, details);
    $('clips').append(b);
  }
  calendar();
  $('workspace').hidden = !clip;
  $('empty').hidden = !!clip || showBrief;
  const video = $('video');
  if (!clip) {
    video.pause();
    return;
  }
  if (video.dataset.id !== clip.id) {
    video.dataset.id = clip.id;
    video.poster = '/media/' + clip.id + '/cover';
    video.src = '/media/' + clip.id + '/video';
  }
  $('variant').textContent =
    variant(clip).toUpperCase() +
    '  /  ' +
    clip.width +
    ' × ' +
    clip.height +
    '  /  ' +
    clip.duration +
    ' с';
  $('title').textContent = clip.title;
  $('hook').textContent = clip.hook;
  $('campaign').hidden = !clip.campaign;
  if (clip.campaign) {
    const ad = clip.campaign;
    const {platform:channel,code,post} = clip.placement;
    $('campaignName').textContent = networks[channel]+' · Сюжет '+ad.slot+' · Вариант '+ad.take;
    $('campaignGoal').textContent = ad.kpi;
    $('placementCode').textContent = code;
    $('placementState').textContent = post ? 'Пост '+post : 'Публикация не подтверждена';
    $('placementLink').hidden = $('metricsLink').hidden;
    $('placementLink').href = $('metricsLink').href+'#placement-'+code;
  }
  $('audit').hidden=!clip.audit;
  if(clip.audit) showAudit($('audit'),clip.audit,'Глазами зрителя');
  const basis = clip.basis;
  $('basis').hidden = !basis;
  if (basis) {
    $('basis').href = '/media/' + clip.id + '/research';
    $('basisSources').textContent = [
      basis.brands.join(' + '),
      basis.mode==='editorial' ? 'Фактов в архиве — '+basis.count : basis.count ? 'Примеров в ТЗ — ' + basis.count : '',
    ]
      .filter(Boolean)
      .join(' · ');
    $('basisTerm').textContent = [
      basis.keyword,
      basis.volume == null
        ? ''
        : basis.volume.toLocaleString('ru-RU') +
          ' в месяц · ' +
          (basis.market === 'g_us' ? 'Google US' : basis.market || 'рынок не указан'),
    ]
      .filter(Boolean)
      .join(' · ');
  }
  $('status').replaceChildren(badge(clip.status));
  $('note').textContent = clip.note;
  $('note').hidden = !clip.note;
  const remote = Object.values(clip.slots).some((s) => s.status !== 'local');
  $('approve').hidden = clip.status !== 'review';
  $('return').hidden = clip.status !== 'revision';
  $('startPlan').hidden = clip.status !== 'approved';
  $('revise').hidden = remote;
  $('comment').disabled = remote;
  $('reviewHint').textContent = remote
    ? 'Переданные задания можно изменить или отменить в Buffer.'
    : clip.status === 'revision'
      ? 'Комментарий сохранён. Новая сборка появится отдельной карточкой.'
      : 'Для доработки оставьте комментарий. Согласование действует только для этой версии видео. Публикация подтверждается отдельно.';
  $('history').replaceChildren();
  for (const h of [...clip.history, { at: clip.created, message: 'Видео собрано · ' + clip.run }]) {
    const line = el('div', '', h.message);
    line.prepend(el('small', '', stamp(h.at)));
    $('history').append(line);
  }
  fillPlan();
  switchTab(tab);
}
function switchTab(next) {
  tab = next;
  for (const t of ['review', 'plan', 'history']) {
    $(t).hidden = t !== tab;
    $(t + 'Tab').classList.toggle('chosen', t === tab);
  }
}
function fillPlan() {
  dirty = false;
  if (clip.placement) platform = clip.placement.platform;
  for (const k of Object.keys(networks)) $(k).hidden = !!clip.placement && k!==platform;
  const suggested = editorial()
    .find((row) => row.v?.id === clip.id)
    ?.d.slots.find((s) => s.platform === platform);
  const s = clip.slots[platform],
    b = state.buffer,
    tiktok = platform === 'tiktok';
  for (const k of Object.keys(networks)) $(k).classList.toggle('chosen', k === platform);
  const rows = b.channels
    .filter((c) => c.platform === platform)
    .map((c) => [c.id, c.name + (c.available ? '' : ' · отключён'), !c.available]);
  if (s?.channel && !rows.some((c) => c[0] === s.channel))
    rows.push([s.channel, s.account + ' · требуется вход', true]);
  options('account', [['', 'Без аккаунта · локальный план'], ...rows], s?.channel || '');
  const [date, time] = (s?.local || suggested?.local || ymd(day) + 'T').split('T');
  $('date').value = date;
  $('time').value = time;
  const zones = new Set(
    [zone, 'UTC', s?.zone, suggested?.zone, ...Intl.supportedValuesOf('timeZone')].filter(Boolean),
  );
  options(
    'zone',
    [...zones].map((z) => [z, z]),
    s?.zone || suggested?.zone || zone,
  );
  $('copy').value =
    s?.text ??
    suggested?.text ??
    clip.basis?.caption ??
    [clip.hook,clip.cta,clip.hashtags]
      .filter(Boolean)
      .join('\n\n');
  $('mode').value = s?.mode || 'automatic';
  $('promoBox').hidden = $('aiBox').hidden = !tiktok;
  $('feedBox').hidden = tiktok;
  $('promo').checked = s?.promo ?? true;
  $('ai').checked = s?.ai ?? true;
  $('feed').checked = s?.feed ?? true;
  const locked = !!s && s.status !== 'local';
  $('config').disabled = locked;
  $('save').hidden = $('prepare').hidden = locked;
  $('sync').hidden = !locked;
  $('sync').disabled = !b.connected || s?.org !== b.org || state.busy;
  $('remove').hidden = !s || locked;
  $('slotState').replaceChildren(
    badge(s?.status || 'local'),
    el('span', '', s?.postId ? 'ID ' + s.postId : s ? stamp(s.dueAt) : 'Не сохранён'),
  );
  hints();
}
function hints() {
  const b = state.buffer,
    s = clip.slots[platform],
    ch = b.channels.find((c) => c.id === $('account').value);
  const locked = s && s.status !== 'local';
  const issues = [];
  if (!locked) {
    if (clip.status !== 'approved') issues.push('Согласуйте ролик.');
    if (!b.connected) issues.push('Подключите Buffer.');
    else if (!ch?.available) issues.push('Выберите доступный аккаунт.');
    if (!s || dirty) issues.push('Сохраните план.');
    else if (Date.parse(s.dueAt) <= Date.now()) issues.push('Выберите будущее время.');
    if (ch?.personal && platform === 'instagram' && $('mode').value === 'automatic')
      issues.push('Выберите напоминание для личного Instagram.');
  }
  $('prepare').disabled = !!issues.length || state.busy;
  const hint = locked
    ? (s.status === 'unknown'
        ? 'Проверьте очередь в Buffer. Повтор заблокирован.'
        : 'Изменение и отмена доступны в Buffer.') +
      (s.actualDueAt ? ' Время Buffer в календаре — ' + stamp(s.actualDueAt) + '.' : '')
    : 'План хранится на этом Mac. ' + issues.join(' ');
  $('planHint').textContent =
    hint +
    ($('mode').value === 'notification'
      ? ' Завершите публикацию и добавьте маркировки на телефоне.'
      : '') +
    (platform === 'instagram' ? ' Проверьте маркировку ИИ в Instagram.' : '');
}
function settings(message = '') {
  const box = $('connection'),
    b = state.buffer;
  box.replaceChildren();
  if (message) box.append(el('p', 'notice', message));
  if (!b.connected) {
    box.append(
      el(
        'p',
        '',
        'Войдите в Buffer и разрешите доступ к каналам, материалам и постам. После входа выберите организацию и аккаунт для каждой публикации.',
      ),
      button(
        'Войти через Buffer',
        () => {
          if (discard()) action('login');
        },
        'primary',
      ),
    );
  } else {
    const select = el('select');
    select.id = 'org';
    select.setAttribute('aria-label', 'Организация');
    box.append(el('p', '', 'Организация'), select);
    options('org', [['', 'Выберите организацию'], ...b.organizations.map((o) => [o.id, o.name])], b.org);
    box.append(
      button(
        'Загрузить каналы',
        () => {
          if (discard()) action('organization', { org: select.value }, 'Каналы обновлены');
        },
        'primary',
      ),
    );
    if (b.org && !b.channels.length) box.append(el('p', 'hint', 'Нет каналов TikTok или Instagram.'));
    for (const c of b.channels)
      box.append(
        el('p', '', networks[c.platform] + ' · ' + c.name + (c.available ? '' : ' · отключён')),
      );
    box.append(
      button(
        'Отключить сеанс',
        () => {
          if (discard()) action('disconnect');
        },
        'text',
      ),
    );
  }
  const a = el('a', '', 'Управлять каналами в Buffer');
  a.href = 'https://publish.buffer.com/settings/channels';
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  box.append(
    el(
      'p',
      'hint',
      'Доступ действует в этом процессе до отключения или перезапуска. Сохранённые планы останутся на Mac. Отключение не отменяет задания Buffer.',
    ),
    a,
  );
  if (!$('settings').open) $('settings').showModal();
}
function confirmation(data) {
  ticket = data.ticket;
  const s = data.slot;
  $('summary').replaceChildren(
    el('p', '', clip.product + ' · ' + clip.title + ' · ' + variant(clip) + '\n' + clip.hook),
    el(
      'strong',
      '',
      networks[s.platform] +
        ' · ' +
        s.account +
        ' · ' +
        (state.buffer.organizations.find((o) => o.id === s.org)?.name || s.org),
    ),
    el(
      'p',
      '',
      s.local.replace('T', ' ') +
        ' · ' +
        s.zone +
        '\n' +
        (s.mode === 'automatic' ? 'Автопубликация' : 'Напоминание на телефоне'),
    ),
    el('p', 'notice', s.text),
    el(
      'p',
      'hint',
      s.mode === 'notification'
        ? 'Добавьте маркировки на телефоне.'
        : s.platform === 'instagram'
          ? s.feed
            ? 'Показать в ленте'
            : 'Только Reels'
          : 'Свой бренд — ' +
            (s.promo ? 'да' : 'нет') +
            '. Создано с ИИ — ' +
            (s.ai ? 'да' : 'нет') +
            '.',
    ),
  );
  $('ok').checked = false;
  $('send').disabled = true;
  $('confirm').showModal();
}
$('ok').onchange = () => ($('send').disabled = !$('ok').checked);
$('send').onclick = () => {
  if ($('ok').checked) {
    $('confirm').close();
    notify('Загружаю видео в Buffer…');
    action('send', { ticket });
  }
};
for (const b of document.querySelectorAll('.close')) b.onclick = () => b.closest('dialog').close();
$('connect').onclick = () => settings();
$('today').onclick = () => chooseDay(new Date());
$('prev').onclick = () => chooseDay(shift(day, -7));
$('next').onclick = () => chooseDay(shift(day, 7));
$('allDates').onclick = () => {
  all = !all;
  calendar();
};
$('reload').onclick = () => {
  if (discard()) action(null, {}, 'Список обновлён');
};
for (const id of ['product', 'filter']) {
  $(id).onfocus = () => ($(id).dataset.previous = $(id).value);
  $(id).onchange = () => {
    if (!discard()) {
      $(id).value = $(id).dataset.previous;
      return;
    }
    $(id).dataset.previous = $(id).value;
    dayMode = false;
    tab = 'review';
    render();
  };
}
for (const t of ['review', 'plan', 'history']) $(t + 'Tab').onclick = () => switchTab(t);
$('startPlan').onclick = () => switchTab('plan');
for (const [id, name] of [
  ['approve', 'approve'],
  ['revise', 'revise'],
  ['return', 'review'],
]) {
  $(id).onclick = () => {
    const note = $('comment').value.trim();
    if (name === 'revise' && !note) {
      $('comment').focus();
      notify('Напишите, что изменить в ролике.');
      return;
    }
    if (dirty) {
      notify('Сначала сохраните изменения во вкладке «Публикация».');
      return;
    }
    action(
      name,
      { note },
      name === 'revise'
        ? 'Комментарий сохранён'
        : name === 'approve'
          ? 'Видео согласовано'
          : 'На проверке',
    );
  };
}
for (const k of Object.keys(networks))
  $(k).onclick = () => {
    if (!clip?.placement && k !== platform && (!dirty || window.confirm('Закрыть без сохранения плана?'))) {
      platform = k;
      fillPlan();
    }
  };
$('config').oninput = () => {
  dirty = true;
  hints();
};
$('plan').onsubmit = (e) => {
  e.preventDefault();

  action(
    'save',
    {
      channel: $('account').value,
      local: $('date').value + 'T' + $('time').value,
      zone: $('zone').value,
      text: $('copy').value,
      mode: $('mode').value,
      promo: $('promo').checked,
      ai: $('ai').checked,
      feed: $('feed').checked,
    },
    'Сохранено локально. В Buffer ничего не отправлено.',
  );
};
$('prepare').onclick = () => action('prepare');
$('sync').onclick = () => action('sync');
$('remove').onclick = () => {
  if (window.confirm('Удалить локальный план для ' + networks[platform] + '?'))
    action('remove', {}, 'Убрано из плана');
};
window.addEventListener('beforeunload', (e) => {
  if (dirty || $('comment').value.trim()) {
    e.preventDefault();
    e.returnValue = '';
  }
});
const result = new URL(location.href).searchParams.get('buffer');
await action();
if (result && state) {
  history.replaceState(null, '', '/');
  settings(
    result === 'ok'
      ? 'Вход выполнен.'
      : 'Не удалось завершить подключение. Проверьте доступ к Buffer и повторите вход.',
  );
}
