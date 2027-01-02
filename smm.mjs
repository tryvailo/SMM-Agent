// Launch from the product checkout. The agent owns code, the caller owns data.
import {readFileSync,writeFileSync,mkdirSync,existsSync,lstatSync,realpathSync} from 'node:fs';
import {join,dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {parseArgs} from 'node:util';
import studio from './engine.js';

const agent=dirname(fileURLToPath(import.meta.url));
const project=realpathSync(process.cwd());
const home=join(project,'.smm-agent');
const marker=join(home,'workspace.json');
const usage='smm.mjs run [--mode sales|editorial] [--topic "topic or archive ID"] [--slug id --brief description.md] [--studio id] [--plan-only] [--max-attempts 1..5] [--from-job id] [--channel tiktok|reels] [--take A|B] [--voice-provider local|openai] [--voice name] | init <slug> [product.json] | status | visual-patterns [--studio id] [--media directory [--fps 4|8] [--faces]] | posts browser <batch> {--plan|--capture|--review|--public [--login] [--copy-links]} [--studio id] | posts {init|research|build} <batch> [--author x=cofounder --author linkedin=co-builder] [--studio id] | campaign {init|plan|handoff|scripts|storyboard|concepts|experiment|render|review} <id> [--input request.json] [--studio id] [--slot n ...] [--channel tiktok|reels] [--package id --take A|B --voice-provider local] [--visual-engine remotion] [--source cut-directory-name] [--improve-cta [--max-attempts 1..3]] | voice-status | renderer {status [--source directory]|install --source directory --digest sha256|remove} | plan [tiktok|reels] [screen|avatar] | ci | watcher {run|schedule|status|stop} [--public] [--notify] [--studio id] | compare-media [--studio id] [--post platform:id ...] | analyze-media --file clip.mp4 [--studio id] [--post platform:id] [--language en] [--library local.db] [--partial] [--refresh] [--asr auto|parakeet|whisper|apple|off] [--ocr auto|tesseract|apple|off] [--vlm auto|litert|off] [--ai auto|llama|apple|off] | content [--studio id] [--channel tiktok|reels] [--topic keyword] [--from-analysis id] [--local-model] [--library local.db] | discover [--studio id] [--library local.db] [--query phrase] [--channel tiktok|reels] [--public] [--limit 1..16] [--days 30|90] [--scope id] [--review platform:id --decision yes|no|reset --reason text --cue phrase] | trends [--studio id] [--library local.db] [--review platform:id --decision save|hide|snooze|reset] | research [--media directory] | render <variant> [--week YYYY-MM-DD] [--voice-provider local|openai] [--voice name] | calendar | revisions | metrics {run|produce|status|schedule|stop|post|repeat}';
const read=file=>JSON.parse(readFileSync(file,'utf8').replace(/^\uFEFF/,''));
function create(file,value){
  writeFileSync(file,typeof value==='string'?value:JSON.stringify(value,null,2)+'\n',{flag:'wx',mode:0o600});
}
function slug(value){
  if(typeof value!=='string'||!/^[a-z0-9][a-z0-9-]{0,62}$/.test(value))throw Error('Укажите идентификатор продукта из латинских букв нижнего регистра, цифр и дефисов.');
  return value;
}
function plain(path){
  if(lstatSync(path).isSymbolicLink())throw Error('Рабочая папка и её настройки не должны быть символьными ссылками.');
  return path;
}
function execute(program,args,extra={}){
  const result=spawnSync(program,args,{cwd:agent,stdio:'inherit',env:{...process.env,...extra}});
  if(result.error)throw result.error;
  process.exitCode=result.status??1;
}
function validateProfile(p){
  if(p?.editorialOnly!==true)return studio.validate(p);
  for(const key of ['name','market','language','audience','goal'])
    if(typeof p[key]!=='string'||!p[key].trim())throw Error('Missing editorial field '+key);
  return p;
}
function initialize(brand,profile,source=null){
  if(profile.demo)throw Error('Для реального запуска нужен собственный профиль без demo.');
  mkdirSync(home,{mode:0o700});
  create(join(home,'.gitignore'),'*\n');
  const dir=join(home,'products',brand);
  for(const part of ['media','recipes','production/weeks','renders','runs'])mkdirSync(join(dir,part),{recursive:true,mode:0o700});
  create(join(dir,'product.json'),profile);
  create(join(dir,'sources.md'),'# Источники и ограничения\n\n');
  create(join(dir,'discovery.json'),{searches:[],sites:[],watch:[]});
  create(join(dir,'links.json'),[]);
  create(join(dir,'observations.csv'),studio.columns.join(',')+'\n');
  create(marker,{version:1,brand,source});
}

const voiceOptions={'voice-provider':{type:'string'},voice:{type:'string'}};
function voiceArgs(v){
  const provider=v['voice-provider']??'local';
  if(!['local','openai'].includes(provider) || (v.voice!==undefined &&
     !(provider==='openai'?['cedar','marin','ash'].includes(v.voice):/^[ab][fm]_[a-z0-9]+$/.test(v.voice))))throw Error(usage);
  return [...(v['voice-provider']?['--voice-provider',provider]:[]),...(v.voice?['--voice',v.voice]:[])];
}
function run(args){
  const str={type:'string'};
  const {values:v}=parseArgs({args,options:{...voiceOptions,mode:str,topic:str,slug:str,brief:str,studio:str,channel:str,take:str,'max-attempts':str,'from-job':str,'plan-only':{type:'boolean'}}});
  const narration=voiceArgs(v);
  const mode=v.mode??'sales', topic=v.topic?.trim();
  if(!['sales','editorial'].includes(mode) || (mode==='editorial'
      ? !topic || topic.length>120 || (v.brief && !v.brief.endsWith('.json'))
      : v.topic!==undefined))throw Error(usage);
  const channel=v.channel??(mode==='editorial'?'reels':'tiktok'), take=v.take??'A';
  if(!['tiktok','reels'].includes(channel)||!['A','B'].includes(take))throw Error(usage);
  const attempts=v['max-attempts']??'3', from=v['from-job'];
  if(!/^[1-5]$/.test(attempts)||(from!==undefined&&(!/^[a-f0-9]{24}$/.test(from)||v.brief||v.slug)))throw Error(usage);
  let dir;
  if(project===agent){
    if(!v.studio||v.slug||v.brief)throw Error('Use --studio <slug> only for an existing studio product.');
    dir=plain(join(plain(join(agent,'products')),slug(v.studio)));
  }else{
    if(v.studio)throw Error('Run --studio only in the agent checkout.');
    const file=v.brief===undefined?null:plain(resolve(v.brief));
    if(file && (!lstatSync(file).isFile() || lstatSync(file).size>256000))throw Error('Supply a short document.');
    const source=file?createHash('sha256').update(readFileSync(file)).digest('hex'):null;
    if(!existsSync(home)){
      const brand=slug(v.slug);
      if(!file)throw Error('New workspace requires --slug and --brief.');
      let profile;
      if(file.endsWith('.json'))profile=read(file);
      else{
        const r=spawnSync('python3',['-B','-m','production.pipeline','--extract',file],
          {cwd:agent,encoding:'utf8',stdio:['ignore','pipe','inherit']});
        if(r.status!==0)throw Error('Could not extract the profile. Check your local model and description.');
        profile=JSON.parse(r.stdout);
      }
      if(mode==='sales' && profile.editorialOnly)throw Error('Use --mode editorial --topic ...');
      initialize(brand,validateProfile(profile),source);
    }
    const cfg=read(plain(join(plain(home),'workspace.json')));
    if(cfg.version!==1||(v.slug!==undefined&&v.slug!==cfg.brand)||(source&&source!==cfg.source))
      throw Error('Workspace mismatch. Edit the existing profile or choose a new product folder.');
    dir=plain(join(plain(join(home,'products')),slug(cfg.brand)));
  }
  const profile=validateProfile(read(plain(join(dir,'product.json'))));
  if(mode==='sales' && profile.editorialOnly)throw Error('Use --mode editorial --topic ...');
  if(profile.demo)throw Error('Use a real product profile.');
  execute('python3',['-B','-m','production.pipeline',dir,...narration,'--channel',channel,'--take',take,
    '--mode',mode,...(topic?['--topic',topic]:[]),'--max-attempts',attempts,...(from?['--from-job',from]:[]),
    ...(v['plan-only']?['--plan-only']:[])]);
}
function patterns(args,workspace){
  const {values:v}=parseArgs({args,options:{studio:{type:'string'},media:{type:'string'},fps:{type:'string'},faces:{type:'boolean'}}});
  if(workspace&&v.studio!==undefined)throw Error(usage);
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  if(validateProfile(read(plain(join(dir,'product.json')))).demo)throw Error('Use a real product profile.');
  return execute('python3',['-B','-m','production.patterns',dir,
    ...(v.media!==undefined?['--media',realpathSync(v.media)]:[]),...(v.fps!==undefined?['--fps='+v.fps]:[]),...(v.faces?['--faces']:[])]);
}

function posts(args,workspace){
  const flag={type:'boolean'};
  const {values:v,positionals}=parseArgs({args,allowPositionals:true,options:{
    studio:{type:'string'},author:{type:'string',multiple:true},
    plan:flag,public:flag,login:flag,'copy-links':flag,capture:flag,review:flag}});
  const [action,id]=positionals;
  const flags=['plan','public','capture','review'].filter(k=>v[k]);
  if(positionals.length!==2||!['init','research','build','browser'].includes(action)||
     flags.length!==(action==='browser'?1:0)||((v.login||v['copy-links'])&&!v.public)||
     (workspace&&v.studio!==undefined)||((action==='init')!==Boolean(v.author)))throw Error(usage);
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  const profile=validateProfile(read(plain(join(dir,'product.json'))));
  if(profile.demo)throw Error('Use a real product profile.');
  if(action==='browser')return execute('python3',['-B','-E','-m','posts.browser',dir,slug(id),'--'+flags[0],
    ...(v.login?['--login']:[]),...(v['copy-links']?['--copy-links']:[])]);
  return execute('python3',['-B','-E','-m','posts',dir,action,slug(id),...(v.author??[]).map(x=>'--author='+x)]);
}

function campaign(args,workspace){
  const str={type:'string'};
  const {values:v,positionals}=parseArgs({args,allowPositionals:true,options:{studio:str,input:str,source:str,slot:{...str,multiple:true},channel:str,package:str,take:str,'visual-engine':str,'improve-cta':{type:'boolean'},'max-attempts':str,...voiceOptions}});
  const [action,id]=positionals;
  if(positionals.length!==2||!['init','plan','handoff','scripts','storyboard','concepts','experiment','render','review'].includes(action)||(workspace&&v.studio!==undefined))throw Error(usage);
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  const profile=validateProfile(read(plain(join(dir,'product.json'))));
  if(profile.demo)throw Error('Use a real product profile.');
  if((v['improve-cta']&&action!=='render')||(v['max-attempts']!==undefined&&!v['improve-cta']))throw Error(usage);
  if(v['visual-engine']!==undefined&&action!=='render')throw Error(usage);
  if(action==='experiment'){
    if(!v.source||Object.keys(v).some(k=>!['studio','source','input','voice-provider'].includes(k))||
       (v['voice-provider']!==undefined&&v['voice-provider']!=='local'))throw Error(usage);
    return execute('python3',['-B','-m','campaign.experiment',dir,slug(id),'--source='+v.source,
      ...(v.input!==undefined?['--input='+plain(resolve(v.input))]:[]),...voiceArgs(v)]);
  }
  if(action==='concepts'||action==='review'){
    if(!v.source||Object.keys(v).some(k=>!['studio','source'].includes(k)))throw Error(usage);
    return execute('python3',['-B','-m','campaign.'+action,dir,slug(id),'--source='+v.source]);
  }
  if(v.source!==undefined)throw Error(usage);
  if(action==='storyboard'){
    if(v.input!==undefined||v.voice!==undefined||v['voice-provider']!==undefined||!v.slot?.length||
       !v.package||!v.channel||!v.take)throw Error(usage);
    return execute('python3',['-B','-m','campaign.render',dir,slug(id),'--storyboard-only','--package='+v.package,
      '--channel='+v.channel,'--take='+v.take,...v.slot.map(n=>'--slot='+n)]);
  }
  if(action==='render'){
    if(v.input!==undefined || !v.slot?.length || !v.package || !v.channel || !v.take ||
       v['voice-provider']!=='local')throw Error('Choose --package, --slot, --channel, --take and --voice-provider local');
    return execute('python3',['-B','-m','campaign.render',dir,slug(id),'--package='+v.package,
      '--channel='+v.channel,'--take='+v.take,...v.slot.map(n=>'--slot='+n),...voiceArgs(v),
      ...(v['visual-engine']!==undefined?['--visual-engine='+v['visual-engine']]:[]),
      ...(v['improve-cta']?['--improve-cta','--max-attempts='+(v['max-attempts']??3)]:[])]);
  }
  if([v.package,v.take,v.voice,v['voice-provider']].some(x=>x!==undefined))throw Error(usage);
  return execute('python3',['-B','-S','-E','-m','campaign',dir,action,slug(id),
    ...(v.input!==undefined?['--input='+plain(resolve(v.input))]:[]),
    ...(v.slot??[]).map(n=>'--slot='+n),...(v.channel!==undefined?['--channel='+v.channel]:[])]);
}

function extension(args,workspace){
  const str={type:'string'};
  const {values:v,positionals}=parseArgs({args,allowPositionals:true,options:{source:str,digest:str}});
  const [action]=positionals;
  if(positionals.length!==1||!['status','install','remove'].includes(action)||
     (action==='install')!==(v.digest!==undefined)||(action==='install'&&v.source===undefined)||
     (action==='remove'&&v.source!==undefined)||(v.digest!==undefined&&!/^[a-f0-9]{64}$/.test(v.digest)))throw Error(usage);
  return execute('python3',['-B','-m','production.engine.extensions',workspace,action,
    ...(v.source!==undefined?['--source='+resolve(v.source)]:[]),...(v.digest!==undefined?['--digest='+v.digest]:[])]);
}

function watcher(args,workspace){
  const {values:v,positionals}=parseArgs({args,allowPositionals:true,options:{studio:{type:'string'},public:{type:'boolean'},notify:{type:'boolean'}}});
  if(positionals.length!==1||!['run','schedule','status','stop'].includes(positionals[0])||
     (workspace&&v.studio!==undefined))throw Error(usage);
  if(Boolean(v.public)!==['run','schedule'].includes(positionals[0]))throw Error('Only watcher run and schedule require --public.');
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  return execute('python3',['-B','-S','-E','-m','ops.watcher',dir,...positionals,...(v.public?['--public']:[]),...(v.notify?['--notify']:[])]);
}

function compareMedia(args,workspace){
  const {values:v}=parseArgs({args,options:{studio:{type:'string'},post:{type:'string',multiple:true}}});
  if(workspace && v.studio!==undefined)throw Error(usage);
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  return execute('python3',['-B','-E','-m','trends.story_pairs',dir,...(v.post??[]).map(id=>'--post='+id)]);
}

function analyzeMedia(args,workspace){
  const str={type:'string'},flag={type:'boolean'};
  const {values:v}=parseArgs({args,options:{studio:str,file:str,post:str,language:str,library:str,
    asr:str,ocr:str,vlm:str,ai:str,partial:flag,refresh:flag}});
  if(!v.file || (workspace&&v.studio!==undefined) || (v.library&&!v.post))throw Error(usage);
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  const options=['file','post','language','asr','ocr','vlm','ai'].filter(k=>v[k]!==undefined).map(k=>'--'+k+'='+v[k]);
  return execute('python3',['-B','-E','-m','production.analyze_media',dir,...options,
    ...(v.library?['--library',plain(resolve(v.library))]:[]),...(v.partial?['--partial']:[]),
    ...(v.refresh?['--refresh']:[])]);
}

function content(args,workspace){
  const str={type:'string'};
  const {values:v}=parseArgs({args,options:{studio:str,library:str,channel:str,topic:str,'from-analysis':str,'local-model':{type:'boolean'}}});
  if(workspace&&v.studio!==undefined)throw Error('Use --studio only in the agent checkout.');
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  const profile=validateProfile(read(plain(join(dir,'product.json'))));
  if(profile.demo||profile.editorialOnly)throw Error('Use a real sales profile.');
  const db=v.library!==undefined?['--library',plain(resolve(v.library))]:[];
  const local=v['local-model'];
  return execute('python3',['-B','-E',...(local?[]:['-S']),'-m','trends.content',dir,...db,
    '--channel',v.channel??'tiktok',...(v.topic!==undefined?['--topic',v.topic]:[]),...(v['from-analysis']!==undefined?['--from-analysis='+v['from-analysis']]:[]),
    ...(local?['--local-model']:[])]);
}

function discover(args,workspace){
  const str={type:'string'};
  const {values:v}=parseArgs({args,options:{studio:str,library:str,scope:str,days:str,review:str,decision:str,reason:str,cue:str,query:{...str,multiple:true},channel:str,limit:str,public:{type:'boolean'}}});
  if(workspace&&v.studio!==undefined)throw Error('Use --studio only in the agent checkout.');
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  if((v.days!==undefined&&!['30','90'].includes(v.days))||
     (v.limit!==undefined&&!/^(?:[1-9]|1[0-6])$/.test(v.limit))||
     (v.channel!==undefined&&!['tiktok','reels'].includes(v.channel)))throw Error(usage);
  return execute('python3',['-B','-S','-E','-m','trends.discovery',dir,
    ...(v.library!==undefined?['--library',plain(resolve(v.library))]:[]),
    ...['scope','days','review','decision','reason','cue'].filter(k=>v[k]!==undefined).map(k=>'--'+k+'='+v[k]),
    ...(v.query||[]).map(q=>'--query='+q),...(v.channel!==undefined?['--channel='+v.channel]:[]),
    ...(v.limit!==undefined?['--limit='+v.limit]:[]),...(v.public?['--public']:[])]);
}

function trends(args,workspace){
  const str={type:'string'};
  const {values:v}=parseArgs({args,options:{studio:str,library:str,review:str,decision:str}});
  if(workspace&&v.studio!==undefined)throw Error('Use --studio only in the agent checkout.');
  const dir=workspace||plain(join(plain(join(agent,'products')),slug(v.studio)));
  const db=v.library!==undefined?['--library',plain(resolve(v.library))]:[];
  return execute('python3',['-B','-S','-E','-m','trends',dir,...db,
    ...(v.review!==undefined?['--review='+v.review]:[]),...(v.decision!==undefined?['--decision='+v.decision]:[])]);
}

function main([action,...args]){
  if(action==='run')return run(args);
  if(!action||action==='--help')return console.log(usage);
  if(action==='visual-patterns'&&project===agent)return patterns(args);
  if(action==='posts'&&project===agent)return posts(args);
  if(action==='campaign'&&project===agent)return campaign(args);
  if(action==='watcher'&&project===agent)return watcher(args);
  if(action==='compare-media'&&project===agent)return compareMedia(args);
  if(action==='analyze-media'&&project===agent)return analyzeMedia(args);
  if(action==='content'&&project===agent)return content(args);
  if(action==='discover'&&project===agent)return discover(args);
  if(action==='trends'&&project===agent)return trends(args);
  if(project===agent)throw Error('Запустите из папки продукта, а не из репозитория агента.');
  if(action==='init'){
    if(args.length>2)throw Error(usage);
    const brand=slug(args[0]);
    if(existsSync(home))throw Error('Workspace exists. Use status.');
    initialize(brand,args[1]?validateProfile(read(resolve(args[1]))):read(join(agent,'templates/product.json')));
  }
  if(!existsSync(marker))throw Error('В этой папке нет контекста. '+usage);
  plain(home);
  const config=read(plain(marker));
  if(config.version!==1)throw Error('Неизвестная версия контекста');
  const brand=slug(config.brand);
  const dir=plain(join(plain(join(home,'products')),brand));
  const profile=plain(join(dir,'product.json'));
  const p=read(profile);
  let problem;
  try{validateProfile(p);if(p.demo)throw Error('Учебный профиль');}catch(err){problem=err.message;}
  const port=process.env.SMM_PORT||String(48000+parseInt(createHash('sha256').update(home).digest('hex').slice(0,4),16)%12000);
  if(['init','status'].includes(action)){
    console.log(JSON.stringify({brand,directory:dir,profile,ready:!problem,problem,calendarPort:port},null,2));
    return;
  }
  if(action==='voice-status'){
    if(args.length)throw Error(usage);
    const check=spawnSync(process.execPath,[join(agent,'production/engine/openai/speak.mjs'),project,'--available'],{stdio:'ignore'});
    if(![0,2].includes(check.status))throw Error('Cannot check OpenAI configuration.');
    console.log(JSON.stringify({openaiKeyPresent:check.status===0,recommended:'local'}));
    return;
  }
  if(problem)throw Error(problem);
  const node=(file,a,env)=>execute(process.execPath,[join(agent,file),...a],env);
  const python=(...a)=>execute('python3',a);
  switch(action){
    case 'visual-patterns':
      return patterns(args,dir);
    case 'posts':
      return posts(args,dir);
    case 'campaign':
      return campaign(args,dir);
    case 'renderer':
      return extension(args,dir);
    case 'watcher':
      return watcher(args,dir);
    case 'compare-media':
      return compareMedia(args,dir);
    case 'analyze-media':
      return analyzeMedia(args,dir);
    case 'content':
      return content(args,dir);
    case 'discover':
      return discover(args,dir);
    case 'trends':
      return trends(args,dir);
    case 'metrics':
      return python('-B','-m','ops',dir,...args);
    case 'plan':
      if(args.length>2)throw Error(usage);
      return node('plan.js',[profile,plain(join(dir,'observations.csv')),args[0]||'tiktok',args[1]||'screen'],{SMM_RUNS:plain(join(dir,'runs'))});
    case 'ci':
      if(args.some(a=>!['--discover','--watch','--refresh'].includes(a)))throw Error(usage);
      return python('-m','ci',dir,...args);
    case 'research': {
      if(args.length&&!(args.length===2&&args[0]==='--media'))throw Error(usage);
      const media=args.length?['--media',realpathSync(args[1])]:[];
      return python('production/run.py',dir,'--local',...media);
    }
    case 'render': {
      const {values:v,positionals}=parseArgs({args,allowPositionals:true,options:{...voiceOptions,week:{type:'string'}}});
      if(positionals.length!==1||!/^[-a-z0-9]+-[AB]$/.test(positionals[0]))throw Error(usage);
      return python('-m','production.engine',dir,positionals[0],...voiceArgs(v),...(v.week!==undefined?['--week',v.week]:[]));
    }
    case 'calendar':
    case 'revisions':
      if(args.length)throw Error(usage);
      return node('calendar/'+(action==='calendar'?'server':'revisions')+'.mjs',[],{
        STUDIO_ROOT:home,SMM_DATA:join(home,'.local','calendar'),SMM_PORT:port});
    default: throw Error(usage);
  }
}
try{main(process.argv.slice(2))}catch(e){console.error(e.message);process.exitCode=1}

