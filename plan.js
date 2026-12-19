'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {plan,brief}=require('./engine.js');
function main(){
  const [file,csv='-',channel='tiktok',mode='avatar']=process.argv.slice(2);
  if(!file||!['avatar','screen'].includes(mode))throw Error('node plan.js product.json [observations.csv|-] [tiktok|reels] [avatar|screen]');
  const read=f=>fs.readFileSync(f,'utf8').replace(/^\uFEFF/,'');
  const run=plan(JSON.parse(read(file)),csv==='-'?'':read(csv),channel,mode==='avatar');
  const feedback=path.join(path.dirname(path.resolve(file)),'metrics','feedback.json');
  if(fs.existsSync(feedback)){
    const f=JSON.parse(read(feedback)),age=Date.now()-Date.parse(f.at);
    if(f.name===run.product.name && f.market===run.product.market && !f.paused && age>=0 && age<=48*3600*1000){
      const data=f.recommendations?.[channel==='reels'?'instagram':channel]||{};
      for(const item of run.ideas){
        const key=item.topic.keyword;
        if(Object.hasOwn(data,key)){
          const e=data[key];
          if(e.kind==='experiment' && Date.now()-Date.parse(e.measured)>48*3600*1000)continue;
          item.feedback=e;
          item.direction+=' '+e.why;
        }
      }
      run.ideas.sort((a,b)=>(b.feedback?.tier||0)-(a.feedback?.tier||0)||
        (b.feedback?.score||0)-(a.feedback?.score||0));
    }
  }
  const parent=process.env.SMM_RUNS || path.join(path.dirname(path.resolve(file)),'runs');
  fs.mkdirSync(parent,{recursive:true,mode:0o700});
  const dir=fs.mkdtempSync(path.join(parent,channel+'-'));
  const save=(name,body)=>fs.writeFileSync(path.join(dir,name),body,{flag:'wx',mode:0o600});
  run.campaign=path.basename(dir);
  run.created_at=new Date().toISOString();
  for(const item of run.ideas){
    for(const v of item.variants){
      v.id=run.campaign+'-'+v.id;
      const lines=[v.hook,item.topic.action,item.topic.result,run.product.cta], times=[0,3,9,12,15];
      const stamp=n=>'00:00:'+String(n).padStart(2,'0')+',000';
      save(v.id+'.srt',lines.map((line,i)=>[i+1,stamp(times[i])+' --> '+stamp(times[i+1]),line].join('\n')).join('\n\n')+'\n');
      save(v.id+'.txt',v.voice+'\n');
    }
    save(item.variants[0].id+'-pair.md',brief(run,item));
  }
  save('campaign.json',JSON.stringify(run,null,2)+'\n');
  save('results.csv','variant_id,post_id,views_7d,attributed_events_30d,unattributed_events_30d,notes\n'+run.ideas.flatMap(x=>x.variants.map(v=>v.id+',,,,,')).join('\n')+'\n');
  console.log(dir);
}
try{main()}catch(e){console.error(e.message);process.exitCode=1}

