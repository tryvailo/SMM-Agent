import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, unlinkSync, mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
import { Board, toUTC } from './calendar.mjs';
import { postArgs, upload, BufferConnection } from './buffer.mjs';

function context(t) {
  const root = mkdtempSync(join(tmpdir(), 'smm-test-'));
  const render = join(root, 'brand', 'renders', 'a');
  const json = (file, obj) => writeFileSync(file, JSON.stringify(obj));
  mkdirSync(join(root,'brand'),{recursive:true});
  json(join(root, 'brand', 'product.json'), { name: 'A' });
  function build(text = 'video', dir = render, supersedes) {
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, 'video.mp4'), text);
    writeFileSync(join(dir, 'cover.jpg'), 'cover');
    json(join(dir, 'timeline.json'), {
      variant: 'X', supersedes,
      fps: 30,
      frames: 450,
      scenes: [{ spoken: 'Test' }],
      sha256: createHash('sha256').update(text).digest('hex'),
    });
    writeFileSync(join(dir,'subtitles.srt'),'test');
    writeFileSync(join(dir,'voice.wav'),'test');
    const hashes = {};
    for (const file of ['timeline.json','video.mp4','subtitles.srt','voice.wav','product.json']) {
      const source=file==='product.json'?join(root,'brand',file):join(dir,file);
      hashes[file]=createHash('sha256').update(readFileSync(source)).digest('hex');
    }
    const fields='hook pain retention clarity proof trust benefit click muted pace'.split(' ');
    const criteria=Object.fromEntries(fields.map(k=>[k,{score:8,note:'test'}]));
    json(join(dir,'audience.json'),{hashes,criteria,score:8,version:1,model:'fixture',passed:true,blockers:[]});
  }
  build();
  const calls = [];
  const conn = {
    org: 'o',
    generation: 1,
    connected: true,
    view() {
      return {};
    },
    async select() {},
    channels: [
      { platform: 'tiktok', id: 'a', name: '@test', available: true },
      { platform: 'instagram', id: 'b', name: '@ig', available: true },
    ],
    async call(name, args) {
      calls.push({ name, args });
      return { post: { id: '123', status: name === 'get_post' ? 'sent' : 'scheduled' } };
    },
  };
  const db = join(root, 'db');
  const open = () => new Board(db, root, conn, async () => 'file1');
  const board = open();
  t.after(() => {
    board.db.close();
    rmSync(root, { recursive: true, force: true });
  });
  const id = board.view().items[0].id;
  const card = () => board.get(id);
  const act = (action, more = {}) =>
    board.act({ id, version: card().version, platform: 'tiktok', action, ...more });
  const plan = {
    channel: 'a',
    local: '2099-06-20T16:00',
    zone: 'Europe/London',
    mode: 'automatic',
    text: 'Caption',
    promo: true,
    ai: true,
  };
  async function ready() {
    await act('approve');
    await act('save', plan);
    return act('prepare');
  }
  return { board, conn, build, render, id, card, act, plan, ready, calls, open };
}
test('UTC, summer time, invalid and ambiguous wall times', () => {
  assert.equal(toUTC('2027-06-20T12:00', 'Europe/London'), '2027-06-20T11:00:00.000Z');
  assert.equal(toUTC('2027-01-20T12:00', 'Asia/Kathmandu'), '2027-01-20T06:15:00.000Z');
  for (const local of ['2027-03-28T01:30', '2027-10-31T01:30', '2027-02-29T12:00'])
    assert.throws(() => toUTC(local, 'Europe/London'));
});
test('local plans and review are independent, notes survive restart', async (t) => {
  const { act, card, id, open, plan, calls } = context(t);
  await act('save', { ...plan, channel: '' });
  await act('save', { ...plan, platform: 'instagram', channel: 'b' });
  assert.equal(Object.keys(card().slots).length, 2);
  await assert.rejects(act('prepare'));
  await assert.rejects(act('revise', { note: ' ' }));
  await act('revise', { note: 'Fix intro' });
  await assert.rejects(act('approve'));
  const other = open();
  assert.equal(other.get(id).note, 'Fix intro');
  other.db.close();
  await act('review');
  await act('approve');
  await assert.rejects(act('prepare'));
  await act('remove');
  assert.equal(card().slots.tiktok, undefined);
  assert.equal(calls.length, 0);
});
test('changed bytes need fresh review, stale version and wrong account rejected', async (t) => {
  const { act, plan, board, build, ready } = context(t);
  const { ticket } = await ready();
  await assert.rejects(act('save', { ...plan, version: 0 }));
  await assert.rejects(act('save', { ...plan, channel: 'b' }));
  build('other');
  await assert.rejects(act('send', { ticket }));
  board.refresh();
  assert.equal(board.view().items[0].status, 'review');
});
test('ticket covers caption, channel, time and session and only works once', async (t) => {
  const { ready, act, conn, plan, calls, card } = context(t);
  const first = await ready();
  await act('save', { ...plan, text: 'Changed' });
  await assert.rejects(act('send', { ticket: first.ticket }));
  const second = await act('prepare');
  conn.generation++;
  await assert.rejects(act('send', { ticket: second.ticket }));
  const { ticket } = await act('prepare');
  const results = await Promise.allSettled([act('send', { ticket }), act('send', { ticket })]);
  assert.equal(results.filter((x) => x.status === 'fulfilled').length, 1);
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0], {
    name: 'create_post',
    args: {
      channelId: 'a',
      mode: 'customScheduled',
      dueAt: '2099-06-20T15:00:00.000Z',
      schedulingType: 'automatic',
      text: 'Changed',
      assets: [{ id: 'file1', type: 'video' }],
      metadata: { tiktok: { isAiGenerated: true, isBrandOrganic: true, isBrandedContent: false } },
    },
  });
  assert.equal(card().slots.tiktok.status, 'scheduled');
  await assert.rejects(act('remove'));
  await assert.rejects(act('send', { ticket }));
  await act('sync');
  assert.equal(card().slots.tiktok.status, 'sent');
});
test('lost response stays locked until exact matching post found', async (t) => {
  const { ready, act, conn, card } = context(t);
  const { ticket } = await ready();
  conn.call = async () => {
    throw Error('timeout');
  };
  await assert.rejects(act('send', { ticket }));
  assert.equal(card().slots.tiktok.status, 'unknown');
  await assert.rejects(act('prepare'));
  conn.call = async () => ({ posts: [] });
  await assert.rejects(act('sync'));
  conn.call = async () => ({
    posts: [
      {
        id: 'found',
        channelId: 'a',
        text: 'Caption',
        dueAt: card().slots.tiktok.dueAt,
        assets: [{ id: 'file1' }],
        status: 'scheduled',
      },
    ],
  });
  await act('sync');
  assert.equal(card().slots.tiktok.postId, 'found');
});
test('recovery never retries interrupted create_post', async (t) => {
  const { ready, card, board, id, open, calls } = context(t);
  await ready();
  const r = card();
  r.slots.tiktok.status = 'creating';
  board.save(id, r, 'interrupted');
  const other = open();
  assert.equal(other.get(id).slots.tiktok.status, 'unknown');
  other.db.close();
  assert.equal(calls.length, 0);
});
test('personal Instagram requires notification, slot conflict rejected', async (t) => {
  const { act, plan, conn, board, build, render } = context(t);
  conn.channels[1].personal = true;
  const ig = { ...plan, platform: 'instagram', channel: 'b', feed: true };
  await assert.rejects(act('save', ig));
  ig.mode = 'notification';
  await act('save', ig);
  assert.deepEqual(postArgs(ig, 'id').metadata, {
    instagram: { type: 'reel', shouldShareToFeed: true },
  });
  build('another', join(render, '..', 'b'));
  board.refresh();
  await assert.rejects(act('save', { ...ig, id: board.view().items[1].id, version: 0 }), /занято/);
});
test('upload accepts only Buffer destination and ready asset', async () => {
  const conn = { call: async () => ({ uploadUrl: 'https://uploads.buffer.com/123', id: '123' }) };
  const put = async (url, opts) => {
    assert.equal(opts.method, 'PUT');
    assert.equal(opts.body.length, 2);
    return Response.json({ status: 'ready', id: '123' });
  };
  assert.equal(await upload(conn, { org: 'o' }, Buffer.from('ok'), put), '123');
  conn.call = async () => ({ uploadUrl: 'https://uploads.buffer.com.example.org/123', id: '123' });
  await assert.rejects(upload(conn, { org: 'o' }, Buffer.from('ok'), put), /адрес/);
});
test('MCP adapter reads channel lists from text and structured JSON', async () => {
  const c = new BufferConnection('http://127.0.0.1:47841');
  c.organizations = [{ id: 'o' }];
  const obj = { channels: [{ id: 'ch', service: 'instagram', type: 'personal', name: '@ig' }] };
  for (const reply of [
    { structuredContent: obj },
    { content: [{ type: 'text', text: JSON.stringify(obj) }] },
  ]) {
    c.client = { callTool: async () => reply };
    await c.select('o');
    assert.equal(c.channels[0].personal, true);
  }
});

test('exactly 8 passes, missing or stale audit fails even for a previously visible review',async t=>{
  const {render,board,act,build}=context(t);
  const path=join(render,'audience.json');
  assert.equal(board.view().items[0].audit.score,8);
  unlinkSync(path);
  await assert.rejects(act('approve'));
  assert.equal(board.view().items.length,0);
  assert.equal(board.view().held.length,1);
  build();
  writeFileSync(join(render,'subtitles.srt'),'edited');
  await assert.rejects(act('approve'));
  build();
  writeFileSync(join(render,'voice.wav'),'edited');
  await assert.rejects(act('approve'));
  build();
  writeFileSync(join(render,'..','..','product.json'),'{}');
  await assert.rejects(act('approve'));
});
test('7.9, malformed reports, fake pass flags, and technical blockers stay out of review',async t=>{
  const {render,board,act,build}=context(t);
  const path=join(render,'audience.json');
  for(const edit of [
    a=>{a.criteria.click.score=7;a.score=7.9;a.passed=false},
    a=>{a.criteria.click.score=7},
    a=>{a.blockers=['audio']},
    a=>{delete a.criteria.pain},
    a=>{a.hashes['video.mp4']='not-file'},
    a=>{a.version=0},
  ]){
    build();
    const audit=JSON.parse(readFileSync(path));
    edit(audit);
    writeFileSync(path,JSON.stringify(audit));
    await assert.rejects(act('approve'));
    assert.equal(board.view().items.length,0);
  }
});
test('audit withdrawal invalidates the pending Buffer ticket',async t=>{
  const {render,act,ready,calls}=context(t);
  const {ticket}=await ready();
  unlinkSync(join(render,'audience.json'));
  await assert.rejects(act('send',{ticket}));
  assert.equal(calls.length,0);
});

test('only a matching audited revision supersedes a local draft and keeps its history', async t => {
  const {board, build, render, id, act, plan} = context(t);
  await act('save', {...plan, channel:''});
  const next = join(render, '..', 'b');
  const old = { run:'a', sha256:board.entry(id).digest };
  build('replacement', next, {...old, sha256:'wrong'});
  board.refresh();
  assert.equal(board.view().items.length,2);
  build('replacement', next, old);
  board.refresh();
  assert.deepEqual(board.view().items.map(v=>v.run),['b']);
  assert.equal(board.view().held[0].superseded,true);
  assert.deepEqual(board.view().items[0].slots,{});
  assert.equal(board.get(id).slots.tiktok.status,'local');
  unlinkSync(join(next,'audience.json'));
  board.refresh();
  assert.equal(board.entry(id).run,'a');
  await act('approve');
  build('replacement', next, old);
  board.refresh();
  assert.equal(board.view().items.length,2);
});
