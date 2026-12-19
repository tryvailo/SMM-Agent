const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {plan,brief,csv}=require('../engine');
const p=require('../examples/foldline.json');
const rows=fs.readFileSync(__dirname+'/../examples/observations.csv','utf8');
const first=rows.split('\n')[1];
test('Median by author, then replication across creators',()=>{
  const result=plan(p,rows);
  assert.equal(result.used,4);
  assert.equal(result.ideas[0].support,2);
  assert.equal(result.ideas[0].lift,2.1);
  assert.equal(result.ideas[2].lift,0.8);
  assert.equal(result.ideas[0].format,'demo');
});
test('Platform, market and source isolation',()=>{
  assert.equal(plan(p,rows,'reels').used,1);
  assert.equal(plan({...p,market:'US'},rows).used,0);
  assert.equal(plan({...p,demo:false},rows).used,0);
  assert.equal(plan({...p,demo:false},rows.replaceAll('synthetic','https://example.org/video')).used,4);
});
test('No synthetic fallback and no repeated posts or creators',()=>{
  assert.equal(plan(p).ideas[0].lift,null);
  const run=plan(p,rows+'\n'+first+'\n'+first.replace('s1','s9'));
  assert.equal(run.used,5);
  assert.equal(run.ideas[0].authors,2);
});
test('Reject paid, missing denominator, invalid or immature samples',()=>{
  for(const suffix of ['paid,72,5,20,10','organic,24,5,20,10','organic,72,5,0,10','organic,72,5,20,9','organic,72,,20,10']){
    assert.equal(plan(p,rows.replace('organic,72,36000,15000,12',suffix)).used,3);
  }
});
test('CSV quotes, malformed rows, profile validation',()=>{
  assert.equal(csv(rows.replace('Draftpath','"Draft, path"'))[0].creator,'Draft, path');
  assert.throws(()=>csv(rows+'\nabc'));
  assert.throws(()=>plan({...p,audience:''}));
  assert.throws(()=>plan({...p,topics:[]}));
});
test('Two starts, common body, proof, optional avatar',()=>{
  const r=plan(p,rows,'tiktok',false),item=r.ideas[0];
  assert.ok(brief(r,item).includes('Только видеоряд'));
  assert.ok(brief(r,item).includes(item.topic.proof));
  assert.notEqual(item.variants[0].hook,item.variants[1].hook);
  for(const v of item.variants)assert.ok(v.voice.includes(item.topic.action));
});

