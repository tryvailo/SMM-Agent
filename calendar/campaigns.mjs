// A primary placement is the review receipt. Never enumerate private campaign drafts.
import { DatabaseSync } from 'node:sqlite';
import { createHash } from 'node:crypto';
import { existsSync, lstatSync, readFileSync, realpathSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const hash = bytes => createHash('sha256').update(bytes).digest('hex');
function requireMatch(valid) {
  if (!valid) throw Error('Invalid campaign placement');
}

export function campaignEntries(home, profile, warnings, brand) {
  const base = realpathSync(home);
  const file = join(base,'metrics','metrics.sqlite');
  if (!existsSync(file)) return [];
  const scoped = join(homedir(),'Library/Application Support/SMM-Agent',hash(base).slice(0,20),'input/metrics/metrics.sqlite');
  requireMatch([file,scoped].includes(realpathSync(file)) && lstatSync(file).isFile());
  const db = new DatabaseSync(file, {readOnly:true});
  const entries = [];
  try {
    if (!db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campaigns'").get()) return [];
    const rows = db.prepare("SELECT code,platform,cut,digest,tag,post FROM campaigns WHERE tag GLOB 'campaign:*:main' ORDER BY rowid DESC").all();
    if (!rows.length) return [];
    const identity = db.prepare('SELECT name,market FROM identity').get();
    requireMatch(identity?.name===profile.name && identity.market===(profile.market??''));
    for (const row of rows) {
      try {
        const item = JSON.parse(row.cut);
        const ad = item.campaign;
        const platform = ad.channel==='reels' ? 'instagram' : 'tiktok';
        requireMatch(typeof ad.name==='string' && /^[a-z0-9][a-z0-9-]{0,62}$/.test(ad.name) &&
          ['tiktok','reels'].includes(ad.channel) && Number.isInteger(ad.slot) &&
          /^ad-[0-9]{2,3}-(tiktok|reels)-[AB]-[a-f0-9]{20}$/.test(ad.source) &&
          /^[a-f0-9]{20}$/.test(ad.package) && /^[a-f0-9]{20}$/.test(ad.revision) &&
          /^campaign-[a-f0-9]{20}$/.test(item.run) && row.tag==='campaign:'+item.run+':main' &&
          row.platform===platform && row.digest===item.digest && /^S[A-F0-9]{10}$/.test(row.code));
        const path = join(base,'campaigns',ad.name,'cuts',ad.source);
        requireMatch(realpathSync(path)===path);
        entries.push({path,run:item.run,receipt:item,placement:{platform,code:row.code,post:row.post}});
      } catch {
        warnings.push(brand+' · проверьте исходную версию кампании');
      }
    }
    return entries;
  } finally {
    db.close();
  }
}

function pinned(path,digest) {
  const info = lstatSync(path);
  requireMatch(info.isFile() && info.size>0 && info.size<=100000000 && realpathSync(path)===path);
  const bytes = readFileSync(path);
  requireMatch(hash(bytes)===digest);
  return bytes;
}

export function verifyCampaign(home, profile, path, item, meta, audit) {
  const ad = item.campaign;
  const variant = 'ad-'+String(ad.slot).padStart(2,'0')+'-'+ad.channel+'-'+ad.take;
  requireMatch(ad.source.startsWith(variant+'-') && variant===item.variant && variant===meta.variant &&
    !('week' in meta || 'pipeline' in meta || 'supersedes' in meta) && meta.sha256===item.digest &&
    meta.package===ad.package && meta.brief_sha256===ad.brief && item.hook===meta.scenes[0].spoken &&
    audit.mode==='sales' && audit.passed && audit.score===item.score &&
    audit.criteria.click.score===ad.click && ad.click>=8);
  const file = join(realpathSync(home),'campaigns',ad.name,'scripts',ad.package,'briefs.json');
  const data = JSON.parse(pinned(file,ad.brief));
  const story = data.items.find(i=>i.slot===ad.slot && i.slug===variant.slice(0,-2));
  requireMatch(data.name===profile.name && data.campaign===ad.name && data.revision===ad.revision &&
    data.brief.primary_kpi===ad.kpi && data.brief.goal===ad.goal && story?.name===item.title &&
    story.variants.some(v=>v.id===variant));
  const origin = JSON.parse(pinned(join(path,'inputs.json'),ad.pins['inputs.json']));
  requireMatch(origin.campaign===ad.name && origin.variant===variant && origin.package===ad.package &&
    origin.revision===ad.revision);
  for (const name of ['cover.jpg','audience.json',...(origin.motion?['storyboard.json']:[])])
    pinned(join(path,name),ad.pins[name]);
}
