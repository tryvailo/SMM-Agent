import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { forClip, loadResearch } from './research.mjs';

test('a verified previous snapshot preserves only unchanged stories', (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'week-history-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const weeks = join(dir, 'production', 'weeks');
  mkdirSync(join(weeks, 'versions'), { recursive: true });
  const week = '2026-12-21';
  const story = (id) => ({
    slug: id, refs: ['v'], variants: [{ id, blocks: [{ spoken: 'Hook' }] }],
  });
  const brief = { name: 'Demo', week, items: [story('A'), story('B')] };
  const old = JSON.stringify(brief);
  const hash = createHash('sha256').update(old).digest('hex');
  const file = join(weeks, 'versions', hash + '.json');
  writeFileSync(file, old);
  brief.previousDigests = [hash];
  brief.items[1].refs = ['another'];
  writeFileSync(join(weeks, week + '.json'), JSON.stringify(brief));
  const clip = variant => ({ variant, scenes: [{ spoken: 'Hook' }], brief_sha256: hash });
  const data = loadResearch(dir, week);
  assert.ok(forClip(data, clip('A')));
  assert.equal(forClip(data, clip('B')), null);
  writeFileSync(file, old + ' ');
  assert.equal(forClip(loadResearch(dir, week), clip('A')), null);
});
