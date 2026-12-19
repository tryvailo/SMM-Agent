import { join, basename, relative } from 'node:path';
import { writeFileSync } from 'node:fs';
import { weekPage } from './weeks.mjs';

const { catalog } = await import('./calendar.mjs');
const [dir, week] = process.argv.slice(2);
const library = catalog(join(dir, '..'), undefined, basename(dir));
const plan = library.weeks.find(w=>w.week===week);
if (!plan) throw Error('Missing weekly plan');
writeFileSync(
  join(dir, 'production', 'weeks', week + '.html'),
  weekPage(plan, library.items, (clip,type) =>
    relative(join(dir, 'production', 'weeks'), type==='video' ? clip.file : clip.cover)
      .split('/').map(encodeURIComponent).join('/')),
);
