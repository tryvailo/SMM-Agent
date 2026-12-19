import test from 'node:test';
import assert from 'node:assert/strict';
import { forClip, report } from './research.mjs';

function sample() {
  const v = {
    id: 'v',
    brand: 'Studio',
    creator: 'example',
    platform: 'tiktok',
    views: 1000,
    likes: 0,
    placement: 'unknown',
    url: 'javascript:alert(1)',
    analysis: { title: '<b>untrusted</b>' },
  };
  const item = {
    name: 'Demo',
    slug: 'test',
    keyword: 'query',
    variants: [{ id: 'test-A', blocks: [{ spoken: 'Hook' }] }],
    refs: ['v', 'missing'],
  };
  const data = {
    digest: 'd',
    product: { name: 'Demo' },
    brief: { items: [item] },
    hooks: { series: { test: { caption: 'Test caption' } } },
    search: { se: 'g_us' },
    videos: [v],
    visuals: { v: ['Problem', 'Opening', 'Demo', 'End', 'Action'] },
    metric: new Map([['query', { volume: 120 }]]),
    rankings: [],
  };
  const meta = { brief_sha256: 'd', variant: 'test-A', scenes: [{ spoken: 'Hook' }] };
  return { data, meta };
}
test('only link research for matching rendered brief and actual opening', () => {
  const { data, meta } = sample();
  assert.equal(forClip(data, { ...meta, brief_sha256: 'different' }), null);
  assert.equal(forClip(data, { ...meta, scenes: [{ spoken: 'Changed' }] }), null);
  assert.equal(forClip(null, meta), null);
  assert.equal(forClip(data, meta).count, 1);
  assert.equal(forClip(data, meta).volume, 120);
  assert.equal(forClip(data, meta).caption, 'Test caption');
});
test('report distinguishes an observed zero from missing metrics and escapes external text', () => {
  const { data } = sample();
  data.visuals.v[1] = '<script>x()</script>';
  const page = report(data, 'test-A');
  assert.ok(!page.includes('<script>') && !page.includes('javascript:'));
  assert.ok(page.includes('&lt;script&gt;') && page.includes('0,00%'));
  assert.ok(page.includes('id="post-v"') && !page.includes('href="#post-missing"'));
  data.videos[0].likes = null;
  assert.ok(report(data).includes('Лайки неизвестны'));
});
