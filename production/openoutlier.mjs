import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const root=fileURLToPath(new URL('../',import.meta.url));
if(!process.argv[2])throw Error('Pass a product directory');
const product=resolve(process.argv[2]);
const out=join(product,'production');
const base=join(root,'.local/openoutlier/mcp');
const home=join(product,'.local/library');
mkdirSync(home,{recursive:true,mode:0o700});
process.env.OPENOUTLIER_HOME=home;
const {applySync,store}=await import(join(base,'library.mjs'));
const sdk=join(base,'node_modules/@modelcontextprotocol/sdk/dist/esm/client');
const {Client}=await import(join(sdk,'index.js'));
const {StdioClientTransport}=await import(join(sdk,'stdio.js'));
const videos=JSON.parse(readFileSync(join(product,'intel.json'),'utf8')).videos.filter(v=>v.views!=null);
if(!videos.length) throw Error('No measured views');
const old=store().readLibrary().accounts, accounts=Object.create(null);
const keys=new Map(), scope={instagram:new Set(),tiktok:new Set()};
for(const v of videos){
  const platform={tiktok:'tiktok',reels:'instagram'}[v.platform];
  if(!platform || !/^[\w.]+$/.test(v.creator)||!/^[-\w]+$/.test(v.id)||!Number.isFinite(v.views)) throw Error('Invalid video');
  const account=(platform==='tiktok'?'tt/':'')+v.creator.toLowerCase();
  const seenAt=Date.parse(v.measured);
  if(!Number.isFinite(seenAt)) throw Error('Missing measurement date');
  keys.set(platform+'/'+v.id,v);
  scope[platform].add(account);
  const saved=old[account]?.posts?.[v.id];
  if(saved && saved.seenAt>=seenAt) continue;
  const a=accounts[account]??={...old[account],platform,posts:{...old[account]?.posts}};
  a.updatedAt=Math.max(a.updatedAt||0,seenAt);
  a.posts[v.id]={files:[],...saved,platform,code:v.id,url:v.url,owner:account,author:v.creator,
    type:'video',seenAt,takenAt:Date.parse(v.published)||null,duration:v.duration||null,
    views:v.views,likes:v.likes,comments:v.comments,shares:v.shares,saves:v.saves};
}
if(Object.keys(accounts).length) await applySync({full:true,accounts});
const client=new Client({name:'smm-agent',version:'0.3.0'});
async function call(name,args={}){
  const resp=await client.callTool({name,arguments:args});
  if(resp.isError) throw Error(resp.content[0].text.slice(0,200));
  return JSON.parse(resp.content[0].text);
}
try{
  await client.connect(new StdioClientTransport({command:process.execPath,args:[join(base,'server.mjs')],
    env:{PATH:process.env.PATH,HOME:process.env.HOME,OPENOUTLIER_HOME:home},stderr:'inherit'}));
  const tools=(await client.listTools()).tools.map(t=>t.name);
  const status=await call('bridge_status');
  console.log({tools:tools.length,extension:status.extension_connected,updatedAccounts:Object.keys(accounts).length});
  const ranking={};
  for(const [platform,names] of Object.entries(scope)){
    if(!names.size)continue;
    const found=await call('top_reels',{platform,sort:'views',include_small_accounts:true,limit:200,usernames:[...names]});
    const rows=found.reels.filter(r=>keys.has(platform+'/'+r.code)).map(r=>{
      const v=keys.get(platform+'/'+r.code);
      return {id:r.code,brand:v.brand,creator:v.creator,views:r.views,url:v.url,source:v.source,measured:v.measured,
        snapshotViews:v.views,placement:v.placement};
    });
    console.log(platform,found.matched,rows.length,rows[0]?.id,rows[0]?.views);
    ranking[platform]=rows;
  }
  if(Object.values(ranking).flat().length!==videos.length) throw Error('Incomplete MCP response. Split scope into smaller batches (200 results per query).');
  mkdirSync(out,{recursive:true});
  writeFileSync(join(out,'ranking.json'),JSON.stringify({method:'OpenOutlier MCP • top_reels • views',ranking},null,2));
}finally{await client.close()}
