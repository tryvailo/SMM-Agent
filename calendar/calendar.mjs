import { campaignEntries, verifyCampaign } from './campaigns.mjs';
import { audience } from './audience.mjs';
import { weeklyPlan } from './weeks.mjs';
import { loadResearch, forClip } from './research.mjs';
import { DatabaseSync } from 'node:sqlite';
import { createHash, randomUUID } from 'node:crypto';
import { realpathSync, readdirSync, readFileSync, existsSync, statSync, lstatSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { check, upload, postArgs, unpackPost, reconcile } from './buffer.mjs';

const hash = (x) => createHash('sha256').update(x).digest('hex');
const read = (p) => JSON.parse(readFileSync(p, 'utf8'));
const dirs = (p) =>
  existsSync(p)
    ? readdirSync(p, { withFileTypes: true })
        .filter((e) => e.isDirectory())
        .map((e) => e.name)
        .sort()
    : [];
const now = () => new Date().toISOString();
const platforms = ['tiktok', 'instagram'];
const seed = () => ({ version: 0, status: 'review', note: '', slots: {}, history: [] });
export function toUTC(local, zone) {
  check(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(local), 'Выберите дату и время.');
  const base = Date.parse(local + ':00Z');
  let formatter;
  try {
    formatter = new Intl.DateTimeFormat('sv-SE', {
      timeZone: zone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    });
  } catch {}
  check(formatter && zone && Number.isFinite(base), 'Некорректная дата или часовой пояс.');
  const wall = (ms) => formatter.format(ms).replace(' ', 'T');
  const offsets = new Set(
    [-1, 0, 1].map((n) => {
      const ms = base + n * 86400000;
      return Date.parse(wall(ms) + ':00Z') - ms;
    }),
  );
  const times = [...offsets].map((delta) => base - delta).filter((ms) => wall(ms) === local);
  check(
    times.length === 1,
    'Время не существует или повторяется при переводе часов. Выберите другой час.',
  );
  return new Date(times[0]).toISOString();
}

export function catalog(root, canArchive = () => true, onlyBrand = null) {
  const items = [], held = [],
    weeks = [],
    warnings = [];
  for (const brand of dirs(root)) {
    if (onlyBrand !== null && onlyBrand !== brand) continue;
    const home = join(root, brand);
    if (!existsSync(join(home, 'product.json'))) continue;
    let profile,
      titles = {};
    try {
      profile = read(join(home, 'product.json'));
    } catch {
      warnings.push(brand + ' · ошибка профиля');
      continue;
    }
    try {
      for (const x of read(join(home, 'production', 'briefs.json')).items)
        for (const v of x.variants) titles[v.id] = x.name;
    } catch {}
    let research;
    try {
      research = loadResearch(home);
    } catch {
      warnings.push(brand + ' · проверьте файлы исследования');
    }
    const weekly = new Map();
    const folder = join(home, 'production', 'weeks');
    for (const file of existsSync(folder) ? readdirSync(folder).sort() : []) {
      if (!/^\d{4}-\d{2}-\d{2}\.json$/.test(file)) continue;
      const key = file.slice(0, 10);
      try {
        const data = loadResearch(home, key);
        weeks.push(weeklyPlan(data, brand, key, toUTC));
        weekly.set(key, data);
      } catch {
        warnings.push(brand + ' · не удалось загрузить план ' + key);
      }
    }
    const roots = [join(home, 'renders')];
    const automatic = join(home, 'metrics', 'produced');
    if (existsSync(automatic)) {
      const base = realpathSync(home);
      const scoped = join(homedir(), 'Library/Application Support/SMM-Agent', hash(base).slice(0,20), 'input/metrics/produced');
      if ([join(base, 'metrics', 'produced'), scoped].includes(realpathSync(automatic))) roots.push(automatic);
      else warnings.push(brand+' · неверный путь к автоматическим сборкам');
    }
    const entries = roots.flatMap(parent=>dirs(parent).map(run=>({parent,run,path:join(parent,run)})));
    try {
      entries.push(...campaignEntries(home,profile,warnings,brand));
    } catch {
      warnings.push(brand+' · недоступны размещения кампаний');
    }
    for (const {parent,run,path,receipt,placement} of entries) {
      if (!receipt && !existsSync(join(path, 'timeline.json'))) continue;
      try {
        if (receipt) check(lstatSync(join(path,'timeline.json')).isFile(),'invalid timeline');
        const meta = read(join(path, 'timeline.json'));
        check(receipt || !('package' in meta), 'Use campaign review for campaign cuts');
        const file = join(path, 'video.mp4'),
          cover = join(path, 'cover.jpg');
        check(
          lstatSync(file).isFile() && lstatSync(cover).isFile() && statSync(file).size <= 100000000,
          'invalid media',
        );
        const bytes = readFileSync(file);
        const digest = hash(bytes);
        check(digest === meta.sha256 && statSync(cover).isFile(), 'invalid media');
        const id = hash(JSON.stringify(placement ? [brand, run, digest, placement.code] : [brand, run, digest]));
        let basis = null;
        if (!receipt) try {
          const source = meta.pipeline !== undefined ? loadResearch(home, undefined, meta.pipeline)
            : meta.week ? weekly.get(meta.week) : research;
          basis = forClip(source, meta);
        } catch {
          warnings.push(brand + ' · разбор варианта недоступен');
        }
        const audit = audience(home,run,digest,path);
        if (receipt) verifyCampaign(home,profile,path,receipt,meta,audit);
        const day = weeks.find(w=>w.brand===brand && w.week===meta.week)?.days.find(d=>d.variant===meta.variant);
        if (!receipt && parent===roots[1] && (!meta.production || !day || meta.production.date!==day.date ||
            run!==meta.variant+'-'+meta.production.key.slice(0,20))) basis=null;
        const title = basis?.title || titles[meta.variant] || meta.variant;
        // Both weekly and single-video cuts must still match their source brief.
        const stale = (meta.mode??'sales') !== (audit.mode??'sales') ||
          (meta.mode??'sales') !== (basis?.mode??'sales') || !!(meta.week || meta.pipeline !== undefined) && !basis;
        if (!audit.passed || stale) {
          held.push({brand,product:profile.name,run,title,audit,stale});
          continue;
        }
        if (day && meta.production) {
          day.blocks = meta.scenes.map(({start,end,track,spoken,action,overlay})=>
            ({start,end,track,spoken,action,overlay}));
          day.production = meta.production.revision;
          if (meta.production.notes) day.props = meta.production.notes;
        }
        items.push({
          audit,
          supersedes: meta.supersedes,
          basis,
          week: meta.week,
          id,
          brand,
          product: profile.name,
          variant: meta.variant,
          run,
          title: receipt?.title || title,
          ...(receipt ? {campaign:receipt.campaign,placement} : {}),
          hook: meta.scenes[0].spoken,
          cta: receipt || meta.pipeline ? meta.scenes.at(-1).spoken : profile.cta,
          hashtags: meta.mode!=='editorial' && Array.isArray(profile.hashtags) ? profile.hashtags.join(' ') : '',
          duration: meta.frames / meta.fps,
          width: meta.width,
          height: meta.height,
          size: bytes.length,
          digest,
          file,
          cover,
          created: statSync(file).mtime.toISOString(),
        });
      } catch {
        warnings.push(brand + ' / ' + run + ' · проверьте файл и контрольную сумму');
      }
    }
  }
  // Only an audited successor for exactly the same story can retire a cut.
  const archived = new Set();
  const parent = new Map();
  for (const item of items) {
    if (!item.supersedes) continue;
    const old = items.find(v => v.brand === item.brand && v.week === item.week &&
      v.variant === item.variant && v.run === item.supersedes.run &&
      v.digest === item.supersedes.sha256 && v.digest !== item.digest);
    if (!old || !canArchive(old.id)) continue;
    // Reject loops even in malformed imported timelines.
    let ancestor = old.id;
    while (parent.has(ancestor)) ancestor = parent.get(ancestor);
    if (ancestor === item.id) continue;
    parent.set(item.id, old.id);
    archived.add(old.id);
  }
  for (const {id, brand, product, run, title, audit} of items) {
    if (archived.has(id)) held.push({brand, product, run, title, audit, superseded: true});
  }
  return { items: items.filter(v => !archived.has(v.id)), warnings, weeks, held };
}
export class Board {
  constructor(dbfile, root, connection, transfer = upload) {
    this.db = new DatabaseSync(dbfile);
    this.db.exec('CREATE TABLE IF NOT EXISTS reviews (id TEXT PRIMARY KEY, data TEXT NOT NULL)');
    this.root = root;
    this.conn = connection;
    this.transfer = transfer;
    this.pending = new Map();
    this.busy = false;
    this.refresh();
    for (const { id, data } of this.db.prepare('SELECT * FROM reviews').all()) {
      const r = JSON.parse(data);
      for (const s of Object.values(r.slots)) {
        if (['creating', 'uploading'].includes(s.status)) {
          s.status = s.status === 'creating' ? 'unknown' : 'local';
          this.save(id, r, 'Прервано. Проверьте статус в Buffer.');
        }
      }
    }
  }
  refresh() {
    this.library = catalog(this.root, id => {
      const review = this.get(id);
      return ['review', 'revision'].includes(review.status) &&
        Object.values(review.slots).every(slot => slot.status === 'local');
    });
  }
  entry(id) {
    const v = this.library.items.find((i) => i.id === id);
    check(v, 'Ролик не найден. Обновите страницу.');
    return v;
  }
  get(id) {
    const row = this.db.prepare('SELECT data FROM reviews WHERE id=?').get(id);
    return row ? JSON.parse(row.data) : seed();
  }
  save(id, r, msg) {
    r.version++;
    r.history.unshift({ at: now(), message: msg });
    this.db.prepare('INSERT OR REPLACE INTO reviews (id,data) VALUES (?,?)').run(id, JSON.stringify(r));
  }
  view() {
    return {
      items: this.library.items.map(({ file, cover, ...v }) => ({ ...v, ...this.get(v.id) })),
      weeks: this.library.weeks,
      held: this.library.held,
      warnings: this.library.warnings,
      buffer: this.conn.view(),
      busy: this.busy,
    };
  }
  current(v) {
    check(
      statSync(v.file).size === v.size && v.size <= 100000000,
      'Проверьте размер MP4. Максимум 100 МБ.',
    );
    const b = readFileSync(v.file);
    check(hash(b) === v.digest, 'Видео изменилось. Обновите список и проверьте новую версию.');
    return b;
  }
  validateChannel(s) {
    const ch = this.conn.channels.find((x) => x.id === s.channel && x.platform === s.platform);
    check(
      this.conn.connected && s.org === this.conn.org && ch?.available && ch.name === s.account,
      'Подключите и выберите нужный аккаунт Buffer.',
    );
    check(
      !(ch.personal && s.platform === 'instagram' && s.mode !== 'notification'),
      'Для личного Instagram выберите напоминание.',
    );
  }
  collision(s, id) {
    if (!s.channel) return;
    for (const row of this.db.prepare('SELECT * FROM reviews WHERE id != ?').all(id)) {
      const other = JSON.parse(row.data).slots[s.platform];
      check(
        !other ||
          other.channel !== s.channel ||
          Date.parse(other.actualDueAt || other.dueAt) !== Date.parse(s.dueAt),
        'Это время уже занято для данного аккаунта.',
      );
    }
  }
  async act(a) {
    check(!this.busy, 'Дождитесь завершения текущего запроса.');
    this.refresh();
    const v = this.entry(a.id),
      r = this.get(a.id);
    check(a.version === r.version, 'Карточка изменилась. Обновите страницу.');
    const save = (msg) => this.save(a.id, r, msg);
    const note = typeof a.note === 'string' ? a.note.trim() : '';
    check(note.length <= 2000, 'Комментарий длиннее 2 000 символов.');
    if (['approve', 'revise', 'review'].includes(a.action)) {
      if (a.action === 'revise') {
        check(note, 'Напишите, что изменить.');
        check(
          !Object.values(r.slots).some((s) => s.status !== 'local'),
          'Сначала проверьте отправленные задания в Buffer. Изменения не отменяют их.',
        );
        r.status = 'revision';
        r.note = note;
        save('На доработку · ' + note);
      } else if (a.action === 'review') {
        check(r.status === 'revision', 'Ролик уже на проверке.');
        r.status = 'review';
        save('Возвращён на проверку' + (note ? ' · ' + note : ''));
      } else {
        check(r.status === 'review', 'Для согласования верните ролик на проверку.');
        this.current(v);
        r.status = 'approved';
        r.note = '';
        save('Видео согласовано' + (note ? ' · ' + note : ''));
      }
      return;
    }
    const k = a.platform;
    check(platforms.includes(k), 'Выберите площадку.');
    check(!v.placement || v.placement.platform===k,'Для этой версии выбрана другая площадка.');
    const s = r.slots[k],
      label = k === 'tiktok' ? 'TikTok' : 'Instagram';
    if (a.action === 'save') {
      check(!s || s.status === 'local', 'Уже передано в Buffer. Проверьте статус.');
      const dueAt = toUTC(a.local, a.zone);
      check(Date.parse(dueAt) > Date.now(), 'Выберите время в будущем.');
      check(
        typeof a.text === 'string' && a.text.trim() && a.text.length <= 2200,
        'Добавьте подпись до 2 200 символов.',
      );
      check(['notification', 'automatic'].includes(a.mode), 'Выберите режим.');
      const ch = a.channel ? this.conn.channels.find((c) => c.id === a.channel) : null;
      const slot = {
        platform: k,
        local: a.local,
        zone: a.zone,
        dueAt,
        text: a.text.trim(),
        mode: a.mode,
        org: ch ? this.conn.org : '',
        channel: a.channel || '',
        account: ch?.name || '',
        promo: a.promo === true,
        ai: a.ai === true,
        feed: a.feed === true,
        status: 'local',
      };
      if (a.channel) this.validateChannel(slot);
      this.collision(slot, v.id);
      r.slots[k] = slot;
      save(label + ' · локальный план ' + slot.local.replace('T', ' ') + ' ' + slot.zone);
      return;
    }
    check(s, 'Сначала сохраните план.');
    if (a.action === 'remove') {
      check(s.status === 'local', 'Удаление доступно только для локального плана.');
      delete r.slots[k];
      save(label + ' · локальный план удалён');
      return;
    }
    if (a.action === 'sync') {
      check(s.postId || s.status === 'unknown', 'Нет задания в Buffer.');
      check(this.conn.connected && this.conn.org === s.org, 'Подключите исходную организацию.');
      this.busy = true;
      try {
        Object.assign(s, await reconcile(this.conn, s));
        save(label + ' · статус Buffer обновлён');
      } finally {
        this.busy = false;
      }
      return;
    }
    check(
      r.status === 'approved' && s.status === 'local',
      'Требуется согласование видео и свободный слот.',
    );
    this.validateChannel(s);
    this.collision(s, v.id);
    check(Date.parse(s.dueAt) > Date.now(), 'Запланированное время прошло.');
    const bytes = this.current(v);
    const digest = hash(JSON.stringify([v.id, v.digest, r.version, s]));
    if (a.action === 'prepare') {
      const ticket = randomUUID();
      this.pending.set(v.id, {
        ticket,
        digest,
        until: Date.now() + 300000,
        generation: this.conn.generation,
      });
      return { ticket, digest, slot: s };
    }
    const prev = this.pending.get(v.id);
    check(
      a.action === 'send' &&
        prev &&
        a.ticket === prev.ticket &&
        prev.until > Date.now() &&
        prev.digest === digest &&
        prev.generation === this.conn.generation,
      'Подтвердите актуальную версию плана ещё раз.',
    );
    this.pending.delete(v.id);
    this.busy = true;
    try {
      await this.conn.select(s.org);
      this.validateChannel(s);
      s.approvalHash = digest;
      s.confirmedAt = now();
      s.status = 'uploading';
      save(label + ' · пакет подтверждён, загрузка');
      s.assetId = await this.transfer(this.conn, s, bytes);
      check(Date.parse(s.dueAt) > Date.now(), 'Время прошло во время загрузки. Сохраните новый план.');
      s.status = 'creating';
      save(label + ' · создание задания в Buffer');
      const post = unpackPost(await this.conn.call('create_post', postArgs(s, s.assetId)));
      Object.assign(s, post);
      save(label + ' · Buffer принял запрос, ID ' + post.postId);
    } catch (e) {
      if (s.status === 'creating') {
        s.status = 'unknown';
        save(label + ' · ответ не получен. Повтор заблокирован.');
      } else if (s.status === 'uploading') {
        s.status = 'local';
        save(label + ' · пост не создан, проверьте загрузку');
      }
      throw e;
    } finally {
      this.busy = false;
    }
  }
}
