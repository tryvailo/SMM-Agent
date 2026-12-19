import test from 'node:test';
import assert from 'node:assert/strict';
import { weeklyPlan, weekPage } from './weeks.mjs';
import { toUTC } from './calendar.mjs';

function sample() {
  const week = '2026-12-21';
  const items = Array.from({ length: 7 }, (_, i) => {
    const date = '2026-12-' + (21 + i);
    return {
      date,
      name: 'Hello',
      hooks: ['A', 'B'],
      keyword: 'notes',
      secondary: 'reminders',
      variants: [{ id: 'w' + i + '-A', blocks: [{ spoken: 'First', start: 0, end: 3 }] }],
      refs: ['1'],
      slots: ['tiktok', 'instagram'].map((platform) => ({
        platform,
        local: date + 'T12:15',
        text: '<unsafe>',
      })),
    };
  });
  return {
    brief: { name: 'Demo', zone: 'America/New_York', week, items },
    metric: new Map([['notes', { volume: 70 }]]),
    search: { se: 'g_us' },
    visuals: {},
    videos: [{ id: '1', brand: 'Test', url: 'https://www.tiktok.com/@example/video/1' }],
  };
}
const build = (d) => weeklyPlan(d, 'demo', d.brief.week, toUTC);
test('seven editorial days, two drafts per day and correct zone', () => {
  const w = build(sample());
  assert.equal(w.days.length, 7);
  assert.equal(w.days.flatMap((d) => d.slots).length, 14);
  assert.equal(w.days[0].slots[0].dueAt, '2026-12-21T17:15:00.000Z');
  const page = weekPage(w, []);
  assert.ok(!page.includes('<unsafe>') && page.includes('&lt;unsafe&gt;'));
  assert.equal((page.match(/ТЗ к съёмке/g) || []).length, 7);
});
test('bad source, duplicate date and duplicate platform cannot enter schedule', () => {
  const d = sample();
  d.videos[0].url = 'javascript:alert(1)';
  assert.throws(() => build(d));
  const e = sample();
  e.brief.items[1].date = e.brief.week;
  assert.throws(() => build(e));
  const f = sample();
  f.brief.items[0].slots[0].platform = 'instagram';
  assert.throws(() => build(f));
});

test('feedback reorders draft stories only for the matching immutable week', () => {
  const d=sample();
  d.digest='v1';
  d.brief.items.forEach((x,i)=>{
    x.slug='test-'+i;
    x.code='day-'+i;
    x.slots.forEach(s=>s.text='caption-'+i);
  });
  const items=d.brief.items;
  const rows=[1,0,2,3,4,5,6].map((i,n)=>({
    slug:items[i].slug,original:items[i].date,date:items[n].date,reason:'<experiment>',hook:'Injected',slots:[]
  }));
  d.decision={digest:'v1',week:d.brief.week,rows,revision:4};
  const plan=build(d);
  assert.equal(plan.days[0].variant,'w1-A');
  assert.equal(plan.days[0].code,'day-0');
  assert.equal(plan.days[0].slots[0].text,'caption-1');
  assert.equal(plan.days[0].slots[0].dueAt,'2026-12-21T17:15:00.000Z');
  assert.equal(plan.days[0].hooks[0],'A');
  assert.ok(weekPage(plan,[]).includes('&lt;experiment&gt;'));
  assert.equal(items[0].slug,'test-0');
  d.digest='v2';
  assert.equal(build(d).days[0].variant,'w0-A');
  d.digest='v1';
  rows[1].slug=rows[0].slug;
  assert.equal(build(d).days[0].variant,'w0-A');
});

test('weekly preview links only the selected product, week and variant', () => {
  const w=build(sample());
  const clip={brand:'demo', week:w.week, variant:w.days[0].variant, id:'selected',
    basis:{}, audit:{score:8,passed:true}};
  const clips=[{...clip,id:'wrong',brand:'elsewhere'},{...clip,id:'old',week:'2026-01-01'},clip];
  const html=weekPage(w,clips);
  assert.equal(html.match(/<video /g)?.length,1);
  assert.ok(html.includes('/media/selected/video') && !html.includes('/media/wrong/'));
  const exported=weekPage(w,clips,(v,type)=>'../../'+v.id+'/'+type);
  assert.ok(exported.includes('../../selected/video'));
});
