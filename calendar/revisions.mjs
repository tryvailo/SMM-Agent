import { DatabaseSync } from 'node:sqlite';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { existsSync } from 'node:fs';
import { catalog } from './calendar.mjs';

const root = process.env.STUDIO_ROOT || dirname(dirname(fileURLToPath(import.meta.url)));
const file = join(process.env.SMM_DATA || join(root, '.local', 'calendar'), 'calendar.sqlite');
const tasks = [];
if (existsSync(file)) {
  const db = new DatabaseSync(file, { readOnly: true });
  const get = db.prepare('SELECT data FROM reviews WHERE id=?');
  for (const v of catalog(join(root, 'products')).items) {
    const raw = get.get(v.id);
    if (!raw) continue;
    const r = JSON.parse(raw.data);
    if (r.status === 'revision')
      tasks.push({
        brand: v.brand,
        variant: v.variant,
        ...(v.campaign ? {campaign:v.campaign.name,source:v.campaign.source,package:v.campaign.package,
          platform:v.placement.platform,code:v.placement.code} : {}),
        run: v.run,
        sha256: v.digest,
        timeline: join(dirname(v.file), 'timeline.json'),
        comment: r.note,
        at: r.history[0]?.at,
      });
  }
  db.close();
}
console.log(JSON.stringify(tasks, null, 2));
