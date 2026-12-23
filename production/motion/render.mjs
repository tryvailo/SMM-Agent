// Deliberately use a local headless shell. Never fetch a browser during production.
import {bundle} from '@remotion/bundler';
import {selectComposition,renderFrames} from '@remotion/renderer';
import {access,readFile,writeFile} from 'node:fs/promises';
import {constants} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const job=resolve(process.argv[2]);
const browserExecutable=process.env.SMM_CHROME;
if(!browserExecutable)throw Error('Set SMM_CHROME to a local Chrome Headless Shell executable');
await access(browserExecutable,constants.X_OK);
const inputProps=JSON.parse(await readFile(join(job,'motion.json'),'utf8'));
const serveUrl=await bundle({
  entryPoint:fileURLToPath(new URL('./composition.jsx',import.meta.url)),
  outDir:join(job,'bundle'),publicDir:join(job,'public'),enableCaching:false,
});
const config={serveUrl,inputProps,browserExecutable,logLevel:'error'};
const composition=await selectComposition({...config,id:'Campaign'});
await renderFrames({
  ...config,composition,concurrency:2,muted:true,imageFormat:'jpeg',jpegQuality:97,
  outputDir:null,onStart:()=>{},onFrameUpdate:()=>{},
  onFrameBuffer:(buf,i)=>writeFile(join(job,'sequence',i+'.jpg'),buf,{flag:'wx'}),
});
