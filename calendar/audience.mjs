import { createHash } from 'node:crypto';
import { lstatSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const keys = ['hook','pain','retention','clarity','proof','trust','benefit','click','muted','pace'];
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const fileHash = path => {
  const stat=lstatSync(path);
  if (!stat.isFile() || stat.size>100000000) throw Error('Unsupported evidence');
  return hash(readFileSync(path));
};

export function audience(home, run, digest, folder=join(home,'renders',run)) {
  try {
    const path=join(folder,'audience.json');
    if (!lstatSync(path).isFile() || lstatSync(path).size>512000) throw Error();
    const r=JSON.parse(readFileSync(path,'utf8'));
    if (r.version!==1 || !r.model || !Array.isArray(r.blockers) ||
        !keys.every(k=>Number.isInteger(r.criteria[k]?.score) && r.criteria[k].score>=0 &&
          r.criteria[k].score<=10 && typeof r.criteria[k].note==='string' &&
          r.criteria[k].note.trim().length>0) || Object.keys(r.criteria).length!==keys.length) throw Error();
    const score=keys.reduce((n,k)=>n+r.criteria[k].score,0)/10;
    if (r.score!==score || r.passed!==(score>=8 && r.blockers.length===0)) throw Error();
    const hashes=r.hashes;
    if (hashes['video.mp4']!==digest || hashes['product.json']!==fileHash(join(home,'product.json')) ||
        !['timeline.json','subtitles.srt','voice.wav'].every(name=>hashes[name]===fileHash(join(folder,name))))
      throw Error();
    const address = (r.evidence?.sample?.bottomText || r.evidence?.bottomText || [])
      .find(x => /^[a-z0-9.-]+\.[a-z]{2,}$/i.test(x));
    const mode=r.mode??'sales';
    if(!['sales','editorial'].includes(mode))throw Error();
    if(mode==='editorial' && JSON.parse(readFileSync(join(folder,'timeline.json'),'utf8')).mode!==mode)throw Error();
    return {mode,score,passed:r.passed,criteria:r.criteria,model:r.model,blockers:r.blockers,
      address,legacy:!r.evidence?.bottomText,translation:r.translation};
  } catch {
    return {passed:false,score:null,blockers:['Нужна оценка текущей версии']};
  }
}

