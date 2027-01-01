const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {join}=require('node:path');
const {tmpdir}=require('node:os');
const {spawnSync}=require('node:child_process');
const agent=join(__dirname,'..','smm.mjs');
const read=path=>JSON.parse(fs.readFileSync(path,'utf8'));
function workspace(t){
  const cwd=fs.mkdtempSync(join(tmpdir(),'проект с пробелом-'));
  t.after(()=>fs.rmSync(cwd,{force:true,recursive:true}));
  function run(...args) {
    const result=spawnSync(process.execPath,[agent,...args],{cwd,encoding:'utf8'});
    assert.equal(result.status,0,result.stderr);
    return result.stdout.trim();
  }
  function fails(...args){
    assert.equal(spawnSync(process.execPath,[agent,...args],{cwd}).status,1);
  }
  return {cwd,run,fails};
}
function profile(name){
  return {name,description:'Service',audience:'Owners',market:'GB',language:'en',competitors:[],
    goal:'Visit '+name,cta:'Try '+name,topics:[{keyword:'test',pain:'Why wait?',action:'Open '+name,result:'Done today',proof:'Live demo'}]};
}
test('posts tie every private review to a current platform search and explicit role',t=>{
  const {run,fails,cwd}=workspace(t);
  fs.writeFileSync(join(cwd,'profile.json'),JSON.stringify(profile('Widget')));
  const {directory}=JSON.parse(run('init','widget','profile.json'));
  fails('posts','init','batch');
  fails('posts','init','batch','--author','x=team','--studio','other');
  const {request,observations}=JSON.parse(run('posts','init','batch','--author','x=team'));
  assert.equal(request,join(directory,'posts','batch','request.json'));
  fails('posts','browser','batch');
  fails('posts','browser','batch','--plan','--public');
  fails('posts','browser','batch','--plan','--login');
  fails('posts','research','batch','--public');
  const search=JSON.parse(run('posts','browser','batch','--plan'));
  assert.equal(search.queries.length,1);
  assert.equal(search.capture,join(directory,'posts','batch','browser','capture.json'));
  fs.writeFileSync(search.capture,JSON.stringify({plan_id:search.plan_id,results:[
    {id:search.queries[0].id,status:'login_required',cards:[],observed_at:new Date().toISOString()}]}));
  const blocked=JSON.parse(run('posts','browser','batch','--capture'));
  assert.equal(blocked.status,'access_or_layout_issue');
  assert.equal(blocked.research.status,'needs_research');
  assert.deepEqual(read(observations),[]);
  fails('posts','build','batch');
  assert.equal(JSON.parse(run('posts','research','batch')).status,'needs_research');
  const brief=read(request);
  Object.assign(brief.posts[0],{verified:true,proof:'Synthetic example'});
  fs.writeFileSync(request,JSON.stringify(brief));
  const published=new Date(Date.now()-86400000).toISOString().slice(0,10);
  fs.writeFileSync(observations,JSON.stringify([1,2].map(n=>({
    author:'sample'+n,url:'https://x.com/sample'+n+'/status/'+n,
    market:'GB',language:'en',placement:'organic',channel:'x',published,excerpt:'test '+n
  }))));
  fails('posts','build','batch');
  const result=JSON.parse(run('posts','research','batch'));
  assert.equal(result.status,'researched');
  const {posts,preview}=JSON.parse(run('posts','build','batch'));
  assert.equal(read(posts).drafts['x-1'].author,'team');
  assert.ok(fs.existsSync(preview));
  assert.ok(fs.existsSync(join(preview,'..','x-1.png')));
  fails('posts','build','batch','--author','x=founder');
  assert.equal(fs.existsSync(join(directory,'calendar')),false);
});
test('blank workspace never inherits a demo or overwrites an existing profile',t=>{
  const {run,fails,cwd}=workspace(t);
  fails('status');
  fails('init','../escape');
  fs.writeFileSync(join(cwd,'demo.json'),JSON.stringify({...profile('Test'),demo:true}));
  fails('init','test','demo.json');
  const state=JSON.parse(run('init','test'));
  assert.equal(state.ready,false);
  assert.equal(read(state.profile).name,'');
  fails('plan');
  fails('init','other');
  assert.deepEqual(read(join(state.directory,'discovery.json')),{sites:[],searches:[],watch:[]});
  assert.equal(fs.readFileSync(join(cwd,'.smm-agent','.gitignore'),'utf8').trim(),'*');
});
test('same slug in two repositories keeps independent campaigns and local research',t=>{
  const folders=[];
  for(const name of ['First','Second']){
    const {run,cwd}=workspace(t);
    fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile(name)));
    run('init','project','input.json');
    const state=JSON.parse(run('status'));
    assert.equal(state.ready,true);
    const dir=state.directory;
    folders.push(dir);
    const campaign=run('plan','reels','screen');
    assert.equal(read(join(campaign,'campaign.json')).product.name,name);
    assert.ok(campaign.startsWith(join(dir,'runs')));
    run('ci');
    run('research');
    assert.deepEqual(read(join(dir,'production/ranking.json')).ranking,{tiktok:[],instagram:[]});
    const [item]=read(join(__dirname,'../templates/direction.json'));
    Object.assign(item,{name,channel:'reels',keyword:'test',why:'Local idea',props:'Video',hooks:['Try this','Can you?']});
    item.scenes[1][3]='Open '+name;
    fs.writeFileSync(join(dir,'direction.json'),JSON.stringify([item]));
    run('research');
    const brief=read(join(dir,'production/briefs.json'));
    assert.equal(brief.name,name);
    assert.deepEqual(brief.refs,{});
    assert.equal(brief.items[0].variants[1].blocks.at(-1).spoken,'Try '+name);
  }
  assert.notEqual(...folders);
  assert.equal(read(join(folders[0],'production/briefs.json')).name,'First');
});

test('trends stays in the active workspace and rejects network and studio flags',t=>{
  const {cwd,run,fails}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Fresh')));
  const {directory}=JSON.parse(run('init','project','input.json'));
  fails('trends','--refresh');
  fails('trends','--studio','another');
  const result=JSON.parse(run('trends'));
  assert.equal(result.report,join(directory,'trends','index.html'));
  assert.equal(result.stats.posts,0);
  assert.equal(read(join(directory,'trends','report.json')).offline,true);
});
test('watcher is local until public access is explicitly selected',t=>{
  const {cwd,run,fails}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Local')));
  run('init','project','input.json');
  fails('watcher','run');
  fails('watcher','schedule');
  fails('watcher','status','--public');
  fails('watcher','status','--studio','other');
  assert.equal(JSON.parse(run('watcher','status')).active,false);
});
test('offline content produces three private drafts and keeps the active plan untouched',t=>{
  const {cwd,run,fails}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Fresh')));
  const {directory}=JSON.parse(run('init','project','input.json'));
  const output=JSON.parse(run('content','--channel','reels'));
  assert.equal(output.scripts.length,3);
  assert.equal(output.rising,0);
  assert.ok(output.report.startsWith(join(directory,'trends','content')));
  assert.equal(fs.existsSync(join(directory,'direction.json')),false);
  fails('content','--topic','unlisted');
  fails('content','--public');
});

test('keyword discovery uses the current workspace and cannot switch products',t=>{
  const {cwd,run,fails}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Fresh')));
  const {directory}=JSON.parse(run('init','project','input.json'));
  const result=JSON.parse(run('discover','--query','new topic','--query=--public','--channel','reels'));
  assert.equal(result.report,join(directory,'trends','discovery','index.html'));
  const report=read(join(directory,'trends','discovery','report.json'));
  assert.deepEqual(report.terms,['new topic','--public']);
  assert.deepEqual(report.channels,['reels']);
  assert.equal(report.last_public,null);
  fails('discover','--studio','elsewhere');
  fails('discover','--limit','17');
});

test('voice status never selects a paid default when a key is configured',t=>{
  const {cwd,run}=workspace(t);
  run('init','project');
  fs.writeFileSync(join(cwd,'.env'),'OPENAI_API_KEY="fixture"');
  assert.deepEqual(JSON.parse(run('voice-status')),{openaiKeyPresent:true,recommended:'local'});
});

test('campaigns ask for a direction, keep revisions private and scope the handoff',t=>{
  const {cwd,run,fails}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Studio')));
  const {directory}=JSON.parse(run('init','project','input.json'));
  const init=JSON.parse(run('campaign','init','promo'));
  assert.equal(init.status,'needs_input');
  assert.equal(init.request,join(directory,'campaigns','promo','request.json'));
  const config={...read(init.request),goal:'installs',content_type:'advertising',formats:['product_demo'],
    topics:['test'],cta:'Try Studio',platforms:['instagram'],videos:1,primary_kpi:'First installs'};
  fs.writeFileSync(init.request,JSON.stringify(config));
  const output=JSON.parse(run('campaign','plan','promo'));
  assert.equal(output.engine,'sales');
  assert.equal(output.methodology_version,'1.3');
  assert.equal(output.review_scope,'private_campaign');
  assert.equal(read(output.route).offline,true);
  const handoff=JSON.parse(run('campaign','handoff','promo','--slot','1','--channel','reels'));
  assert.equal(handoff.revision,output.revision);
  assert.deepEqual(output.idea_decisions,{unassessed:1});
  assert.equal(handoff.eligible_for_owner_selection,false);
  assert.equal(handoff.next_action,'complete_assessment');
  assert.equal(read(output.evidence).ideas[0].score,null);
  assert.equal(fs.existsSync(output.advertising),true);
  assert.equal(handoff.production_allowed,false);
  fails('campaign','scripts','promo','--slot','1');
  fails('campaign','scripts','promo','--public');
  fails('campaign','review','promo');
  const invalid=spawnSync(process.execPath,[agent,'campaign','review','promo','--source','../other'],{cwd,encoding:'utf8'});
  assert.equal(invalid.status,2);
  assert.match(invalid.stderr,/Expected the directory name/);
  assert.equal(fs.existsSync(join(directory,'metrics')),false);
  fails('campaign','review','promo','--source','cut','--public');
  fails('campaign','review','promo','--source','cut','--voice-provider','openai');
  fails('campaign','render','promo','--slot','1','--channel','reels','--take','A','--package','bad','--voice-provider','openai');
  fails('campaign','render','promo','--slot','1','--channel','reels','--take','A','--package','bad');
  fails('campaign','scripts','promo','--slot','1','--take','A');
  fails('campaign','handoff','promo','--slot','1','--slot','1','--channel','reels');
  fails('campaign','plan','promo','--public');
  fails('campaign','plan','promo','--studio','other');
  fails('campaign','plan','../bad');
  fails('campaign','handoff','promo','--slot','1','--channel','tiktok');
});
test('renderer approval starts empty and needs a reviewed digest',t=>{
  const {run,fails,cwd}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Test')));
  run('init','test','input.json');
  assert.equal(JSON.parse(run('renderer','status')).state,'not_installed');
  fs.mkdirSync(join(cwd,'shots'));
  fs.writeFileSync(join(cwd,'shots/__init__.py'),"raise SystemExit('executed')\n");
  const state=JSON.parse(run('renderer','status','--source','shots'));
  assert.equal(state.source,'shots');
  assert.match(state.digest,/^[a-f0-9]{64}$/);
  fails('renderer');
  fails('renderer','install','--source','shots');
  fails('renderer','install','--source','shots','--digest','0'.repeat(64));
  fails('renderer','remove','--source','shots');
  fails('renderer','status','--source','..');
  assert.equal(JSON.parse(run('renderer','status')).state,'not_installed');
});

test('OpenOutlier observations survive delayed sync, repeat runs and review from the CLI',t=>{
  const {cwd,run}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Fixture')));
  const {directory}=JSON.parse(run('init','project','input.json'));
  const code='123456789123456';
  fs.writeFileSync(join(directory,'trend-sources.json'),JSON.stringify({
    accounts:[{platform:'tiktok',creator:'alpha',brand:'Demo',official:true}]
  }));
  const file=join(cwd,'fixture.db');
  const {DatabaseSync}=require('node:sqlite');
  const hour=3600000, start=Date.now()-8*hour;
  const db=new DatabaseSync(file);
  db.exec('PRAGMA journal_mode=WAL; CREATE TABLE posts(account_id,code,data,taken_at); CREATE TABLE snapshots(account_id,code,seen_at,views,comments)');
  const cmd=['trends','--library',file];
  try{
    for (const [i,views] of [[1,10],[3,30],[5,90]]){
      const seenAt=start+i*hour;
      const data={code,seenAt,views,owner:'tt/alpha',type:'video',caption:'Version history',
        url:'https://www.tiktok.com/@alpha/video/'+code};
      db.exec('DELETE FROM posts');
      db.prepare('INSERT INTO posts VALUES(?,?,?,?)').run('tt/alpha',code,JSON.stringify(data),start);
      db.prepare('INSERT INTO snapshots VALUES(?,?,?,?,?)').run('tt/alpha',code,seenAt+hour,views,0);
      assert.equal(JSON.parse(run(...cmd)).new_alerts,i===5?1:0);
    }
  }finally{ db.close(); }
  const before=fs.readFileSync(file);
  const replay=JSON.parse(run(...cmd,'--review','tiktok:'+code,'--decision','save'));
  assert.equal(replay.new_alerts,0);
  assert.equal(replay.stats.samples,3);
  const {radar}=read(join(directory,'trends/report.json'));
  assert.equal(radar.cards[0].decision,'save');
  assert.equal(radar.cards[0].growth.ratio,3);
  assert.equal(JSON.parse(run('discover','--query','version history','--library',file)).matches,1);
  assert.deepEqual(fs.readFileSync(file),before);
});

test('analyze-media rejects URLs, outside files, symlinks and mismatched post IDs before processing',t=>{
  const {run,fails,cwd}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Media')));
  const {directory}=JSON.parse(run('init','media','input.json'));
  const dir=join(directory,'media');
  fs.mkdirSync(dir,{recursive:true});
  fs.writeFileSync(join(dir,'one.mp4'),'fixture');
  fs.symlinkSync(join(dir,'one.mp4'),join(dir,'link.mp4'));
  function rejectsInput(pattern,...args){
    const result=spawnSync(process.execPath,[agent,'analyze-media',...args],{cwd,encoding:'utf8'});
    assert.equal(result.status,2);
    assert.match(result.stderr,pattern);
  }
  for(const file of ['https://example.invalid/file.mp4','../product.json',join(dir,'one.mp4'),'link.mp4']){
    rejectsInput(/under the product media directory/,'--file',file);
  }
  rejectsInput(/linked media/,'--file','one.mp4','--post','tiktok:123456789123');
  rejectsInput(/invalid choice/,'--file','one.mp4','--ai','cloud');
  fails('analyze-media','--file','one.mp4','--public');
  fails('content','--from-analysis','../reports');
  assert.ok(!fs.existsSync(join(directory,'trends','analysis')));
});

test('offline discovery records a scoped owner answer without performing another search',t=>{
  const {cwd,run,fails}=workspace(t);
  fs.writeFileSync(join(cwd,'input.json'),JSON.stringify(profile('Notes')));
  const {directory}=JSON.parse(run('init','project','input.json'));
  fs.writeFileSync(join(directory,'search-results.json'),JSON.stringify([
    {platform:'reels',creator:'case',url:'https://www.instagram.com/reel/Case123/',caption:'Recover a draft'}
  ]));
  const args=['discover','--scope','launch'];
  assert.equal(JSON.parse(run(...args,'--query','recover')).pending,1);
  const answer=[...args,'--review','reels:Case123','--decision','yes'];
  fails(...answer);
  fails(...answer,'--reason','specific loss','--public');
  const result=JSON.parse(run(...answer,'--reason','specific loss','--cue','a draft'));
  assert.equal(result.pending,0);
  assert.equal(result.decisions,1);
  assert.equal(JSON.parse(run('discover','--query','recover')).decisions,0);
});
