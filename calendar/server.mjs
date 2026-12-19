import { weekPage } from './weeks.mjs';
import { loadResearch, report, forClip } from './research.mjs';
import { createServer } from 'node:http';
import { readdirSync, realpathSync, readFileSync, mkdirSync, createReadStream, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomBytes, createHash } from 'node:crypto';
import { homedir } from 'node:os';
import { Board } from './calendar.mjs';
import { BufferConnection, Problem, check } from './buffer.mjs';

process.umask(0o077);
const here = dirname(fileURLToPath(import.meta.url)),
  root = process.env.STUDIO_ROOT || dirname(here);
const port = Number(process.env.SMM_PORT || 47841);
const host = '127.0.0.1:' + port,
  origin = 'http://' + host;
const connection = new BufferConnection(origin);
const dir = process.env.SMM_DATA || join(root, '.local', 'calendar');
mkdirSync(dir, { recursive: true });
let board;
async function connectAction(fn) {
  check(!board.busy, 'Дождитесь завершения запроса.');
  board.busy = true;
  try {
    return await fn();
  } finally {
    board.busy = false;
  }
}
function reports(){
  const base=join(root,'products');
  const names={};
  for(const item of readdirSync(base,{withFileTypes:true})){
    const slug=item.name;
    if(!item.isDirectory()||!(/^[a-z0-9][a-z0-9-]{0,62}$/).test(slug))continue;
    try{
      const path=join(base,slug,'metrics','index.html');
      const key=createHash('sha256').update(realpathSync(join(base,slug))).digest('hex').slice(0,20);
      const scoped=join(homedir(),'Library/Application Support/SMM-Agent',key,'input/metrics/index.html');
      if(![path,scoped].includes(realpathSync(path))||!statSync(path).isFile())continue;
      names[slug]=JSON.parse(readFileSync(join(base,slug,'product.json'),'utf8')).name;
    }catch{}
  }
  return names;
}
const csrf = randomBytes(32).toString('hex');
const files = {
  '/': ['index.html', 'text/html'],
  '/app.js': ['app.js', 'text/javascript'],
  '/style.css': ['style.css', 'text/css'],
};
function stream(req, res, video, kind) {
  const isVideo = kind === 'video',
    file = isVideo ? video.file : video.cover;
  const size = statSync(file).size;
  let start = 0,
    end = size - 1;
  const range = req.headers.range;
  if (range) {
    const m = /^bytes=(\d*)-(\d*)$/.exec(range);
    if (m) {
      start = m[1] ? Number(m[1]) : Math.max(0, size - Number(m[2]));
      end = m[1] && m[2] ? Math.min(end, Number(m[2])) : end;
    }
    if (!m || start > end) {
      res.writeHead(416, { 'Content-Range': 'bytes */' + size });
      res.end();
      return;
    }
    res.setHeader('Content-Range', 'bytes ' + start + '-' + end + '/' + size);
  }
  res.writeHead(range ? 206 : 200, {
    'Accept-Ranges': 'bytes',
    'Content-Length': end - start + 1,
    'Content-Type': isVideo ? 'video/mp4' : 'image/jpeg',
  });
  if (req.method === 'HEAD') return res.end();
  const s = createReadStream(file, { start, end });
  s.on('error', () => res.destroy());
  res.on('close', () => s.destroy());
  s.pipe(res);
}
const server = createServer(async (req, res) => {
  const json = (status, obj) => {
    res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify(obj));
  };
  res.setHeader('Cache-Control', 'no-store');
  res.setHeader('Referrer-Policy', 'no-referrer');
  res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader(
    'Content-Security-Policy',
    "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
  );
  try {
    check(req.headers.host === host, 'Откройте календарь по локальному адресу.');
    const url = new URL(req.url, origin),
      p = url.pathname;
    if (req.method === 'GET' && p === '/oauth/callback') {
      try {
        check(!board.busy, 'Дождитесь отправки.');
        await connectAction(() =>
          connection.callback(url.searchParams.get('state'), url.searchParams.get('code')),
        );
        res.writeHead(303, { Location: '/?buffer=ok' });
      } catch {
        res.writeHead(303, { Location: '/?buffer=error' });
      }
      res.end();
      return;
    }
    if (req.method === 'GET' && Object.hasOwn(files, p)) {
      const [file, type] = files[p];
      res.writeHead(200, { 'Content-Type': type + '; charset=utf-8' });
      res.end(readFileSync(join(here, 'public', file)));
      return;
    }
    if (req.method === 'GET' && p === '/week') {
      const plan = board.library.weeks.find(
        (w) => w.brand === url.searchParams.get('brand') && w.week === url.searchParams.get('date'),
      );
      check(plan, 'Неделя не найдена');
      res.setHeader(
        'Content-Security-Policy',
        "default-src 'none'; media-src 'self'; img-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
      );
      const page = weekPage(plan, board.library.items);
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(page);
      return;
    }
    const study = /^\/media\/([a-f0-9]{64})\/research$/.exec(p);
    if (req.method === 'GET' && study) {
      const v = board.entry(study[1]);
      const meta = JSON.parse(
        readFileSync(join(dirname(v.file), 'timeline.json'), 'utf8'),
      );
      const data = loadResearch(join(root, 'products', v.brand), v.week, meta.pipeline);
      check(
        meta.sha256 === v.digest && forClip(data, meta),
        'ТЗ или видео изменилось. Обновите календарь.',
      );
      const page = report(data, v.variant);
      res.setHeader(
        'Content-Security-Policy',
        "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
      );
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(page);
      return;
    }
    const media = /^\/media\/([a-f0-9]{64})\/(cover|video)$/.exec(p);
    if (['GET', 'HEAD'].includes(req.method) && media)
      return stream(req, res, board.entry(media[1]), media[2]);
    if (req.method === 'GET' && p === '/metrics') {
      const brand=url.searchParams.get('brand');
      check(Object.hasOwn(reports(),brand),'Нет отчёта');
      res.setHeader('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; sandbox allow-popups allow-popups-to-escape-sandbox; base-uri 'none'; frame-ancestors 'none'");
      res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});
      res.end(readFileSync(join(root,'products',brand,'metrics','index.html')));
      return;
    }
    if (req.method === 'GET' && p === '/api/state') {
      if (!board.busy) board.refresh();
      return json(200, { ...board.view(), reports:reports(), csrf });
    }
    if (req.method !== 'POST' || p !== '/api/action') return json(404, { error: 'Нет такой страницы' });
    check(
      req.headers.origin === origin &&
        req.headers['x-smm-token'] === csrf &&
        req.headers['content-type'] === 'application/json',
      'Обновите страницу календаря.',
    );
    const chunks = [];
    let n = 0;
    for await (const chunk of req) {
      n += chunk.length;
      check(n < 24000, 'Слишком большой запрос');
      chunks.push(chunk);
    }
    const a = JSON.parse(Buffer.concat(chunks).toString());
    check(!board.busy, 'Подождите, выполняется запрос к Buffer.');
    if (a.action === 'login')
      return json(200, { redirect: await connectAction(() => connection.login()) });
    if (a.action === 'disconnect') connection.reset();
    else if (a.action === 'organization') await connectAction(() => connection.select(a.org));
    else {
      const result = await board.act(a);
      if (result) return json(200, result);
    }
    json(200, { ...board.view(), reports:reports(), csrf });
  } catch (e) {
    if (res.headersSent) {
      res.destroy();
      return;
    }
    json(400, {
      error:
        e instanceof Problem
          ? e.message
          : 'Запрос не завершён. Проверьте доступ к Buffer и статус задания перед повтором.',
    });
  }
});
server.listen(port, '127.0.0.1', () => {
  board = new Board(join(dir, 'calendar.sqlite'), join(root, 'products'), connection);
  console.log('SMM Agent · ' + origin);
});
